from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from . import models, schemas
from .config import settings
from .db import get_db, init_db
from .seed import seed_database
from .services.costs import estimate_run_cost
from .services.evaluators import aggregate_results
from .services.exports import export_experiment
from .services.judges import judge_experiment, judge_results_for_experiment, judge_results_for_run, judge_summary
from .services.prompt_rendering import render_prompt
from .services.run_matrix import create_run_matrix
from .services.runner import log_event, run_experiment, run_one, run_summary
from .services.utils import new_id, now_iso, row_to_dict, stable_hash


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    settings.artifact_dir.mkdir(parents=True, exist_ok=True)
    settings.export_dir.mkdir(parents=True, exist_ok=True)
    with next(get_db()) as db:
        seed_database(db)
    yield


app = FastAPI(title="AI PromptLab API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5174", "http://localhost:5174"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    db.query(models.Provider).count()
    return {
        "status": "ok",
        "database": "connected",
        "local_only": True,
        "provider_key_status": settings.provider_key_status,
        "live_provider_calls_allowed": settings.allow_live_provider_calls,
        "warning": settings.host_warning,
    }


@app.get("/bootstrap")
def bootstrap(db: Session = Depends(get_db)) -> dict:
    case = db.query(models.ResearchCase).filter(models.ResearchCase.deleted.is_(False)).first()
    experiment = db.query(models.Experiment).first()
    return {
        "health": health(db),
        "research_cases": list_rows(db.query(models.ResearchCase).filter(models.ResearchCase.deleted.is_(False)).all()),
        "task_sets": list_rows(db.query(models.TaskSet).all()),
        "experiments": list_rows(db.query(models.Experiment).all()),
        "providers": _providers_with_status(db),
        "models": list_rows(db.query(models.ModelConfig).all()),
        "default_research_case_id": case.id if case else None,
        "default_experiment_id": experiment.id if experiment else None,
    }


@app.post("/research-cases")
def create_research_case(payload: schemas.ResearchCaseCreate, db: Session = Depends(get_db)) -> dict:
    ts = now_iso()
    row = models.ResearchCase(id=new_id("case"), created_at=ts, updated_at=ts, deleted=False, **payload.model_dump())
    db.add(row)
    log_event(db, entity_type="research_case", entity_id=row.id, level="info", message="Research case created.")
    db.commit()
    return row_to_dict(row)


@app.get("/research-cases")
def list_research_cases(db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.ResearchCase).filter(models.ResearchCase.deleted.is_(False)).all())


@app.get("/research-cases/{case_id}")
def get_research_case(case_id: str, db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.ResearchCase, case_id), "Research case not found.")
    return row_to_dict(row)


@app.patch("/research-cases/{case_id}")
def patch_research_case(case_id: str, payload: schemas.ResearchCasePatch, db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.ResearchCase, case_id), "Research case not found.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    row.updated_at = now_iso()
    log_event(db, entity_type="research_case", entity_id=row.id, level="info", message="Research case updated.")
    db.commit()
    return row_to_dict(row)


@app.delete("/research-cases/{case_id}")
def delete_research_case(case_id: str, db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.ResearchCase, case_id), "Research case not found.")
    row.deleted = True
    row.updated_at = now_iso()
    log_event(db, entity_type="research_case", entity_id=row.id, level="info", message="Research case soft deleted.")
    db.commit()
    return {"deleted": True, "id": case_id}


@app.post("/task-sets")
def create_task_set(payload: schemas.TaskSetCreate, db: Session = Depends(get_db)) -> dict:
    row = models.TaskSet(id=new_id("taskset"), hash=stable_hash(payload.model_dump()), created_at=now_iso(), **payload.model_dump())
    db.add(row)
    log_event(db, entity_type="task_set", entity_id=row.id, level="info", message="Task set created.")
    db.commit()
    return row_to_dict(row)


@app.get("/task-sets")
def list_task_sets(db: Session = Depends(get_db)) -> list[dict]:
    rows = []
    for task_set in db.query(models.TaskSet).all():
        data = row_to_dict(task_set)
        data["task_count"] = db.query(models.TaskItem).filter(models.TaskItem.task_set_id == task_set.id).count()
        rows.append(data)
    return rows


@app.get("/task-sets/{task_set_id}")
def get_task_set(task_set_id: str, db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.TaskSet, task_set_id), "Task set not found.")
    data = row_to_dict(row)
    data["task_count"] = db.query(models.TaskItem).filter(models.TaskItem.task_set_id == row.id).count()
    return data


@app.post("/task-sets/{task_set_id}/items")
def add_task_item(task_set_id: str, payload: schemas.TaskItemCreate, db: Session = Depends(get_db)) -> dict:
    require(db.get(models.TaskSet, task_set_id), "Task set not found.")
    row = models.TaskItem(id=new_id("item"), task_set_id=task_set_id, created_at=now_iso(), **payload.model_dump())
    db.add(row)
    log_event(db, entity_type="task_set", entity_id=task_set_id, level="info", message="Task item added.")
    db.commit()
    return row_to_dict(row)


@app.post("/task-sets/import")
def import_task_set(payload: schemas.TaskSetImport, db: Session = Depends(get_db)) -> dict:
    task_rows = _parse_imported_tasks(payload.content, payload.format)
    task_set = models.TaskSet(
        id=new_id("taskset"),
        name=payload.name,
        description=payload.description,
        task_category="structured_extraction",
        source_type="import",
        version="1",
        hash=stable_hash(task_rows),
        created_at=now_iso(),
    )
    db.add(task_set)
    for index, item in enumerate(task_rows, start=1):
        db.add(
            models.TaskItem(
                id=new_id("item"),
                task_set_id=task_set.id,
                external_id=str(item.get("external_id") or f"import-{index:03d}"),
                input_payload=item.get("input_payload") or {"input_text": item.get("input_text", "")},
                expected_output=item.get("expected_output") or {},
                rubric_notes=item.get("rubric_notes", ""),
                difficulty=item.get("difficulty", "medium"),
                tags=item.get("tags", ["imported"]),
                created_at=now_iso(),
            )
        )
    log_event(db, entity_type="task_set", entity_id=task_set.id, level="info", message="Task set imported.", metadata={"items": len(task_rows)})
    db.commit()
    return {"task_set": row_to_dict(task_set), "imported_items": len(task_rows)}


@app.get("/task-sets/{task_set_id}/items")
def list_task_items(task_set_id: str, db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.TaskItem).filter(models.TaskItem.task_set_id == task_set_id).all())


@app.post("/experiments")
def create_experiment(payload: schemas.ExperimentCreate, db: Session = Depends(get_db)) -> dict:
    require(db.get(models.ResearchCase, payload.research_case_id), "Research case not found.")
    require(db.get(models.TaskSet, payload.task_set_id), "Task set not found.")
    row = models.Experiment(
        id=new_id("exp"),
        estimated_cost_usd=0,
        actual_cost_usd=0,
        created_at=now_iso(),
        started_at=None,
        completed_at=None,
        **payload.model_dump(),
    )
    db.add(row)
    log_event(db, entity_type="experiment", entity_id=row.id, level="info", message="Experiment created.")
    db.commit()
    return row_to_dict(row)


@app.get("/experiments")
def list_experiments(db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.Experiment).all())


@app.get("/experiments/{experiment_id}")
def get_experiment(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    data = row_to_dict(row)
    data["prompt_variants"] = list_rows(db.query(models.PromptVariant).filter(models.PromptVariant.experiment_id == row.id).all())
    data["status_summary"] = run_summary(db, row.id)
    return data


@app.patch("/experiments/{experiment_id}")
def patch_experiment(experiment_id: str, payload: schemas.ExperimentPatch, db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    log_event(db, entity_type="experiment", entity_id=row.id, level="info", message="Experiment updated.")
    db.commit()
    return row_to_dict(row)


@app.post("/experiments/{experiment_id}/validate")
def validate_experiment(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    task_count = db.query(models.TaskItem).filter(models.TaskItem.task_set_id == experiment.task_set_id).count()
    variant_count = db.query(models.PromptVariant).filter(models.PromptVariant.experiment_id == experiment.id).count()
    warnings = []
    if task_count < 10:
        warnings.append("Sample size is small; do not claim statistical certainty.")
    if not experiment.model_ids:
        warnings.append("No models selected; mock model will be used as fallback.")
    selected_models = db.query(models.ModelConfig).filter(models.ModelConfig.id.in_(experiment.model_ids or [])).all()
    if any(model.provider_id != "provider-mock" for model in selected_models):
        warnings.append("Live provider models are selected; prompts and outputs leave this machine when live calls are enabled.")
        if not settings.allow_live_provider_calls:
            warnings.append("Live provider calls are locked by PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS=false.")
    return {"valid": task_count > 0 and variant_count > 0, "task_count": task_count, "variant_count": variant_count, "warnings": warnings}


@app.post("/experiments/{experiment_id}/estimate-cost")
def estimate_cost(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    task_count = db.query(models.TaskItem).filter(models.TaskItem.task_set_id == experiment.task_set_id).count()
    variant_count = db.query(models.PromptVariant).filter(models.PromptVariant.experiment_id == experiment.id).count()
    model_ids = experiment.model_ids or ["model-mock-json-extractor"]
    selected_models = db.query(models.ModelConfig).filter(models.ModelConfig.id.in_(model_ids)).all()
    estimate = estimate_run_cost(selected_models, task_count * variant_count * max(1, experiment.repeats_per_cell))
    experiment.estimated_cost_usd = estimate["estimated_cost_usd"]
    db.commit()
    return estimate


@app.post("/experiments/{experiment_id}/create-run-matrix")
def create_matrix(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    result = create_run_matrix(db, experiment)
    log_event(db, entity_type="experiment", entity_id=experiment.id, level="info", message="Run matrix created.", metadata=result)
    db.commit()
    return result


@app.post("/experiments/{experiment_id}/run-smoke")
def run_smoke(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    if db.query(models.Run).filter(models.Run.experiment_id == experiment.id).count() == 0:
        create_run_matrix(db, experiment)
    return run_experiment(db, experiment, limit=1)


@app.post("/experiments/{experiment_id}/run")
def run_full_experiment(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    if db.query(models.Run).filter(models.Run.experiment_id == experiment.id).count() == 0:
        create_run_matrix(db, experiment)
    return run_experiment(db, experiment)


@app.post("/experiments/{experiment_id}/pause")
def pause_experiment(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    return _set_experiment_status(db, experiment_id, "paused")


@app.post("/experiments/{experiment_id}/resume")
def resume_experiment(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    return _set_experiment_status(db, experiment_id, "matrix_created")


@app.post("/experiments/{experiment_id}/cancel")
def cancel_experiment(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    return _set_experiment_status(db, experiment_id, "canceled")


@app.get("/experiments/{experiment_id}/status")
def experiment_status(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    return run_summary(db, experiment_id)


@app.get("/experiments/{experiment_id}/results")
def experiment_results(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    runs = _runs_enriched(db, experiment.id)
    metrics = [run["evaluation"]["metrics"] for run in runs if run.get("evaluation")]
    by_variant: dict[str, list[dict]] = {}
    for run in runs:
        by_variant.setdefault(run["prompt_variant"]["id"], []).append(run["evaluation"]["metrics"] if run.get("evaluation") else {})
    return {
        "experiment": row_to_dict(experiment),
        "summary": run_summary(db, experiment.id),
        "aggregate": aggregate_results(metrics),
        "by_variant": {variant_id: aggregate_results([item for item in values if item]) for variant_id, values in by_variant.items()},
        "judge_summary": judge_summary(db, experiment.id),
        "judge_results": judge_results_for_experiment(db, experiment.id),
        "runs": runs,
        "comparisons": _side_by_side(runs),
    }


@app.post("/experiments/{experiment_id}/prompt-variants")
def create_prompt_variant(experiment_id: str, payload: schemas.PromptVariantCreate, db: Session = Depends(get_db)) -> dict:
    require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    data = payload.model_dump()
    row = models.PromptVariant(id=new_id("variant"), experiment_id=experiment_id, hash=stable_hash(data), **data)
    db.add(row)
    log_event(db, entity_type="prompt_variant", entity_id=row.id, level="info", message="Prompt variant created.")
    db.commit()
    return row_to_dict(row)


@app.get("/experiments/{experiment_id}/prompt-variants")
def list_prompt_variants(experiment_id: str, db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.PromptVariant).filter(models.PromptVariant.experiment_id == experiment_id).all())


@app.get("/prompt-variants/{variant_id}")
def get_prompt_variant(variant_id: str, db: Session = Depends(get_db)) -> dict:
    return row_to_dict(require(db.get(models.PromptVariant, variant_id), "Prompt variant not found."))


@app.patch("/prompt-variants/{variant_id}")
def patch_prompt_variant(variant_id: str, payload: schemas.PromptVariantPatch, db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.PromptVariant, variant_id), "Prompt variant not found.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    row.hash = stable_hash(row_to_dict(row))
    log_event(db, entity_type="prompt_variant", entity_id=row.id, level="info", message="Prompt variant updated.")
    db.commit()
    return row_to_dict(row)


@app.post("/prompt-variants/{variant_id}/render-preview")
def render_preview(variant_id: str, payload: schemas.RenderPreviewRequest, db: Session = Depends(get_db)) -> dict:
    variant = require(db.get(models.PromptVariant, variant_id), "Prompt variant not found.")
    task = require(db.get(models.TaskItem, payload.task_item_id), "Task item not found.")
    return render_prompt(variant, task)


@app.get("/providers")
def list_providers(db: Session = Depends(get_db)) -> list[dict]:
    return _providers_with_status(db)


@app.post("/providers")
def create_provider(payload: schemas.ProviderCreate, db: Session = Depends(get_db)) -> dict:
    row = models.Provider(id=new_id("provider"), **payload.model_dump())
    db.add(row)
    db.commit()
    return row_to_dict(row)


@app.patch("/providers/{provider_id}")
def patch_provider(provider_id: str, payload: dict[str, Any], db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.Provider, provider_id), "Provider not found.")
    for key in ["name", "base_url", "enabled", "privacy_notes"]:
        if key in payload:
            setattr(row, key, payload[key])
    db.commit()
    return row_to_dict(row)


@app.get("/models")
def list_models(db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.ModelConfig).all())


@app.post("/models")
def create_model(payload: schemas.ModelCreate, db: Session = Depends(get_db)) -> dict:
    require(db.get(models.Provider, payload.provider_id), "Provider not found.")
    row = models.ModelConfig(id=new_id("model"), **payload.model_dump())
    db.add(row)
    db.commit()
    return row_to_dict(row)


@app.patch("/models/{model_id}")
def patch_model(model_id: str, payload: dict[str, Any], db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.ModelConfig, model_id), "Model not found.")
    for key, value in payload.items():
        if hasattr(row, key) and key != "id":
            setattr(row, key, value)
    db.commit()
    return row_to_dict(row)


@app.get("/runs")
def list_runs(db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.Run).all())


@app.get("/runs/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.Run, run_id), "Run not found.")
    return _run_enriched(db, row)


@app.get("/experiments/{experiment_id}/runs")
def list_experiment_runs(experiment_id: str, db: Session = Depends(get_db)) -> list[dict]:
    return _runs_enriched(db, experiment_id)


@app.post("/runs/{run_id}/rerun")
def rerun(run_id: str, db: Session = Depends(get_db)) -> dict:
    row = require(db.get(models.Run, run_id), "Run not found.")
    row.status = "pending"
    row.error_id = None
    db.commit()
    ok = run_one(db, row)
    return {"rerun": True, "succeeded": ok, "run": _run_enriched(db, row)}


@app.post("/experiments/{experiment_id}/rerun-failed")
def rerun_failed(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    return run_experiment(db, experiment, only_failed=True)


@app.post("/experiments/{experiment_id}/evaluations")
def create_evaluation(experiment_id: str, payload: dict[str, Any], db: Session = Depends(get_db)) -> dict:
    require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    row = models.Evaluation(
        id=new_id("eval"),
        experiment_id=experiment_id,
        name=payload.get("name", "Evaluation"),
        evaluation_type=payload.get("evaluation_type", "deterministic"),
        rubric=payload.get("rubric", {}),
        evaluator_config=payload.get("evaluator_config", {}),
        version=payload.get("version", "1"),
        hash=stable_hash(payload),
    )
    db.add(row)
    db.commit()
    return row_to_dict(row)


@app.get("/experiments/{experiment_id}/evaluations")
def list_evaluations(experiment_id: str, db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.Evaluation).filter(models.Evaluation.experiment_id == experiment_id).all())


@app.post("/experiments/{experiment_id}/evaluate")
def evaluate_experiment(experiment_id: str, payload: schemas.EvaluateRequest | None = None, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    request = payload or schemas.EvaluateRequest()
    if request.evaluation_type == "judge":
        return judge_experiment(db, experiment, judge_model_id=request.judge_model_id, max_pairs=request.max_pairs)
    results = (
        db.query(models.EvaluationResult)
        .join(models.Run, models.EvaluationResult.run_id == models.Run.id)
        .filter(models.Run.experiment_id == experiment_id)
        .all()
    )
    return {"evaluated_runs": len(results), "aggregate": aggregate_results([row.metrics for row in results])}


@app.get("/runs/{run_id}/evaluations")
def run_evaluations(run_id: str, db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.EvaluationResult).filter(models.EvaluationResult.run_id == run_id).all())


@app.get("/experiments/{experiment_id}/judge-results")
def list_experiment_judge_results(experiment_id: str, db: Session = Depends(get_db)) -> list[dict]:
    require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    return judge_results_for_experiment(db, experiment_id)


@app.get("/runs/{run_id}/judge-results")
def list_run_judge_results(run_id: str, db: Session = Depends(get_db)) -> list[dict]:
    require(db.get(models.Run, run_id), "Run not found.")
    return judge_results_for_run(db, run_id)


@app.get("/logs")
def list_logs(db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.Log).order_by(models.Log.created_at.desc()).limit(250).all())


@app.get("/experiments/{experiment_id}/logs")
def experiment_logs(experiment_id: str, db: Session = Depends(get_db)) -> list[dict]:
    run_ids = [row.id for row in db.query(models.Run.id).filter(models.Run.experiment_id == experiment_id).all()]
    return list_rows(
        db.query(models.Log)
        .filter((models.Log.entity_id == experiment_id) | (models.Log.entity_id.in_(run_ids)))
        .order_by(models.Log.created_at.desc())
        .all()
    )


@app.get("/runs/{run_id}/logs")
def run_logs(run_id: str, db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.Log).filter(models.Log.entity_id == run_id).order_by(models.Log.created_at.desc()).all())


@app.post("/experiments/{experiment_id}/export/jsonl")
def export_jsonl(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    return row_to_dict(export_experiment(db, experiment, "jsonl"))


@app.post("/experiments/{experiment_id}/export/csv")
def export_csv(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    return row_to_dict(export_experiment(db, experiment, "csv"))


@app.post("/experiments/{experiment_id}/export/markdown")
def export_markdown(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    return row_to_dict(export_experiment(db, experiment, "markdown"))


@app.get("/artifacts")
def list_artifacts(db: Session = Depends(get_db)) -> list[dict]:
    return list_rows(db.query(models.Artifact).order_by(models.Artifact.created_at.desc()).all())


@app.get("/artifacts/{artifact_id}")
def get_artifact(artifact_id: str, db: Session = Depends(get_db)) -> dict:
    return row_to_dict(require(db.get(models.Artifact, artifact_id), "Artifact not found."))


def require(row: Any, message: str) -> Any:
    if row is None:
        raise HTTPException(status_code=404, detail=message)
    return row


def list_rows(rows: list[Any]) -> list[dict]:
    return [row_to_dict(row) for row in rows]


def _set_experiment_status(db: Session, experiment_id: str, status: str) -> dict:
    row = require(db.get(models.Experiment, experiment_id), "Experiment not found.")
    row.status = status
    log_event(db, entity_type="experiment", entity_id=row.id, level="info", message=f"Experiment status changed to {status}.")
    db.commit()
    return row_to_dict(row)


def _parse_imported_tasks(content: str, format_name: str) -> list[dict[str, Any]]:
    try:
        if format_name.lower() == "json":
            parsed = json.loads(content)
            if isinstance(parsed, dict) and "items" in parsed:
                parsed = parsed["items"]
            if not isinstance(parsed, list):
                raise ValueError("JSON import must be a list or object with items.")
            return parsed
        return [json.loads(line) for line in content.splitlines() if line.strip()]
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Task import failed: {exc}") from exc


def _providers_with_status(db: Session) -> list[dict]:
    status = settings.provider_key_status
    providers = []
    for provider in db.query(models.Provider).all():
        data = row_to_dict(provider)
        data["api_key_configured"] = True if provider.adapter_type == "mock" else status.get(provider.adapter_type, False)
        data["configuration_status"] = "configured" if data["api_key_configured"] else "missing"
        data["live_calls_allowed"] = settings.allow_live_provider_calls
        providers.append(data)
    return providers


def _runs_enriched(db: Session, experiment_id: str) -> list[dict]:
    return [_run_enriched(db, row) for row in db.query(models.Run).filter(models.Run.experiment_id == experiment_id).all()]


def _run_enriched(db: Session, run: models.Run) -> dict:
    output = db.query(models.Output).filter(models.Output.run_id == run.id).order_by(models.Output.created_at.desc()).first()
    usage = db.query(models.TokenUsage).filter(models.TokenUsage.run_id == run.id).first()
    evaluation = db.query(models.EvaluationResult).filter(models.EvaluationResult.run_id == run.id).order_by(models.EvaluationResult.created_at.desc()).first()
    error = db.get(models.ErrorRecord, run.error_id) if run.error_id else None
    task = db.get(models.TaskItem, run.task_item_id)
    variant = db.get(models.PromptVariant, run.prompt_variant_id)
    model = db.get(models.ModelConfig, run.model_id)
    return {
        **row_to_dict(run),
        "task_item": row_to_dict(task) if task else None,
        "prompt_variant": row_to_dict(variant) if variant else None,
        "model": row_to_dict(model) if model else None,
        "output": row_to_dict(output) if output else None,
        "token_usage": row_to_dict(usage) if usage else None,
        "evaluation": row_to_dict(evaluation) if evaluation else None,
        "judge_results": judge_results_for_run(db, run.id),
        "error": row_to_dict(error) if error else None,
    }


def _side_by_side(runs: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for run in runs:
        if run["status"] != "succeeded":
            continue
        grouped.setdefault(run["task_item_id"], []).append(run)
    comparisons = []
    for task_id, task_runs in grouped.items():
        if len(task_runs) < 2:
            continue
        task_runs = sorted(task_runs, key=lambda item: item["prompt_variant"]["name"])
        comparisons.append(
            {
                "task_item_id": task_id,
                "task_input": task_runs[0]["task_item"]["input_payload"],
                "left": task_runs[0],
                "right": task_runs[1],
                "judge_result": _judge_for_pair(task_runs[0], task_runs[1]),
            }
        )
    return comparisons


def _judge_for_pair(left: dict, right: dict) -> dict | None:
    left_judges = left.get("judge_results") or []
    for judge in left_judges:
        labels = judge.get("blinded_labels") or {}
        values = {labels.get("A"), labels.get("B")}
        if left["id"] in values and right["id"] in values:
            return judge
    return None
