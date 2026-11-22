"""Escolhe o provedor do agente e percorre a cadeia de fallback."""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace

from agents.loader import AgentConfig
from providers.base import ChatMessage, GenerateParams, ProviderResponse
from providers.errors import ErrorCode, ProviderError
from providers.registry import ProviderRegistry

logger = logging.getLogger("cybersentinel.router")


@dataclass(frozen=True)
class RouteResult:
    response: ProviderResponse
    attempted: tuple[str, ...]
    failures: tuple[dict, ...]


class RouterError(Exception):
    def __init__(self, failures: list[dict]):
        self.failures = failures
        super().__init__("Nenhum provedor da cadeia respondeu.")

    def to_dict(self) -> dict:
        return {
            "message": "Nenhum provedor da cadeia respondeu.",
            "failures": self.failures,
        }


class ProviderRouter:
    def __init__(self, registry: ProviderRegistry):
        self.registry = registry

    def route(
        self,
        agent: AgentConfig,
        messages: list[ChatMessage],
        params: GenerateParams | None = None,
    ) -> RouteResult:
        attempted: list[str] = []
        failures: list[dict] = []
        for index, name in enumerate(agent.provider_chain):
            attempted.append(name)
            provider = self.registry.get(name)
            if provider is None or not provider.is_configured():
                failures.append(
                    ProviderError(
                        provider=name,
                        code=ErrorCode.NOT_CONFIGURED,
                        message="Provedor não configurado.",
                    ).to_dict()
                )
                continue
            model = agent.model if index == 0 else None
            try:
                response = provider.chat(messages, model=model, params=params)
            except ProviderError as exc:
                failures.append(exc.to_dict())
                continue
            except Exception as exc:  # um adaptador quebrado não interrompe a cadeia
                failures.append(
                    ProviderError(
                        provider=name,
                        code=ErrorCode.PROVIDER_ERROR,
                        message=str(exc) or "Falha inesperada no adaptador.",
                        retryable=True,
                    ).to_dict()
                )
                continue
            if response.provider != provider.name:
                response = replace(response, provider=provider.name)
            logger.info(
                "provider_responded agent=%s provider=%s model=%s attempted=%s",
                agent.id,
                response.provider,
                response.model,
                ",".join(attempted),
            )
            return RouteResult(response=response, attempted=tuple(attempted), failures=tuple(failures))
        raise RouterError(failures)
