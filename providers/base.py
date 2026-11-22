"""Contrato único dos provedores de modelo."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str

    def as_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass(frozen=True)
class GenerateParams:
    temperature: float | None = None
    max_tokens: int | None = None
    top_p: float | None = None


@dataclass(frozen=True)
class ProviderResponse:
    content: str
    provider: str
    model: str
    finish_reason: str | None = None
    usage: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class BaseProvider(ABC):
    """Mesmo contrato para todos os adaptadores: chat/generate, modelo, parâmetros e erros."""

    name: str
    requires_api_key: bool = True

    def __init__(
        self,
        *,
        name: str,
        default_model: str,
        transport,
        timeout: float,
        api_key: str = "",
        base_url: str = "",
        requires_api_key: bool = True,
    ):
        self.name = name
        self.default_model = default_model
        self.transport = transport
        self.timeout = timeout
        self.api_key = (api_key or "").strip()
        self.base_url = (base_url or "").strip()
        self.requires_api_key = requires_api_key

    def is_configured(self) -> bool:
        if self.requires_api_key and not self.api_key:
            return False
        if not self.base_url:
            return False
        return True

    def public_status(self) -> dict:
        missing: list[str] = []
        if self.requires_api_key and not self.api_key:
            missing.append("api_key")
        if not self.base_url:
            missing.append("base_url")
        return {
            "id": self.name,
            "configured": self.is_configured(),
            "default_model": self.default_model,
            "missing": missing,
        }

    def generate(
        self,
        messages: list[ChatMessage],
        model: str | None = None,
        params: GenerateParams | None = None,
    ) -> ProviderResponse:
        return self.chat(messages, model=model, params=params)

    @abstractmethod
    def chat(
        self,
        messages: list[ChatMessage],
        model: str | None = None,
        params: GenerateParams | None = None,
    ) -> ProviderResponse:
        """Envia mensagens e devolve uma resposta normalizada."""
