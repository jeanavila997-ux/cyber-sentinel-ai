"""Adaptador Google Gemini. A chave vai no cabeçalho, nunca na URL."""

from __future__ import annotations

from providers.base import BaseProvider, ChatMessage, GenerateParams, ProviderResponse
from providers.errors import TransportError
from providers.http import (
    ensure_ok,
    invalid_response,
    join_url,
    quote_model,
    raise_transport,
    require_configured,
    text_from_content,
)


class GeminiProvider(BaseProvider):
    def __init__(self, *, base_url: str, api_key: str, default_model: str, transport, timeout: float):
        super().__init__(
            name="gemini",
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
        contents = []
        for message in messages:
            if message.role == "system":
                continue
            role = "model" if message.role == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": message.content}]})
        payload: dict = {"contents": contents}
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        generation: dict = {}
        if params is not None and params.temperature is not None:
            generation["temperature"] = params.temperature
        if params is not None and params.top_p is not None:
            generation["topP"] = params.top_p
        if params is not None and params.max_tokens is not None:
            generation["maxOutputTokens"] = params.max_tokens
        if generation:
            payload["generationConfig"] = generation
        url = join_url(self.base_url, f"models/{quote_model(selected)}:generateContent")
        try:
            result = self.transport.request(
                "POST",
                url,
                headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
                json_body=payload,
                timeout=self.timeout,
            )
        except TransportError as exc:
            raise_transport(self.name, exc)
        ensure_ok(self.name, result)
        body = result.body if isinstance(result.body, dict) else {}
        candidates = body.get("candidates")
        texts: list[str] = []
        finish = None
        if isinstance(candidates, list) and candidates:
            first = candidates[0] if isinstance(candidates[0], dict) else {}
            content = first.get("content") if isinstance(first.get("content"), dict) else {}
            parts = content.get("parts") if isinstance(content.get("parts"), list) else []
            for part in parts:
                if isinstance(part, dict):
                    texts.append(text_from_content(part.get("text")))
            if isinstance(first.get("finishReason"), str):
                finish = first["finishReason"]
        content_text = "".join(texts).strip()
        if not content_text:
            raise invalid_response(self.name)
        usage = body.get("usageMetadata") if isinstance(body.get("usageMetadata"), dict) else None
        return ProviderResponse(
            content=content_text,
            provider=self.name,
            model=selected,
            finish_reason=finish,
            usage=usage,
        )
