"""Adaptador do Ollama local. Modelo padrão Gemma 4, configurável."""

from __future__ import annotations

from providers.base import ChatMessage, GenerateParams, ProviderResponse
from providers.errors import TransportError
from providers.http import ensure_ok, invalid_response, join_url, raise_transport, require_configured, text_from_content
from providers.openai_compat import OpenAICompatibleProvider


class OllamaProvider(OpenAICompatibleProvider):
    def __init__(self, *, base_url: str, default_model: str, transport, timeout: float):
        super().__init__(
            name="ollama",
            default_model=default_model,
            transport=transport,
            timeout=timeout,
            api_key="",
            base_url=base_url,
            requires_api_key=False,
        )

    def chat(
        self,
        messages: list[ChatMessage],
        model: str | None = None,
        params: GenerateParams | None = None,
    ) -> ProviderResponse:
        require_configured(self)
        selected = model or self.default_model
        options: dict = {}
        if params is not None:
            if params.temperature is not None:
                options["temperature"] = params.temperature
            if params.top_p is not None:
                options["top_p"] = params.top_p
            if params.max_tokens is not None:
                options["num_predict"] = params.max_tokens
        payload: dict = {
            "model": selected,
            "messages": [message.as_dict() for message in messages],
            "stream": False,
        }
        if options:
            payload["options"] = options
        try:
            result = self.transport.request(
                "POST",
                join_url(self.base_url, "api/chat"),
                headers={"Content-Type": "application/json"},
                json_body=payload,
                timeout=self.timeout,
            )
        except TransportError as exc:
            raise_transport(self.name, exc)
        ensure_ok(self.name, result)
        body = result.body if isinstance(result.body, dict) else {}
        message = body.get("message") if isinstance(body.get("message"), dict) else {}
        content = text_from_content(message.get("content"))
        if not content.strip():
            raise invalid_response(self.name)
        return ProviderResponse(
            content=content,
            provider=self.name,
            model=str(body.get("model") or selected),
            finish_reason="stop" if body.get("done") else None,
            usage=None,
        )
