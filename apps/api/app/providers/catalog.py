from __future__ import annotations

from typing import Any


def _model(
    *,
    id: str,
    provider_id: str,
    model_name: str,
    display_name: str,
    context_window_tokens: int,
    input_cost_per_million: float,
    output_cost_per_million: float,
    pricing_effective_date: str,
    supports_tools: bool = True,
    supports_json_schema: bool = True,
    supports_seed: bool = False,
    supports_native_web_search: bool = False,
    supports_native_code_execution: bool = False,
    enabled: bool = True,
    parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": id,
        "provider_id": provider_id,
        "model_name": model_name,
        "display_name": display_name,
        "context_window_tokens": context_window_tokens,
        "supports_tools": supports_tools,
        "supports_json_schema": supports_json_schema,
        "supports_seed": supports_seed,
        "supports_logprobs": False,
        "supports_native_web_search": supports_native_web_search,
        "supports_native_code_execution": supports_native_code_execution,
        "input_cost_per_million": input_cost_per_million,
        "output_cost_per_million": output_cost_per_million,
        "pricing_effective_date": pricing_effective_date,
        "enabled": enabled,
        "parameters": parameters or {},
    }


def _reasoning_rows(prefix: str, provider_id: str, model_name: str, display_prefix: str, efforts: list[str], **kwargs: Any) -> list[dict[str, Any]]:
    return [
        _model(
            id=f"{prefix}-{effort}",
            provider_id=provider_id,
            model_name=model_name,
            display_name=f"{display_prefix} - reasoning {effort}",
            parameters={"reasoning_effort": effort},
            **kwargs,
        )
        for effort in efforts
    ]


def _thinking_rows(prefix: str, provider_id: str, model_name: str, display_prefix: str, levels: list[str], **kwargs: Any) -> list[dict[str, Any]]:
    return [
        _model(
            id=f"{prefix}-{level}",
            provider_id=provider_id,
            model_name=model_name,
            display_name=f"{display_prefix} - thinking {level}",
            parameters={"thinking_level": level},
            **kwargs,
        )
        for level in levels
    ]


LIVE_MODEL_CATALOG: list[dict[str, Any]] = [
    *_reasoning_rows(
        "model-openai-gpt-55",
        "provider-openai",
        "gpt-5.5",
        "OpenAI GPT-5.5",
        ["none", "low", "medium", "high", "xhigh"],
        context_window_tokens=1_000_000,
        input_cost_per_million=5.0,
        output_cost_per_million=30.0,
        pricing_effective_date="2026-05-19",
        supports_native_web_search=True,
        supports_native_code_execution=True,
    ),
    *_thinking_rows(
        "model-google-gemini-31-pro",
        "provider-google",
        "gemini-3.1-pro-preview",
        "Google Gemini 3.1 Pro Preview",
        ["low", "medium", "high"],
        context_window_tokens=1_000_000,
        input_cost_per_million=2.0,
        output_cost_per_million=12.0,
        pricing_effective_date="2026-05-19",
        supports_native_web_search=True,
        supports_native_code_execution=True,
    ),
    *_thinking_rows(
        "model-google-gemini-3-flash",
        "provider-google",
        "gemini-3-flash-preview",
        "Google Gemini 3 Flash Preview",
        ["minimal", "low", "medium", "high"],
        context_window_tokens=1_000_000,
        input_cost_per_million=0.5,
        output_cost_per_million=3.0,
        pricing_effective_date="2026-05-19",
        supports_native_web_search=True,
        supports_native_code_execution=True,
    ),
    _model(
        id="model-anthropic-sonnet-46-standard",
        provider_id="provider-anthropic",
        model_name="claude-sonnet-4-6",
        display_name="Anthropic Claude Sonnet 4.6 - standard",
        context_window_tokens=1_000_000,
        input_cost_per_million=3.0,
        output_cost_per_million=15.0,
        pricing_effective_date="2026-05-19",
        supports_json_schema=False,
        parameters={"thinking_mode": "off"},
    ),
    _model(
        id="model-anthropic-sonnet-46-thinking-low",
        provider_id="provider-anthropic",
        model_name="claude-sonnet-4-6",
        display_name="Anthropic Claude Sonnet 4.6 - thinking low",
        context_window_tokens=1_000_000,
        input_cost_per_million=3.0,
        output_cost_per_million=15.0,
        pricing_effective_date="2026-05-19",
        supports_json_schema=False,
        parameters={"thinking_budget_tokens": 1024},
    ),
    _model(
        id="model-anthropic-sonnet-46-thinking-medium",
        provider_id="provider-anthropic",
        model_name="claude-sonnet-4-6",
        display_name="Anthropic Claude Sonnet 4.6 - thinking medium",
        context_window_tokens=1_000_000,
        input_cost_per_million=3.0,
        output_cost_per_million=15.0,
        pricing_effective_date="2026-05-19",
        supports_json_schema=False,
        parameters={"thinking_budget_tokens": 4096},
    ),
    _model(
        id="model-anthropic-sonnet-46-thinking-high",
        provider_id="provider-anthropic",
        model_name="claude-sonnet-4-6",
        display_name="Anthropic Claude Sonnet 4.6 - thinking high",
        context_window_tokens=1_000_000,
        input_cost_per_million=3.0,
        output_cost_per_million=15.0,
        pricing_effective_date="2026-05-19",
        supports_json_schema=False,
        parameters={"thinking_budget_tokens": 8192},
    ),
    _model(
        id="model-anthropic-opus-47",
        provider_id="provider-anthropic",
        model_name="claude-opus-4-7",
        display_name="Anthropic Claude Opus 4.7",
        context_window_tokens=1_000_000,
        input_cost_per_million=5.0,
        output_cost_per_million=25.0,
        pricing_effective_date="2026-05-19",
        supports_json_schema=False,
        parameters={"thinking_mode": "adaptive"},
    ),
    *_reasoning_rows(
        "model-xai-grok-43",
        "provider-xai",
        "grok-4.3",
        "xAI Grok 4.3",
        ["none", "low", "medium", "high"],
        context_window_tokens=1_000_000,
        input_cost_per_million=1.25,
        output_cost_per_million=2.5,
        pricing_effective_date="2026-05-19",
    ),
]


_PARAMETERS_BY_MODEL_ID = {row["id"]: row["parameters"] for row in LIVE_MODEL_CATALOG}


def default_model_parameters(model_id: str) -> dict[str, Any]:
    parameters = {
        "temperature": 0,
        "max_output_tokens": 900,
        "seed": 1,
    }
    parameters.update(_PARAMETERS_BY_MODEL_ID.get(model_id, {}))
    return parameters
