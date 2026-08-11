import json

from langchain_core.messages import AIMessage, HumanMessage

from app.agent.prompts import (
    CLASSIFY_INTENT_PROMPT,
    FALLBACK_PROMPT,
    GENERAL_ANSWER_PROMPT,
    KNOWLEDGE_ANSWER_PROMPT,
    response_system_prompt,
)
from app.agent.state import AgentState, Intent
from app.api.schemas import Source
from app.config import Settings
from app.errors import ModelError
from app.llm.base import ChatMessage, ChatModel
from app.rag.qdrant import RetrievedChunk
from app.rag.retriever import Retriever


class AgentNodes:
    def __init__(
        self,
        model: ChatModel,
        retriever: Retriever,
        settings: Settings,
    ) -> None:
        self._model = model
        self._retriever = retriever
        self._max_context_chars = settings.max_context_chars

    async def local_greeting(self, state: AgentState) -> AgentState:
        answer = state["local_response"]
        return {"answer": answer, "messages": [AIMessage(content=answer)], "sources": []}

    async def classify_intent(self, state: AgentState) -> AgentState:
        response = await self._model.complete(
            [
                ChatMessage(role="system", content=CLASSIFY_INTENT_PROMPT),
                *self._conversation_messages(state),
            ],
            json_mode=True,
            temperature=0,
        )
        return {"intent": self._parse_intent(response)}

    async def retrieve_knowledge(self, state: AgentState) -> AgentState:
        chunks = await self._retriever.retrieve(self._retrieval_query(state))
        return {"chunks": chunks}

    async def build_context(self, state: AgentState) -> AgentState:
        context, sources = self._render_context(state.get("chunks", []))
        return {"context": context, "sources": sources}

    async def generate_answer(self, state: AgentState) -> AgentState:
        intent = state["intent"]
        if intent == Intent.KNOWLEDGE_QUERY:
            context = state.get("context", "")
            evidence = context or "No relevant knowledge chunks were retrieved."
            instructions = f"{KNOWLEDGE_ANSWER_PROMPT}\n\nKNOWLEDGE CONTEXT:\n{evidence}"
        else:
            instructions = GENERAL_ANSWER_PROMPT

        answer = await self._model.complete(
            [
                ChatMessage(role="system", content=response_system_prompt(instructions)),
                *self._conversation_messages(state),
            ],
            temperature=0.2,
        )
        return {"answer": answer, "messages": [AIMessage(content=answer)]}

    async def call_tool(self, _state: AgentState) -> AgentState:
        return {
            "fallback_reason": (
                "This request requires current data from an external tool, but no MCP "
                "tool is enabled for it yet."
            )
        }

    async def fallback_response(self, state: AgentState) -> AgentState:
        reason = state.get("fallback_reason") or self._fallback_reason(state["intent"])
        answer = await self._model.complete(
            [
                ChatMessage(
                    role="system",
                    content=response_system_prompt(f"{FALLBACK_PROMPT}\n\nLIMITATION: {reason}"),
                ),
                *self._conversation_messages(state),
            ],
            temperature=0.1,
        )
        return {"answer": answer, "messages": [AIMessage(content=answer)], "sources": []}

    @staticmethod
    def _conversation_messages(state: AgentState) -> list[ChatMessage]:
        messages: list[ChatMessage] = []
        for message in state.get("messages", []):
            if not isinstance(message.content, str):
                continue
            if isinstance(message, HumanMessage):
                messages.append(ChatMessage(role="user", content=message.content))
            elif isinstance(message, AIMessage):
                messages.append(ChatMessage(role="assistant", content=message.content))
        return messages

    @staticmethod
    def _retrieval_query(state: AgentState) -> str:
        user_messages = [
            message.content
            for message in state.get("messages", [])
            if isinstance(message, HumanMessage) and isinstance(message.content, str)
        ]
        return "\n".join(user_messages[-3:]) or state["message"]

    @staticmethod
    def _parse_intent(response: str) -> Intent:
        candidate = response.strip()
        if candidate.startswith("```"):
            lines = candidate.splitlines()
            candidate = "\n".join(lines[1:-1]).strip() if len(lines) > 2 else candidate
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start >= 0 and end > start:
            candidate = candidate[start : end + 1]
        try:
            payload = json.loads(candidate)
            intent_value = payload["intent"]
            return Intent(intent_value)
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            raise ModelError("The LLM returned an invalid intent classification") from error

    def _render_context(self, chunks: list[RetrievedChunk]) -> tuple[str, list[Source]]:
        rendered: list[str] = []
        sources: list[Source] = []
        seen: set[tuple[str, str]] = set()
        used_chars = 0

        for chunk in chunks:
            identity = (chunk.source_path, chunk.content)
            if identity in seen:
                continue
            seen.add(identity)
            source_number = len(sources) + 1
            section = f"; section={chunk.section}" if chunk.section else ""
            header = (
                f"[SOURCE {source_number}] title={chunk.title}; "
                f"path={chunk.source_path}{section}; score={chunk.score:.4f}"
            )
            separator = "\n\n" if rendered else ""
            remaining = self._max_context_chars - used_chars - len(separator) - len(header) - 1
            if remaining <= 0:
                break
            content = chunk.content[:remaining]
            rendered.append(f"{header}\n{content}")
            used_chars += len(separator) + len(header) + 1 + len(content)
            sources.append(
                Source(
                    title=chunk.title,
                    source_path=chunk.source_path,
                    section=chunk.section,
                    score=chunk.score,
                )
            )
            if len(content) < len(chunk.content):
                break

        return "\n\n".join(rendered), sources

    @staticmethod
    def _fallback_reason(intent: Intent) -> str:
        if intent == Intent.INCOMPLETE_QUERY:
            return "The request does not contain enough information to answer safely."
        return "The request is outside the capabilities currently enabled for this agent."
