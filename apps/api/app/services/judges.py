from __future__ import annotations

import itertools
import json
import re
import time
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app import models
from app.providers import default_model_parameters, run_live_provider
from app.providers.dispatcher import LiveProviderConfigurationError, LiveProviderExecutionError

from .utils import estimate_tokens, new_id, now_iso, redact_secrets, row_to_dict, stable_hash


JUDGE_RUBRIC = {
    "correctness": "Factual match to the task input and expected output.",
    "completeness": "All required fields are present and meaningfully filled.",
    "format_compliance": "Output is valid JSON matching the requested schema.",
    "ambiguity_handling": "Missing or unclear fields are represented as null or unknown instead of guessed.",
    "conciseness": "The output contains only the requested structured data.",
}

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "rubric_scores": {
            "type": "object",
            "properties": {key: {"type": "number", "minimum": 0, "maximum": 1} for key in JUDGE_RUBRIC},
            "required": list(JUDGE_RUBRIC),
            "additionalProperties": False,
        },
        "overall_score": {"type": "number", "minimum": 0, "maximum": 1},
        "preference": {"type": "string", "enum": ["A", "B", "tie"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reasoning_summary": {"type": "string"},
    },
    "required": ["rubric_scores", "overall_score", "preference", "confidence", "reasoning_summary"],
    "additionalProperties": False,
}


class JudgeResponseError(ValueError):
    pass


def judge_experiment(
    db: Session,
    experiment: models.Experiment,
    *,
    judge_model_id: str,
    max_pairs: int | None = None,
) -> dict[str, Any]:
    judge_model = db.get(models.ModelConfig, judge_model_id)
    if judge_model is None:
        raise ValueError("Judge model not found.")
    judge_provider = db.get(models.Provider, judge_model.provider_id)
    if judge_provider is None:
        raise ValueError("Judge provider not found.")

    evaluation = _get_or_create_judge_evaluation(db, experiment, judge_model)
    pairs = _candidate_pairs(db, experiment.id)
    if max_pairs is not None:
        pairs = pairs[: max(0, max_pairs)]

    judged = 0
    skipped = 0
    failed = 0
    errors: list[str] = []
    for run_a, run_b in pairs:
        existing = (
            db.query(models.JudgeResult)
            .filter(
                models.JudgeResult.evaluation_id == evaluation.id,
                models.JudgeResult.compared_run_a_id == run_a.id,
                models.JudgeResult.compared_run_b_id == run_b.id,
                models.JudgeResult.judge_model_id == judge_model.id,
            )
            .first()
        )
        if existing is not None:
            skipped += 1
            continue
        try:
            _judge_pair(db, evaluation, judge_provider, judge_model, run_a, run_b)
            judged += 1
        except (JudgeResponseError, LiveProviderConfigurationError, LiveProviderExecutionError, Exception) as exc:
            failed += 1
            errors.append(str(exc))
            _log_event(
                db,
                entity_type="experiment",
                entity_id=experiment.id,
                level="error",
                message="Judge evaluation failed for a pair.",
                metadata={"error_type": exc.__class__.__name__, "run_a": run_a.id, "run_b": run_b.id, "message": str(exc)},
            )
            db.commit()

    summary = judge_summary(db, experiment.id)
    _log_event(
        db,
        entity_type="experiment",
        entity_id=experiment.id,
        level="info",
        message="Judge evaluation completed.",
        metadata={"judge_model_id": judge_model.id, "judged": judged, "skipped": skipped, "failed": failed},
    )
    db.commit()
    return {
        "evaluation": row_to_dict(evaluation),
        "judge_model": row_to_dict(judge_model),
        "pairs_considered": len(pairs),
        "judged": judged,
        "skipped": skipped,
        "failed": failed,
        "errors": errors[:5],
        "summary": summary,
    }


def judge_summary(db: Session, experiment_id: str) -> dict[str, Any]:
    rows = (
        db.query(models.JudgeResult)
        .join(models.Evaluation, models.JudgeResult.evaluation_id == models.Evaluation.id)
        .filter(models.Evaluation.experiment_id == experiment_id)
        .all()
    )
    if not rows:
        return {
            "judge_result_count": 0,
            "average_overall_score": 0,
            "average_confidence": 0,
            "preference_counts": {"A": 0, "B": 0, "tie": 0},
            "estimated_cost_usd": 0,
            "total_tokens": 0,
        }
    usage_rows = db.query(models.TokenUsage).filter(models.TokenUsage.judge_result_id.in_([row.id for row in rows])).all()
    preference_counts = {"A": 0, "B": 0, "tie": 0}
    for row in rows:
        preference_counts[row.preference if row.preference in preference_counts else "tie"] += 1
    return {
        "judge_result_count": len(rows),
        "average_overall_score": round(sum(row.overall_score for row in rows) / len(rows), 4),
        "average_confidence": round(sum(row.confidence for row in rows) / len(rows), 4),
        "preference_counts": preference_counts,
        "estimated_cost_usd": round(sum(row.estimated_cost_usd for row in usage_rows), 6),
        "total_tokens": sum(row.total_tokens for row in usage_rows),
    }


def judge_results_for_experiment(db: Session, experiment_id: str) -> list[dict[str, Any]]:
    rows = (
        db.query(models.JudgeResult)
        .join(models.Evaluation, models.JudgeResult.evaluation_id == models.Evaluation.id)
        .filter(models.Evaluation.experiment_id == experiment_id)
        .order_by(models.JudgeResult.created_at.desc())
        .all()
    )
    return [_judge_result_dict(db, row) for row in rows]


def judge_results_for_run(db: Session, run_id: str) -> list[dict[str, Any]]:
    rows = (
        db.query(models.JudgeResult)
        .filter(
            or_(
                models.JudgeResult.run_id == run_id,
                models.JudgeResult.compared_run_a_id == run_id,
                models.JudgeResult.compared_run_b_id == run_id,
            )
        )
        .order_by(models.JudgeResult.created_at.desc())
        .all()
    )
    return [_judge_result_dict(db, row) for row in rows]


def _get_or_create_judge_evaluation(db: Session, experiment: models.Experiment, judge_model: models.ModelConfig) -> models.Evaluation:
    payload = {
        "evaluation_type": "judge",
        "rubric": JUDGE_RUBRIC,
        "judge_model_id": judge_model.id,
        "mode": "pairwise_by_task_model_repetition",
        "schema": JUDGE_SCHEMA,
        "version": "1",
    }
    payload_hash = stable_hash(payload)
    existing = (
        db.query(models.Evaluation)
        .filter(
            models.Evaluation.experiment_id == experiment.id,
            models.Evaluation.evaluation_type == "judge",
            models.Evaluation.hash == payload_hash,
        )
        .first()
    )
    if existing is not None:
        return existing
    evaluation = models.Evaluation(
        id=new_id("eval"),
        experiment_id=experiment.id,
        name=f"Pairwise judge evaluation - {judge_model.display_name}",
        evaluation_type="judge",
        rubric=JUDGE_RUBRIC,
        evaluator_config={
            "judge_model_id": judge_model.id,
            "judge_model_name": judge_model.model_name,
            "mode": "pairwise_by_task_model_repetition",
            "score_range": "0..1",
            "preference_values": ["A", "B", "tie"],
        },
        version="1",
        hash=payload_hash,
    )
    db.add(evaluation)
    db.flush()
    return evaluation


def _candidate_pairs(db: Session, experiment_id: str) -> list[tuple[models.Run, models.Run]]:
    runs = (
        db.query(models.Run)
        .filter(models.Run.experiment_id == experiment_id, models.Run.status == "succeeded")
        .order_by(models.Run.task_item_id, models.Run.model_id, models.Run.repetition_index, models.Run.prompt_variant_id)
        .all()
    )
    grouped: dict[tuple[str, str, int], list[models.Run]] = {}
    for run in runs:
        grouped.setdefault((run.task_item_id, run.model_id, run.repetition_index), []).append(run)

    pairs: list[tuple[models.Run, models.Run]] = []
    for key in sorted(grouped):
        group = sorted(grouped[key], key=lambda row: (row.prompt_variant_id, row.id))
        if len(group) < 2:
            continue
        pairs.extend(itertools.combinations(group, 2))
    return pairs


def _judge_pair(
    db: Session,
    evaluation: models.Evaluation,
    judge_provider: models.Provider,
    judge_model: models.ModelConfig,
    run_a: models.Run,
    run_b: models.Run,
) -> models.JudgeResult:
    task = db.get(models.TaskItem, run_a.task_item_id)
    if task is None:
        raise JudgeResponseError("Cannot judge pair because task item is missing.")
    prompt = _judge_prompt(db, task, run_a, run_b)
    started = time.perf_counter()
    if judge_provider.adapter_type == "mock":
        response = _mock_judge_response(db, prompt, judge_model, run_a, run_b)
    else:
        parameters = default_model_parameters(judge_model.id)
        parameters["temperature"] = 0
        parameters["max_output_tokens"] = max(900, int(parameters.get("max_output_tokens", 900)))
        response = run_live_provider(
            rendered_prompt=prompt,
            provider=judge_provider,
            model=judge_model,
            model_parameters=parameters,
        )
    latency_ms = response["latency_ms"] or max(1, int((time.perf_counter() - started) * 1000))
    parsed = _parse_judge_response(response["raw_text"])
    parsed = _coerce_judge_payload(parsed)

    result = models.JudgeResult(
        id=new_id("judge"),
        evaluation_id=evaluation.id,
        run_id=None,
        compared_run_a_id=run_a.id,
        compared_run_b_id=run_b.id,
        judge_provider_id=judge_provider.id,
        judge_model_id=judge_model.id,
        blinded_labels={"A": run_a.id, "B": run_b.id},
        rubric_scores=parsed["rubric_scores"],
        overall_score=parsed["overall_score"],
        preference=parsed["preference"],
        confidence=parsed["confidence"],
        reasoning_summary=parsed["reasoning_summary"][:1200],
        raw_judge_response=redact_secrets({"raw_text": response["raw_text"], "response_payload": response["response_payload"]}),
        latency_ms=latency_ms,
        token_usage_id=None,
        created_at=now_iso(),
    )
    db.add(result)
    db.flush()

    usage = models.TokenUsage(id=new_id("tok"), run_id=None, judge_result_id=result.id, **response["token_usage"])
    db.add(usage)
    db.flush()
    result.token_usage_id = usage.id
    return result


def _judge_prompt(db: Session, task: models.TaskItem, run_a: models.Run, run_b: models.Run) -> dict[str, Any]:
    payload = {
        "task_input": task.input_payload,
        "expected_output": task.expected_output,
        "rubric": JUDGE_RUBRIC,
        "outputs": {
            "A": _run_output_payload(db, run_a),
            "B": _run_output_payload(db, run_b),
        },
    }
    messages = [
        {
            "role": "system",
            "content": (
                "You are a neutral evaluator for a prompt engineering experiment. "
                "Judge only the visible outputs against the task, expected answer, and rubric. "
                "Do not infer which prompt variant produced an output."
            ),
        },
        {
            "role": "developer",
            "content": (
                "Return only valid JSON matching the supplied schema. "
                "Scores must be numbers from 0 to 1. Preference must be A, B, or tie. "
                "The reasoning_summary must be concise and must not include hidden chain-of-thought."
            ),
        },
        {
            "role": "user",
            "content": (
                "Compare output A and output B for structured extraction quality.\n\n"
                f"Rubric:\n{json.dumps(JUDGE_RUBRIC, indent=2, sort_keys=True)}\n\n"
                f"Task, expected output, and candidate outputs:\n{json.dumps(payload, indent=2, sort_keys=True)}"
            ),
        },
    ]
    rendered = {
        "messages": messages,
        "examples": [],
        "output_schema": JUDGE_SCHEMA,
        "task_item_id": task.id,
        "prompt_variant_id": "judge-pairwise",
    }
    rendered["hash"] = stable_hash(rendered)
    return rendered


def _run_output_payload(db: Session, run: models.Run) -> dict[str, Any]:
    output = db.query(models.Output).filter(models.Output.run_id == run.id).order_by(models.Output.created_at.desc()).first()
    model = db.get(models.ModelConfig, run.model_id)
    deterministic = db.query(models.EvaluationResult).filter(models.EvaluationResult.run_id == run.id).order_by(models.EvaluationResult.created_at.desc()).first()
    return {
        "run_id": run.id,
        "model": model.display_name if model else run.model_id,
        "raw_output": output.raw_text if output else "",
        "parsed_json": output.parsed_json if output else None,
        "deterministic_metrics": deterministic.metrics if deterministic else {},
    }


def _mock_judge_response(db: Session, rendered_prompt: dict[str, Any], judge_model: models.ModelConfig, run_a: models.Run, run_b: models.Run) -> dict[str, Any]:
    a = _latest_metrics(db, run_a)
    b = _latest_metrics(db, run_b)
    score_a = float(a.get("overall_score", 0))
    score_b = float(b.get("overall_score", 0))
    if abs(score_a - score_b) < 0.025:
        preference = "tie"
    else:
        preference = "A" if score_a > score_b else "B"
    overall = max(score_a, score_b) if preference != "tie" else round((score_a + score_b) / 2, 4)
    rubric_scores = {
        "correctness": round(max(float(a.get("field_exact_match_accuracy", 0)), float(b.get("field_exact_match_accuracy", 0))), 4),
        "completeness": round(max(float(a.get("required_fields_present", 0)), float(b.get("required_fields_present", 0))), 4),
        "format_compliance": round(max(float(a.get("schema_compliant", 0)), float(b.get("schema_compliant", 0))), 4),
        "ambiguity_handling": overall,
        "conciseness": 1.0,
    }
    payload = {
        "rubric_scores": rubric_scores,
        "overall_score": overall,
        "preference": preference,
        "confidence": 0.72,
        "reasoning_summary": "Mock judge compared deterministic metrics and selected the stronger structured extraction output.",
    }
    raw_text = json.dumps(payload, sort_keys=True)
    input_tokens = estimate_tokens(json.dumps(rendered_prompt, sort_keys=True))
    output_tokens = estimate_tokens(raw_text)
    return {
        "provider_response_id": new_id("mockjudge"),
        "raw_text": raw_text,
        "finish_reason": "stop",
        "refusal_detected": False,
        "latency_ms": 1,
        "token_usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "reasoning_tokens": 0,
            "cached_tokens": 0,
            "total_tokens": input_tokens + output_tokens,
            "estimated_cost_usd": 0.0,
            "provider_reported_cost_usd": None,
        },
        "response_payload": {"provider": "mock", "model": judge_model.model_name, "mock_judge": True},
    }


def _latest_metrics(db: Session, run: models.Run) -> dict[str, Any]:
    result = db.query(models.EvaluationResult).filter(models.EvaluationResult.run_id == run.id).order_by(models.EvaluationResult.created_at.desc()).first()
    return result.metrics if result else {}


def _parse_judge_response(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    for candidate in [text, _strip_fence(text), _extract_first_object(text)]:
        if not candidate:
            continue
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise JudgeResponseError("Judge response was not parseable JSON.")


def _strip_fence(text: str) -> str:
    match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _extract_first_object(text: str) -> str:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return ""
    return text[start : end + 1]


def _coerce_judge_payload(parsed: dict[str, Any]) -> dict[str, Any]:
    parsed = _normalize_judge_keys(parsed)
    scores = parsed.get("rubric_scores")
    if not isinstance(scores, dict):
        raise JudgeResponseError("Judge response missing rubric_scores object.")
    scores = _normalize_rubric_score_keys(scores)
    rubric_scores = {key: _score(scores.get(key)) for key in JUDGE_RUBRIC}
    overall_score = _score(parsed.get("overall_score"))
    confidence = _score(parsed.get("confidence"))
    preference = parsed.get("preference")
    if preference not in {"A", "B", "tie"}:
        preference = "tie"
    reasoning_summary = parsed.get("reasoning_summary")
    if not isinstance(reasoning_summary, str) or not reasoning_summary.strip():
        reasoning_summary = "Judge returned scores without a usable summary."
    return {
        "rubric_scores": rubric_scores,
        "overall_score": overall_score,
        "preference": preference,
        "confidence": confidence,
        "reasoning_summary": reasoning_summary.strip(),
    }


def _normalize_judge_keys(parsed: dict[str, Any]) -> dict[str, Any]:
    aliases = {
        "rubricScores": "rubric_scores",
        "scores": "rubric_scores",
        "overallScore": "overall_score",
        "confidenceScore": "confidence",
        "reasoningSummary": "reasoning_summary",
        "summary": "reasoning_summary",
        "winner": "preference",
    }
    normalized = dict(parsed)
    for old, new in aliases.items():
        if old in normalized and new not in normalized:
            normalized[new] = normalized[old]
    if "preference" in normalized and isinstance(normalized["preference"], str):
        preference = normalized["preference"].strip().upper()
        if preference in {"OUTPUT_A", "A_WINS", "LEFT", "RUN_A"}:
            normalized["preference"] = "A"
        elif preference in {"OUTPUT_B", "B_WINS", "RIGHT", "RUN_B"}:
            normalized["preference"] = "B"
        elif preference in {"TIE", "DRAW", "EQUAL"}:
            normalized["preference"] = "tie"
    return normalized


def _normalize_rubric_score_keys(scores: dict[str, Any]) -> dict[str, Any]:
    aliases = {
        "formatCompliance": "format_compliance",
        "format": "format_compliance",
        "ambiguityHandling": "ambiguity_handling",
        "ambiguity": "ambiguity_handling",
    }
    normalized = dict(scores)
    for old, new in aliases.items():
        if old in normalized and new not in normalized:
            normalized[new] = normalized[old]
    return normalized


def _score(value: Any) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0.0
    return round(min(1.0, max(0.0, numeric)), 4)


def _judge_result_dict(db: Session, row: models.JudgeResult) -> dict[str, Any]:
    data = row_to_dict(row)
    usage = db.get(models.TokenUsage, row.token_usage_id) if row.token_usage_id else None
    judge_model = db.get(models.ModelConfig, row.judge_model_id)
    data["token_usage"] = row_to_dict(usage) if usage else None
    data["judge_model"] = row_to_dict(judge_model) if judge_model else None
    return data


def _log_event(db: Session, *, entity_type: str, entity_id: str, level: str, message: str, metadata: dict[str, Any]) -> None:
    db.add(
        models.Log(
            id=new_id("log"),
            entity_type=entity_type,
            entity_id=entity_id,
            level=level,
            message=message,
            metadata_json=redact_secrets(metadata),
            created_at=now_iso(),
        )
    )
