"""BGE-M3 embedding and BGE-Reranker-v2-m3 reranking.

FlagEmbedding is a heavy optional dependency (GPU nodes only).
In development / CI, this module gracefully stubs out both models.
"""
from typing import List
import structlog
from core.config import settings

logger = structlog.get_logger()

# ── Load models once at import time ──────────────────────────────────────────
# These are loaded lazily so that non-GPU API nodes don't crash on import.
_embedding_model = None
_reranker_model = None


def _get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        try:
            from FlagEmbedding import FlagModel
            _embedding_model = FlagModel(settings.bge_embedding_model, use_fp16=True)
            logger.info("embeddings.model_loaded", model=settings.bge_embedding_model)
        except ImportError:
            logger.warning("embeddings.flagembedding_not_installed — using zero-vector stub")
            _embedding_model = None
    return _embedding_model


def _get_reranker():
    global _reranker_model
    if _reranker_model is None:
        try:
            from FlagEmbedding import FlagReranker
            _reranker_model = FlagReranker(settings.bge_reranker_model, use_fp16=True)
            logger.info("reranker.model_loaded", model=settings.bge_reranker_model)
        except ImportError:
            logger.warning("reranker.flagembedding_not_installed — using passthrough stub")
            _reranker_model = None
    return _reranker_model


def embed_query(text: str) -> List[float]:
    """Embed a single query string. Returns a zero vector stub if FlagEmbedding not installed."""
    model = _get_embedding_model()
    if model is None:
        return [0.0] * 1024   # stub: BGE-M3 dimension
    return model.encode(text).tolist()


def embed_documents(texts: List[str]) -> List[List[float]]:
    """Embed a batch of documents."""
    model = _get_embedding_model()
    if model is None:
        return [[0.0] * 1024 for _ in texts]
    return model.encode(texts).tolist()


def rerank(query: str, passages: List[str], top_k: int = 5) -> List[tuple[float, str]]:
    """Rerank passages by relevance to query. Falls back to identity order if no reranker."""
    model = _get_reranker()
    if model is None:
        # Passthrough stub: return first top_k with score 1.0
        return [(1.0, p) for p in passages[:top_k]]

    pairs = [[query, p] for p in passages]
    scores = model.compute_score(pairs)
    ranked = sorted(zip(scores, passages), key=lambda x: x[0], reverse=True)
    return ranked[:top_k]
