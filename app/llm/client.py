from collections.abc import Sequence
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import Settings
from app.errors import ModelError
from app.llm.base import ChatMessage


class HttpChatModel:
    def __init__(
        self,
        settings: Settings,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.llm_timeout_seconds)
        )

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        json_mode: bool = False,
        temperature: float = 0.1,
    ) -> str:
        if self._settings.llm_provider == "ollama":
            return await self._complete_ollama(messages, json_mode, temperature)
        return await self._complete_openai(messages, json_mode, temperature)

    async def _complete_ollama(
        self,
        messages: Sequence[ChatMessage],
        json_mode: bool,
        temperature: float,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self._settings.llm_model,
            "messages": list(messages),
            "stream": False,
            "options": {"temperature": temperature},
        }
        if json_mode:
            payload["format"] = "json"

        data = await self._post_json(f"{self._settings.llm_base_url}/api/chat", payload, headers={})
        try:
            content = data["message"]["content"]
        except (KeyError, TypeError) as error:
            raise ModelError("The Ollama response did not contain message content") from error
        return self._require_content(content)

    async def _complete_openai(
        self,
        messages: Sequence[ChatMessage],
        json_mode: bool,
        temperature: float,
    ) -> str:
        base_url = self._settings.llm_base_url
        api_root = base_url if urlparse(base_url).path else f"{base_url}/v1"
        endpoint = f"{api_root}/chat/completions"
        payload: dict[str, Any] = {
            "model": self._settings.llm_model,
            "messages": list(messages),
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json"}
        api_key = self._settings.llm_api_key.get_secret_value()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        data = await self._post_json(endpoint, payload, headers=headers)
        try:
            content = data["choices"][0]["message"]["content"]
        except (IndexError, KeyError, TypeError) as error:
            raise ModelError(
                "The OpenAI-compatible response did not contain message content"
            ) from error
        return self._require_content(content)

    async def _post_json(
        self,
        endpoint: str,
        payload: dict[str, Any],
        *,
        headers: dict[str, str],
    ) -> dict[str, Any]:
        try:
            response = await self._client.post(endpoint, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as error:
            raise ModelError(
                f"The LLM backend returned HTTP {error.response.status_code}"
            ) from error
        except (httpx.HTTPError, ValueError) as error:
            raise ModelError("The LLM backend is unavailable or returned invalid JSON") from error
        if not isinstance(data, dict):
            raise ModelError("The LLM backend returned an unexpected response")
        return data

    @staticmethod
    def _require_content(content: object) -> str:
        if not isinstance(content, str) or not content.strip():
            raise ModelError("The LLM backend returned empty message content")
        return content.strip()

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()
