"""Erros normalizados dos provedores. Mensagens passam por redação."""

from __future__ import annotations

import re

_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{8,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{8,}", re.IGNORECASE),
    re.compile(r"(?i)(api[_-]?key|token|secret)\s*[:=]\s*\S+"),
)


class ErrorCode:
    NOT_CONFIGURED = "not_configured"
    AUTHENTICATION = "authentication"
    RATE_LIMIT = "rate_limit"
    TIMEOUT = "timeout"
    NETWORK = "network"
    PROVIDER_ERROR = "provider_error"
    INVALID_RESPONSE = "invalid_response"
    INVALID_REQUEST = "invalid_request"


class ProviderError(Exception):
    def __init__(
        self,
        *,
        provider: str,
        code: str,
        message: str,
        retryable: bool = False,
    ):
        self.provider = provider
        self.code = code
        self.message = redact_text(message)
        self.retryable = retryable
        super().__init__(f"[{provider}] {code}: {self.message}")

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
        }


class TransportError(Exception):
    def __init__(self, *, code: str, message: str, retryable: bool = False):
        self.code = code
        self.message = message
        self.retryable = retryable
        super().__init__(message)


def redact_text(text: str) -> str:
    redacted = text or ""
    for pattern in _SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted[:300]
