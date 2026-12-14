"""Local LLM client implementations for Canonical Inference Snaps and Ollama."""

import asyncio
from typing import Protocol

import httpx
import ollama

from .config import Settings


class LocalLLMServiceError(Exception):
    """Base error raised when communicating with the local LLM backend."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class LocalLLMConnectionError(LocalLLMServiceError):
    """Raised when the local LLM server cannot be reached."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=503)


class LocalLLMTimeoutError(LocalLLMServiceError):
    """Raised when a local LLM inference call exceeds the configured timeout."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=504)


class LocalLLMModelError(LocalLLMServiceError):
    """Raised when the local LLM server returns a model or API error."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message, status_code=status_code)


class LocalLLMClient(Protocol):
    """Interface implemented by all local inference backends."""

    provider_name: str
    base_url: str
    model: str

    async def is_reachable(self) -> bool: ...

    async def chat(self, messages: list[dict[str, str]]) -> str: ...


class LocalCanonicalClient:
    """Async client for Canonical Ubuntu Inference Snaps (OpenAI-compatible loopback API)."""

    provider_name = "canonical"

    def __init__(self, base_url: str, model: str, timeout_seconds: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def is_reachable(self) -> bool:
        """Check whether the local Canonical inference server responds on /models."""
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=3.0) as client:
                response = await client.get("/models")
                return response.status_code == 200
        except Exception:
            return False

    async def chat(self, messages: list[dict[str, str]]) -> str:
        """Send formatted messages to the local Canonical OpenAI-compatible server."""
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
            ) as client:
                response = await client.post(
                    "/chat/completions",
                    json={
                        "model": self.model,
                        "messages": messages,
                        "stream": False,
                    },
                )
        except (httpx.TimeoutException, asyncio.TimeoutError, TimeoutError) as exc:
            raise LocalLLMTimeoutError(
                f"Local Canonical brain '{self.model}' timed out after "
                f"{self.timeout_seconds:.0f}s. Increase LLM_TIMEOUT_SECONDS if needed."
            ) from exc
        except (httpx.ConnectError, httpx.NetworkError, ConnectionError, OSError) as exc:
            raise LocalLLMConnectionError(
                f"Unable to connect to local Canonical inference server at {self.base_url}. "
                "Verify it is running with `gemma4 status`."
            ) from exc
        except httpx.HTTPError as exc:
            raise LocalLLMConnectionError(
                f"HTTP communication failure with local Canonical server at {self.base_url}: {exc}"
            ) from exc

        if response.status_code == 404:
            raise LocalLLMModelError(
                f"Canonical local API endpoint returned 404 at {self.base_url}/chat/completions. "
                "If using the Ubuntu `gemma4` snap, ensure the API and WebUI are not sharing "
                "the same port (e.g., `gemma4 set webui.http.port=8338`) and check `gemma4 status`.",
                status_code=503,
            )

        if response.status_code >= 400:
            detail = _extract_error_detail(response)
            raise LocalLLMModelError(
                f"Local Canonical server returned HTTP {response.status_code}: {detail}",
                status_code=502,
            )

        try:
            payload = response.json()
            content = payload["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LocalLLMModelError(
                "Local Canonical server returned an unexpected response payload.",
                status_code=502,
            ) from exc

        if not isinstance(content, str) or not content.strip():
            raise LocalLLMModelError(
                "Local Canonical server returned an empty response.",
                status_code=502,
            )
        return content.strip()


class LocalOllamaClient:
    """Async client strictly bound to a local Ollama instance."""

    provider_name = "ollama"

    def __init__(self, base_url: str, model: str, timeout_seconds: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._client = ollama.AsyncClient(host=self.base_url, timeout=timeout_seconds)

    async def is_reachable(self) -> bool:
        """Check whether the local Ollama instance responds to a lightweight tag list."""
        try:
            await asyncio.wait_for(self._client.list(), timeout=3.0)
            return True
        except Exception:
            return False

    async def chat(self, messages: list[dict[str, str]]) -> str:
        """Send formatted messages to the local Ollama instance and return the assistant reply."""
        try:
            response = await asyncio.wait_for(
                self._client.chat(
                    model=self.model,
                    messages=messages,
                    stream=False,
                ),
                timeout=self.timeout_seconds + 2.0,
            )
        except (httpx.TimeoutException, asyncio.TimeoutError, TimeoutError) as exc:
            raise LocalLLMTimeoutError(
                f"Local Ollama timed out after {self.timeout_seconds:.0f}s while generating "
                f"a response with model '{self.model}'. Try a shorter prompt or increase "
                "LLM_TIMEOUT_SECONDS."
            ) from exc
        except (httpx.ConnectError, httpx.NetworkError, ConnectionError, OSError) as exc:
            raise LocalLLMConnectionError(
                f"Unable to connect to local Ollama at {self.base_url}. "
                "Ensure Ollama is running locally (e.g., `ollama serve`)."
            ) from exc
        except ollama.ResponseError as exc:
            detail = str(exc)
            if getattr(exc, "status_code", None) == 404 or "not found" in detail.lower():
                raise LocalLLMModelError(
                    f"Local Ollama model '{self.model}' was not found. "
                    f"Pull it locally with `ollama pull {self.model}`.",
                    status_code=503,
                ) from exc
            raise LocalLLMModelError(
                f"Local Ollama returned an error: {detail}",
                status_code=502,
            ) from exc
        except httpx.HTTPError as exc:
            raise LocalLLMConnectionError(
                f"HTTP communication failure with local Ollama at {self.base_url}: {exc}"
            ) from exc

        content = (response.get("message") or {}).get("content", "")
        if not isinstance(content, str) or not content.strip():
            raise LocalLLMModelError(
                "Local Ollama returned an empty response.",
                status_code=502,
            )
        return content.strip()


def _extract_error_detail(response: httpx.Response) -> str:
    """Extract a readable error string from a failed HTTP response."""
    try:
        data = response.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"])
            if data.get("detail"):
                return str(data["detail"])
    except ValueError:
        pass
    return response.text.strip() or response.reason_phrase or "Unknown error"


def create_local_llm_client(cfg: Settings) -> LocalLLMClient:
    """Instantiate the configured local inference client."""
    if cfg.llm_provider == "canonical":
        return LocalCanonicalClient(
            base_url=cfg.canonical_base_url,
            model=cfg.canonical_model,
            timeout_seconds=cfg.llm_timeout_seconds,
        )
    return LocalOllamaClient(
        base_url=cfg.ollama_base_url,
        model=cfg.ollama_model,
        timeout_seconds=cfg.llm_timeout_seconds,
    )
