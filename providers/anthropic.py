"""Adaptador Anthropic Messages API."""

from __future__ import annotations

from providers.base import BaseProvider, ChatMessage, GenerateParams, ProviderResponse
from providers.errors import TransportError
from providers.http import ensure_ok, invalid_response, join_url, raise_transport, require_configured, text_from_content


class AnthropicProvider(BaseProvider):
    def __init__(self, *, base_url: str, api_key: str, default_model: str, transport, timeout: float):
        super().__init__(
            name="anthropic",
            default_model=default_model,
            transport=transport,
            timeout=timeout,
            api_key=api_key,
            base_url=base_url,
            requires_api_key=True,
        )

    def chat(
        self,
        messages: list[ChatMessage],
        model: str | None = None,
        params: GenerateParams | None = None,
    ) -> ProviderResponse:
        require_configured(self)
        selected = model or self.default_model
        system_parts = [message.content for message in messages if message.role == "system"]
        dialogue = [
            {"role": message.role, "content": message.content}
            for message in messages
            if message.role != "system"
        ]
        payload: dict = {
            "model": selected,
            "max_tokens": params.max_tokens if params and params.max_tokens is not None else 1024,
            "messages": dialogue,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        if params is not None and params.temperature is not None:
            payload["temperature"] = params.temperature
        if params is not None and params.top_p is not None:
            payload["top_p"] = params.top_p
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        try:
            result = self.transport.request(
                "POST",
                join_url(self.base_url, "v1/messages"),
                headers=headers,
                json_body=payload,
                timeout=self.timeout,
            )
        except TransportError as exc:
            raise_transport(self.name, exc)
        ensure_ok(self.name, result)
        body = result.body if isinstance(result.body, dict) else {}
        blocks = body.get("content")
        texts: list[str] = []
        if isinstance(blocks, list):
            for block in blocks:
                if isinstance(block, dict):
                    texts.append(text_from_content(block.get("text")))
        content = "".join(texts).strip()
        if not content:
            raise invalid_response(self.name)
        usage = body.get("usage") if isinstance(body.get("usage"), dict) else None
        return ProviderResponse(
            content=content,
            provider=self.name,
            model=str(body.get("model") or selected),
            finish_reason=body.get("stop_reason") if isinstance(body.get("stop_reason"), str) else None,
            usage=usage,
        )
