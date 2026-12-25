"""Turns texts into vectors: texts about the same work end up close to each other.

EMBEDDING_PROVIDER says where they come from:
  - "gemini": Google's API. No model in memory, so it fits a server with 512 MB.
  - "sentence-transformers": a local model.
  - "deterministic": looks at shared words only. For tests and work without a network.

A résumé is the question and the jobs are the documents. The models are trained on
such pairs, so both sides say which one they are.
"""
import hashlib
import logging
import re
import threading
from typing import Literal

import numpy as np

from app.core.config import get_settings
from app.core.types import EMBEDDING_DIM
from app.services.gemini import gemini_call
from app.services.job_text import about_the_work, clip

logger = logging.getLogger(__name__)

Side = Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
JOB: Side = "RETRIEVAL_DOCUMENT"
RESUME: Side = "RETRIEVAL_QUERY"

# Texts per call to Gemini. Its free plan reads about 30,000 tokens a minute, and the
# longest texts here have about 500.
BATCH_SIZE = 25
_MAX_LETTERS = 2000

_lock = threading.Lock()
_model = None


def model_name() -> str:
    """Vectors of different models can't be compared, so each one remembers its model."""
    settings = get_settings()
    return {
        "gemini": settings.GEMINI_EMBEDDING_MODEL,
        "sentence-transformers": settings.EMBEDDING_MODEL,
    }.get(settings.EMBEDDING_PROVIDER, "shared-words")


def text_key(text: str) -> str:
    """Changes when the text does: then a new vector is needed."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


def vector_key(text: str) -> str:
    """Stored next to a vector: the model and the text that it was made from."""
    return f"{model_name()}:{text_key(text)}"


def is_usable(vector_key: str | None) -> bool:
    """Vectors of different models have nothing to do with each other. One that was made
    from an older text is still a good guess, until its turn comes."""
    return (vector_key or "").startswith(f"{model_name()}:")


# ── What is compared ─────────────────────────────────────────────────────────

def job_text(title: str, skills: list[str], description: str) -> str:
    """The title, the skills and the beginning of the part about the work."""
    return "\n".join(filter(None, (title, ", ".join(skills), clip(about_the_work(description), 1500))))


def resume_text(profile: dict) -> str:
    skills = [skill for group in profile.get("technical_skills") or [] for skill in group.get("skills", [])]
    parts = (
        profile.get("current_title"), ", ".join(skills), ", ".join(profile.get("domain_expertise") or []),
        profile.get("summary"),
    )
    return "\n".join(filter(None, parts))


# ── Vectors ──────────────────────────────────────────────────────────────────

def embed_texts(texts: list[str], side: Side) -> list[list[float]]:
    """One vector per text, in the same order. Raises when the service fails: a made-up
    vector would put wrong jobs in front of people."""
    texts = [text.strip()[:_MAX_LETTERS] or "unknown" for text in texts]
    provider = get_settings().EMBEDDING_PROVIDER
    if provider == "gemini":
        batches = [texts[i:i + BATCH_SIZE] for i in range(0, len(texts), BATCH_SIZE)]
        vectors = [vector for batch in batches for vector in _ask_gemini(batch, side)]
    elif provider == "sentence-transformers":
        vectors = _local_model().encode(texts, show_progress_bar=False)
    else:
        vectors = [_shared_words(text) for text in texts]
    return [_to_unit_length(vector) for vector in vectors]


def embed_text(text: str, side: Side = JOB) -> list[float]:
    return embed_texts([text], side)[0]


def _ask_gemini(texts: list[str], side: Side) -> list[list[float]]:
    model = f"models/{get_settings().GEMINI_EMBEDDING_MODEL}"
    answer = gemini_call(f"{model}:batchEmbedContents", {
        "requests": [
            {
                "model": model, "content": {"parts": [{"text": text}]},
                "taskType": side, "outputDimensionality": EMBEDDING_DIM,
            }
            for text in texts
        ],
    })
    vectors = [embedding["values"] for embedding in answer["embeddings"]]
    if len(vectors) != len(texts):
        raise ValueError(f"Gemini sent {len(vectors)} vectors for {len(texts)} texts")
    return vectors


def _local_model():
    global _model
    with _lock:
        if _model is None:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading embedding model: %s", get_settings().EMBEDDING_MODEL)
            _model = SentenceTransformer(get_settings().EMBEDDING_MODEL)
        return _model


def _shared_words(text: str) -> np.ndarray:
    """Every word points in its own fixed direction, so texts with the same words are close."""
    vector = np.zeros(EMBEDDING_DIM)
    for word in re.findall(r"[a-z0-9+#]+", text.lower()) or ["unknown"]:
        digest = hashlib.sha256(word.encode()).digest()
        vector[int.from_bytes(digest[:4], "big") % EMBEDDING_DIM] += 1 if digest[4] % 2 else -1
    return vector if vector.any() else vector + 1  # all words cancelled each other out


def _to_unit_length(vector) -> list[float]:
    vector = np.asarray(vector, dtype=np.float32)
    return (vector / np.linalg.norm(vector)).tolist()


def cosine_similarity(a: list[float], b: list[float]) -> float:
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) or 1.0))
