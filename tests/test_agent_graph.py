from collections import deque
from collections.abc import Sequence

from app.agent.graph import LangGraphAgent
from app.agent.nodes import AgentNodes
from app.config import Settings
from app.llm.base import ChatMessage
from app.rag.qdrant import RetrievedChunk


class FakeChatModel:
    def __init__(self, responses: list[str]) -> None:
        self.responses = deque(responses)
        self.calls: list[tuple[Sequence[ChatMessage], bool]] = []

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        json_mode: bool = False,
        temperature: float = 0.1,
    ) -> str:
        del temperature
        self.calls.append((messages, json_mode))
        return self.responses.popleft()

    async def close(self) -> None:
        return None


class FakeRetriever:
    def __init__(self, chunks: list[RetrievedChunk] | None = None) -> None:
        self.chunks = chunks or []
        self.queries: list[str] = []

    async def retrieve(self, query: str) -> list[RetrievedChunk]:
        self.queries.append(query)
        return self.chunks


def build_agent(model: FakeChatModel, retriever: FakeRetriever) -> LangGraphAgent:
    settings = Settings(_env_file=None)
    return LangGraphAgent(AgentNodes(model, retriever, settings))


async def test_knowledge_query_retrieves_context_and_returns_sources() -> None:
    model = FakeChatModel(
        [
            '{"intent":"knowledge_query"}',
            "Registrations are managed by the coordination team.",
        ]
    )
    retriever = FakeRetriever(
        [
            RetrievedChunk(
                content="# Registrations\n\nThe coordination team manages registrations.",
                title="Registrations",
                source_path="docs/campamentos/inscripciones.md",
                section="Process",
                score=0.82,
            )
        ]
    )

    response = await build_agent(model, retriever).answer("How is a registration managed?")

    assert retriever.queries == ["How is a registration managed?"]
    assert response.sources[0].title == "Registrations"
    assert "KNOWLEDGE CONTEXT" in model.calls[1][0][0]["content"]
    assert "docs/campamentos/inscripciones.md" in model.calls[1][0][0]["content"]


async def test_general_query_does_not_call_retriever() -> None:
    model = FakeChatModel(['{"intent":"general_query"}', "Hello! How can I help?"])
    retriever = FakeRetriever()

    response = await build_agent(model, retriever).answer("Hello")

    assert response.answer == "Hello! How can I help?"
    assert response.sources == []
    assert retriever.queries == []


async def test_tool_query_returns_controlled_fallback_without_retrieval() -> None:
    model = FakeChatModel(
        [
            '{"intent":"tool_query"}',
            "I cannot access current registration totals yet.",
        ]
    )
    retriever = FakeRetriever()

    response = await build_agent(model, retriever).answer("How many people are registered?")

    assert "cannot access" in response.answer
    assert response.sources == []
    assert retriever.queries == []
    assert "no MCP tool is enabled" in model.calls[1][0][0]["content"]
