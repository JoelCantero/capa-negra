from collections import deque
from collections.abc import Sequence

from langchain_core.messages import AIMessage, HumanMessage

from app.agent.graph import LangGraphAgent
from app.agent.greetings import SPANISH_GREETING_RESPONSE
from app.agent.nodes import AgentNodes
from app.agent.prompts import BASE_SYSTEM_PROMPT
from app.agent.state import add_recent_messages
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


def test_recent_messages_stay_bounded_and_start_with_user() -> None:
    history = [
        message
        for turn in range(10)
        for message in (
            HumanMessage(content=f"User {turn}"),
            AIMessage(content=f"Assistant {turn}"),
        )
    ]

    history = add_recent_messages(history, [HumanMessage(content="New turn")])
    history = add_recent_messages(history, [AIMessage(content="New answer")])

    assert len(history) == 20
    assert isinstance(history[0], HumanMessage)
    assert history[-1].content == "New answer"


async def test_standalone_greeting_uses_local_response() -> None:
    model = FakeChatModel([])
    retriever = FakeRetriever()

    response = await build_agent(model, retriever).answer("¡Hola! 👋", "greeting-session")

    assert response.answer == SPANISH_GREETING_RESPONSE
    assert response.sources == []
    assert model.calls == []
    assert retriever.queries == []


async def test_greeting_with_a_question_still_uses_the_agent() -> None:
    model = FakeChatModel(['{"intent":"general_query"}', "I can help with that."])
    retriever = FakeRetriever()

    await build_agent(model, retriever).answer(
        "Hola, ¿puedes ayudarme con una inscripción?", "question-session"
    )

    assert len(model.calls) == 2


async def test_local_greeting_is_saved_in_conversation_history() -> None:
    model = FakeChatModel(['{"intent":"general_query"}', "Acabo de saludarte."])
    agent = build_agent(model, FakeRetriever())

    await agent.answer("Hola", "greeting-memory-session")
    await agent.answer("¿Qué acabas de hacer?", "greeting-memory-session")

    classifier_messages = model.calls[0][0]
    assert [message["content"] for message in classifier_messages[1:]] == [
        "Hola",
        SPANISH_GREETING_RESPONSE,
        "¿Qué acabas de hacer?",
    ]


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

    response = await build_agent(model, retriever).answer(
        "How is a registration managed?", "knowledge-session"
    )

    assert retriever.queries == ["How is a registration managed?"]
    assert response.sources[0].title == "Registrations"
    assert BASE_SYSTEM_PROMPT in model.calls[1][0][0]["content"]
    assert "KNOWLEDGE CONTEXT" in model.calls[1][0][0]["content"]
    assert "docs/campamentos/inscripciones.md" in model.calls[1][0][0]["content"]


async def test_general_query_does_not_call_retriever() -> None:
    model = FakeChatModel(['{"intent":"general_query"}', "You are welcome!"])
    retriever = FakeRetriever()

    response = await build_agent(model, retriever).answer("Thank you", "general-session")

    assert response.answer == "You are welcome!"
    assert response.sources == []
    assert retriever.queries == []
    assert BASE_SYSTEM_PROMPT not in model.calls[0][0][0]["content"]
    assert BASE_SYSTEM_PROMPT in model.calls[1][0][0]["content"]


async def test_tool_query_returns_controlled_fallback_without_retrieval() -> None:
    model = FakeChatModel(
        [
            '{"intent":"tool_query"}',
            "I cannot access current registration totals yet.",
        ]
    )
    retriever = FakeRetriever()

    response = await build_agent(model, retriever).answer(
        "How many people are registered?", "tool-session"
    )

    assert "cannot access" in response.answer
    assert response.sources == []
    assert retriever.queries == []
    assert BASE_SYSTEM_PROMPT in model.calls[1][0][0]["content"]
    assert "no MCP tool is enabled" in model.calls[1][0][0]["content"]


async def test_conversation_history_is_scoped_to_session() -> None:
    model = FakeChatModel(
        [
            '{"intent":"general_query"}',
            "Understood.",
            '{"intent":"general_query"}',
            "You mentioned Alpha.",
            '{"intent":"general_query"}',
            "I do not have prior context.",
        ]
    )
    agent = build_agent(model, FakeRetriever())

    await agent.answer("My camp is Alpha.", "session-a")
    await agent.answer("Which camp did I mention?", "session-a")
    await agent.answer("Which camp did I mention?", "session-b")

    same_session_messages = model.calls[2][0]
    assert [message["content"] for message in same_session_messages[1:]] == [
        "My camp is Alpha.",
        "Understood.",
        "Which camp did I mention?",
    ]
    other_session_messages = model.calls[4][0]
    assert [message["content"] for message in other_session_messages[1:]] == [
        "Which camp did I mention?"
    ]
