import pytest
from pydantic import ValidationError

from app.api.schemas import ChatRequest, ChatResponse, Source


def test_chat_request_strips_whitespace() -> None:
    request = ChatRequest(message="  How is registration handled?  ")

    assert request.message == "How is registration handled?"


def test_chat_request_rejects_empty_message() -> None:
    with pytest.raises(ValidationError):
        ChatRequest(message="   ")


def test_chat_response_keeps_source_traceability() -> None:
    response = ChatResponse(
        answer="Registration is handled by the coordination team.",
        sources=[
            Source(
                title="Registrations",
                source_path="docs/campamentos/inscripciones.md",
                section="Process",
                score=0.82,
            )
        ],
    )

    assert response.sources[0].source_path == "docs/campamentos/inscripciones.md"
