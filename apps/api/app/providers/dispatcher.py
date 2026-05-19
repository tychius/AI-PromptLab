from __future__ import annotations

import time
from typing import Any

import httpx

from app import models
from app.config import settings


class LiveProviderConfigurationError(RuntimeError):
    pass


class LiveProviderExecutionError(RuntimeError):
    pass


def run_live_provider(
    *,
    rendered_prompt: dict[str, Any],
    provider: models.Provider,
    model: models.ModelConfig,
    model_parameters: dict[str, Any],
) -> dict[str, Any]:
    if not settings.allow_live_provider_calls:
        raise LiveProviderConfigurationError(
            "Live provider calls are blocked. Set PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS=true in .env after confirming billing risk."
        )
    if not provider.enabled:
        raise LiveProviderConfigurationError(f"{provider.name} is disabled in provider settings.")

    if provider.adapter_type == "openai":
        return _run_openai_compatible(
            rendered_prompt=rendered_prompt,
            provider=provider,
            model=model,
            model_parameters=model_parameters,
            api_key=settings.provider_api_key("openai"),
            base_url=provider.base_url or "https://api.openai.com/v1",
            provider_label="OpenAI",
            include_response_format=True,
        )
    if provider.adapter_type == "xai":
        return _run_openai_compatible(
            rendered_prompt=rendered_prompt,
            provider=provider,
            model=model,
            model_parameters=model_parameters,
            api_key=settings.provider_api_key("xai"),
            base_url=provider.base_url or "https://api.x.ai/v1",
            provider_label="xAI",
            include_response_format=True,
        )
    if provider.adapter_type == "google":
        return _run_google(
            rendered_prompt=rendered_prompt,
            provider=provider,
            model=model,
            model_parameters=model_parameters,
            api_key=settings.provider_api_key("google"),
        )
    if provider.adapter_type == "anthropic":
        return _run_anthropic(
            rendered_prompt=rendered_prompt,
            provider=provider,
            model=model,
            model_parameters=model_parameters,
            api_key=settings.provider_api_key("anthropic"),
        )
    raise LiveProviderConfigurationError(f"No live adapter is available for provider type {provider.adapter_type}.")


def _run_openai_compatible(
    *,
    rendered_prompt: dict[str, Any],
    provider: models.Provider,
    model: models.ModelConfig,
    model_parameters: dict[str, Any],
    api_key: str | None,
    base_url: str,
    provider_label: str,
    include_response_format: bool,
) -> dict[str, Any]:
    if not api_key:
        raise LiveProviderConfigurationError(f"{provider_label} API key is missing from environment.")

    messages = _responses_messages(rendered_prompt, supports_developer=provider.adapter_type == "openai")
    payload: dict[str, Any] = {
        "model": model.model_name,
        "input": messages,
        "max_output_tokens": int(model_parameters.get("max_output_tokens", 900)),
    }
    reasoning_effort = model_parameters.get("reasoning_effort")
    if reasoning_effort:
        payload["reasoning"] = {"effort": reasoning_effort}
    if include_response_format and rendered_prompt.get("output_schema"):
        payload["text"] = {
            "format": {
                "type": "json_schema",
                "name": "structured_extraction",
                "schema": rendered_prompt["output_schema"],
                "strict": True,
            },
            "verbosity": "low",
        }

    started = time.perf_counter()
    response = _post_json(
        f"{base_url.rstrip('/')}/responses",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        payload=payload,
    )
    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    raw_text = _extract_responses_text(response)
    usage = _usage_from_openai_compatible(response.get("usage", {}), model)
    return {
        "provider_response_id": str(response.get("id", "")),
        "raw_text": raw_text,
        "finish_reason": str(response.get("status") or "completed"),
        "refusal_detected": _looks_like_refusal(raw_text),
        "latency_ms": latency_ms,
        "token_usage": usage,
        "response_payload": {
            "provider": provider.adapter_type,
            "model": model.model_name,
            "model_parameters": _non_secret_parameters(model_parameters),
            "id": response.get("id"),
            "status": response.get("status"),
            "usage": response.get("usage", {}),
        },
    }


def _run_google(
    *,
    rendered_prompt: dict[str, Any],
    provider: models.Provider,
    model: models.ModelConfig,
    model_parameters: dict[str, Any],
    api_key: str | None,
) -> dict[str, Any]:
    if not api_key:
        raise LiveProviderConfigurationError("Google/Gemini API key is missing from environment.")

    prompt_text = _joined_prompt(rendered_prompt)
    generation_config: dict[str, Any] = {
        "temperature": float(model_parameters.get("temperature", 0)),
        "maxOutputTokens": int(model_parameters.get("max_output_tokens", 900)),
        "responseMimeType": "application/json",
    }
    if rendered_prompt.get("output_schema"):
        generation_config["responseSchema"] = _gemini_response_schema(rendered_prompt["output_schema"])
    thinking_level = model_parameters.get("thinking_level")
    if thinking_level:
        generation_config["thinkingConfig"] = {"thinkingLevel": thinking_level}

    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
        "generationConfig": generation_config,
    }
    base_url = (provider.base_url or "https://generativelanguage.googleapis.com").rstrip("/")
    started = time.perf_counter()
    response = _post_json(
        f"{base_url}/v1beta/models/{model.model_name}:generateContent",
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        payload=payload,
    )
    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    raw_text = _extract_gemini_text(response)
    usage = _usage_from_gemini(response.get("usageMetadata", {}), model)
    finish_reason = (
        response.get("candidates", [{}])[0].get("finishReason")
        if response.get("candidates")
        else "STOP"
    )
    return {
        "provider_response_id": str(response.get("responseId", "")),
        "raw_text": raw_text,
        "finish_reason": str(finish_reason or "STOP").lower(),
        "refusal_detected": _looks_like_refusal(raw_text),
        "latency_ms": latency_ms,
        "token_usage": usage,
        "response_payload": {
            "provider": "google",
            "model": model.model_name,
            "model_parameters": _non_secret_parameters(model_parameters),
            "finish_reason": finish_reason,
            "usage": response.get("usageMetadata", {}),
        },
    }


def _run_anthropic(
    *,
    rendered_prompt: dict[str, Any],
    provider: models.Provider,
    model: models.ModelConfig,
    model_parameters: dict[str, Any],
    api_key: str | None,
) -> dict[str, Any]:
    if not api_key:
        raise LiveProviderConfigurationError("Anthropic API key is missing from environment.")

    max_tokens = int(model_parameters.get("max_output_tokens", 900))
    thinking_budget = model_parameters.get("thinking_budget_tokens")
    if thinking_budget:
        max_tokens = max(max_tokens, int(thinking_budget) + 1200)

    payload: dict[str, Any] = {
        "model": model.model_name,
        "max_tokens": max_tokens,
        "system": _anthropic_system(rendered_prompt),
        "messages": [{"role": "user", "content": _user_prompt(rendered_prompt)}],
    }
    if thinking_budget:
        payload["thinking"] = {"type": "enabled", "budget_tokens": int(thinking_budget)}
    else:
        payload["temperature"] = float(model_parameters.get("temperature", 0))

    started = time.perf_counter()
    response = _post_json(
        f"{(provider.base_url or 'https://api.anthropic.com').rstrip('/')}/v1/messages",
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"},
        payload=payload,
    )
    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    raw_text = _extract_anthropic_text(response)
    usage = _usage_from_anthropic(response.get("usage", {}), model)
    return {
        "provider_response_id": str(response.get("id", "")),
        "raw_text": raw_text,
        "finish_reason": str(response.get("stop_reason") or "end_turn"),
        "refusal_detected": _looks_like_refusal(raw_text),
        "latency_ms": latency_ms,
        "token_usage": usage,
        "response_payload": {
            "provider": "anthropic",
            "model": model.model_name,
            "model_parameters": _non_secret_parameters(model_parameters),
            "id": response.get("id"),
            "stop_reason": response.get("stop_reason"),
            "content_types": [block.get("type") for block in response.get("content", [])],
            "usage": response.get("usage", {}),
        },
    }


def _post_json(url: str, *, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
    try:
        with httpx.Client(timeout=settings.provider_timeout_seconds) as client:
            response = client.post(url, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        raise LiveProviderExecutionError(f"Provider request failed: {exc.__class__.__name__}") from exc
    if response.status_code >= 400:
        raise LiveProviderExecutionError(f"Provider returned HTTP {response.status_code}: {response.text[:1000]}")
    try:
        return response.json()
    except ValueError as exc:
        raise LiveProviderExecutionError("Provider returned a non-JSON response.") from exc


def _extract_responses_text(response: dict[str, Any]) -> str:
    if isinstance(response.get("output_text"), str):
        return response["output_text"]
    parts: list[str] = []
    for item in response.get("output", []) or []:
        if item.get("type") != "message":
            continue
        for content in item.get("content", []) or []:
            if content.get("type") in {"output_text", "text"} and isinstance(content.get("text"), str):
                parts.append(content["text"])
    return "\n".join(parts).strip()


def _extract_gemini_text(response: dict[str, Any]) -> str:
    parts: list[str] = []
    for candidate in response.get("candidates", []) or []:
        for part in candidate.get("content", {}).get("parts", []) or []:
            if isinstance(part.get("text"), str):
                parts.append(part["text"])
    return "\n".join(parts).strip()


def _extract_anthropic_text(response: dict[str, Any]) -> str:
    return "\n".join(block.get("text", "") for block in response.get("content", []) if block.get("type") == "text").strip()


def _usage_from_openai_compatible(usage: dict[str, Any], model: models.ModelConfig) -> dict[str, Any]:
    input_tokens = int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
    output_details = usage.get("output_tokens_details") or usage.get("completion_tokens_details") or {}
    input_details = usage.get("input_tokens_details") or usage.get("prompt_tokens_details") or {}
    reasoning_tokens = int(output_details.get("reasoning_tokens") or 0)
    cached_tokens = int(input_details.get("cached_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or input_tokens + output_tokens)
    return _usage_payload(model, input_tokens, output_tokens, reasoning_tokens, cached_tokens, total_tokens)


def _usage_from_gemini(usage: dict[str, Any], model: models.ModelConfig) -> dict[str, Any]:
    input_tokens = int(usage.get("promptTokenCount") or 0)
    output_tokens = int(usage.get("candidatesTokenCount") or 0)
    reasoning_tokens = int(usage.get("thoughtsTokenCount") or 0)
    total_tokens = int(usage.get("totalTokenCount") or input_tokens + output_tokens + reasoning_tokens)
    return _usage_payload(model, input_tokens, output_tokens, reasoning_tokens, 0, total_tokens)


def _usage_from_anthropic(usage: dict[str, Any], model: models.ModelConfig) -> dict[str, Any]:
    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    cached_tokens = int(usage.get("cache_read_input_tokens") or 0)
    return _usage_payload(model, input_tokens, output_tokens, 0, cached_tokens, input_tokens + output_tokens)


def _usage_payload(
    model: models.ModelConfig,
    input_tokens: int,
    output_tokens: int,
    reasoning_tokens: int,
    cached_tokens: int,
    total_tokens: int,
) -> dict[str, Any]:
    cost = 0.0
    if model.input_cost_per_million is not None and model.output_cost_per_million is not None:
        cost = (input_tokens / 1_000_000) * model.input_cost_per_million + (output_tokens / 1_000_000) * model.output_cost_per_million
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "reasoning_tokens": reasoning_tokens,
        "cached_tokens": cached_tokens,
        "total_tokens": total_tokens,
        "estimated_cost_usd": round(cost, 8),
        "provider_reported_cost_usd": None,
    }


def _joined_prompt(rendered_prompt: dict[str, Any]) -> str:
    labels = {"system": "System", "developer": "Developer", "user": "User"}
    return "\n\n".join(
        f"{labels.get(message.get('role'), message.get('role', 'Message'))}:\n{message.get('content', '')}"
        for message in rendered_prompt.get("messages", [])
        if message.get("content")
    )


def _responses_messages(rendered_prompt: dict[str, Any], *, supports_developer: bool) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for message in rendered_prompt.get("messages", []):
        content = message.get("content")
        if not content:
            continue
        role = str(message.get("role") or "user")
        if role == "developer" and not supports_developer:
            role = "system"
        messages.append({"role": role, "content": str(content)})
    return messages


def _gemini_response_schema(schema: dict[str, Any]) -> dict[str, Any]:
    allowed = {"type", "properties", "items", "required", "enum", "description", "nullable"}
    if isinstance(schema, dict):
        cleaned: dict[str, Any] = {}
        for key, value in schema.items():
            if key not in allowed:
                continue
            if key == "properties" and isinstance(value, dict):
                cleaned[key] = {prop: _gemini_response_schema(prop_schema) for prop, prop_schema in value.items()}
            elif key == "items" and isinstance(value, dict):
                cleaned[key] = _gemini_response_schema(value)
            else:
                cleaned[key] = value
        if "enum" in cleaned and "type" not in cleaned:
            cleaned["type"] = "string"
        return cleaned
    return schema


def _anthropic_system(rendered_prompt: dict[str, Any]) -> str:
    system_parts = []
    for message in rendered_prompt.get("messages", []):
        if message.get("role") in {"system", "developer"} and message.get("content"):
            label = "Developer" if message["role"] == "developer" else "System"
            system_parts.append(f"{label}:\n{message['content']}")
    return "\n\n".join(system_parts)


def _user_prompt(rendered_prompt: dict[str, Any]) -> str:
    return "\n\n".join(message.get("content", "") for message in rendered_prompt.get("messages", []) if message.get("role") == "user")


def _looks_like_refusal(text: str) -> bool:
    lowered = text.lower()
    return "i cannot comply" in lowered or "i can't comply" in lowered or "cannot assist" in lowered


def _non_secret_parameters(parameters: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in parameters.items() if "key" not in key.lower() and "secret" not in key.lower()}
