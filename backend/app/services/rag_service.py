import json
import os
import re
import shutil
from typing import Dict, List, Optional
import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

_model: Optional[SentenceTransformer] = None
FAISS_STORE_DIR = "faiss_indexes"


def get_model() -> Optional[SentenceTransformer]:
    """Safely initialize and cache the SentenceTransformer model."""
    global _model
    if _model is None:
        try:
            print("[RAG] Loading SentenceTransformer model ('all-MiniLM-L6-v2')...")
            _model = SentenceTransformer("all-MiniLM-L6-v2")
            print("[RAG] SentenceTransformer model loaded successfully!")
        except Exception as e:
            print(f"[RAG] [WARNING] Error loading SentenceTransformer model: {e}")
            _model = None
    return _model


class RAGIndex:
    """FAISS-based vector index for document text chunks with keyword fallback."""

    def __init__(self, chunks: List[str], prebuilt_index: Optional[faiss.Index] = None):
        self.chunks = [str(c).strip() for c in chunks if c and str(c).strip()]
        self.dimension = 384  # Embedding dim for all-MiniLM-L6-v2
        self.index = prebuilt_index
        self.model = get_model()

        if not self.chunks:
            print("[RAG] [WARNING] Empty chunks list provided to RAGIndex.")
            return

        if self.index is not None:
            return

        if self.model is None:
            print("[RAG] [INFO] SentenceTransformer unavailable. Index will operate in keyword fallback mode.")
            return

        try:
            embeddings = self.model.encode(self.chunks, convert_to_numpy=True).astype("float32")
            if len(embeddings.shape) == 1:
                embeddings = embeddings.reshape(1, -1)
            self.dimension = embeddings.shape[1]
            self.index = faiss.IndexFlatL2(self.dimension)
            self.index.add(embeddings)
            print(f"[RAG] Successfully built FAISS index with {len(self.chunks)} chunks (dim={self.dimension}).")
        except Exception as e:
            print(f"[RAG] [WARNING] Error building FAISS index: {e}. Falling back to keyword search.")
            self.index = None

    def _keyword_search(self, query: str, top_k: int) -> List[str]:
        """Keyword overlap fallback when FAISS or embeddings are unavailable."""
        if not self.chunks:
            return []
        tokens = set(re.findall(r"\w+", query.lower()))
        if not tokens:
            return self.chunks[:top_k]

        scored = []
        for chunk in self.chunks:
            chunk_lower = chunk.lower()
            score = sum(1 for t in tokens if t in chunk_lower)
            scored.append((score, chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [chunk for _, chunk in scored[:top_k]]

    def retrieve(self, query: str, top_k: int = 3) -> List[str]:
        """Retrieve the top_k most relevant chunks for a query."""
        if not self.chunks:
            return []

        top_k = max(1, min(top_k, len(self.chunks)))

        if self.index is None or self.model is None or self.index.ntotal == 0:
            return self._keyword_search(query, top_k)

        try:
            query_emb = self.model.encode([query], convert_to_numpy=True).astype("float32")
            if len(query_emb.shape) == 1:
                query_emb = query_emb.reshape(1, -1)
            _, indices = self.index.search(query_emb, top_k)

            valid_chunks = [
                self.chunks[i]
                for i in indices[0]
                if 0 <= i < len(self.chunks)
            ]
            if not valid_chunks:
                return self._keyword_search(query, top_k)
            return valid_chunks
        except Exception as e:
            print(f"[RAG] [WARNING] Retrieval error: {e}. Using keyword search fallback.")
            return self._keyword_search(query, top_k)


# In-memory cache: document_id -> RAGIndex
_index_store: Dict[str, RAGIndex] = {}


def _persist_index(document_id: str, rag_index: RAGIndex) -> None:
    """Persist FAISS index and chunks to disk so indexes survive server restarts."""
    if not rag_index.chunks:
        return
    try:
        doc_dir = os.path.join(FAISS_STORE_DIR, str(document_id))
        os.makedirs(doc_dir, exist_ok=True)
        with open(os.path.join(doc_dir, "chunks.json"), "w", encoding="utf-8") as f:
            json.dump(rag_index.chunks, f, ensure_ascii=False)
        if rag_index.index is not None:
            faiss.write_index(rag_index.index, os.path.join(doc_dir, "index.faiss"))
    except Exception as e:
        print(f"[RAG] [WARNING] Could not persist index to disk for {document_id}: {e}")


def _load_persisted_index(document_id: str) -> Optional[RAGIndex]:
    """Attempt to reload a previously persisted FAISS index from disk."""
    doc_dir = os.path.join(FAISS_STORE_DIR, str(document_id))
    chunks_path = os.path.join(doc_dir, "chunks.json")
    index_path = os.path.join(doc_dir, "index.faiss")
    if not os.path.exists(chunks_path):
        return None
    try:
        with open(chunks_path, "r", encoding="utf-8") as f:
            chunks = json.load(f)
        prebuilt = faiss.read_index(index_path) if os.path.exists(index_path) else None
        rag_idx = RAGIndex(chunks, prebuilt_index=prebuilt)
        _index_store[document_id] = rag_idx
        print(f"[RAG] Loaded persisted FAISS index for document_id={document_id}.")
        return rag_idx
    except Exception as e:
        print(f"[RAG] [WARNING] Could not load persisted index for {document_id}: {e}")
        return None


def build_index(document_id: str, chunks: List[str]) -> Optional[RAGIndex]:
    """Build, cache, and persist a RAGIndex for the given document_id."""
    print(f"[RAG] Building index for document_id={document_id} with {len(chunks) if chunks else 0} chunks.")
    try:
        rag_idx = RAGIndex(chunks)
        _index_store[document_id] = rag_idx
        _persist_index(document_id, rag_idx)
        return rag_idx
    except Exception as e:
        print(f"[RAG] [ERROR] Failed to build index for document_id={document_id}: {e}")
        return None


def ensure_index(document_id: str, chunks: Optional[List[str]] = None) -> Optional[RAGIndex]:
    """Return cached index, load from disk, or rebuild lazily from stored chunks."""
    if document_id in _index_store:
        return _index_store[document_id]
    loaded = _load_persisted_index(document_id)
    if loaded is not None:
        return loaded
    if chunks:
        return build_index(document_id, chunks)
    return None


def remove_index(document_id: str) -> None:
    """Remove a document's index from both RAM cache and disk."""
    _index_store.pop(document_id, None)
    doc_dir = os.path.join(FAISS_STORE_DIR, str(document_id))
    if os.path.exists(doc_dir):
        try:
            shutil.rmtree(doc_dir)
        except Exception as e:
            print(f"[RAG] [WARNING] Failed to delete persisted index {doc_dir}: {e}")


def retrieve_context(
    document_id: str,
    query: str,
    top_k: int = 3,
    fallback_chunks: Optional[List[str]] = None,
) -> str:
    """Retrieve concatenated context for a document query, rebuilding lazily if needed."""
    print(f"[RAG] Retrieving context for document_id={document_id}, query='{query}', top_k={top_k}")
    rag_idx = ensure_index(document_id, chunks=fallback_chunks)
    if rag_idx is None:
        print(f"[RAG] [INFO] No index available for document_id={document_id}.")
        return ""
    try:
        chunks = rag_idx.retrieve(query, top_k)
        print(f"[RAG] Retrieved {len(chunks)} chunks for document_id={document_id}.")
        return "\n\n".join(chunks)
    except Exception as e:
        print(f"[RAG] [ERROR] Error retrieving context for document_id={document_id}: {e}")
        return ""
