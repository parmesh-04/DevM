"""
Git repository cloner for DevMind.
Clones GitHub repositories to a local temp directory for processing.
"""
import os
import hashlib
import shutil
import logging
from pathlib import Path
from typing import Tuple, List

from git import Repo
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("devmind.cloner")

REPOS_TEMP_PATH = os.getenv("REPOS_TEMP_PATH", "./tmp/devmind_repos")
MAX_REPO_SIZE_MB = int(os.getenv("MAX_REPO_SIZE_MB", "200"))

# File extensions we care about for indexing
SUPPORTED_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".go", ".java", ".cpp", ".c",
    ".h", ".hpp", ".rs", ".rb", ".php", ".swift", ".kt", ".scala",
    ".cs", ".vue", ".svelte", ".html", ".css", ".scss", ".sass",
    ".json", ".yaml", ".yml", ".toml", ".md", ".txt", ".sh", ".bash",
    ".dockerfile", ".sql", ".graphql", ".proto",
}

# Directories to skip
SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", ".venv", "venv", "env",
    ".tox", ".mypy_cache", ".pytest_cache", "dist", "build",
    ".next", ".nuxt", "vendor", "target", ".gradle",
    "coverage", ".nyc_output", ".cache",
}


def generate_repo_id(repo_url: str) -> str:
    """Generate a deterministic repo ID from the URL."""
    return hashlib.sha256(repo_url.encode()).hexdigest()[:16]


def clone_repo(repo_url: str, repo_id: str) -> Tuple[str, List[str]]:
    """
    Clone a GitHub repository to a local temporary directory.

    Args:
        repo_url: GitHub repository URL
        repo_id: Unique identifier for the repository

    Returns:
        Tuple of (local_path, list_of_file_paths)
    """
    local_path = os.path.join(REPOS_TEMP_PATH, repo_id)

    # Clean up existing clone if present (robust for Windows .git locks)
    if os.path.exists(local_path):
        def _on_rm_error(func, path, exc_info):
            """Handle read-only files on Windows (e.g. .git objects)."""
            import stat
            os.chmod(path, stat.S_IWRITE)
            func(path)

        try:
            shutil.rmtree(local_path, onerror=_on_rm_error)
        except Exception:
            shutil.rmtree(local_path, ignore_errors=True)

    # Ensure parent directory exists
    os.makedirs(REPOS_TEMP_PATH, exist_ok=True)

    logger.info(f"Cloning {repo_url} to {local_path}...")

    try:
        # Shallow clone (depth=1) for speed  no full history
        Repo.clone_from(
            repo_url,
            local_path,
            depth=1,
            single_branch=True,
            no_checkout=False,
        )
    except Exception as e:
        logger.error(f"Failed to clone {repo_url}: {e}")
        raise RuntimeError(f"Failed to clone repository: {e}")

    # Check repo size
    repo_size_mb = _get_dir_size_mb(local_path)
    if repo_size_mb > MAX_REPO_SIZE_MB:
        shutil.rmtree(local_path, ignore_errors=True)
        raise RuntimeError(
            f"Repository too large ({repo_size_mb:.1f}MB). "
            f"Maximum allowed: {MAX_REPO_SIZE_MB}MB"
        )

    # Collect all indexable file paths
    file_list = _collect_files(local_path)

    logger.info(f"Cloned {repo_url}: {len(file_list)} indexable files, {repo_size_mb:.1f}MB")

    return local_path, file_list


def _collect_files(root_path: str) -> List[str]:
    """Collect all indexable files from the cloned repository."""
    files = []
    root = Path(root_path)

    for path in root.rglob("*"):
        # Skip directories
        if path.is_dir():
            continue

        # Skip files in excluded directories
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue

        # Only include supported file extensions
        if path.suffix.lower() in SUPPORTED_EXTENSIONS:
            files.append(str(path.relative_to(root)))

    return sorted(files)


def _get_dir_size_mb(path: str) -> float:
    """Calculate the total size of a directory in megabytes."""
    total = 0
    for dirpath, _, filenames in os.walk(path):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            if os.path.isfile(fp):
                total += os.path.getsize(fp)
    return total / (1024 * 1024)


def cleanup_repo(repo_id: str):
    """Remove the cloned repository from the temp directory."""
    local_path = os.path.join(REPOS_TEMP_PATH, repo_id)
    if os.path.exists(local_path):
        shutil.rmtree(local_path, ignore_errors=True)
        logger.info(f"Cleaned up repo {repo_id}")

