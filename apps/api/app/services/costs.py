from __future__ import annotations

from app.models import ModelConfig


def estimate_run_cost(models: list[ModelConfig], runs_per_model: int, expected_input_tokens: int = 650, expected_output_tokens: int = 120) -> dict:
    warnings: list[str] = []
    total = 0.0
    incomplete = False
    for model in models:
        if model.provider_id != "provider-mock":
            warnings.append(f"{model.display_name} is a live provider model and may incur cost when live calls are enabled.")
        if model.input_cost_per_million is None or model.output_cost_per_million is None:
            incomplete = True
            warnings.append(f"Price data missing for {model.display_name}.")
            continue
        total += runs_per_model * (
            (expected_input_tokens / 1_000_000) * model.input_cost_per_million
            + (expected_output_tokens / 1_000_000) * model.output_cost_per_million
        )
    total_run_count = runs_per_model * len(models)
    return {
        "run_count": total_run_count,
        "runs_per_model": runs_per_model,
        "model_count": len(models),
        "expected_input_tokens": total_run_count * expected_input_tokens,
        "expected_output_tokens": total_run_count * expected_output_tokens,
        "estimated_cost_usd": round(total, 6),
        "incomplete": incomplete,
        "warnings": warnings,
    }
