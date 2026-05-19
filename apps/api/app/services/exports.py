from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app import models
from app.config import settings

from .evaluators import aggregate_results
from .utils import new_id, now_iso, stable_hash


def export_experiment(db: Session, experiment: models.Experiment, artifact_type: str) -> models.Artifact:
    settings.export_dir.mkdir(parents=True, exist_ok=True)
    rows = _export_rows(db, experiment.id)
    if artifact_type == "jsonl":
        path = settings.export_dir / f"{experiment.id}.jsonl"
        content = "\n".join(json.dumps(row, sort_keys=True, default=str) for row in rows) + "\n"
        path.write_text(content, encoding="utf-8")
    elif artifact_type == "csv":
        path = settings.export_dir / f"{experiment.id}.csv"
        _write_csv(path, rows)
    elif artifact_type == "markdown":
        path = settings.export_dir / f"{experiment.id}.md"
        path.write_text(_markdown_report(db, experiment, rows), encoding="utf-8")
    else:
        raise ValueError(f"Unsupported export type: {artifact_type}")
    artifact = models.Artifact(
        id=new_id("artifact"),
        experiment_id=experiment.id,
        run_id=None,
        artifact_type=artifact_type,
        path=str(path),
        content_hash=stable_hash(path.read_text(encoding="utf-8")),
        size_bytes=path.stat().st_size,
        created_at=now_iso(),
    )
    db.add(artifact)
    db.commit()
    return artifact


def _export_rows(db: Session, experiment_id: str) -> list[dict[str, Any]]:
    runs = db.query(models.Run).filter(models.Run.experiment_id == experiment_id).all()
    rows: list[dict[str, Any]] = []
    for run in runs:
        task = db.get(models.TaskItem, run.task_item_id)
        variant = db.get(models.PromptVariant, run.prompt_variant_id)
        model = db.get(models.ModelConfig, run.model_id)
        output = db.query(models.Output).filter(models.Output.run_id == run.id).order_by(models.Output.created_at.desc()).first()
        usage = db.query(models.TokenUsage).filter(models.TokenUsage.run_id == run.id).first()
        eval_result = db.query(models.EvaluationResult).filter(models.EvaluationResult.run_id == run.id).order_by(models.EvaluationResult.created_at.desc()).first()
        judge_results = (
            db.query(models.JudgeResult)
            .filter((models.JudgeResult.compared_run_a_id == run.id) | (models.JudgeResult.compared_run_b_id == run.id) | (models.JudgeResult.run_id == run.id))
            .order_by(models.JudgeResult.created_at.desc())
            .all()
        )
        error = db.get(models.ErrorRecord, run.error_id) if run.error_id else None
        rows.append(
            {
                "run_id": run.id,
                "experiment_id": run.experiment_id,
                "task_item": task.input_payload if task else None,
                "task_item_id": run.task_item_id,
                "expected_output": task.expected_output if task else None,
                "prompt_variant": variant.name if variant else run.prompt_variant_id,
                "model": model.display_name if model else run.model_id,
                "repetition_index": run.repetition_index,
                "status": run.status,
                "rendered_prompt_hash": run.rendered_prompt_hash,
                "request_payload": run.request_payload,
                "response_payload": run.response_payload,
                "output": output.raw_text if output else "",
                "parsed_json": output.parsed_json if output else None,
                "metrics": eval_result.metrics if eval_result else {},
                "judge_results": [
                    {
                        "judge_model_id": judge.judge_model_id,
                        "rubric_scores": judge.rubric_scores,
                        "overall_score": judge.overall_score,
                        "preference": judge.preference,
                        "confidence": judge.confidence,
                        "reasoning_summary": judge.reasoning_summary,
                    }
                    for judge in judge_results
                ],
                "input_tokens": usage.input_tokens if usage else 0,
                "output_tokens": usage.output_tokens if usage else 0,
                "estimated_cost_usd": usage.estimated_cost_usd if usage else 0,
                "latency_ms": run.latency_ms,
                "error": error.message if error else "",
            }
        )
    return rows


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = [
        "run_id",
        "task_item_id",
        "prompt_variant",
        "model",
        "repetition_index",
        "valid_json",
        "schema_compliant",
        "field_accuracy",
        "input_tokens",
        "output_tokens",
        "estimated_cost_usd",
        "latency_ms",
        "status",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            metrics = row.get("metrics") or {}
            writer.writerow(
                {
                    "run_id": row["run_id"],
                    "task_item_id": row["task_item_id"],
                    "prompt_variant": row["prompt_variant"],
                    "model": row["model"],
                    "repetition_index": row["repetition_index"],
                    "valid_json": metrics.get("valid_json", False),
                    "schema_compliant": metrics.get("schema_compliant", False),
                    "field_accuracy": metrics.get("field_exact_match_accuracy", 0),
                    "input_tokens": row["input_tokens"],
                    "output_tokens": row["output_tokens"],
                    "estimated_cost_usd": row["estimated_cost_usd"],
                    "latency_ms": row["latency_ms"] or 0,
                    "status": row["status"],
                }
            )


def _markdown_report(db: Session, experiment: models.Experiment, rows: list[dict[str, Any]]) -> str:
    research_case = db.get(models.ResearchCase, experiment.research_case_id)
    metrics = [row["metrics"] for row in rows if row.get("metrics")]
    aggregate = aggregate_results(metrics)
    failures = [row for row in rows if row["status"] == "failed"]
    return f"""# {experiment.name}

## Research Question

{research_case.research_question if research_case else "Unknown research case"}

## Hypothesis

{experiment.hypothesis}

## Experiment Design

- Design type: {experiment.design_type}
- Task set: {experiment.task_set_id}
- Repeats per cell: {experiment.repeats_per_cell}
- Runs exported: {len(rows)}

## Evaluation Methods

Deterministic structured-output evaluation for valid JSON, schema compliance, field accuracy, missing fields, and extra fields. Pairwise judge evaluations are included when configured and run.

## Aggregate Results

- Valid JSON rate: {aggregate["valid_json_rate"]}
- Schema compliance rate: {aggregate["schema_compliance_rate"]}
- Field accuracy: {aggregate["field_accuracy"]}
- Overall score: {aggregate["overall_score"]}

## Cost And Latency

- Estimated cost: ${sum(float(row["estimated_cost_usd"]) for row in rows):.6f}
- Average latency: {_average([row["latency_ms"] or 0 for row in rows])} ms

## Failure Analysis

Failed runs: {len(failures)}

## Representative Examples

{_representative_examples(rows)}

## Caveats

This local mock-provider result applies only to the tested dataset, prompt variants, model configuration, and deterministic evaluator. It should not be treated as evidence about live provider behavior until separately validated with approved live calls.

## Conclusion

On this local structured extraction dataset, the compared prompt variants produced the aggregate scores above with zero paid-provider cost. Treat this as an MVP reproducibility check rather than a general claim about prompting.
"""


def _representative_examples(rows: list[dict[str, Any]]) -> str:
    examples = rows[:2]
    if not examples:
        return "No completed examples."
    return "\n\n".join(f"- `{row['prompt_variant']}` on `{row['task_item_id']}`: `{str(row['output'])[:240]}`" for row in examples)


def _average(values: list[int]) -> int:
    return int(sum(values) / len(values)) if values else 0
