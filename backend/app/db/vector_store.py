import hashlib
import math
import re
from typing import Any, Optional
import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

from app.config import get_settings
from app.services.pdf_parser import DocumentChunk


class HashingEmbeddingFunction(EmbeddingFunction[Documents]):
    """Lightweight dependency-free fallback embedding when ONNX runtime is unavailable."""

    def __init__(self, dims: int = 384) -> None:
        self.dims = dims

    def __call__(self, input: Documents) -> Embeddings:
        vectors: Embeddings = []
        for doc in input:
            vec = [0.0] * self.dims
            tokens = re.findall(r"[a-z0-9]+", doc.lower())
            for tok in tokens:
                digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(digest[:4], "little") % self.dims
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


_COLLECTION = None


def _get_embedding_function() -> Optional[EmbeddingFunction[Documents]]:
    """Prefer Chroma's built-in sentence-transformer/ONNX embeddings, falling back cleanly."""
    try:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        ef = DefaultEmbeddingFunction()
        # Probe once to verify onnxruntime loads cleanly on the active Python runtime
        ef(["probe financial text"])
        return ef
    except Exception:
        return HashingEmbeddingFunction()


def get_vector_collection():
    """Return cached persistent ChromaDB collection."""
    global _COLLECTION
    if _COLLECTION is None:
        settings = get_settings()
        client = chromadb.PersistentClient(path=settings.chroma_persist_dir)
        ef = _get_embedding_function()
        _COLLECTION = client.get_or_create_collection(
            name="finagent_reports",
            embedding_function=ef,
            metadata={"hnsw:space": "cosine"},
        )
    return _COLLECTION


def index_document_chunks(
    doc_id: str,
    ticker: str,
    company_hint: str,
    report_year: str,
    chunks: list[DocumentChunk],
) -> int:
    """Upsert parsed report chunks into ChromaDB with rich metadata."""
    if not chunks:
        return 0

    collection = get_vector_collection()
    batch_size = 80
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        collection.upsert(
            ids=[c.chunk_id for c in batch],
            documents=[c.text for c in batch],
            metadatas=[
                {
                    "doc_id": doc_id,
                    "ticker": ticker.upper(),
                    "company_hint": company_hint.lower(),
                    "report_year": report_year,
                    "page_number": c.page_number,
                    "section_hint": c.section_hint,
                    "source_type": c.source_type,
                    "title": c.title,
                }
                for c in batch
            ],
        )
    return len(chunks)


def query_report_chunks(
    queries: list[str],
    ticker: str,
    company_name: str,
    document_ids: Optional[list[str]] = None,
    n_results_per_query: int = 4,
) -> list[dict[str, Any]]:
    """Retrieve and deduplicate relevant report chunks using metadata filters + semantic search."""
    collection = get_vector_collection()
    if collection.count() == 0:
        return []

    where_filter: Optional[dict[str, Any]] = None
    if document_ids:
        if len(document_ids) == 1:
            where_filter = {"doc_id": document_ids[0]}
        else:
            where_filter = {"doc_id": {"$in": document_ids}}
    elif ticker:
        where_filter = {"ticker": ticker.upper()}

    retrieved: dict[str, dict[str, Any]] = {}
    for q in queries:
        try:
            res = collection.query(
                query_texts=[q],
                n_results=n_results_per_query,
                where=where_filter,
            )
        except Exception:
            # Retry without strict ticker filter if no exact ticker match exists
            try:
                res = collection.query(
                    query_texts=[q],
                    n_results=n_results_per_query,
                )
            except Exception:
                continue

        ids_list = (res.get("ids") or [[]])[0]
        docs_list = (res.get("documents") or [[]])[0]
        metas_list = (res.get("metadatas") or [[]])[0]
        dists_list = (res.get("distances") or [[]])[0]

        for cid, doc_text, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
            if not meta:
                continue
            # If we fell back to unfiltered query, verify company/ticker relevance
            if where_filter is None:
                meta_ticker = str(meta.get("ticker", "")).upper()
                meta_hint = str(meta.get("company_hint", "")).lower()
                if ticker.upper() not in meta_ticker and company_name.lower().split()[0] not in meta_hint:
                    continue
            if cid not in retrieved:
                retrieved[cid] = {
                    "chunk_id": cid,
                    "text": doc_text,
                    "metadata": meta,
                    "distance": dist,
                }

    # If ticker-filtered search returned nothing, also try matching company_hint
    if not retrieved and not document_ids and company_name:
        try:
            res = collection.query(
                query_texts=queries[:2],
                n_results=n_results_per_query,
                where={"company_hint": company_name.lower()},
            )
            for q_idx in range(len(res.get("ids") or [])):
                for cid, doc_text, meta, dist in zip(
                    res["ids"][q_idx],
                    res["documents"][q_idx],
                    res["metadatas"][q_idx],
                    res["distances"][q_idx],
                ):
                    if cid not in retrieved:
                        retrieved[cid] = {
                            "chunk_id": cid,
                            "text": doc_text,
                            "metadata": meta,
                            "distance": dist,
                        }
        except Exception:
            pass

    return list(retrieved.values())
