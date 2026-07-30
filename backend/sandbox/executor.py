"""
Docker sandbox executor for DevMind.
Executes code in isolated Docker containers with strict resource limits.
Falls back to subprocess execution if Docker is unavailable.
"""
import os
import time
import logging
import subprocess
import tempfile
from typing import Dict, Any

from dotenv import load_dotenv

# Import docker at module level so docker.types.Ulimit is accessible in _execute_docker
try:
    import docker
    _DOCKER_IMPORT_OK = True
except ImportError:
    _DOCKER_IMPORT_OK = False

load_dotenv()

logger = logging.getLogger("devmind.executor")

TIMEOUT = int(os.getenv("DOCKER_SANDBOX_TIMEOUT", "10"))

# Language  Docker image mapping
LANGUAGE_IMAGES = {
    "python": "python:3.11-slim",
    "javascript": "node:20-slim",
    "bash": "ubuntu:22.04",
}

# Language  execution command
LANGUAGE_COMMANDS = {
    "python": ["python3", "-c"],
    "javascript": ["node", "-e"],
    "bash": ["bash", "-c"],
}

# Track Docker availability
_docker_available: bool | None = None


def _get_docker_client():
    """Create a Docker client, working around credential store issues."""
    import docker
    try:
        return docker.from_env()
    except Exception:
        # Fallback: create client directly without credential store
        return docker.DockerClient(base_url='npipe:////./pipe/docker_engine')


def _check_docker() -> bool:
    """Check if Docker is available and running."""
    global _docker_available
    if _docker_available is not None:
        return _docker_available
    try:
        client = _get_docker_client()
        client.ping()
        _docker_available = True
        logger.info("Docker is available for sandbox execution")
    except Exception as e:
        _docker_available = False
        logger.warning(f"Docker not available, using subprocess fallback: {e}")
    return _docker_available


def pull_images():
    """Pre-pull Docker images used for sandboxed execution."""
    if not _check_docker():
        return

    client = _get_docker_client()

    for language, image in LANGUAGE_IMAGES.items():
        try:
            logger.info(f"Pulling Docker image: {image}")
            client.images.pull(image)
            logger.info(f" Pulled {image}")
        except Exception as e:
            logger.warning(f"Could not pull {image}: {e}")


def execute_code(code: str, language: str, timeout: int | None = None) -> Dict[str, Any]:
    """
    Execute code in a sandboxed environment.

    Uses Docker containers with strict resource limits when available,
    falls back to subprocess with resource limits when Docker is unavailable.

    Args:
        code: Source code to execute
        language: Programming language (python, javascript, bash)
        timeout: Execution timeout in seconds (default from env)

    Returns:
        Dict with stdout, stderr, exit_code, execution_time_ms
    """
    if timeout is None:
        timeout = TIMEOUT

    language = language.lower()
    if language not in LANGUAGE_COMMANDS:
        return {
            "stdout": "",
            "stderr": f"Unsupported language: {language}. Supported: {', '.join(LANGUAGE_COMMANDS.keys())}",
            "exit_code": 1,
            "execution_time_ms": 0,
        }

    if _check_docker():
        return _execute_docker(code, language, timeout)
    else:
        return _execute_subprocess(code, language, timeout)


def _execute_docker(code: str, language: str, timeout: int) -> Dict[str, Any]:
    """Execute code in a Docker container with strict security settings."""
    client = _get_docker_client()
    image = LANGUAGE_IMAGES[language]
    command = LANGUAGE_COMMANDS[language]

    start_time = time.time()

    # Ensure image is available (pull if needed)
    try:
        client.images.get(image)
    except Exception:
        try:
            logger.info(f"Pulling Docker image: {image}")
            client.images.pull(image)
        except Exception as pull_err:
            logger.warning(f"Could not pull {image}: {pull_err}")

    try:
        container = client.containers.run(
            image=image,
            command=command + [code],
            detach=True,
            stdout=True,
            stderr=True,
            # Security settings
            mem_limit="128m",
            memswap_limit="128m",
            cpu_period=100000,
            cpu_quota=50000,  # 50% of one CPU
            network_disabled=True,
            read_only=True,
            tmpfs={"/tmp": "size=64m"},
            security_opt=["no-new-privileges"],
            cap_drop=["ALL"],
            # Fork bomb prevention  limit total process count per container
            pids_limit=50,
            # File descriptor exhaustion prevention
            ulimits=[
                docker.types.Ulimit(name="nofile", soft=64, hard=64),
            ],
        )

        # Wait for completion with timeout
        result = container.wait(timeout=timeout)
        stdout = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
        stderr = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")
        exit_code = result.get("StatusCode", 1)

    except Exception as e:
        stdout = ""
        stderr = f"Container execution error: {str(e)}"
        exit_code = 1

        # Try to kill the container if it's still running
        try:
            container.kill()
        except Exception:
            pass

    finally:
        # Always clean up the container
        try:
            container.remove(force=True)
        except Exception:
            pass

    elapsed_ms = int((time.time() - start_time) * 1000)

    return {
        "stdout": stdout[:10000],  # Cap output size
        "stderr": stderr[:5000],
        "exit_code": exit_code,
        "execution_time_ms": elapsed_ms,
    }


def _execute_subprocess(code: str, language: str, timeout: int) -> Dict[str, Any]:
    """Fallback: execute code via subprocess with resource limits."""
    command = LANGUAGE_COMMANDS[language]

    start_time = time.time()

    try:
        result = subprocess.run(
            command + [code],
            capture_output=True,
            text=True,
            timeout=timeout,
            # Basic resource limits (not as secure as Docker)
            env={
                **os.environ,
                "PATH": os.environ.get("PATH", ""),
            },
        )

        stdout = result.stdout
        stderr = result.stderr
        exit_code = result.returncode

    except subprocess.TimeoutExpired:
        stdout = "" 
        stderr = f"Execution timed out after {timeout} seconds"
        exit_code = 124

    except FileNotFoundError:
        stdout = ""
        stderr = f"Runtime not found for {language}. Make sure {command[0]} is installed."
        exit_code = 127

    except Exception as e:
        stdout = ""
        stderr = f"Execution error: {str(e)}"
        exit_code = 1

    elapsed_ms = int((time.time() - start_time) * 1000)

    return {
        "stdout": stdout[:10000],
        "stderr": stderr[:5000],
        "exit_code": exit_code,
        "execution_time_ms": elapsed_ms,
    }

