from __future__ import annotations

import json
from sqlalchemy.orm import Session

from app import models
from app.providers import default_model_parameters, run_live_provider
from app.providers.dispatcher import LiveProviderConfigurationError, LiveProviderExecutionError

from .evaluators import evaluate_structured_output, parse_json_raw
from .judges import judge_summary
from .mock_provider import MockProviderError, run_mock_provider
from .prompt_rendering import PromptRenderError, render_prompt
from .utils import new_id, now_iso, redact_secrets, stable_hash


def log_event(db: Session, *, entity_type: str, entity_id: str, level: str, message: str, metadata: dict | None = None) -> models.Log:
    log = models.Log(
        id=new_id("log"),
        entity_type=entity_type,
        entity_id=entity_id,
        level=level,
        message=message,
        metadata_json=redact_secrets(metadata or {}),
        created_at=now_iso(),
    )
    db.add(log)
    return log


def run_experiment(db: Session, experiment: models.Experiment, limit: int | None = None, only_failed: bool = False) -> dict:
    statuses = ["failed"] if only_failed else ["pending", "failed"]
    query = (
        db.query(models.Run)
        .filter(models.Run.experiment_id == experiment.id, models.Run.status.in_(statuses))
        .order_by(models.Run.id)
    )
    runs = query.limit(limit).all() if limit else query.all()
    experiment.status = "running"
    experiment.started_at = experiment.started_at or now_iso()
    db.commit()

    completed = 0
    failed = 0
    for run in runs:
        ok = run_one(db, run)
        completed += int(ok)
        failed += int(not ok)

    remaining = db.query(models.Run).filter(models.Run.experiment_id == experiment.id, models.Run.status.in_(["pending", "running"])).count()
    if remaining == 0:
        experiment.status = "completed" if failed == 0 else "completed_with_failures"
        experiment.completed_at = now_iso()
    db.commit()
    return {"attempted": len(runs), "completed": completed, "failed": failed, "remaining": remaining}


def run_one(db: Session, run: models.Run) -> bool:
    task = db.get(models.TaskItem, run.task_item_id)
    variant = db.get(models.PromptVariant, run.prompt_variant_id)
    model = db.get(models.ModelConfig, run.model_id)
    provider = db.get(models.Provider, run.provider_id)
    if task is None or variant is None or model is None or provider is None:
        return _fail_run(db, run, "missing_dependency", "Run dependency is missing.", {})

    run.status = "running"
    run.started_at = now_iso()
    run.error_id = None
    db.commit()

    try:
        rendered = render_prompt(variant, task)
        run.request_payload = rendered
        run.rendered_prompt_hash = rendered["hash"]
        if not run.model_parameters:
            run.model_parameters = default_model_parameters(model.id)
        if provider.adapter_type == "mock":
            response = run_mock_provider(rendered_prompt=rendered, task_item=task, prompt_variant=variant, model=model)
        else:
            response = run_live_provider(
                rendered_prompt=rendered,
                provider=provider,
                model=model,
                model_parameters=run.model_parameters,
            )
        run.response_payload = response["response_payload"]
        run.provider_response_id = response["provider_response_id"]
        run.latency_ms = response["latency_ms"]
        run.status = "succeeded"
        run.completed_at = now_iso()

        parsed, _parse_error = parse_json_raw(response["raw_text"])
        output = models.Output(
            id=new_id("out"),
            run_id=run.id,
            raw_text=response["raw_text"],
            parsed_json=parsed,
            normalized_text=response["raw_text"].strip(),
            finish_reason=response["finish_reason"],
            refusal_detected=response["refusal_detected"],
            output_hash=stable_hash(response["raw_text"]),
            created_at=now_iso(),
        )
        usage = models.TokenUsage(id=new_id("tok"), run_id=run.id, judge_result_id=None, **response["token_usage"])
        db.add(output)
        db.add(usage)
        _evaluate_run(db, run, task, response["raw_text"])
        log_event(
            db,
            entity_type="run",
            entity_id=run.id,
            level="info",
            message=f"{provider.name} run succeeded.",
            metadata={"latency_ms": run.latency_ms, "provider": provider.adapter_type, "model": model.model_name},
        )
        db.commit()
        return True
    except (PromptRenderError, MockProviderError, LiveProviderConfigurationError, LiveProviderExecutionError, Exception) as exc:
        return _fail_run(db, run, exc.__class__.__name__, str(exc), {"run_id": run.id})


def _evaluate_run(db: Session, run: models.Run, task: models.TaskItem, raw_text: str) -> None:
    evaluation = (
        db.query(models.Evaluation)
        .filter(models.Evaluation.experiment_id == run.experiment_id, models.Evaluation.evaluation_type == "deterministic")
        .first()
    )
    if evaluation is None:
        rubric = {
            "metrics": [
                "valid_json",
                "schema_compliant",
                "required_fields_present",
                "field_exact_match_accuracy",
                "missing_field_count",
                "extra_field_count",
            ]
        }
        evaluation = models.Evaluation(
            id=new_id("eval"),
            experiment_id=run.experiment_id,
            name="Deterministic structured-output evaluation",
            evaluation_type="deterministic",
            rubric=rubric,
            evaluator_config={"schema": "messy_request_email_v1"},
            version="1",
            hash=stable_hash(rubric),
        )
        db.add(evaluation)
        db.flush()
    metrics = evaluate_structured_output(raw_text, task.expected_output)
    result = models.EvaluationResult(
        id=new_id("evalres"),
        evaluation_id=evaluation.id,
        run_id=run.id,
        metrics=metrics,
        overall_score=metrics["overall_score"],
        created_at=now_iso(),
    )
    db.add(result)


def _fail_run(db: Session, run: models.Run, error_type: str, message: str, raw_error: dict) -> bool:
    error = models.ErrorRecord(
        id=new_id("err"),
        run_id=run.id,
        error_type=error_type,
        message=message,
        raw_error=redact_secrets(raw_error),
        retry_count=0,
        created_at=now_iso(),
    )
    db.add(error)
    run.status = "failed"
    run.error_id = error.id
    run.completed_at = now_iso()
    log_event(db, entity_type="run", entity_id=run.id, level="error", message=message, metadata={"error_type": error_type})
    db.commit()
    return False


def run_summary(db: Session, experiment_id: str) -> dict:
    runs = db.query(models.Run).filter(models.Run.experiment_id == experiment_id).all()
    counts = {status: 0 for status in ["pending", "running", "succeeded", "failed", "canceled"]}
    for run in runs:
        counts[run.status] = counts.get(run.status, 0) + 1
    usage = db.query(models.TokenUsage).join(models.Run, models.TokenUsage.run_id == models.Run.id).filter(models.Run.experiment_id == experiment_id).all()
    judge_usage = (
        db.query(models.TokenUsage)
        .join(models.JudgeResult, models.TokenUsage.judge_result_id == models.JudgeResult.id)
        .join(models.Evaluation, models.JudgeResult.evaluation_id == models.Evaluation.id)
        .filter(models.Evaluation.experiment_id == experiment_id)
        .all()
    )
    all_usage = [*usage, *judge_usage]
    return {
        "total": len(runs),
        **counts,
        "cost_so_far": round(sum(item.estimated_cost_usd for item in all_usage), 6),
        "total_tokens": sum(item.total_tokens for item in all_usage),
        "judge": judge_summary(db, experiment_id),
    }
