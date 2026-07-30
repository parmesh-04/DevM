"""
ChromaDB client and collection management for DevMind.
Singleton persistent vector store for code chunk storage and retrieval.
"""
import os
import json
import logging
from datetime import datetime
from typing import List, Dict, Optional, Any

import chromadb
from chromadb.config import Settings
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("devmind.chroma")

CHROMA_DB_PATH = os.getenv("CHROMA_DB_PATH", "./chroma_db")


class ChromaManager:
    """Singleton manager for ChromaDB operations."""

    _instance: Optional["ChromaManager"] = None
    _client: Optional[chromadb.PersistentClient] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def client(self) -> chromadb.PersistentClient:
        """Get or create the ChromaDB persistent client."""
        if self._client is None:
            os.makedirs(CHROMA_DB_PATH, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=CHROMA_DB_PATH,
                settings=Settings(anonymized_telemetry=False),
            )
            logger.info(f"ChromaDB initialized at {CHROMA_DB_PATH}")
        return self._client

    def get_or_create_collection(self, repo_id: str) -> chromadb.Collection:
        """Get an existing collection or create a new one for a repo."""
        collection_name = f"repo_{repo_id}"
        return self.client.get_or_create_collection(
            name=collection_name,
            metadata={"repo_id": repo_id, "hnsw:space": "cosine"},
        )

    def get_collection(self, repo_id: str) -> chromadb.Collection:
        """Get an existing collection. Raises if not found."""
        collection_name = f"repo_{repo_id}"
        try:
            return self.client.get_collection(name=collection_name)
        except Exception:
            raise ValueError(f"Collection for repo {repo_id} not found")

    def get_collection_info(self, repo_id: str) -> Optional[Dict[str, Any]]:
        """Get metadata about a collection if it exists."""
        try:
            collection = self.get_collection(repo_id)
            count = collection.count()
            if count > 0:
                return {
                    "repo_id": repo_id,
                    "chunks_created": count,
                    "files_indexed": 0,  # Will be updated from metadata
                }
            return None
        except Exception:
            return None

    def query_collection(
        self, repo_id: str, query_text: str, n_results: int = 8
    ) -> List[Dict[str, Any]]:
        """
        Query a collection for similar code chunks.

        Args:
            repo_id: Repository identifier
            query_text: Search query
            n_results: Number of results to return

        Returns:
            List of dicts with content, metadata, and similarity scores
        """
        try:
            collection = self.get_collection(repo_id)
        except ValueError:
            return []

        # Ensure we don't request more results than available
        count = collection.count()
        actual_n = min(n_results, count) if count > 0 else 0

        if actual_n == 0:
            return []

        results = collection.query(
            query_texts=[query_text],
            n_results=actual_n,
            include=["documents", "metadatas", "distances"],
        )

        chunks = []
        if results and results["documents"]:
            for i, doc in enumerate(results["documents"][0]):
                metadata = results["metadatas"][0][i] if results["metadatas"] else {}
                distance = results["distances"][0][i] if results["distances"] else 0

                chunks.append({
                    "content": doc,
                    "file_path": metadata.get("file_path", "unknown"),
                    "language": metadata.get("language", ""),
                    "chunk_type": metadata.get("chunk_type", ""),
                    "name": metadata.get("name", ""),
                    "start_line": metadata.get("start_line", 0),
                    "end_line": metadata.get("end_line", 0),
                    "similarity": 1 - distance,  # Convert distance to similarity
                })

        return chunks

    def store_repo_metadata(
        self, repo_id: str, repo_name: str, repo_url: str,
        files_indexed: int, chunks_created: int, languages: List[str],
    ):
        """Store repository metadata in a special metadata collection."""
        meta_collection = self.client.get_or_create_collection(name="devmind_repo_metadata")

        metadata = {
            "repo_id": repo_id,
            "repo_name": repo_name,
            "repo_url": repo_url,
            "files_indexed": files_indexed,
            "chunks_created": chunks_created,
            "languages": json.dumps(languages),
            "indexed_at": datetime.utcnow().isoformat(),
        }

        meta_collection.upsert(
            ids=[repo_id],
            documents=[f"{repo_name} - {repo_url}"],
            metadatas=[metadata],
        )

    def list_repos(self) -> List[Dict[str, Any]]:
        """List all indexed repositories with metadata."""
        try:
            meta_collection = self.client.get_or_create_collection(name="devmind_repo_metadata")
            results = meta_collection.get(include=["metadatas"])

            repos = []
            if results and results["metadatas"]:
                for metadata in results["metadatas"]:
                    languages = metadata.get("languages", "[]")
                    if isinstance(languages, str):
                        try:
                            languages = json.loads(languages)
                        except json.JSONDecodeError:
                            languages = []

                    repos.append({
                        "repo_id": metadata.get("repo_id", ""),
                        "repo_name": metadata.get("repo_name", ""),
                        "repo_url": metadata.get("repo_url", ""),
                        "files_indexed": metadata.get("files_indexed", 0),
                        "chunks_created": metadata.get("chunks_created", 0),
                        "languages": languages,
                        "indexed_at": metadata.get("indexed_at", ""),
                    })

            return repos
        except Exception as e:
            logger.error(f"Error listing repos: {e}")
            return []

    def delete_collection(self, repo_id: str):
        """Delete a repository's collection and metadata."""
        collection_name = f"repo_{repo_id}"
        try:
            self.client.delete_collection(name=collection_name)
            logger.info(f"Deleted collection {collection_name}")
        except Exception as e:
            logger.warning(f"Could not delete collection {collection_name}: {e}")

        # Also remove from metadata
        try:
            meta_collection = self.client.get_or_create_collection(name="devmind_repo_metadata")
            meta_collection.delete(ids=[repo_id])
        except Exception:
            pass


# Global singleton instance
chroma_manager = ChromaManager()
