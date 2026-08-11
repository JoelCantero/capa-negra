from typing import Protocol

from app.rag.embeddings import EmbeddingProvider
from app.rag.qdrant import RetrievedChunk, VectorStore


class Retriever(Protocol):
    async def retrieve(self, query: str) -> list[RetrievedChunk]: ...


class KnowledgeRetriever:
    def __init__(self, embeddings: EmbeddingProvider, vector_store: VectorStore) -> None:
        self._embeddings = embeddings
        self._vector_store = vector_store

    async def retrieve(self, query: str) -> list[RetrievedChunk]:
        vector = await self._embeddings.embed_query(query)
        return await self._vector_store.search(vector)
