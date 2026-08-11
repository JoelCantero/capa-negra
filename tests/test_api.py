from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.schemas import ChatResponse, Source
from app.config import Settings
from app.errors import RetrievalError
from app.main import create_app


class FakeRuntime:
    def __init__(self, response: ChatResponse | None = None) -> None:
        self.response = response or ChatResponse(answer="Hello", sources=[])
        self.messages: list[tuple[str, str]] = []

    async def answer(self, message: str, session_id: str) -> ChatResponse:
        self.messages.append((message, session_id))
        return self.response


class FailingRuntime:
    async def answer(self, _message: str, _session_id: str) -> ChatResponse:
        raise RetrievalError("contains an internal endpoint that must not leak")


@asynccontextmanager
async def api_client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        yield client


async def test_health_and_chat_contract() -> None:
    runtime = FakeRuntime(
        ChatResponse(
            answer="The coordination team manages registrations.",
            sources=[
                Source(
                    title="Registrations",
                    source_path="docs/campamentos/inscripciones.md",
                    section="Process",
                    score=0.82,
                )
            ],
        )
    )
    app = create_app(runtime=runtime, settings=Settings(_env_file=None))

    async with api_client(app) as client:
        health_response = await client.get("/health")
        chat_response = await client.post(
            "/chat",
            json={
                "session_id": "test-session",
                "message": "How is a registration managed?",
            },
        )

    assert health_response.json() == {"status": "ok"}
    assert chat_response.status_code == 200
    assert chat_response.json()["sources"][0]["score"] == 0.82
    assert runtime.messages == [("How is a registration managed?", "test-session")]
    assert chat_response.headers["x-request-id"]


async def test_chat_requires_configured_api_key() -> None:
    settings = Settings(_env_file=None, agent_api_key="test-secret")
    app = create_app(runtime=FakeRuntime(), settings=settings)

    async with api_client(app) as client:
        unauthorized = await client.post(
            "/chat", json={"session_id": "auth-session", "message": "Hello"}
        )
        authorized = await client.post(
            "/chat",
            json={"session_id": "auth-session", "message": "Hello"},
            headers={"Authorization": "Bearer test-secret"},
        )

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200


async def test_external_failure_returns_sanitized_service_unavailable() -> None:
    app = create_app(runtime=FailingRuntime(), settings=Settings(_env_file=None))

    async with api_client(app) as client:
        response = await client.post(
            "/chat",
            json={"session_id": "failure-session", "message": "Registration process"},
            headers={"X-Request-ID": "test-request-123"},
        )

    assert response.status_code == 503
    assert response.json() == {
        "detail": "The agent is temporarily unavailable",
        "request_id": "test-request-123",
    }
    assert "internal endpoint" not in response.text
