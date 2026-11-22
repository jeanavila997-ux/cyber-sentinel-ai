"""Provedores e transporte em memória para testes sem rede."""

from __future__ import annotations

from providers.base import ChatMessage, GenerateParams, ProviderResponse
from providers.http import HttpResult


class ScriptedTransport:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def request(self, method, url, *, headers, json_body, timeout):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": dict(headers),
                "json_body": json_body,
                "timeout": timeout,
            }
        )
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeProvider:
    def __init__(
        self,
        name: str,
        *,
        configured: bool = True,
        content: str = "resposta defensiva",
        error: Exception | None = None,
        model: str = "modelo-teste",
        boom: Exception | None = None,
    ):
        self.name = name
        self.default_model = model
        self._configured = configured
        self.content = content
        self.error = error
        self.boom = boom
        self.calls: list[dict] = []

    def is_configured(self) -> bool:
        return self._configured

    def public_status(self) -> dict:
        return {
            "id": self.name,
            "configured": self._configured,
            "default_model": self.default_model,
            "missing": [] if self._configured else ["api_key"],
        }

    def chat(
        self,
        messages: list[ChatMessage],
        model: str | None = None,
        params: GenerateParams | None = None,
    ) -> ProviderResponse:
        self.calls.append({"messages": messages, "model": model, "params": params})
        if self.boom:
            raise self.boom
        if self.error:
            raise self.error
        return ProviderResponse(
            content=self.content,
            provider=self.name,
            model=model or self.default_model,
        )

    def generate(self, messages, model=None, params=None) -> ProviderResponse:
        return self.chat(messages, model=model, params=params)


def http_json(status: int, body) -> HttpResult:
    return HttpResult(status_code=status, body=body, text="")
