"""
Embedding engine for DevMind.
Uses sentence-transformers to embed code chunks and store them in ChromaDB.
"""
import logging
from typing import List

from sentence_transformers import SentenceTransformer

from ingestion.parser import CodeChunk
from db.chroma import chroma_manager

logger = logging.getLogger("devmind.embedder")

# Singleton embedding model  loaded once, reused
_model: SentenceTransformer | None = None

BATCH_SIZE = 100


def get_model() -> SentenceTransformer:
    """Get or initialize the sentence-transformers embedding model."""
    global _model
    if _model is None:
        logger.info("Loading embedding model: all-MiniLM-L6-v2...")
        _model = SentenceTransformer("all-MiniLM-L6-v2")
        logger.info("Embedding model loaded successfully")
    return _model


def embed_chunks(chunks: List[CodeChunk], repo_id: str) -> None:
    """
    Embed code chunks and store them in ChromaDB.

    Args:
        chunks: List of CodeChunk objects to embed
        repo_id: Repository identifier for collection naming
    """
    if not chunks:
        logger.warning("No chunks to embed")
        return

    model = get_model()
    collection = chroma_manager.get_or_create_collection(repo_id)

    total = len(chunks)
    logger.info(f"Embedding {total} chunks for repo {repo_id}...")

    for i in range(0, total, BATCH_SIZE):
        batch = chunks[i:i + BATCH_SIZE]
        batch_end = min(i + BATCH_SIZE, total)

        # Prepare batch data
        documents = []
        metadatas = []
        ids = []

        for chunk in batch:
            documents.append(chunk.content)
            metadatas.append({
                "file_path": chunk.file_path,
                "language": chunk.language,
                "chunk_type": chunk.chunk_type,
                "name": chunk.name,
                "start_line": chunk.start_line,
                "end_line": chunk.end_line,
                "repo_id": chunk.repo_id,
            })
            ids.append(chunk.chunk_id)

        # Generate embeddings for the batch
        embeddings = model.encode(documents, show_progress_bar=False).tolist()

        # Upsert into ChromaDB
        collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )

        progress = batch_end / total
        logger.info(f"Embedded batch {i // BATCH_SIZE + 1}: {batch_end}/{total} chunks ({progress:.0%})")

    logger.info(f" Finished embedding {total} chunks for repo {repo_id}")

