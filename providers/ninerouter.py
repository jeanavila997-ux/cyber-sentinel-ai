"""9Router: gateway compatível com OpenAI. URL e chave só pelo ambiente."""

from __future__ import annotations

from providers.openai_compat import OpenAICompatibleProvider


class NineRouterProvider(OpenAICompatibleProvider):
    def __init__(self, *, base_url: str, api_key: str, default_model: str, transport, timeout: float):
        super().__init__(
            name="ninerouter",
            default_model=default_model,
            transport=transport,
            timeout=timeout,
            api_key=api_key,
            base_url=base_url,
            requires_api_key=True,
        )
