from __future__ import annotations

import pytest

from poise.core.config import Settings
from poise.core.llm import FakeLLM, LLMError, build_llm, with_retries


def test_retries_then_succeeds() -> None:
    attempts = []

    def call() -> str:
        attempts.append(1)
        if len(attempts) < 3:
            raise TimeoutError
        return "ok"

    sleeps: list[float] = []
    assert with_retries(call, max_retries=2, sleep=sleeps.append) == "ok"
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0] * 0.5


def test_gives_up_after_max_retries() -> None:
    def call() -> str:
        raise TimeoutError

    with pytest.raises(LLMError):
        with_retries(call, max_retries=1, sleep=lambda _: None)


def test_non_retryable_error_fails_immediately() -> None:
    calls = []

    def call() -> str:
        calls.append(1)
        raise ValueError("bad request")

    with pytest.raises(LLMError):
        with_retries(call, max_retries=5, sleep=lambda _: None)
    assert len(calls) == 1


def test_model_id_comes_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POISE_LLM_MODEL", "org/some-model")
    monkeypatch.setenv("HF_TOKEN", "hf_secretvalue123")
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.llm_model == "org/some-model"
    assert settings.hf_token is not None
    assert "hf_secretvalue123" not in repr(settings)


def test_fake_backend() -> None:
    llm = build_llm(Settings(llm_backend="fake", _env_file=None))  # type: ignore[call-arg]
    assert isinstance(llm, FakeLLM)
    assert llm.chat([{"role": "user", "content": "hi"}])
