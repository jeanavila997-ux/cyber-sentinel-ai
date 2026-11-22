"""Adaptador base para APIs compatíveis com o endpoint de chat da OpenAI."""

from __future__ import annotations

from providers.base import BaseProvider, ChatMessage, GenerateParams, ProviderResponse
from providers.errors import TransportError
from providers.http import (
    ensure_ok,
    invalid_response,
    join_url,
    optional_sampling,
    raise_transport,
    require_configured,
    text_from_content,
)


class OpenAICompatibleProvider(BaseProvider):
    def chat(
        self,
        messages: list[ChatMessage],
        model: str | None = None,
        params: GenerateParams | None = None,
    ) -> ProviderResponse:
        require_configured(self)
        selected = model or self.default_model
        payload = {
            "model": selected,
            "messages": [message.as_dict() for message in messages],
            **optional_sampling(params),
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            result = self.transport.request(
                "POST",
                join_url(self.base_url, "chat/completions"),
                headers=headers,
                json_body=payload,
                timeout=self.timeout,
            )
        except TransportError as exc:
            raise_transport(self.name, exc)
        ensure_ok(self.name, result)
        return _parse_chat_completion(self.name, result.body, selected)


def _parse_chat_completion(provider: str, body, requested_model: str) -> ProviderResponse:
    if not isinstance(body, dict):
        raise invalid_response(provider)
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise invalid_response(provider)
    choice = choices[0]
    message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
    content = text_from_content(message.get("content")).strip()
    if not content:
        raise invalid_response(provider)
    usage = body.get("usage") if isinstance(body.get("usage"), dict) else None
    finish = choice.get("finish_reason")
    return ProviderResponse(
        content=content,
        provider=provider,
        model=str(body.get("model") or requested_model),
        finish_reason=finish if isinstance(finish, str) else None,
        usage=usage,
    )
