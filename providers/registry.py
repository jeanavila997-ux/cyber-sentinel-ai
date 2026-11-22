"""Registro de provedores em memória."""

from __future__ import annotations

from providers.base import BaseProvider


class ProviderRegistry:
    def __init__(self, providers: list[BaseProvider]):
        self._providers = list(providers)
        self._by_name = {provider.name: provider for provider in providers}

    def get(self, name: str) -> BaseProvider | None:
        return self._by_name.get(name)

    def list(self) -> list[BaseProvider]:
        return list(self._providers)

    def status(self) -> list[dict]:
        return [provider.public_status() for provider in self._providers]
