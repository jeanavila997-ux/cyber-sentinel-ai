"""Transporte HTTP e leitura defensiva de respostas. Não registra cabeçalhos."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from providers.errors import ErrorCode, ProviderError, TransportError, redact_text


@dataclass(frozen=True)
class HttpResult:
    status_code: int
    body: Any
    text: str


class HttpxTransport:
    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        json_body: dict,
        timeout: float,
    ) -> HttpResult:
        try:
            response = httpx.request(
                method,
                url,
                headers=headers,
                json=json_body,
                timeout=timeout,
            )
        except httpx.TimeoutException as exc:
            raise TransportError(
                code=ErrorCode.TIMEOUT,
                message="Tempo esgotado ao contatar o provedor.",
                retryable=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise TransportError(
                code=ErrorCode.NETWORK,
                message="Falha de rede ao contatar o provedor.",
                retryable=True,
            ) from exc
        return HttpResult(
            status_code=response.status_code,
            body=_parse_json(response.text),
            text=redact_text(response.text),
        )


def join_url(base: str, path: str) -> str:
    return base.rstrip("/") + "/" + path.lstrip("/")


def quote_model(model: str) -> str:
    return quote(model, safe="")


def ensure_ok(provider: str, result: HttpResult) -> None:
    if 200 <= result.status_code < 300:
        return
    code = _code_for_status(result.status_code)
    retryable = result.status_code in {408, 409, 429} or result.status_code >= 500
    raise ProviderError(
        provider=provider,
        code=code,
        message=_safe_error_message(result),
        retryable=retryable,
    )


def raise_transport(provider: str, exc: TransportError) -> None:
    raise ProviderError(
        provider=provider,
        code=exc.code,
        message=exc.message,
        retryable=exc.retryable,
    ) from exc


def require_configured(provider) -> None:
    if provider.is_configured():
        return
    raise ProviderError(
        provider=provider.name,
        code=ErrorCode.NOT_CONFIGURED,
        message="Provedor não configurado.",
        retryable=False,
    )


def text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return ""


def invalid_response(provider: str) -> ProviderError:
    return ProviderError(
        provider=provider,
        code=ErrorCode.INVALID_RESPONSE,
        message="Resposta sem conteúdo utilizável.",
        retryable=False,
    )


def optional_sampling(params, *, max_tokens_key: str = "max_tokens") -> dict:
    if params is None:
        return {}
    payload: dict = {}
    if params.temperature is not None:
        payload["temperature"] = params.temperature
    if params.top_p is not None:
        payload["top_p"] = params.top_p
    if params.max_tokens is not None:
        payload[max_tokens_key] = params.max_tokens
    return payload


def _parse_json(text: str) -> Any:
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _code_for_status(status_code: int) -> str:
    if status_code in {401, 403}:
        return ErrorCode.AUTHENTICATION
    if status_code == 429:
        return ErrorCode.RATE_LIMIT
    if status_code == 408:
        return ErrorCode.TIMEOUT
    if status_code >= 500:
        return ErrorCode.PROVIDER_ERROR
    return ErrorCode.INVALID_REQUEST


def _safe_error_message(result: HttpResult) -> str:
    body = result.body
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            return redact_text(error["message"])
        if isinstance(error, str):
            return redact_text(error)
        if isinstance(body.get("message"), str):
            return redact_text(body["message"])
    return "O provedor recusou ou falhou a solicitação."
