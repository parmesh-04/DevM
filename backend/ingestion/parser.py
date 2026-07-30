"""
Code parser for DevMind.
Uses tree-sitter to parse source files into function/class-level chunks.
"""
import os
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional

import tree_sitter_languages

logger = logging.getLogger("devmind.parser")

# Maximum chunk size in characters
MAX_CHUNK_SIZE = 1500

# File extensions to tree-sitter language mapping
LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".go": "go",
    ".java": "java",
    ".cpp": "cpp",
    ".c": "c",
    ".h": "c",
    ".hpp": "cpp",
    ".rs": "rust",
    ".rb": "ruby",
    ".php": "php",
}

# tree-sitter node types for function/class extraction by language
EXTRACT_NODES = {
    "python": {
        "function": ["function_definition"],
        "class": ["class_definition"],
    },
    "javascript": {
        "function": [
            "function_declaration",
            "arrow_function",
            "method_definition",
            "export_statement",
        ],
        "class": ["class_declaration"],
    },
    "typescript": {
        "function": [
            "function_declaration",
            "arrow_function",
            "method_definition",
            "export_statement",
        ],
        "class": ["class_declaration", "interface_declaration"],
    },
    "go": {
        "function": ["function_declaration", "method_declaration"],
        "class": ["type_declaration"],
    },
    "java": {
        "function": ["method_declaration", "constructor_declaration"],
        "class": ["class_declaration", "interface_declaration"],
    },
    "cpp": {
        "function": ["function_definition"],
        "class": ["class_specifier", "struct_specifier"],
    },
    "c": {
        "function": ["function_definition"],
        "class": ["struct_specifier"],
    },
    "rust": {
        "function": ["function_item"],
        "class": ["struct_item", "impl_item", "trait_item"],
    },
    "ruby": {
        "function": ["method"],
        "class": ["class", "module"],
    },
    "php": {
        "function": ["function_definition", "method_declaration"],
        "class": ["class_declaration"],
    },
}

# Directories to skip during parsing
SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", ".venv", "venv", "env",
    ".tox", ".mypy_cache", ".pytest_cache", "dist", "build",
    ".next", ".nuxt", "vendor", "target", ".gradle",
    "coverage", ".nyc_output", ".cache",
}


@dataclass
class CodeChunk:
    """Represents a chunk of code extracted from a source file."""
    content: str
    file_path: str
    language: str
    chunk_type: str  # "function", "class", "module", "file_overview"
    name: str
    start_line: int
    end_line: int
    repo_id: str
    chunk_id: str = ""

    def __post_init__(self):
        if not self.chunk_id:
            self.chunk_id = f"{self.repo_id}:{self.file_path}:{self.chunk_type}:{self.name}:{self.start_line}"


def parse_repository(local_path: str, repo_id: str) -> List[CodeChunk]:
    """
    Parse all source files in a repository into code chunks.

    Args:
        local_path: Path to the cloned repository
        repo_id: Unique identifier for the repository

    Returns:
        List of CodeChunk objects
    """
    chunks: List[CodeChunk] = []
    root = Path(local_path)

    for path in root.rglob("*"):
        if path.is_dir():
            continue

        # Skip excluded directories
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue

        rel_path = str(path.relative_to(root)).replace("\\", "/")
        ext = path.suffix.lower()

        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        if not content.strip():
            continue

        # Add file overview chunk (first 50 lines)
        file_overview = _create_file_overview(content, rel_path, ext, repo_id)
        if file_overview:
            chunks.append(file_overview)

        # Parse with tree-sitter if supported
        if ext in LANGUAGE_MAP:
            language = LANGUAGE_MAP[ext]
            parsed = _parse_with_treesitter(content, rel_path, language, repo_id)
            chunks.extend(parsed)
        else:
            # Fallback: sliding window chunking
            windowed = _sliding_window_chunks(content, rel_path, ext, repo_id)
            chunks.extend(windowed)

    logger.info(f"Parsed {len(chunks)} chunks from {local_path}")
    return chunks


def _create_file_overview(
    content: str, file_path: str, ext: str, repo_id: str
) -> Optional[CodeChunk]:
    """Create a file-level overview chunk from the first 50 lines."""
    lines = content.split("\n")
    overview_lines = lines[:50]
    overview_content = "\n".join(overview_lines)

    if not overview_content.strip():
        return None

    language = LANGUAGE_MAP.get(ext, ext.lstrip(".") or "text")

    return CodeChunk(
        content=overview_content[:MAX_CHUNK_SIZE],
        file_path=file_path,
        language=language,
        chunk_type="file_overview",
        name=file_path,
        start_line=1,
        end_line=min(50, len(lines)),
        repo_id=repo_id,
    )


def _parse_with_treesitter(
    content: str, file_path: str, language: str, repo_id: str
) -> List[CodeChunk]:
    """Parse a source file using tree-sitter to extract functions and classes."""
    chunks: List[CodeChunk] = []

    try:
        from tree_sitter import Parser
        lang = tree_sitter_languages.get_language(language)
        # Always use Parser() + set_language(); Parser(lang) silently accepts
        # the Language object without TypeError but then fails at parse() time
        # with "ValueError: Parsing failed" on this installed tree-sitter version.
        parser = Parser()
        parser.set_language(lang)
        tree = parser.parse(content.encode("utf-8"))
    except Exception as e:
        logger.warning(f"tree-sitter parse failed for {file_path}: {e}")
        return _sliding_window_chunks(content, file_path, f".{language}", repo_id)

    node_types = EXTRACT_NODES.get(language, {})
    function_types = node_types.get("function", [])
    class_types = node_types.get("class", [])
    all_types = set(function_types + class_types)

    def extract_nodes(node, depth=0):
        """Recursively extract function and class nodes."""
        if node.type in all_types:
            chunk_type = "function" if node.type in function_types else "class"
            name = _extract_node_name(node, language)
            start_line = node.start_point[0] + 1
            end_line = node.end_point[0] + 1
            node_text = content[node.start_byte:node.end_byte]

            # Split oversized chunks
            if len(node_text) > MAX_CHUNK_SIZE:
                sub_chunks = _split_large_chunk(
                    node_text, file_path, language, chunk_type, name,
                    start_line, repo_id,
                )
                chunks.extend(sub_chunks)
            else:
                chunks.append(CodeChunk(
                    content=node_text,
                    file_path=file_path,
                    language=language,
                    chunk_type=chunk_type,
                    name=name,
                    start_line=start_line,
                    end_line=end_line,
                    repo_id=repo_id,
                ))

        # Recurse into children (but not too deep)
        if depth < 3:
            for child in node.children:
                extract_nodes(child, depth + 1)

    extract_nodes(tree.root_node)
    return chunks


def _extract_node_name(node, language: str) -> str:
    """Extract the name of a function or class node."""
    # Look for an identifier child node
    for child in node.children:
        if child.type in ("identifier", "name", "property_identifier"):
            return child.text.decode("utf-8") if isinstance(child.text, bytes) else child.text

        # For Python decorated functions
        if child.type == "function_definition" or child.type == "class_definition":
            return _extract_node_name(child, language)

    return "anonymous"


def _split_large_chunk(
    content: str, file_path: str, language: str,
    chunk_type: str, name: str, start_line: int, repo_id: str,
) -> List[CodeChunk]:
    """Split a chunk that exceeds MAX_CHUNK_SIZE into smaller pieces."""
    chunks: List[CodeChunk] = []
    lines = content.split("\n")
    current_chunk_lines: List[str] = []
    current_start = start_line
    current_size = 0

    for i, line in enumerate(lines):
        line_size = len(line) + 1  # +1 for newline
        if current_size + line_size > MAX_CHUNK_SIZE and current_chunk_lines:
            chunk_content = "\n".join(current_chunk_lines)
            chunks.append(CodeChunk(
                content=chunk_content,
                file_path=file_path,
                language=language,
                chunk_type=chunk_type,
                name=f"{name}_part{len(chunks) + 1}",
                start_line=current_start,
                end_line=current_start + len(current_chunk_lines) - 1,
                repo_id=repo_id,
            ))
            current_chunk_lines = []
            current_start = start_line + i
            current_size = 0

        current_chunk_lines.append(line)
        current_size += line_size

    # Remaining lines
    if current_chunk_lines:
        chunk_content = "\n".join(current_chunk_lines)
        chunks.append(CodeChunk(
            content=chunk_content,
            file_path=file_path,
            language=language,
            chunk_type=chunk_type,
            name=f"{name}_part{len(chunks) + 1}" if len(chunks) > 0 else name,
            start_line=current_start,
            end_line=current_start + len(current_chunk_lines) - 1,
            repo_id=repo_id,
        ))

    return chunks


def _sliding_window_chunks(
    content: str, file_path: str, ext: str, repo_id: str
) -> List[CodeChunk]:
    """Chunk file content using a sliding window (for unsupported languages)."""
    chunks: List[CodeChunk] = []
    lines = content.split("\n")
    language = ext.lstrip(".") or "text"

    window_size = 100
    overlap = 20
    step = window_size - overlap

    if len(lines) <= window_size:
        # Entire file fits in one chunk
        chunk_content = "\n".join(lines)
        if len(chunk_content) > 0:
            chunks.append(CodeChunk(
                content=chunk_content[:MAX_CHUNK_SIZE],
                file_path=file_path,
                language=language,
                chunk_type="module",
                name=file_path,
                start_line=1,
                end_line=len(lines),
                repo_id=repo_id,
            ))
        return chunks

    for i in range(0, len(lines), step):
        window_lines = lines[i:i + window_size]
        chunk_content = "\n".join(window_lines)

        if not chunk_content.strip():
            continue

        chunks.append(CodeChunk(
            content=chunk_content[:MAX_CHUNK_SIZE],
            file_path=file_path,
            language=language,
            chunk_type="module",
            name=f"{file_path}:L{i + 1}",
            start_line=i + 1,
            end_line=i + len(window_lines),
            repo_id=repo_id,
        ))

        # Stop if we've reached the end
        if i + window_size >= len(lines):
            break

    return chunks
