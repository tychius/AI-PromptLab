from __future__ import annotations

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.types import JSON
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class ResearchCase(Base):
    __tablename__ = "research_cases"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    research_question: Mapped[str] = mapped_column(Text, nullable=False)
    hypothesis: Mapped[str] = mapped_column(Text, default="")
    motivation: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="draft")
    conclusion_summary: Mapped[str] = mapped_column(Text, default="")
    limitations: Mapped[str] = mapped_column(Text, default="")
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class TaskSet(Base):
    __tablename__ = "task_sets"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    task_category: Mapped[str] = mapped_column(String, default="structured_extraction")
    source_type: Mapped[str] = mapped_column(String, default="manual")
    version: Mapped[str] = mapped_column(String, default="1")
    hash: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class TaskItem(Base):
    __tablename__ = "task_items"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    task_set_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    external_id: Mapped[str] = mapped_column(String, default="")
    input_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    expected_output: Mapped[dict] = mapped_column(JSON, default=dict)
    rubric_notes: Mapped[str] = mapped_column(Text, default="")
    difficulty: Mapped[str] = mapped_column(String, default="medium")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class Experiment(Base):
    __tablename__ = "experiments"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    research_case_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    design_type: Mapped[str] = mapped_column(String, default="prompt_variant_comparison")
    hypothesis: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="draft")
    task_set_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    repeats_per_cell: Mapped[int] = mapped_column(Integer, default=1)
    budget_limit_usd: Mapped[float] = mapped_column(Float, default=5.0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    actual_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    model_ids: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    started_at: Mapped[str | None] = mapped_column(String, nullable=True)
    completed_at: Mapped[str | None] = mapped_column(String, nullable=True)


class PromptVariant(Base):
    __tablename__ = "prompt_variants"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    experiment_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    technique_type: Mapped[str] = mapped_column(String, default="zero_shot")
    system_message: Mapped[str] = mapped_column(Text, default="")
    developer_message: Mapped[str] = mapped_column(Text, default="")
    user_message_template: Mapped[str] = mapped_column(Text, nullable=False)
    examples: Mapped[list] = mapped_column(JSON, default=list)
    output_schema: Mapped[dict] = mapped_column(JSON, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[str] = mapped_column(String, default="1")
    hash: Mapped[str] = mapped_column(String, nullable=False)
    parent_variant_id: Mapped[str | None] = mapped_column(String, nullable=True)


class Provider(Base):
    __tablename__ = "providers"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    adapter_type: Mapped[str] = mapped_column(String, nullable=False)
    base_url: Mapped[str] = mapped_column(String, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    privacy_notes: Mapped[str] = mapped_column(Text, default="")


class ModelConfig(Base):
    __tablename__ = "models"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    provider_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    model_name: Mapped[str] = mapped_column(String, nullable=False)
    display_name: Mapped[str] = mapped_column(String, nullable=False)
    context_window_tokens: Mapped[int] = mapped_column(Integer, default=0)
    supports_tools: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_json_schema: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_seed: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_logprobs: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_native_web_search: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_native_code_execution: Mapped[bool] = mapped_column(Boolean, default=False)
    input_cost_per_million: Mapped[float | None] = mapped_column(Float, nullable=True)
    output_cost_per_million: Mapped[float | None] = mapped_column(Float, nullable=True)
    pricing_effective_date: Mapped[str] = mapped_column(String, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)


class ToolConfig(Base):
    __tablename__ = "tool_configs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    allowed_tools: Mapped[list] = mapped_column(JSON, default=list)
    provider_native: Mapped[bool] = mapped_column(Boolean, default=False)
    network_access: Mapped[str] = mapped_column(String, default="none")
    filesystem_access: Mapped[str] = mapped_column(String, default="none")
    max_tool_calls: Mapped[int] = mapped_column(Integer, default=0)
    hash: Mapped[str] = mapped_column(String, nullable=False)


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    experiment_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    task_item_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    prompt_variant_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    provider_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    model_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    tool_config_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    repetition_index: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String, default="pending")
    rendered_prompt_hash: Mapped[str] = mapped_column(String, default="")
    request_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    response_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    model_parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    provider_response_id: Mapped[str] = mapped_column(String, default="")
    started_at: Mapped[str | None] = mapped_column(String, nullable=True)
    completed_at: Mapped[str | None] = mapped_column(String, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_id: Mapped[str | None] = mapped_column(String, nullable=True)
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)


class Output(Base):
    __tablename__ = "outputs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    normalized_text: Mapped[str] = mapped_column(Text, default="")
    finish_reason: Mapped[str] = mapped_column(String, default="stop")
    refusal_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    output_hash: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class Evaluation(Base):
    __tablename__ = "evaluations"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    experiment_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    evaluation_type: Mapped[str] = mapped_column(String, default="deterministic")
    rubric: Mapped[dict] = mapped_column(JSON, default=dict)
    evaluator_config: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[str] = mapped_column(String, default="1")
    hash: Mapped[str] = mapped_column(String, nullable=False)


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    evaluation_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    run_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    overall_score: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class JudgeResult(Base):
    __tablename__ = "judge_results"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    evaluation_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    run_id: Mapped[str | None] = mapped_column(String, nullable=True)
    compared_run_a_id: Mapped[str | None] = mapped_column(String, nullable=True)
    compared_run_b_id: Mapped[str | None] = mapped_column(String, nullable=True)
    judge_provider_id: Mapped[str] = mapped_column(String, default="provider-mock")
    judge_model_id: Mapped[str] = mapped_column(String, default="model-mock-json-extractor")
    blinded_labels: Mapped[dict] = mapped_column(JSON, default=dict)
    rubric_scores: Mapped[dict] = mapped_column(JSON, default=dict)
    overall_score: Mapped[float] = mapped_column(Float, default=0.0)
    preference: Mapped[str] = mapped_column(String, default="none")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    reasoning_summary: Mapped[str] = mapped_column(Text, default="")
    raw_judge_response: Mapped[dict] = mapped_column(JSON, default=dict)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    token_usage_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class HumanReview(Base):
    __tablename__ = "human_reviews"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    evaluation_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    run_id: Mapped[str | None] = mapped_column(String, nullable=True)
    compared_run_a_id: Mapped[str | None] = mapped_column(String, nullable=True)
    compared_run_b_id: Mapped[str | None] = mapped_column(String, nullable=True)
    reviewer_id: Mapped[str] = mapped_column(String, default="local-user")
    blinded_labels: Mapped[dict] = mapped_column(JSON, default=dict)
    scores: Mapped[dict] = mapped_column(JSON, default=dict)
    preference: Mapped[str] = mapped_column(String, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class TokenUsage(Base):
    __tablename__ = "token_usage"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    judge_result_id: Mapped[str | None] = mapped_column(String, nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    reasoning_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cached_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    provider_reported_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)


class ErrorRecord(Base):
    __tablename__ = "errors"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    error_type: Mapped[str] = mapped_column(String, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    raw_error: Mapped[dict] = mapped_column(JSON, default=dict)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class Log(Base):
    __tablename__ = "logs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String, index=True, nullable=False)
    entity_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    level: Mapped[str] = mapped_column(String, default="info")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class Artifact(Base):
    __tablename__ = "artifacts"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    experiment_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    run_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    artifact_type: Mapped[str] = mapped_column(String, nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String, nullable=False)

