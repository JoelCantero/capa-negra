import asyncio
from typing import Any, Protocol

from app.config import Settings
from app.errors import EmbeddingError


class EmbeddingProvider(Protocol):
    async def embed_query(self, query: str) -> list[float]: ...


class SentenceTransformerEmbeddings:
    def __init__(self, settings: Settings) -> None:
        self._model_name = settings.embedding_model
        self._device = settings.embedding_device
        self._expected_dimension = settings.embedding_dimension
        self._model: Any | None = None
        self._load_lock = asyncio.Lock()
        self._encode_lock = asyncio.Lock()

    async def embed_query(self, query: str) -> list[float]:
        model = await self._get_model()
        try:
            async with self._encode_lock:
                encoded = await asyncio.to_thread(
                    model.encode,
                    [query],
                    batch_size=1,
                    convert_to_numpy=True,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                )
            vector = encoded[0].tolist()
        except Exception as error:
            raise EmbeddingError("The query embedding could not be generated") from error

        if len(vector) != self._expected_dimension:
            raise EmbeddingError(
                "The embedding dimension does not match the configured Qdrant collection"
            )
        return [float(value) for value in vector]

    async def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        async with self._load_lock:
            if self._model is None:
                self._model = await asyncio.to_thread(self._load_model)
        return self._model

    def _load_model(self) -> Any:
        try:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(self._model_name, device=self._device)
            dimension = model.get_sentence_embedding_dimension()
        except Exception as error:
            raise EmbeddingError(
                f"Embedding model {self._model_name!r} could not be loaded"
            ) from error
        if dimension != self._expected_dimension:
            raise EmbeddingError("The embedding model dimension does not match EMBEDDING_DIMENSION")
        return model
