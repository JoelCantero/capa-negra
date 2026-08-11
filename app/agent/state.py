from enum import StrEnum
from typing import TypedDict

from app.api.schemas import Source
from app.rag.qdrant import RetrievedChunk


class Intent(StrEnum):
    KNOWLEDGE_QUERY = "knowledge_query"
    GENERAL_QUERY = "general_query"
    TOOL_QUERY = "tool_query"
    INCOMPLETE_QUERY = "incomplete_query"
    UNSUPPORTED_QUERY = "unsupported_query"


class AgentState(TypedDict, total=False):
    message: str
    intent: Intent
    chunks: list[RetrievedChunk]
    context: str
    answer: str
    sources: list[Source]
    fallback_reason: str
