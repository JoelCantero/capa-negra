from typing import Any, Protocol

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.agent.greetings import local_greeting_response
from app.agent.nodes import AgentNodes
from app.agent.state import AgentState, Intent
from app.api.schemas import ChatResponse
from app.errors import AgentServiceError


class AgentRuntime(Protocol):
    async def answer(self, message: str, session_id: str) -> ChatResponse: ...


class LangGraphAgent:
    def __init__(self, nodes: AgentNodes) -> None:
        builder = StateGraph(AgentState)
        builder.add_node("local_greeting", nodes.local_greeting)
        builder.add_node("classify_intent", nodes.classify_intent)
        builder.add_node("retrieve_knowledge", nodes.retrieve_knowledge)
        builder.add_node("build_context", nodes.build_context)
        builder.add_node("generate_answer", nodes.generate_answer)
        builder.add_node("call_tool", nodes.call_tool)
        builder.add_node("fallback_response", nodes.fallback_response)

        builder.add_conditional_edges(
            START,
            self._route_entry,
            {
                "local_greeting": "local_greeting",
                "classify_intent": "classify_intent",
            },
        )
        builder.add_conditional_edges(
            "classify_intent",
            self._route_intent,
            {
                "retrieve_knowledge": "retrieve_knowledge",
                "generate_answer": "generate_answer",
                "call_tool": "call_tool",
                "fallback_response": "fallback_response",
            },
        )
        builder.add_edge("retrieve_knowledge", "build_context")
        builder.add_edge("build_context", "generate_answer")
        builder.add_edge("call_tool", "fallback_response")
        builder.add_edge("local_greeting", END)
        builder.add_edge("generate_answer", END)
        builder.add_edge("fallback_response", END)
        self._graph: Any = builder.compile(checkpointer=MemorySaver())

    async def answer(self, message: str, session_id: str) -> ChatResponse:
        state = await self._graph.ainvoke(
            {
                "message": message,
                "messages": [HumanMessage(content=message)],
                "local_response": local_greeting_response(message) or "",
                "chunks": [],
                "context": "",
                "answer": "",
                "sources": [],
                "fallback_reason": "",
            },
            config={"configurable": {"thread_id": session_id}},
        )
        answer = state.get("answer")
        if not isinstance(answer, str) or not answer.strip():
            raise AgentServiceError("The agent completed without producing an answer")
        return ChatResponse(answer=answer, sources=state.get("sources", []))

    @staticmethod
    def _route_entry(state: AgentState) -> str:
        if state.get("local_response"):
            return "local_greeting"
        return "classify_intent"

    @staticmethod
    def _route_intent(state: AgentState) -> str:
        intent = state["intent"]
        if intent == Intent.KNOWLEDGE_QUERY:
            return "retrieve_knowledge"
        if intent == Intent.GENERAL_QUERY:
            return "generate_answer"
        if intent == Intent.TOOL_QUERY:
            return "call_tool"
        return "fallback_response"
