from enum import StrEnum
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage
from langgraph.graph.message import add_messages

from app.api.schemas import Source
from app.rag.qdrant import RetrievedChunk


class Intent(StrEnum):
    KNOWLEDGE_QUERY = "knowledge_query"
    GENERAL_QUERY = "general_query"
    TOOL_QUERY = "tool_query"
    INCOMPLETE_QUERY = "incomplete_query"
    UNSUPPORTED_QUERY = "unsupported_query"


def add_recent_messages(
    existing: list[AnyMessage],
    new: list[AnyMessage],
) -> list[AnyMessage]:
    recent = add_messages(existing, new)[-20:]
    if recent and isinstance(recent[0], AIMessage):
        return recent[1:]
    return recent


class AgentState(TypedDict, total=False):
    message: str
    messages: Annotated[list[AnyMessage], add_recent_messages]
    local_response: str
    intent: Intent
    chunks: list[RetrievedChunk]
    context: str
    answer: str
    sources: list[Source]
    fallback_reason: str
