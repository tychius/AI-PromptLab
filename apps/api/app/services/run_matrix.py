from __future__ import annotations

from sqlalchemy.orm import Session

from app import models
from app.providers.catalog import default_model_parameters

from .utils import new_id


def create_run_matrix(db: Session, experiment: models.Experiment, force: bool = False) -> dict:
    task_items = db.query(models.TaskItem).filter(models.TaskItem.task_set_id == experiment.task_set_id).all()
    variants = db.query(models.PromptVariant).filter(models.PromptVariant.experiment_id == experiment.id).all()
    model_ids = experiment.model_ids or ["model-mock-json-extractor"]
    selected_models = db.query(models.ModelConfig).filter(models.ModelConfig.id.in_(model_ids)).all()
    if not selected_models:
        selected_models = db.query(models.ModelConfig).filter(models.ModelConfig.id == "model-mock-json-extractor").all()
    tool_config = db.query(models.ToolConfig).filter(models.ToolConfig.name == "no_tools").first()
    if tool_config is None:
        raise ValueError("Missing no_tools tool configuration.")

    created = 0
    skipped = 0
    for task in task_items:
        for variant in variants:
            for model in selected_models:
                for repeat in range(experiment.repeats_per_cell):
                    existing = (
                        db.query(models.Run)
                        .filter(
                            models.Run.experiment_id == experiment.id,
                            models.Run.task_item_id == task.id,
                            models.Run.prompt_variant_id == variant.id,
                            models.Run.model_id == model.id,
                            models.Run.tool_config_id == tool_config.id,
                            models.Run.repetition_index == repeat,
                        )
                        .first()
                    )
                    if existing and not force:
                        skipped += 1
                        continue
                    if existing and force:
                        db.delete(existing)
                        db.flush()
                    run = models.Run(
                        id=new_id("run"),
                        experiment_id=experiment.id,
                        task_item_id=task.id,
                        prompt_variant_id=variant.id,
                        provider_id=model.provider_id,
                        model_id=model.id,
                        tool_config_id=tool_config.id,
                        repetition_index=repeat,
                        status="pending",
                        request_payload={},
                        response_payload={},
                        model_parameters=default_model_parameters(model.id),
                    )
                    db.add(run)
                    created += 1
    experiment.status = "matrix_created"
    db.commit()
    return {
        "created": created,
        "skipped": skipped,
        "total_runs": db.query(models.Run).filter(models.Run.experiment_id == experiment.id).count(),
    }
