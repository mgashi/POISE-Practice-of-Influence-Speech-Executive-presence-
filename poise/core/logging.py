"""Structured JSON logging with a redaction safety net.

Use ``log_event(logger, "turn", session_id=..., role=..., turn=..., latency_ms=...)``.
Keys that could carry hidden role data or secrets are always redacted, and token-like strings
are masked in messages, so a careless call cannot leak them.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import time
from typing import Any

REDACTED = "[redacted]"
SENSITIVE_KEYS = frozenset(
    {
        "hidden_goals",
        "walk_away_limits",
        "tactics",
        "escalation",
        "role_card",
        "system_prompt",
        "hf_token",
        "token",
        "api_key",
        "authorization",
        "password",
    }
)
_TOKEN_RE = re.compile(r"\b(hf_[A-Za-z0-9]{8,}|sk-[A-Za-z0-9_-]{8,})")


def _mask(text: str) -> str:
    return _TOKEN_RE.sub("[token]", text)


def redact(fields: dict[str, Any]) -> dict[str, Any]:
    return {k: (REDACTED if k.lower() in SENSITIVE_KEYS else v) for k, v in fields.items()}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "event": _mask(record.getMessage()),
        }
        payload.update(redact(getattr(record, "ctx", {})))
        if record.exc_info:
            payload["exc"] = _mask(self.formatException(record.exc_info))
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger("poise")
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    root.propagate = False


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name if name.startswith("poise") else f"poise.{name}")


def log_event(logger: logging.Logger, event: str, level: int = logging.INFO, **ctx: Any) -> None:
    logger.log(level, event, extra={"ctx": ctx})
