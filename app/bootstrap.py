from dataclasses import dataclass

from app.agent.graph import AgentRuntime, LangGraphAgent
from app.agent.nodes import AgentNodes
from app.config import Settings
from app.llm.client import HttpChatModel
from app.rag.embeddings import SentenceTransformerEmbeddings
from app.rag.qdrant import QdrantVectorStore
from app.rag.retriever import KnowledgeRetriever


@dataclass(slots=True)
class RuntimeResources:
    runtime: AgentRuntime
    model: HttpChatModel
    vector_store: QdrantVectorStore

    async def close(self) -> None:
        await self.model.close()
        await self.vector_store.close()


def build_runtime(settings: Settings) -> RuntimeResources:
    model = HttpChatModel(settings)
    embeddings = SentenceTransformerEmbeddings(settings)
    vector_store = QdrantVectorStore(settings)
    retriever = KnowledgeRetriever(embeddings, vector_store)
    runtime = LangGraphAgent(AgentNodes(model, retriever, settings))
    return RuntimeResources(runtime=runtime, model=model, vector_store=vector_store)
