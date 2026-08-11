from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlparse

from qdrant_client import AsyncQdrantClient

from app.config import Settings
from app.errors import RetrievalError


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    content: str
    title: str
    source_path: str
    score: float
    section: str | None = None


class VectorStore(Protocol):
    async def search(self, vector: list[float]) -> list[RetrievedChunk]: ...

    async def close(self) -> None: ...


class QdrantVectorStore:
    def __init__(
        self,
        settings: Settings,
        client: AsyncQdrantClient | Any | None = None,
    ) -> None:
        self._collection = settings.qdrant_collection
        self._limit = settings.qdrant_search_limit
        self._score_threshold = settings.qdrant_score_threshold
        self._owns_client = client is None
        self._client = client or self._create_client(settings)

    @staticmethod
    def _create_client(settings: Settings) -> AsyncQdrantClient:
        parsed = urlparse(settings.qdrant_url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        api_key = settings.qdrant_api_key.get_secret_value() or None
        return AsyncQdrantClient(
            url=settings.qdrant_url,
            port=port,
            api_key=api_key,
            timeout=settings.qdrant_timeout_seconds,
            check_compatibility=False,
        )

    async def search(self, vector: list[float]) -> list[RetrievedChunk]:
        try:
            response = await self._client.query_points(
                collection_name=self._collection,
                query=vector,
                limit=self._limit,
                score_threshold=self._score_threshold,
                with_payload=True,
                with_vectors=False,
            )
        except Exception as error:
            raise RetrievalError("Qdrant could not complete the knowledge search") from error

        chunks: list[RetrievedChunk] = []
        for point in response.points:
            payload = point.payload or {}
            content = payload.get("content")
            source_path = payload.get("source_path")
            if not isinstance(content, str) or not isinstance(source_path, str):
                continue
            title_value = payload.get("title")
            title = title_value if isinstance(title_value, str) else source_path
            section_value = payload.get("section")
            section = section_value if isinstance(section_value, str) else None
            score = max(0.0, min(1.0, float(point.score)))
            chunks.append(
                RetrievedChunk(
                    content=content,
                    title=title,
                    source_path=source_path,
                    section=section,
                    score=score,
                )
            )
        return chunks

    async def close(self) -> None:
        if self._owns_client:
            await self._client.close()
