"""
FastAPI application for DevMind, an AI-powered coding assistant.
"""
import os
import json
import time
import asyncio
import hashlib
import logging
from collections import defaultdict
from datetime import datetime
from typing import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse
from starlette.middleware.base import BaseHTTPMiddleware
from dotenv import load_dotenv

from models.schemas import (
    IngestRequest, IngestResponse, ChatRequest,
    ExecuteRequest, ExecuteResponse, RepoInfo,
    IngestionProgress, IngestionStatus,
)
from agent.nodes import DEFAULT_GEMINI_FALLBACK_MODEL, DEFAULT_GEMINI_MODEL

load_dotenv()

# Track server start time for uptime reporting
START_TIME = time.time()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("devmind")

# In-memory store for ingestion progress (keyed by repo_id)
ingestion_jobs: dict[str, list[IngestionProgress]] = {}
ingestion_locks: dict[str, asyncio.Event] = {}

# Track currently active ingestion jobs (prevents duplicate concurrent ingestion)
active_ingestions: set[str] = set()

# 
# CORS configuration  read from environment
# 
_raw_origins = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://localhost:3000"
)
allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]


# 
# Rate Limiter  sliding window, in-process dict
# NOTE: single-worker asyncio only (not thread-safe for multi-process deploys)
# 
class RateLimiter:
    """
    In-memory sliding-window rate limiter.
    Stores {client_ip: [timestamp, ...]} and counts requests within the window.
    Not thread-safe for multi-process deployments  use Redis for those.
    """

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._store: dict[str, list[float]] = defaultdict(list)
        self._check_count = 0

    def check(self, client_ip: str) -> None:
        """Raise HTTP 429 if the client has exceeded the rate limit."""
        now = time.time()
        cutoff = now - self.window_seconds

        # Clean up old timestamps for this IP
        self._store[client_ip] = [t for t in self._store[client_ip] if t > cutoff]

        if len(self._store[client_ip]) >= self.max_requests:
            # Calculate seconds until the oldest request falls out of the window
            oldest = self._store[client_ip][0]
            retry_after = int(self.window_seconds - (now - oldest)) + 1
            raise HTTPException(
                status_code=429,
                detail={
                    "error": f"Rate limit exceeded. Try again in {retry_after} seconds.",
                    "code": "RATE_LIMIT_EXCEEDED",
                    "retry_after": retry_after,
                },
                headers={"Retry-After": str(retry_after)},
            )

        self._store[client_ip].append(now)

        # Periodically clean up all stale entries to prevent memory growth
        self._check_count += 1
        if self._check_count % 100 == 0:
            for ip in list(self._store.keys()):
                self._store[ip] = [t for t in self._store[ip] if t > cutoff]
                if not self._store[ip]:
                    del self._store[ip]


# Create limiter instances
ingest_limiter = RateLimiter(max_requests=5, window_seconds=60)
chat_limiter = RateLimiter(max_requests=30, window_seconds=60)
execute_limiter = RateLimiter(max_requests=20, window_seconds=60)

MAX_HISTORY_LENGTH = 20  # Max conversation turns passed to the agent


# 
# Request body size middleware (max 1 MB)
# 
class MaxBodySizeMiddleware(BaseHTTPMiddleware):
    """Reject requests with Content-Length > 1MB to prevent large payload attacks."""

    MAX_BODY_SIZE = 1 * 1024 * 1024  # 1 MB

    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > self.MAX_BODY_SIZE:
            return JSONResponse(
                {"error": "Request body too large. Maximum size is 1MB.", "code": "REQUEST_TOO_LARGE"},
                status_code=413,
            )
        return await call_next(request)


# 
# Application lifespan  startup & shutdown
# 
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    gemini_model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    gemini_fallback_model = os.getenv("GEMINI_FALLBACK_MODEL", DEFAULT_GEMINI_FALLBACK_MODEL)
    chroma_path = os.getenv("CHROMA_DB_PATH", "./chroma_db")
    repos_path = os.getenv("REPOS_TEMP_PATH", "./tmp/devmind_repos")
    max_repo_mb = os.getenv("MAX_REPO_SIZE_MB", "200")
    sandbox_timeout = os.getenv("DOCKER_SANDBOX_TIMEOUT", "10")

    #  1. Validate GEMINI_API_KEY 
    if not gemini_key:
        logger.error("GEMINI_API_KEY is not set. DevMind cannot start without it.")
        logger.error("   Set GEMINI_API_KEY in backend/.env and restart.")
        # Don't hard-exit; allow startup so health endpoint can report the issue,
        # but log prominently so ops teams notice immediately.

    #  2. Log full configuration 
    logger.info("DevMind starting up...")
    logger.info(f"  ChromaDB path:    {chroma_path}")
    logger.info(f"  Repos temp path:  {repos_path}")
    logger.info(f"  Max repo size:    {max_repo_mb} MB")
    logger.info(f"  Sandbox timeout:  {sandbox_timeout}s")
    logger.info(f"  Gemini model:     {gemini_model}")
    logger.info(f"  Gemini fallback:  {gemini_fallback_model}")
    logger.info(f"  Gemini API key:   {'configured' if gemini_key else 'MISSING'}")
    logger.info(f"  CORS origins:     {allowed_origins}")

    #  3. Validate ChromaDB is writable 
    try:
        from db.chroma import chroma_manager
        test_col = chroma_manager.client.get_or_create_collection("startuptest")
        test_col.upsert(ids=["t1"], documents=["startup check"], metadatas=[{"ok": "1"}])
        test_col.query(query_texts=["startup"], n_results=1)
        chroma_manager.client.delete_collection("startuptest")
        logger.info("  ChromaDB:         writable")
    except Exception as e:
        logger.error(f"  ChromaDB:         ERROR - {e}")

    #  4. Pre-load sentence-transformers model 
    loop = asyncio.get_event_loop()
    try:
        await loop.run_in_executor(None, _preload_embedding_model)
        logger.info("  Embedding model:  loaded")
    except Exception as e:
        logger.warning(f"  Embedding model:  could not pre-load - {e}")

    #  5. Check Docker + pre-pull sandbox images 
    docker_available = False
    if not os.getenv("DEVMIND_SKIP_IMAGE_PULL"):
        try:
            from sandbox.executor import pull_images, _check_docker
            docker_available = _check_docker()
            if docker_available:
                await loop.run_in_executor(None, pull_images)
                logger.info("  Docker sandbox:   available + images pulled")
            else:
                logger.info("  Docker sandbox:   unavailable; subprocess fallback active")
        except Exception as e:
            logger.warning(f"  Docker sandbox:   error - {e}")

    yield

    logger.info("DevMind shutting down...")


def _preload_embedding_model():
    """Pre-download and cache the embedding model."""
    from sentence_transformers import SentenceTransformer
    SentenceTransformer("all-MiniLM-L6-v2")


# 
# FastAPI app setup
# 
app = FastAPI(
    title="DevMind API",
    description="AI-powered coding assistant with RAG",
    version="1.0.0",
    lifespan=lifespan,
)

# Add middlewares (order matters  outermost first)
app.add_middleware(MaxBodySizeMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)


# 
# Helper: structured error response
# 
def _err(status: int, error: str, code: str, detail: str = "") -> HTTPException:
    """Return a structured HTTPException with consistent error shape."""
    body: dict = {"error": error, "code": code}
    if detail and os.getenv("DEBUG"):
        body["detail"] = detail
    return HTTPException(status_code=status, detail=body)


# 
# POST /api/ingest  Index a GitHub repository
# 
@app.post("/api/ingest", response_model=IngestResponse)
async def ingest_repository(
    request: Request,
    body: IngestRequest,
    background_tasks: BackgroundTasks,
):
    """Clone, parse, and embed a GitHub repository."""
    ingest_limiter.check(request.client.host)

    repo_url = body.repo_url
    repo_id = hashlib.sha256(repo_url.encode()).hexdigest()[:16]
    repo_name = "/".join(repo_url.rstrip("/").split("/")[-2:])

    # Prevent duplicate concurrent ingestion of the same repo
    if repo_id in active_ingestions:
        raise _err(
            409,
            "This repository is currently being indexed. Please wait for it to complete.",
            "REPO_ALREADY_INDEXING",
        )

    # Short-circuit if already indexed
    try:
        from db.chroma import chroma_manager
        existing = chroma_manager.get_collection_info(repo_id)
        if existing:
            try:
                chroma_manager.store_repo_metadata(
                    repo_id=repo_id,
                    repo_name=repo_name,
                    repo_url=repo_url,
                    files_indexed=existing.get("files_indexed", 0),
                    chunks_created=existing.get("chunks_created", 0),
                    languages=[],
                )
            except Exception:
                pass

            return IngestResponse(
                repo_id=repo_id,
                status="already_indexed",
                repo_name=repo_name,
                files_indexed=existing.get("files_indexed", 0),
                chunks_created=existing.get("chunks_created", 0),
            )
    except Exception:
        pass

    # Initialise progress tracking
    ingestion_jobs[repo_id] = []
    ingestion_locks[repo_id] = asyncio.Event()
    active_ingestions.add(repo_id)

    background_tasks.add_task(_run_ingestion, repo_url, repo_id, repo_name)

    return IngestResponse(
        repo_id=repo_id,
        status="started",
        repo_name=repo_name,
    )


async def _run_ingestion(repo_url: str, repo_id: str, repo_name: str):
    """Background task: clone, parse, and embed the repository."""
    loop = asyncio.get_event_loop()
    try:
        # Stage 1: Clone
        _emit_progress(repo_id, IngestionStatus.CLONING, "Cloning repository...", 0.0)

        from ingestion.cloner import clone_repo
        clone_result = await loop.run_in_executor(None, clone_repo, repo_url, repo_id)
        local_path, file_list = clone_result

        _emit_progress(
            repo_id, IngestionStatus.CLONING,
            f"Cloned {len(file_list)} files", 0.25,
            files_indexed=len(file_list),
        )

        # Stage 2: Parse
        _emit_progress(repo_id, IngestionStatus.PARSING, "Parsing code structure...", 0.3)

        from ingestion.parser import parse_repository
        chunks = await loop.run_in_executor(None, parse_repository, local_path, repo_id)

        languages = list(set(c.language for c in chunks if c.language))

        _emit_progress(
            repo_id, IngestionStatus.PARSING,
            f"Parsed {len(chunks)} code chunks across {len(languages)} languages",
            0.5, files_indexed=len(file_list), chunks_created=len(chunks),
        )

        # Stage 3: Embed
        _emit_progress(repo_id, IngestionStatus.EMBEDDING, "Generating embeddings...", 0.55)

        from ingestion.embedder import embed_chunks
        await loop.run_in_executor(None, embed_chunks, chunks, repo_id)

        from db.chroma import chroma_manager
        chroma_manager.store_repo_metadata(
            repo_id=repo_id,
            repo_name=repo_name,
            repo_url=repo_url,
            files_indexed=len(file_list),
            chunks_created=len(chunks),
            languages=languages,
        )

        _emit_progress(
            repo_id, IngestionStatus.COMPLETE,
            "Repository indexed successfully!",
            1.0, files_indexed=len(file_list), chunks_created=len(chunks),
        )

    except Exception as e:
        logger.error(f"Ingestion failed for {repo_id}: {e}", exc_info=True)
        _emit_progress(repo_id, IngestionStatus.ERROR, f"Error: {str(e)}", 0.0)

    finally:
        active_ingestions.discard(repo_id)
        if repo_id in ingestion_locks:
            ingestion_locks[repo_id].set()


def _emit_progress(
    repo_id: str, status: IngestionStatus, detail: str, progress: float,
    files_indexed: int = 0, chunks_created: int = 0,
):
    """Emit a progress update for SSE consumers."""
    update = IngestionProgress(
        status=status,
        stage=status.value,
        detail=detail,
        progress=progress,
        files_indexed=files_indexed,
        chunks_created=chunks_created,
    )
    if repo_id in ingestion_jobs:
        ingestion_jobs[repo_id].append(update)


# 
# GET /api/ingest/status/{repo_id}  SSE progress
# 
@app.get("/api/ingest/status/{repo_id}")
async def ingest_status(repo_id: str):
    """Stream ingestion progress updates via SSE."""
    if repo_id not in ingestion_jobs:
        raise _err(404, "Ingestion job not found", "REPO_NOT_FOUND")

    async def event_generator() -> AsyncGenerator[dict, None]:
        sent_count = 0
        while True:
            updates = ingestion_jobs.get(repo_id, [])
            while sent_count < len(updates):
                update = updates[sent_count]
                yield {
                    "event": "progress",
                    "data": update.model_dump_json(),
                }
                sent_count += 1

                if update.status in (IngestionStatus.COMPLETE, IngestionStatus.ERROR):
                    return

            await asyncio.sleep(0.3)

    return EventSourceResponse(event_generator())


# 
# POST /api/chat  Chat with the AI agent (SSE)
# 
@app.post("/api/chat")
async def chat(request: Request, body: ChatRequest):
    """Stream AI agent response tokens via SSE."""
    chat_limiter.check(request.client.host)

    from agent.graph import build_graph
    from agent.state import AgentState

    repo_id = body.repo_id

    # Verify repo exists
    try:
        from db.chroma import chroma_manager
        chroma_manager.get_collection(repo_id)
    except Exception:
        raise _err(404, "Repository not found. Please index it first.", "REPO_NOT_FOUND")

    # Trim conversation history to prevent context overflow
    history = body.conversation_history
    if len(history) > MAX_HISTORY_LENGTH:
        history = history[-MAX_HISTORY_LENGTH:]

    messages = [{"role": m.role, "content": m.content} for m in history]
    messages.append({"role": "user", "content": body.message})

    graph = build_graph()

    initial_state: AgentState = {
        "messages": messages,
        "repo_id": repo_id,
        "retrieved_chunks": [],
        "should_execute": False,
        "execution_result": None,
        "final_response": "",
    }

    async def event_generator() -> AsyncGenerator[dict, None]:
        try:
            async for event in graph.astream_events(initial_state, version="v2"):
                kind = event.get("event", "")

                if kind == "on_chat_model_stream":
                    chunk = event.get("data", {}).get("chunk")
                    if chunk and hasattr(chunk, "content") and chunk.content:
                        yield {
                            "event": "token",
                            "data": json.dumps({"token": chunk.content}),
                        }

                elif kind == "on_chain_end" and event.get("name") == "retrieve":
                    output = event.get("data", {}).get("output", {})
                    chunks = output.get("retrieved_chunks", [])
                    if chunks:
                        yield {
                            "event": "context",
                            "data": json.dumps({
                                "chunks_found": len(chunks),
                                "files": list(set(
                                    c.get("file_path", "") for c in chunks
                                )),
                            }),
                        }

                elif kind == "on_chain_end" and event.get("name") == "execute":
                    output = event.get("data", {}).get("output", {})
                    exec_result = output.get("execution_result")
                    if exec_result:
                        yield {
                            "event": "execution",
                            "data": json.dumps(exec_result),
                        }

            yield {"event": "done", "data": json.dumps({"status": "complete"})}

        except Exception as e:
            logger.error(f"Chat stream error: {e}", exc_info=True)
            yield {
                "event": "error",
                "data": json.dumps({"error": str(e), "code": "GEMINI_ERROR"}),
            }

    return EventSourceResponse(event_generator())


# 
# POST /api/execute  Execute code in sandbox
# 
@app.post("/api/execute", response_model=ExecuteResponse)
async def execute_code(request: Request, body: ExecuteRequest):
    """Execute code in a sandboxed Docker container."""
    execute_limiter.check(request.client.host)

    from sandbox.executor import execute_code as run_code

    loop = asyncio.get_event_loop()
    try:
        result = await loop.run_in_executor(None, run_code, body.code, body.language)
        return ExecuteResponse(
            stdout=result["stdout"],
            stderr=result["stderr"],
            exit_code=result["exit_code"],
            execution_time_ms=result["execution_time_ms"],
        )
    except Exception as e:
        logger.error(f"Execution error: {e}", exc_info=True)
        return ExecuteResponse(
            stdout="",
            stderr=str(e),
            exit_code=1,
            execution_time_ms=0,
        )


# 
# GET /api/repos  List indexed repositories
# 
@app.get("/api/repos")
async def list_repos():
    """Return list of all indexed repositories."""
    try:
        from db.chroma import chroma_manager
        repos = chroma_manager.list_repos()
        return {"repos": repos}
    except Exception as e:
        logger.error(f"Error listing repos: {e}")
        return {"repos": []}


# 
# DELETE /api/repos/{repo_id}  Delete a repo
# 
@app.delete("/api/repos/{repo_id}")
async def delete_repo(repo_id: str):
    """Delete an indexed repository and its chunks."""
    try:
        from db.chroma import chroma_manager
        chroma_manager.delete_collection(repo_id)
        return {"status": "deleted", "repo_id": repo_id}
    except Exception as e:
        raise _err(404, str(e), "REPO_NOT_FOUND")


# 
# GET /api/repos/{repo_id}/files  list indexed files
# 
@app.get("/api/repos/{repo_id}/files")
async def get_repo_files(repo_id: str):
    """Return the list of all indexed file paths for a repository."""
    try:
        from db.chroma import chroma_manager
        collection = chroma_manager.get_collection(repo_id)
        results = collection.get(include=["metadatas"], limit=10000)
        if results and results["metadatas"]:
            files = sorted(set(
                m.get("file_path", "") for m in results["metadatas"]
                if m.get("file_path")
            ))
            return {"repo_id": repo_id, "files": files}
        return {"repo_id": repo_id, "files": []}
    except Exception as e:
        raise _err(404, str(e), "REPO_NOT_FOUND")


# 
# GET /api/health  Comprehensive health check
# 
@app.get("/api/health")
async def health_check():
    """Comprehensive system health status."""
    # Check ChromaDB connectivity
    chroma_status = "unknown"
    try:
        from db.chroma import chroma_manager
        chroma_manager.client.heartbeat()
        chroma_status = "connected"
    except Exception as e:
        chroma_status = f"error: {str(e)[:50]}"

    # Check Docker availability (2s timeout to keep health check fast)
    docker_status = "unknown"
    try:
        import docker
        try:
            dc = docker.from_env(timeout=2)
        except Exception:
            dc = docker.DockerClient(base_url="npipe:////./pipe/docker_engine", timeout=2)
        dc.ping()
        docker_status = "available"
    except Exception:
        docker_status = "unavailable (subprocess fallback active)"

    # Gemini API key presence (don't actually call it  costs money)
    gemini_configured = bool(os.getenv("GEMINI_API_KEY"))

    return {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat(),
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "chroma": chroma_status,
        "docker": docker_status,
        "gemini_configured": gemini_configured,
        "gemini_model": os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
        "gemini_fallback_model": os.getenv("GEMINI_FALLBACK_MODEL", DEFAULT_GEMINI_FALLBACK_MODEL),
        "version": "1.0.0",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", 8000)),
        reload=True,
    )

