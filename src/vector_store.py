"""
Vector Store – ChromaDB-based semantic search for legal documents.

Responsibilities:
  - Split documents into chunks
  - Embed chunks using OpenAI embeddings (or sentence-transformers fallback)
  - Store in persistent ChromaDB collection
  - Semantic search: query → top-K most relevant chunks
"""
from __future__ import annotations

import hashlib
import logging
from typing import Optional

from src.config import cfg

logger = logging.getLogger("LegalAgent.VectorStore")

# ---------------------------------------------------------------------------
# Lazy imports
# ---------------------------------------------------------------------------
_chroma_client = None
_collection = None
_known_sources: set[str] = set()  # Lightweight source tracker

COLLECTION_NAME = "legal_documents"


def _get_collection():
    """Get or create the ChromaDB collection with persistence."""
    global _chroma_client, _collection
    if _collection is None:
        import chromadb
        _chroma_client = chromadb.PersistentClient(path=str(cfg.CHROMA_DIR))

        # Use OpenAI embeddings if available, otherwise default
        if cfg.has_openai:
            from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
            embed_fn = OpenAIEmbeddingFunction(
                api_key=cfg.OPENAI_API_KEY,
                model_name=cfg.OPENAI_EMBEDDING_MODEL,
            )
            _collection = _chroma_client.get_or_create_collection(
                name=COLLECTION_NAME,
                embedding_function=embed_fn,
                metadata={"hnsw:space": "cosine"},
            )
        else:
            # Default chromadb embedding (sentence-transformers)
            _collection = _chroma_client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )

        logger.info(
            "ChromaDB collection '%s' ready (%d documents)",
            COLLECTION_NAME,
            _collection.count(),
        )
    return _collection


# ===================================================================
#  TEXT CHUNKING
# ===================================================================

def chunk_text(
    text: str,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[str]:
    """
    Split text into overlapping chunks for embedding.

    Uses paragraph-aware splitting: tries to break on double-newlines first,
    then falls back to character-level splits.
    """
    chunk_size = chunk_size or cfg.CHUNK_SIZE
    overlap = overlap or cfg.CHUNK_OVERLAP

    if len(text) <= chunk_size:
        return [text]

    # Try paragraph-based splitting first
    paragraphs = text.split("\n\n")
    chunks = []
    current = ""

    for para in paragraphs:
        if len(current) + len(para) + 2 <= chunk_size:
            current = current + "\n\n" + para if current else para
        else:
            if current:
                chunks.append(current.strip())
            # If a single paragraph is too long, split it by characters
            if len(para) > chunk_size:
                words = para.split()
                current = ""
                for word in words:
                    if len(current) + len(word) + 1 <= chunk_size:
                        current = current + " " + word if current else word
                    else:
                        if current:
                            chunks.append(current.strip())
                        current = word
            else:
                current = para

    if current.strip():
        chunks.append(current.strip())

    # Add overlap between chunks
    if overlap > 0 and len(chunks) > 1:
        overlapped = [chunks[0]]
        for i in range(1, len(chunks)):
            prev_tail = chunks[i - 1][-overlap:]
            overlapped.append(prev_tail + " " + chunks[i])
        chunks = overlapped

    return chunks


# ===================================================================
#  DOCUMENT OPERATIONS
# ===================================================================

def _doc_id(file_name: str, chunk_idx: int) -> str:
    """Generate a stable ID for a document chunk."""
    raw = f"{file_name}::chunk_{chunk_idx}"
    return hashlib.md5(raw.encode()).hexdigest()


def add_document(
    text: str,
    file_name: str,
    metadata: dict | None = None,
) -> int:
    """
    Chunk a document and add all chunks to the vector store.

    Args:
        text: Full document text
        file_name: Source file name (used for deduplication & retrieval)
        metadata: Additional metadata to attach to each chunk

    Returns:
        Number of chunks added
    """
    collection = _get_collection()

    # Remove old chunks for this document (re-indexing)
    try:
        existing = collection.get(where={"source": file_name})
        if existing and existing["ids"]:
            collection.delete(ids=existing["ids"])
            logger.info("Removed %d old chunks for %s", len(existing["ids"]), file_name)
    except Exception:
        pass  # Collection may be empty

    chunks = chunk_text(text)
    if not chunks:
        return 0

    ids = []
    documents = []
    metadatas = []

    base_meta = {"source": file_name}
    if metadata:
        base_meta.update(metadata)

    for i, chunk in enumerate(chunks):
        chunk_id = _doc_id(file_name, i)
        ids.append(chunk_id)
        documents.append(chunk)
        metadatas.append({**base_meta, "chunk_index": i, "total_chunks": len(chunks)})

    collection.add(ids=ids, documents=documents, metadatas=metadatas)
    logger.info("Added %d chunks for '%s' to vector store", len(chunks), file_name)

    # Invalidate stats cache & track source
    global _stats_cache
    _stats_cache = None
    _known_sources.add(file_name)

    return len(chunks)


def search(
    query: str,
    top_k: int | None = None,
    filter_source: str | None = None,
) -> list[dict]:
    """
    Semantic search across all indexed documents.

    Args:
        query: Search query (Hebrew or English)
        top_k: Number of results to return
        filter_source: If set, only search within this source file

    Returns:
        List of dicts with 'text', 'source', 'score', 'chunk_index' keys
    """
    collection = _get_collection()
    top_k = top_k or cfg.TOP_K_RESULTS

    if collection.count() == 0:
        logger.warning("Vector store is empty – no documents indexed")
        return []

    where = {"source": filter_source} if filter_source else None

    results = collection.query(
        query_texts=[query],
        n_results=min(top_k, collection.count()),
        where=where,
    )

    output = []
    if results and results["documents"]:
        for i, doc in enumerate(results["documents"][0]):
            meta = results["metadatas"][0][i] if results["metadatas"] else {}
            distance = results["distances"][0][i] if results["distances"] else 0
            output.append({
                "text": doc,
                "source": meta.get("source", "unknown"),
                "score": round(max(0.0, 1 - distance), 4),  # cosine similarity, clamped to [0,1]
                "chunk_index": meta.get("chunk_index", 0),
            })

    return output


import time as _time
_stats_cache: dict | None = None
_stats_cache_ts: float = 0.0


def get_stats() -> dict:
    """Return stats about the vector store (cached for 120s)."""
    global _stats_cache, _stats_cache_ts
    now = _time.time()
    if _stats_cache is not None and (now - _stats_cache_ts) < 120:
        return _stats_cache

    try:
        collection = _get_collection()
        count = collection.count()

        if count > 0:
            # Only do the expensive metadata fetch if _known_sources is empty
            if not _known_sources:
                all_meta = collection.get(include=["metadatas"])
                for m in all_meta.get("metadatas", []):
                    if m and "source" in m:
                        _known_sources.add(m["source"])
            result = {
                "total_chunks": count,
                "total_documents": len(_known_sources),
                "sources": sorted(_known_sources),
            }
        else:
            _known_sources.clear()
            result = {"total_chunks": 0, "total_documents": 0, "sources": []}
    except Exception as e:
        logger.error("Failed to get vector store stats: %s", e)
        result = {"total_chunks": 0, "total_documents": 0, "sources": [], "error": str(e)}

    _stats_cache = result
    _stats_cache_ts = now
    return result


def delete_document(file_name: str) -> int:
    """Remove all chunks for a given document from the vector store."""
    global _stats_cache
    collection = _get_collection()
    try:
        existing = collection.get(where={"source": file_name})
        if existing and existing["ids"]:
            collection.delete(ids=existing["ids"])
            _stats_cache = None  # Invalidate cache
            _known_sources.discard(file_name)
            logger.info("Deleted %d chunks for '%s'", len(existing["ids"]), file_name)
            return len(existing["ids"])
    except Exception as e:
        logger.error("Failed to delete document %s: %s", file_name, e)
    return 0


def reset():
    """Delete the entire collection (use with caution)."""
    global _collection, _stats_cache
    _stats_cache = None
    _known_sources.clear()
    try:
        client = _chroma_client or __import__("chromadb").PersistentClient(path=str(cfg.CHROMA_DIR))
        client.delete_collection(COLLECTION_NAME)
        _collection = None
        logger.info("Vector store reset – collection '%s' deleted", COLLECTION_NAME)
    except Exception as e:
        logger.error("Failed to reset vector store: %s", e)
