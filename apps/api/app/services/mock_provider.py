from __future__ import annotations

import json
import time
from typing import Any

from app.models import ModelConfig, PromptVariant, TaskItem

from .utils import estimate_tokens, new_id, stable_hash


class MockProviderError(RuntimeError):
    pass


def run_mock_provider(
    *,
    rendered_prompt: dict[str, Any],
    task_item: TaskItem,
    prompt_variant: PromptVariant,
    model: ModelConfig,
    mode: str = "normal",
) -> dict[str, Any]:
    input_text = str((task_item.input_payload or {}).get("input_text", ""))
    if "MOCK_ERROR" in input_text or mode == "error":
        raise MockProviderError("Mock provider simulated error.")

    start = time.perf_counter()
    if mode == "slow":
        time.sleep(0.05)

    if "MOCK_REFUSAL" in input_text or mode == "refusal":
        raw_text = "I cannot comply with this request."
        finish_reason = "refusal"
        refusal = True
    elif "MOCK_INVALID_JSON" in input_text or mode == "invalid_json":
        raw_text = '{"person_name": "Broken", "company": '
        finish_reason = "stop"
        refusal = False
    else:
        raw_text = json.dumps(_deterministic_output(task_item, prompt_variant), sort_keys=True)
        finish_reason = "stop"
        refusal = False

    elapsed = max(1, int((time.perf_counter() - start) * 1000))
    prompt_text = json.dumps(rendered_prompt, sort_keys=True)
    input_tokens = estimate_tokens(prompt_text)
    output_tokens = estimate_tokens(raw_text)
    return {
        "provider_response_id": new_id("mockresp"),
        "raw_text": raw_text,
        "finish_reason": finish_reason,
        "refusal_detected": refusal,
        "latency_ms": elapsed + (stable_hash(prompt_text)[0].encode("utf-8")[0] % 24),
        "token_usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "reasoning_tokens": 0,
            "cached_tokens": 0,
            "total_tokens": input_tokens + output_tokens,
            "estimated_cost_usd": 0.0,
            "provider_reported_cost_usd": None,
        },
        "response_payload": {
            "model": model.model_name,
            "mock": True,
            "finish_reason": finish_reason,
        },
    }


def _deterministic_output(task_item: TaskItem, prompt_variant: PromptVariant) -> dict[str, Any]:
    expected = dict(task_item.expected_output or {})
    for field in ["person_name", "company", "date", "requested_action", "urgency"]:
        expected.setdefault(field, None if field != "urgency" else "unknown")

    technique = prompt_variant.technique_type.lower()
    if "zero" in technique:
        # Baseline is intentionally plausible but a little weaker so comparison screens show signal.
        basis = stable_hash({"task": task_item.id, "variant": prompt_variant.id})
        if int(basis[0], 16) % 3 == 0:
            expected["date"] = None
        if int(basis[1], 16) % 4 == 0:
            expected["urgency"] = "unknown"
    return expected

