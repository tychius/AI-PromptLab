from __future__ import annotations

from sqlalchemy.orm import Session

from . import models
from .config import settings
from .providers.catalog import LIVE_MODEL_CATALOG
from .services.utils import now_iso, stable_hash


SCHEMA = {
    "type": "object",
    "properties": {
        "person_name": {"type": ["string", "null"]},
        "company": {"type": ["string", "null"]},
        "date": {"type": ["string", "null"]},
        "requested_action": {"type": ["string", "null"]},
        "urgency": {"enum": ["low", "medium", "high", "unknown"]},
    },
    "required": ["person_name", "company", "date", "requested_action", "urgency"],
    "additionalProperties": False,
}


TASKS = [
    ("task-001", "hey it's Maya from Northwind - can you send the revised contract before Friday? kind of urgent", {"person_name": "Maya", "company": "Northwind", "date": "Friday", "requested_action": "send the revised contract", "urgency": "high"}),
    ("task-002", "Raj / Contoso asked if we can move the kickoff to 6/12. no rush, just confirm when you can", {"person_name": "Raj", "company": "Contoso", "date": "6/12", "requested_action": "confirm moving the kickoff", "urgency": "low"}),
    ("task-003", "Can someone follow up with Elena at Globex about the invoice next Tuesday?", {"person_name": "Elena", "company": "Globex", "date": "next Tuesday", "requested_action": "follow up about the invoice", "urgency": "medium"}),
    ("task-004", "Need approval from Sam. Company wasn't mentioned. Today if possible.", {"person_name": "Sam", "company": None, "date": "Today", "requested_action": "get approval", "urgency": "high"}),
    ("task-005", "FYI Omar from Initech wants the deck whenever it's ready", {"person_name": "Omar", "company": "Initech", "date": None, "requested_action": "send the deck", "urgency": "low"}),
    ("task-006", "pls book demo for Acme with Priya on Jan 8. important for renewal", {"person_name": "Priya", "company": "Acme", "date": "Jan 8", "requested_action": "book demo", "urgency": "high"}),
    ("task-007", "No named contact, but Umbrella asked for SOC2 docs by end of month", {"person_name": None, "company": "Umbrella", "date": "end of month", "requested_action": "send SOC2 docs", "urgency": "medium"}),
    ("task-008", "Theo at Hooli says the migration checklist can wait until Q3 planning", {"person_name": "Theo", "company": "Hooli", "date": "Q3 planning", "requested_action": "prepare migration checklist", "urgency": "low"}),
    ("task-009", "URGENT: Lina, Vehement Capital, needs outage summary tonight", {"person_name": "Lina", "company": "Vehement Capital", "date": "tonight", "requested_action": "send outage summary", "urgency": "high"}),
    ("task-010", "Could you ask Morgan whether the BetaCorp legal review is done?", {"person_name": "Morgan", "company": "BetaCorp", "date": None, "requested_action": "ask whether legal review is done", "urgency": "unknown"}),
]


ZERO_SHOT = """Extract the requested fields from the input. Return only valid JSON matching this schema:

{
  "person_name": "string|null",
  "company": "string|null",
  "date": "string|null",
  "requested_action": "string|null",
  "urgency": "low|medium|high|unknown"
}

Input:
{{input_text}}"""


FEW_SHOT = """Extract the requested fields from the input. Return only valid JSON matching this schema:

{
  "person_name": "string|null",
  "company": "string|null",
  "date": "string|null",
  "requested_action": "string|null",
  "urgency": "low|medium|high|unknown"
}

Examples:
Input: Zoe from Acme needs the renewal quote by tomorrow. urgent
Output: {"person_name":"Zoe","company":"Acme","date":"tomorrow","requested_action":"send the renewal quote","urgency":"high"}

Input: can you eventually check if the Hooli notes are ready?
Output: {"person_name":null,"company":"Hooli","date":null,"requested_action":"check if the notes are ready","urgency":"low"}

Input: Ben asked for followup but didn't say when or what company.
Output: {"person_name":"Ben","company":null,"date":null,"requested_action":"follow up","urgency":"unknown"}

Input:
{{input_text}}"""


def seed_database(db: Session) -> None:
    _seed_providers(db)
    _seed_tool_config(db)
    if db.query(models.TaskSet).first():
        db.commit()
        return

    ts = now_iso()
    task_set = models.TaskSet(
        id="taskset-messy-emails",
        name="Structured JSON Extraction: Messy Request Emails",
        description="Seed dataset for comparing zero-shot and few-shot structured extraction prompts.",
        task_category="structured_extraction",
        source_type="seed",
        version="1",
        hash=stable_hash(TASKS),
        created_at=ts,
    )
    db.add(task_set)
    for external_id, input_text, expected in TASKS:
        db.add(
            models.TaskItem(
                id=f"item-{external_id}",
                task_set_id=task_set.id,
                external_id=external_id,
                input_payload={"input_text": input_text},
                expected_output=expected,
                rubric_notes="Compare raw JSON against the expected structured extraction fields.",
                difficulty="medium",
                tags=["seed", "messy_email"],
                created_at=ts,
            )
        )

    research_case = models.ResearchCase(
        id="case-few-shot-json",
        title="Few-shot examples vs zero-shot instructions",
        research_question="Do few-shot examples improve structured JSON extraction quality compared with zero-shot prompting?",
        hypothesis="The few-shot variant will improve schema compliance and field accuracy on messy request emails.",
        motivation="Establish a reproducible local baseline before testing live providers.",
        status="active",
        conclusion_summary="Not yet concluded.",
        limitations="Seed data and mock provider are for MVP validation only.",
        created_at=ts,
        updated_at=ts,
    )
    db.add(research_case)
    experiment = models.Experiment(
        id="exp-few-shot-json",
        research_case_id=research_case.id,
        name="Messy request email extraction",
        design_type="few_shot_vs_zero_shot",
        hypothesis=research_case.hypothesis,
        status="draft",
        task_set_id=task_set.id,
        repeats_per_cell=1,
        budget_limit_usd=settings.default_budget_usd,
        estimated_cost_usd=0,
        actual_cost_usd=0,
        model_ids=["model-mock-json-extractor"],
        created_at=ts,
    )
    db.add(experiment)
    for variant in [
        ("variant-zero-shot", "zero_shot_baseline", "zero_shot", ZERO_SHOT, []),
        (
            "variant-few-shot",
            "few_shot_3_examples",
            "few_shot",
            FEW_SHOT,
            [
                {"input": "Zoe from Acme needs the renewal quote by tomorrow. urgent"},
                {"input": "can you eventually check if the Hooli notes are ready?"},
                {"input": "Ben asked for followup but didn't say when or what company."},
            ],
        ),
    ]:
        variant_payload = {
            "system_message": "You extract structured request data for a local research experiment.",
            "developer_message": "Return only JSON. Do not include prose or markdown.",
            "user_message_template": variant[3],
            "examples": variant[4],
            "output_schema": SCHEMA,
        }
        db.add(
            models.PromptVariant(
                id=variant[0],
                experiment_id=experiment.id,
                name=variant[1],
                technique_type=variant[2],
                system_message=variant_payload["system_message"],
                developer_message=variant_payload["developer_message"],
                user_message_template=variant_payload["user_message_template"],
                examples=variant_payload["examples"],
                output_schema=SCHEMA,
                notes="Seed prompt variant.",
                version="1",
                hash=stable_hash(variant_payload),
                parent_variant_id=None,
            )
        )
    db.commit()


def _seed_providers(db: Session) -> None:
    providers = [
        ("provider-mock", "Mock Provider", "mock", "", True, "Local deterministic mock provider. No external data transfer."),
        ("provider-openai", "OpenAI", "openai", "https://api.openai.com/v1", True, "External provider; prompts and outputs are sent to OpenAI only when live calls are enabled and selected."),
        ("provider-google", "Google", "google", "https://generativelanguage.googleapis.com", True, "External provider; prompts and outputs are sent to Google only when live calls are enabled and selected."),
        ("provider-anthropic", "Anthropic", "anthropic", "https://api.anthropic.com", True, "External provider; prompts and outputs are sent to Anthropic only when live calls are enabled and selected."),
        ("provider-xai", "xAI", "xai", "https://api.x.ai/v1", True, "External provider; prompts and outputs are sent to xAI only when live calls are enabled and selected."),
        ("provider-ollama", "Ollama", "ollama", "http://127.0.0.1:11434", False, "Local model server if installed and explicitly enabled."),
    ]
    for provider_id, name, adapter_type, base_url, enabled, privacy_notes in providers:
        provider = db.get(models.Provider, provider_id)
        if provider is None:
            db.add(models.Provider(id=provider_id, name=name, adapter_type=adapter_type, base_url=base_url, enabled=enabled, privacy_notes=privacy_notes))
        else:
            provider.name = name
            provider.adapter_type = adapter_type
            provider.base_url = base_url
            provider.enabled = enabled
            provider.privacy_notes = privacy_notes

    model_rows = [
        {
            "id": "model-mock-json-extractor",
            "provider_id": "provider-mock",
            "model_name": "mock-json-extractor",
            "display_name": "Mock JSON Extractor",
            "context_window_tokens": 8192,
            "supports_tools": True,
            "supports_json_schema": True,
            "supports_seed": True,
            "supports_logprobs": False,
            "supports_native_web_search": False,
            "supports_native_code_execution": False,
            "input_cost_per_million": 0.0,
            "output_cost_per_million": 0.0,
            "pricing_effective_date": "local",
            "enabled": True,
        },
        {
            "id": "model-ollama-local",
            "provider_id": "provider-ollama",
            "model_name": "OLLAMA_MODEL",
            "display_name": "Ollama local model placeholder",
            "context_window_tokens": 0,
            "supports_tools": False,
            "supports_json_schema": False,
            "supports_seed": False,
            "supports_logprobs": False,
            "supports_native_web_search": False,
            "supports_native_code_execution": False,
            "input_cost_per_million": None,
            "output_cost_per_million": None,
            "pricing_effective_date": "placeholder",
            "enabled": False,
        },
        *LIVE_MODEL_CATALOG,
    ]
    for row in model_rows:
        data = {key: value for key, value in row.items() if key != "parameters"}
        model = db.get(models.ModelConfig, row["id"])
        if model is None:
            db.add(models.ModelConfig(**data))
        else:
            for key, value in data.items():
                if key != "id":
                    setattr(model, key, value)
    for legacy_id in ["model-openai-configured", "model-google-configured", "model-anthropic-configured", "model-xai-configured"]:
        legacy = db.get(models.ModelConfig, legacy_id)
        if legacy is not None:
            legacy.enabled = False
            legacy.display_name = f"{legacy.display_name} (legacy placeholder)"


def _seed_tool_config(db: Session) -> None:
    if db.get(models.ToolConfig, "tool-no-tools") is None:
        payload = {
            "name": "no_tools",
            "allowed_tools": [],
            "provider_native": False,
            "network_access": "none",
            "filesystem_access": "none",
            "max_tool_calls": 0,
        }
        db.add(models.ToolConfig(id="tool-no-tools", hash=stable_hash(payload), **payload))
