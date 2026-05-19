from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ResearchCaseCreate(BaseModel):
    title: str
    research_question: str
    hypothesis: str = ""
    motivation: str = ""
    status: str = "draft"
    conclusion_summary: str = ""
    limitations: str = ""


class ResearchCasePatch(BaseModel):
    title: str | None = None
    research_question: str | None = None
    hypothesis: str | None = None
    motivation: str | None = None
    status: str | None = None
    conclusion_summary: str | None = None
    limitations: str | None = None


class TaskSetCreate(BaseModel):
    name: str
    description: str = ""
    task_category: str = "structured_extraction"
    source_type: str = "manual"
    version: str = "1"


class TaskItemCreate(BaseModel):
    external_id: str = ""
    input_payload: dict[str, Any]
    expected_output: dict[str, Any] = Field(default_factory=dict)
    rubric_notes: str = ""
    difficulty: str = "medium"
    tags: list[str] = Field(default_factory=list)


class TaskSetImport(BaseModel):
    name: str
    description: str = ""
    content: str
    format: str = "jsonl"


class ExperimentCreate(BaseModel):
    research_case_id: str
    name: str
    design_type: str = "prompt_variant_comparison"
    hypothesis: str = ""
    status: str = "draft"
    task_set_id: str
    repeats_per_cell: int = 1
    budget_limit_usd: float = 5.0
    model_ids: list[str] = Field(default_factory=lambda: ["model-mock-json-extractor"])


class ExperimentPatch(BaseModel):
    name: str | None = None
    design_type: str | None = None
    hypothesis: str | None = None
    status: str | None = None
    repeats_per_cell: int | None = None
    budget_limit_usd: float | None = None
    model_ids: list[str] | None = None


class PromptVariantCreate(BaseModel):
    name: str
    technique_type: str = "zero_shot"
    system_message: str = ""
    developer_message: str = ""
    user_message_template: str
    examples: list[dict[str, Any]] = Field(default_factory=list)
    output_schema: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""
    version: str = "1"
    parent_variant_id: str | None = None


class PromptVariantPatch(BaseModel):
    name: str | None = None
    technique_type: str | None = None
    system_message: str | None = None
    developer_message: str | None = None
    user_message_template: str | None = None
    examples: list[dict[str, Any]] | None = None
    output_schema: dict[str, Any] | None = None
    notes: str | None = None
    version: str | None = None
    parent_variant_id: str | None = None


class RenderPreviewRequest(BaseModel):
    task_item_id: str


class ProviderCreate(BaseModel):
    name: str
    adapter_type: str
    base_url: str = ""
    enabled: bool = False
    privacy_notes: str = ""


class ModelCreate(BaseModel):
    provider_id: str
    model_name: str
    display_name: str
    context_window_tokens: int = 0
    supports_tools: bool = False
    supports_json_schema: bool = False
    supports_seed: bool = False
    supports_logprobs: bool = False
    supports_native_web_search: bool = False
    supports_native_code_execution: bool = False
    input_cost_per_million: float | None = None
    output_cost_per_million: float | None = None
    pricing_effective_date: str = ""
    enabled: bool = False


class EvaluateRequest(BaseModel):
    evaluation_type: str = "deterministic"
    judge_model_id: str = "model-mock-json-extractor"
    max_pairs: int | None = Field(default=None, ge=1, le=200)
