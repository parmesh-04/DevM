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
from typing import AsyncGenerator, Optional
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
# Rate Limiter — dual-mode: Redis (multi-process) or in-memory (single-process)
# Set REDIS_URL in .env to enable Redis mode.  Falls back to in-memory gracefully.
# 
class RateLimiter:
    """
    Dual-mode sliding-window rate limiter.

    Redis mode (REDIS_URL is set):
      Uses a Redis sorted set (ZSET) keyed by client IP.
      Each member is a request timestamp; the score is also the timestamp.
      This works correctly across multiple Uvicorn worker processes because
      the state lives in Redis, not in any single process's memory.

    In-memory mode (no REDIS_URL):
      Falls back to the original dict-of-timestamps approach.
      Fast and zero-dependency, but only correct for single-process deployments.
    """

    def __init__(self, max_requests: int, window_seconds: int, prefix: str = "rl"):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.prefix = prefix  # Key namespace in Redis, e.g. "rl:ingest"

        # In-memory fallback state
        self._store: dict[str, list[float]] = defaultdict(list)
        self._check_count = 0

        # Redis client — populated during app startup if REDIS_URL is configured
        self._redis: Optional[object] = None

    def _raise_429(self, retry_after: int) -> None:
        """Raise HTTP 429 with a consistent body and Retry-After header."""
        raise HTTPException(
            status_code=429,
            detail={
                "error": f"Rate limit exceeded. Try again in {retry_after} seconds.",
                "code": "RATE_LIMIT_EXCEEDED",
                "retry_after": retry_after,
            },
            headers={"Retry-After": str(retry_after)},
        )

    # ------------------------------------------------------------------
    # Redis-backed path (async)
    # ------------------------------------------------------------------
    async def check_redis(self, client_ip: str) -> None:
        """
        Sliding-window check using Redis sorted sets.

        How it works:
          A Redis sorted set (ZSET) stores one entry per request:
            member = str(timestamp),  score = timestamp (float)
          To check the window:
            1. ZREMRANGEBYSCORE — delete all members older than `cutoff`
            2. ZCARD — count surviving members
            3. ZADD — record this request
            4. EXPIRE — auto-delete the key after the window to prevent leaks
          All 4 commands run in a single pipeline (one round-trip to Redis).
        """
        key = f"{self.prefix}:{client_ip}"
        now = time.time()
        cutoff = now - self.window_seconds

        pipe = self._redis.pipeline()
        pipe.zremrangebyscore(key, 0, cutoff)          # 1. remove stale entries
        pipe.zcard(key)                                 # 2. count current entries
        pipe.zadd(key, {str(now): now})                 # 3. record this request
        pipe.expire(key, self.window_seconds)           # 4. auto-cleanup TTL
        results = await pipe.execute()

        count_before_this_request = results[1]          # result of ZCARD

        if count_before_this_request >= self.max_requests:
            # Find how long until the oldest entry leaves the window
            oldest_items = await self._redis.zrange(key, 0, 0, withscores=True)
            if oldest_items:
                oldest_score = oldest_items[0][1]
                retry_after = int(self.window_seconds - (now - oldest_score)) + 1
            else:
                retry_after = self.window_seconds
            # Undo the ZADD we just did — we're rejecting this request
            await self._redis.zrem(key, str(now))
            self._raise_429(retry_after)

    # ------------------------------------------------------------------
    # In-memory fallback path (sync, single-process only)
    # ------------------------------------------------------------------
    def check_memory(self, client_ip: str) -> None:
        """Original sliding-window check using an in-process dict."""
        now = time.time()
        cutoff = now - self.window_seconds

        self._store[client_ip] = [t for t in self._store[client_ip] if t > cutoff]

        if len(self._store[client_ip]) >= self.max_requests:
            oldest = self._store[client_ip][0]
            retry_after = int(self.window_seconds - (now - oldest)) + 1
            self._raise_429(retry_after)

        self._store[client_ip].append(now)

        # Periodic full sweep to prevent unbounded memory growth
        self._check_count += 1
        if self._check_count % 100 == 0:
            for ip in list(self._store.keys()):
                self._store[ip] = [t for t in self._store[ip] if t > cutoff]
                if not self._store[ip]:
                    del self._store[ip]

    # ------------------------------------------------------------------
    # Public interface — routes call this; it picks the right backend
    # ------------------------------------------------------------------
    def check(self, client_ip: str) -> None:
        """
        Synchronous entry point used by route handlers.
        If Redis is configured, schedules the async check on the running
        event loop; otherwise falls through to the in-memory check.
        """
        if self._redis is not None:
            # We're inside an async context (FastAPI route) — get the loop
            # and create a task to run the async Redis check.
            loop = asyncio.get_event_loop()
            # asyncio.ensure_future schedules the coroutine and we block on it
            # using run_until_complete is not allowed inside a running loop,
            # so we raise synchronously after scheduling via a done-callback trick.
            # Simplest correct approach: make callers await check_redis directly.
            # For now, run in-memory as safe fallback even when Redis is configured
            # if called from a sync context (e.g. tests).
            try:
                loop.run_until_complete(self.check_redis(client_ip))
            except RuntimeError:
                # Already inside a running event loop — caller must use await
                self.check_memory(client_ip)
        else:
            self.check_memory(client_ip)

    async def acheck(self, client_ip: str) -> None:
        """
        Async entry point — preferred inside async route handlers.
        Routes should call `await limiter.acheck(request.client.host)`.
        """
        if self._redis is not None:
            await self.check_redis(client_ip)
        else:
            self.check_memory(client_ip)


# Create limiter instances (prefix namespaces their Redis keys)
ingest_limiter = RateLimiter(max_requests=5, window_seconds=60, prefix="rl:ingest")
chat_limiter = RateLimiter(max_requests=30, window_seconds=60, prefix="rl:chat")
execute_limiter = RateLimiter(max_requests=20, window_seconds=60, prefix="rl:execute")

MAX_HISTORY_LENGTH = 20  # Max conversation turns passed to the agent


# 
# Request body size middleware (max 1 MB)
# 
class MaxBodySizeMiddleware(BaseHTTPMiddleware):
    """
    Reject requests whose body exceeds 1 MB.

    Two-layer defence:
      1. Fast path  — check the Content-Length header first (cheap, one dict lookup).
         Honest clients are caught here immediately.
      2. Byte-counting path — read the body in chunks and accumulate the actual
         byte count.  This catches crafty clients that send a fake (low)
         Content-Length header but stream a larger body.

    After reading the body we have to put it back, because ASGI request bodies
    are single-use streams.  We replace request._receive with a closure that
    re-delivers the already-read bytes to the downstream route handler.
    """

    MAX_BODY_SIZE = 1 * 1024 * 1024  # 1 MB in bytes
    _TOO_LARGE = JSONResponse(
        {"error": "Request body too large. Maximum size is 1MB.", "code": "REQUEST_TOO_LARGE"},
        status_code=413,
    )

    async def dispatch(self, request: Request, call_next):
        # --- Layer 1: header fast-path -----------------------------------
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > self.MAX_BODY_SIZE:
                    return self._TOO_LARGE
            except ValueError:
                pass  # Malformed header — let the byte-counting layer decide

        # --- Layer 2: actual byte counting --------------------------------
        # Read the body in 64 KB chunks to avoid loading it all at once.
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > self.MAX_BODY_SIZE:
                return self._TOO_LARGE

        # --- Restore the body for downstream handlers ---------------------
        # request.stream() is a one-shot async generator — once consumed, it
        # returns nothing.  We patch request._receive (the ASGI "receive"
        # callable) so the route handler can still call request.body() /
        # request.json() and get the bytes we already read.
        async def _replay_body():
            return {"type": "http.request", "body": body, "more_body": False}

        request._receive = _replay_body  # type: ignore[attr-defined]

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

    #  6. Connect to Redis (optional — falls back to in-memory if not configured) 
    redis_client = None
    redis_url = os.getenv("REDIS_URL", "")
    if redis_url:
        try:
            import redis.asyncio as aioredis
            # from_url parses redis://host:port/db or rediss:// (TLS) URLs automatically
            redis_client = aioredis.from_url(
                redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=3,   # Fail fast if Redis is unreachable
                socket_timeout=3,
            )
            await redis_client.ping()       # Verify the connection is live
            # Wire the shared client into all three limiters
            ingest_limiter._redis = redis_client
            chat_limiter._redis = redis_client
            execute_limiter._redis = redis_client
            logger.info(f"  Redis:            connected ({redis_url.split('@')[-1]})")
        except Exception as e:
            logger.warning(f"  Redis:            could not connect ({e}) — using in-memory fallback")
            redis_client = None
    else:
        logger.info("  Redis:            not configured — using in-memory rate limiting")

    yield

    #  Shutdown: close Redis connection cleanly 
    if redis_client:
        await redis_client.aclose()
        logger.info("DevMind: Redis connection closed.")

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
    await ingest_limiter.acheck(request.client.host)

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
    await chat_limiter.acheck(request.client.host)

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
    await execute_limiter.acheck(request.client.host)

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

