"""Single LLM client wrapper. Model, temperature, timeout and retry policy live here only.

The real client talks to Hugging Face Inference Providers through
``huggingface_hub.InferenceClient``. ``FakeLLM`` returns scripted replies for tests and evals.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, TypedDict

from poise.core.config import Settings
from poise.core.logging import get_logger, log_event

logger = get_logger(__name__)

RETRYABLE_STATUS = frozenset({408, 409, 425, 429, 500, 502, 503, 504})


class ChatMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMError(RuntimeError):
    """Raised when the LLM cannot produce a reply after all retries."""


class LLMClient(Protocol):
    def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_schema: dict[str, Any] | None = None,
    ) -> str: ...


def is_retryable(exc: BaseException) -> bool:
    """Timeouts, connection problems, rate limits and server errors are worth retrying."""
    from huggingface_hub.errors import HfHubHTTPError, InferenceTimeoutError

    if isinstance(exc, (InferenceTimeoutError, TimeoutError, ConnectionError)):
        return True
    if isinstance(exc, HfHubHTTPError):
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
        return status in RETRYABLE_STATUS
    return False


def with_retries(
    call: Callable[[], str],
    *,
    max_retries: int,
    base_delay_s: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    retryable: Callable[[BaseException], bool] = is_retryable,
) -> str:
    """Run ``call``; on a retryable error, back off exponentially with jitter."""
    attempt = 0
    while True:
        try:
            return call()
        except Exception as exc:
            if attempt >= max_retries or not retryable(exc):
                raise LLMError(f"LLM request failed: {type(exc).__name__}") from exc
            delay = base_delay_s * (2**attempt) * (0.5 + random.random())
            log_event(logger, "llm_retry", attempt=attempt + 1, delay_s=round(delay, 2))
            sleep(delay)
            attempt += 1


class HFInferenceLLM:
    """Chat completion via Hugging Face Inference Providers."""

    def __init__(self, settings: Settings) -> None:
        from huggingface_hub import InferenceClient

        token = settings.hf_token.get_secret_value() if settings.hf_token else None
        self._settings = settings
        self._client = InferenceClient(
            model=settings.llm_model,
            provider=settings.llm_provider,
            token=token,
            timeout=settings.llm_timeout_s,
        )

    def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        s = self._settings
        response_format: Any = None
        if json_schema is not None:
            response_format = {
                "type": "json_schema",
                "json_schema": {"name": "response", "schema": json_schema, "strict": True},
            }

        def call() -> str:
            result = self._client.chat_completion(
                messages=list(messages),  # type: ignore[arg-type]
                temperature=s.llm_temperature if temperature is None else temperature,
                max_tokens=max_tokens or s.llm_max_tokens,
                response_format=response_format,
            )
            content = result.choices[0].message.content
            if not content:
                raise LLMError("LLM returned an empty reply")
            return str(content)

        return with_retries(call, max_retries=s.llm_max_retries)


@dataclass
class FakeLLM:
    """Deterministic LLM for tests and offline evals.

    ``replies`` are returned in order (the last one repeats). Alternatively pass ``responder``,
    a function of the messages. Every call is recorded in ``calls``.
    """

    replies: list[str] = field(default_factory=lambda: ["Let's talk numbers."])
    responder: Callable[[Sequence[ChatMessage]], str] | None = None
    calls: list[list[ChatMessage]] = field(default_factory=list)

    def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        self.calls.append(list(messages))
        if self.responder is not None:
            return self.responder(messages)
        index = min(len(self.calls) - 1, len(self.replies) - 1)
        return self.replies[index]


def build_llm(settings: Settings) -> LLMClient:
    if settings.llm_backend == "fake":
        return FakeLLM()
    if settings.llm_backend == "hf":
        return HFInferenceLLM(settings)
    raise ValueError(f"Unknown llm_backend: {settings.llm_backend!r}")
