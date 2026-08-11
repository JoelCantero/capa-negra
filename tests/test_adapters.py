import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.errors import EmbeddingError, ModelError
from app.llm.client import HttpChatModel
from app.rag.embeddings import SentenceTransformerEmbeddings
from app.rag.qdrant import QdrantVectorStore, RetrievedChunk
from app.rag.retriever import KnowledgeRetriever


async def test_ollama_client_requests_json_classification() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["payload"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": '{"intent":"general_query"}'}})

    settings = Settings(
        _env_file=None,
        llm_provider="ollama",
        llm_base_url="http://ollama:11434",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        model = HttpChatModel(settings, client)
        response = await model.complete([{"role": "user", "content": "Hello"}], json_mode=True)

    assert response == '{"intent":"general_query"}'
    assert captured["path"] == "/api/chat"
    assert captured["payload"]["format"] == "json"  # type: ignore[index]


async def test_openai_compatible_client_uses_v1_and_bearer_token() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["authorization"] = request.headers.get("authorization")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "A grounded answer"}}]},
        )

    settings = Settings(
        _env_file=None,
        llm_provider="openai-compatible",
        llm_base_url="https://llm.example.test",
        llm_api_key="model-secret",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        response = await HttpChatModel(settings, client).complete(
            [{"role": "user", "content": "Question"}]
        )

    assert response == "A grounded answer"
    assert captured == {
        "path": "/v1/chat/completions",
        "authorization": "Bearer model-secret",
    }


async def test_openai_compatible_client_preserves_google_api_root() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["authorization"] = request.headers.get("authorization")
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"intent":"general_query"}'}}]},
        )

    settings = Settings(
        _env_file=None,
        llm_provider="openai-compatible",
        llm_model="gemini-flash-latest",
        llm_base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        llm_api_key="google-model-secret",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        response = await HttpChatModel(settings, client).complete(
            [{"role": "user", "content": "Classify this"}],
            json_mode=True,
        )

    assert response == '{"intent":"general_query"}'
    assert captured["path"] == "/v1beta/openai/chat/completions"
    assert captured["authorization"] == "Bearer google-model-secret"
    assert captured["payload"]["model"] == "gemini-flash-latest"  # type: ignore[index]
    assert captured["payload"]["response_format"] == {  # type: ignore[index]
        "type": "json_object"
    }


async def test_llm_http_failure_is_sanitized() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="sensitive backend error")

    settings = Settings(_env_file=None)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ModelError, match="HTTP 500") as captured:
            await HttpChatModel(settings, client).complete(
                [{"role": "user", "content": "Question"}]
            )

    assert "sensitive backend error" not in str(captured.value)


class FakeEncodedVector:
    def __init__(self, values: list[float]) -> None:
        self._values = values

    def tolist(self) -> list[float]:
        return self._values


class FakeEncodedBatch:
    def __init__(self, values: list[float]) -> None:
        self._vector = FakeEncodedVector(values)

    def __getitem__(self, _index: int) -> FakeEncodedVector:
        return self._vector


class FakeSentenceTransformer:
    def __init__(self, values: list[float]) -> None:
        self._values = values
        self.options: dict[str, object] = {}

    def encode(self, _queries: list[str], **options: object) -> FakeEncodedBatch:
        self.options = options
        return FakeEncodedBatch(self._values)


async def test_embeddings_are_normalized_and_dimension_checked() -> None:
    settings = Settings(_env_file=None, embedding_dimension=3)
    embeddings = SentenceTransformerEmbeddings(settings)
    model = FakeSentenceTransformer([0.1, 0.2, 0.3])
    embeddings._model = model

    vector = await embeddings.embed_query("registration")

    assert vector == [0.1, 0.2, 0.3]
    assert model.options["normalize_embeddings"] is True


async def test_embeddings_serialize_model_inference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(_env_file=None, embedding_dimension=3)
    embeddings = SentenceTransformerEmbeddings(settings)
    embeddings._model = FakeSentenceTransformer([0.1, 0.2, 0.3])
    active_calls = 0
    maximum_active_calls = 0

    async def tracked_to_thread(function: object, /, *args: object, **kwargs: object) -> object:
        nonlocal active_calls, maximum_active_calls
        active_calls += 1
        maximum_active_calls = max(maximum_active_calls, active_calls)
        await asyncio.sleep(0)
        try:
            return function(*args, **kwargs)  # type: ignore[operator]
        finally:
            active_calls -= 1

    monkeypatch.setattr(asyncio, "to_thread", tracked_to_thread)

    await asyncio.gather(
        embeddings.embed_query("registration"),
        embeddings.embed_query("activities"),
    )

    assert maximum_active_calls == 1


async def test_embeddings_reject_wrong_dimension() -> None:
    settings = Settings(_env_file=None, embedding_dimension=3)
    embeddings = SentenceTransformerEmbeddings(settings)
    embeddings._model = FakeSentenceTransformer([0.1, 0.2])

    with pytest.raises(EmbeddingError, match="dimension"):
        await embeddings.embed_query("registration")


class FakeQdrantClient:
    def __init__(self) -> None:
        self.arguments: dict[str, object] = {}

    async def query_points(self, **arguments: object) -> SimpleNamespace:
        self.arguments = arguments
        return SimpleNamespace(
            points=[
                SimpleNamespace(
                    score=0.82,
                    payload={
                        "content": "Registration process",
                        "title": "Registrations",
                        "source_path": "docs/campamentos/inscripciones.md",
                        "section": "Process",
                    },
                ),
                SimpleNamespace(score=0.5, payload={"title": "Invalid"}),
            ]
        )


async def test_qdrant_store_maps_index_payload_and_search_options() -> None:
    settings = Settings(
        _env_file=None,
        qdrant_search_limit=4,
        qdrant_score_threshold=0.4,
    )
    client = FakeQdrantClient()
    store = QdrantVectorStore(settings, client)

    chunks = await store.search([0.1, 0.2, 0.3])

    assert chunks == [
        RetrievedChunk(
            content="Registration process",
            title="Registrations",
            source_path="docs/campamentos/inscripciones.md",
            section="Process",
            score=0.82,
        )
    ]
    assert client.arguments["collection_name"] == "club-tiempo-libre-knowledge"
    assert client.arguments["limit"] == 4
    assert client.arguments["score_threshold"] == 0.4
    assert client.arguments["with_vectors"] is False


class FakeEmbeddings:
    async def embed_query(self, _query: str) -> list[float]:
        return [0.1, 0.2]


class FakeVectorStore:
    def __init__(self) -> None:
        self.vector: list[float] = []

    async def search(self, vector: list[float]) -> list[RetrievedChunk]:
        self.vector = vector
        return []

    async def close(self) -> None:
        return None


async def test_retriever_passes_query_embedding_to_vector_store() -> None:
    store = FakeVectorStore()

    chunks = await KnowledgeRetriever(FakeEmbeddings(), store).retrieve("Question")

    assert chunks == []
    assert store.vector == [0.1, 0.2]


def test_settings_reject_credentials_in_service_urls() -> None:
    with pytest.raises(ValidationError, match="must not contain credentials"):
        Settings(_env_file=None, qdrant_url="https://user:password@example.test")


def test_production_requires_qdrant_and_agent_api_keys() -> None:
    with pytest.raises(ValidationError, match="QDRANT_API_KEY, AGENT_API_KEY"):
        Settings(_env_file=None, environment="production")


def test_production_google_ai_requires_llm_api_key() -> None:
    with pytest.raises(ValidationError, match="requires LLM_API_KEY"):
        Settings(
            _env_file=None,
            environment="production",
            qdrant_api_key="qdrant-secret",
            agent_api_key="agent-secret",
            llm_provider="openai-compatible",
            llm_base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        )
