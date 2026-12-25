"""Vectors, and the client for Google's Gemini API. Nothing leaves this computer."""
import httpx
import numpy as np
import pytest

from app.core.config import Settings, get_settings
from app.core.types import EMBEDDING_DIM
from app.services import embedding, gemini


@pytest.fixture
def google(monkeypatch):
    """Gemini as the provider. Its answers come from the list, one per request."""
    monkeypatch.setattr(get_settings(), "EMBEDDING_PROVIDER", "gemini")
    monkeypatch.setattr(get_settings(), "GOOGLE_API_KEY", "secret-key")

    class Google(list):
        requests: list = []
        waited: list = []

    answers = Google()
    answers.requests, answers.waited = [], []

    def post(url, json, headers, timeout):
        answers.requests.append((url, json, headers))
        answer = answers.pop(0) if answers else lambda: _vectors(json)
        if isinstance(answer, Exception):
            raise answer
        return answer() if callable(answer) else answer

    monkeypatch.setattr(gemini.httpx, "post", post)
    monkeypatch.setattr(gemini.time, "sleep", answers.waited.append)
    return answers


def _answer(status: int, body: dict | None = None, **headers) -> httpx.Response:
    return httpx.Response(status, json=body or {}, headers=headers, request=httpx.Request("POST", "https://x"))


def _vectors(payload: dict) -> httpx.Response:
    """One vector per text. Its first number says how long the text was."""
    texts = [request["content"]["parts"][0]["text"] for request in payload["requests"]]
    return _answer(200, {"embeddings": [{"values": [len(text), *[1.0] * (EMBEDDING_DIM - 1)]} for text in texts]})


# ── Vectors ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("wish", [{"EMBEDDING_PROVIDER": "gemini"}, {"RESUME_PARSER": "gemini"}])
def test_the_server_does_not_start_with_gemini_but_without_its_key(wish):
    with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
        Settings(**wish, GOOGLE_API_KEY="", _env_file=None)


def test_a_request(google):
    vector = embedding.embed_text("senior python engineer", embedding.RESUME)
    assert len(vector) == EMBEDDING_DIM and np.linalg.norm(vector) == pytest.approx(1)
    (url, payload, headers), = google.requests
    assert url.endswith("/models/gemini-embedding-001:batchEmbedContents")
    assert "secret-key" not in url and headers == {"x-goog-api-key": "secret-key"}
    request, = payload["requests"]
    assert (request["taskType"], request["outputDimensionality"]) == ("RETRIEVAL_QUERY", EMBEDDING_DIM)


def test_many_texts_keep_their_order(google):
    texts = ["x" * (n + 1) for n in range(embedding.BATCH_SIZE + 3)]
    vectors = embedding.embed_texts(texts, embedding.JOB)
    assert [len(payload["requests"]) for _, payload, _ in google.requests] == [embedding.BATCH_SIZE, 3]
    assert [round(vector[0] / vector[1]) for vector in vectors] == [len(text) for text in texts]


def test_a_missing_vector_is_a_failure(google):
    """Otherwise the vectors after it would end up with the wrong jobs."""
    google.append(_answer(200, {"embeddings": [{"values": [1.0] * EMBEDDING_DIM}]}))
    with pytest.raises(ValueError):
        embedding.embed_texts(["one", "two"], embedding.JOB)


def test_shared_words_make_texts_similar():
    python, same, other, empty = embedding.embed_texts(["Python and Kafka", "kafka and python", "pastry chef", ""], embedding.JOB)
    assert embedding.cosine_similarity(python, same) == pytest.approx(1)
    assert embedding.cosine_similarity(python, other) < 0.5
    assert np.linalg.norm(empty) == pytest.approx(1)


def test_a_vector_knows_its_model_and_its_text(google):
    key = embedding.vector_key("Python")
    assert key.startswith("gemini-embedding-001:") and key != embedding.vector_key("Go")
    assert embedding.is_usable(key) and embedding.is_usable("gemini-embedding-001:old")
    assert not embedding.is_usable("shared-words:1") and not embedding.is_usable(None)


# ── When Google is busy ──────────────────────────────────────────────────────

def test_it_tries_again(google):
    google += [_answer(503), httpx.ReadTimeout("slow"), _vectors_of_one]
    assert len(embedding.embed_text("hello")) == EMBEDDING_DIM
    assert google.waited == [2, 6]


def _vectors_of_one() -> httpx.Response:
    return _answer(200, {"embeddings": [{"values": [1.0] * EMBEDDING_DIM}]})


@pytest.mark.parametrize("response", [
    _answer(429, {"error": {"details": [{"retryDelay": "27s"}]}}), _answer(429, **{"retry-after": "27"}),
])
def test_it_waits_as_long_as_google_asks(google, response):
    google += [response, _vectors_of_one]
    embedding.embed_text("hello")
    assert google.waited == [27]


@pytest.mark.parametrize("response", [
    _answer(400), _answer(403),
    _answer(429, {"error": {"details": [{"quotaId": "EmbedContentRequestsPerDayPerProject"}]}}),  # nothing left today
    _answer(429, {"error": {"details": [{"retryDelay": "300s"}]}}),  # nobody waits that long
])
def test_it_gives_up_at_once_when_waiting_is_pointless(google, response):
    google.append(response)
    with pytest.raises(httpx.HTTPStatusError):
        embedding.embed_text("hello")
    assert google.waited == [] and len(google.requests) == 1


def test_it_does_not_try_forever(google, monkeypatch):
    clock = iter(range(0, 1000, 10))  # every answer takes ten seconds
    monkeypatch.setattr(gemini.time, "monotonic", lambda: next(clock))
    google += [_answer(503)] * 20
    with pytest.raises(httpx.HTTPStatusError):
        embedding.embed_text("hello")
    assert google.waited == [2, 6]
