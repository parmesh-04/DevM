"""
Pydantic models for DevMind API request/response schemas.
"""
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Annotated
from enum import Enum
import re


class Message(BaseModel):
    """A single message in the conversation."""
    role: str = Field(..., description="Message role: 'user' or 'assistant'")
    content: str = Field(..., description="Message content")


class IngestRequest(BaseModel):
    """Request to index a GitHub repository."""
    repo_url: str = Field(..., description="GitHub repository URL to index")

    @field_validator("repo_url")
    @classmethod
    def validate_repo_url(cls, v: str) -> str:
        # Strip surrounding whitespace
        v = v.strip()

        # Block suspiciously long URLs
        if len(v) > 200:
            raise ValueError("URL too long (max 200 characters)")

        # Enforce HTTPS only  no http downgrade
        if not v.startswith("https://github.com/"):
            raise ValueError("Only HTTPS GitHub URLs are supported (https://github.com/...)")

        # Block path traversal attempts
        path_part = v.replace("https://", "")
        if ".." in path_part or "//" in path_part:
            raise ValueError("Invalid URL format  path traversal not allowed")

        # Validate the full URL structure: owner/repo
        pattern = r"^https://github\.com/[\w\-\.]+/[\w\-\.]+/?$"
        if not re.match(pattern, v.rstrip("/")):
            raise ValueError(
                "Invalid GitHub URL. Expected format: https://github.com/owner/repo"
            )

        # Strip trailing .git if present (common mistake)
        if v.endswith(".git"):
            v = v[:-4]

        # Strip trailing slash
        return v.rstrip("/")


class IngestResponse(BaseModel):
    """Response after starting repository indexing."""
    repo_id: str = Field(..., description="Unique ID for the indexed repo")
    status: str = Field(..., description="Current status of indexing")
    repo_name: str = Field("", description="Repository name (owner/repo)")
    files_indexed: int = Field(0, description="Number of files indexed")
    chunks_created: int = Field(0, description="Number of code chunks created")


class ChatRequest(BaseModel):
    """Request to chat with the AI about a codebase."""
    message: str = Field(..., description="User's message/question", max_length=4000)
    repo_id: str = Field(..., description="ID of the indexed repository")
    conversation_history: List[Message] = Field(
        default_factory=list,
        max_length=50,  # Hard cap  server also trims to last 20 turns
        description="Previous conversation messages for context. Older history is trimmed server-side.",
    )


class ExecuteRequest(BaseModel):
    """Request to execute code in the sandbox."""
    code: str = Field(..., description="Code to execute", max_length=50000)
    language: str = Field(..., description="Programming language: python, javascript, bash")

    @field_validator("language")
    @classmethod
    def validate_language(cls, v: str) -> str:
        allowed = {"python", "javascript", "bash"}
        if v.lower() not in allowed:
            raise ValueError(f"Language must be one of: {', '.join(sorted(allowed))}")
        return v.lower()


class ExecuteResponse(BaseModel):
    """Response from code execution."""
    stdout: str = Field("", description="Standard output")
    stderr: str = Field("", description="Standard error")
    exit_code: int = Field(0, description="Process exit code")
    execution_time_ms: int = Field(0, description="Execution time in milliseconds")


class RepoInfo(BaseModel):
    """Information about an indexed repository."""
    repo_id: str
    repo_name: str
    repo_url: str
    files_indexed: int
    chunks_created: int
    indexed_at: str
    languages: List[str] = Field(default_factory=list)


class IngestionStatus(str, Enum):
    """Stages of the ingestion pipeline."""
    CLONING = "cloning"
    PARSING = "parsing"
    EMBEDDING = "embedding"
    COMPLETE = "complete"
    ERROR = "error"


class IngestionProgress(BaseModel):
    """Progress update during ingestion."""
    status: IngestionStatus
    stage: str
    detail: str = ""
    progress: float = 0.0  # 0.0 to 1.0
    files_indexed: int = 0
    chunks_created: int = 0

