from __future__ import annotations

import json
import os
from pathlib import Path

os.environ["PROMPTLAB_SKIP_DOTENV"] = "true"
os.environ["PROMPTLAB_DATABASE_URL"] = "sqlite:///./data/promptlab_test.db"
os.environ["PROMPTLAB_EXPORT_DIR"] = "./data/test_exports"
os.environ["PROMPTLAB_ARTIFACT_DIR"] = "./data/test_artifacts"
os.environ["PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS"] = "false"

import pytest
from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, engine
from app.main import app
from app.seed import SCHEMA, seed_database


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    yield


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_health_and_seeded_provider_status(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"

    providers = client.get("/providers").json()
    provider_names = {provider["name"] for provider in providers}
    assert {"Mock Provider", "OpenAI", "Google", "Anthropic", "xAI"}.issubset(provider_names)
    assert next(provider for provider in providers if provider["adapter_type"] == "openai")["configuration_status"] in {"missing", "configured"}
    models = client.get("/models").json()
    model_names = {model["model_name"] for model in models}
    assert {"gpt-5.5", "gemini-3.1-pro-preview", "gemini-3-flash-preview", "claude-sonnet-4-6", "grok-4.3"}.issubset(model_names)


def test_research_case_crud(client: TestClient):
    created = client.post(
        "/research-cases",
        json={
            "title": "New case",
            "research_question": "Does structure improve extraction?",
            "hypothesis": "Structured prompts improve JSON compliance.",
        },
    ).json()
    assert created["id"].startswith("case-")

    patched = client.patch(f"/research-cases/{created['id']}", json={"status": "active"}).json()
    assert patched["status"] == "active"

    listed = client.get("/research-cases").json()
    assert any(item["id"] == created["id"] for item in listed)

    deleted = client.delete(f"/research-cases/{created['id']}").json()
    assert deleted["deleted"] is True


def test_task_set_import(client: TestClient):
    content = "\n".join(
        [
            json.dumps(
                {
                    "external_id": "import-1",
                    "input_payload": {"input_text": "Alice from Acme needs a quote today"},
                    "expected_output": {
                        "person_name": "Alice",
                        "company": "Acme",
                        "date": "today",
                        "requested_action": "send a quote",
                        "urgency": "medium",
                    },
                }
            )
        ]
    )
    response = client.post("/task-sets/import", json={"name": "Imported Tasks", "content": content, "format": "jsonl"})
    assert response.status_code == 200
    assert response.json()["imported_items"] == 1
    items = client.get(f"/task-sets/{response.json()['task_set']['id']}/items").json()
    assert items[0]["external_id"] == "import-1"


def test_prompt_rendering_and_hash_stability(client: TestClient):
    bootstrap = client.get("/bootstrap").json()
    experiment_id = bootstrap["default_experiment_id"]
    variant = client.get(f"/experiments/{experiment_id}/prompt-variants").json()[0]
    task = client.get("/task-sets/taskset-messy-emails/items").json()[0]

    first = client.post(f"/prompt-variants/{variant['id']}/render-preview", json={"task_item_id": task["id"]}).json()
    second = client.post(f"/prompt-variants/{variant['id']}/render-preview", json={"task_item_id": task["id"]}).json()

    assert first["hash"] == second["hash"]
    assert task["input_payload"]["input_text"] in first["messages"][2]["content"]


def test_run_matrix_mock_run_evaluation_and_results(client: TestClient):
    experiment_id = client.get("/bootstrap").json()["default_experiment_id"]

    estimate = client.post(f"/experiments/{experiment_id}/estimate-cost").json()
    assert estimate["run_count"] == 20

    matrix = client.post(f"/experiments/{experiment_id}/create-run-matrix").json()
    assert matrix["created"] == 20

    run_result = client.post(f"/experiments/{experiment_id}/run").json()
    assert run_result["completed"] == 20
    assert run_result["failed"] == 0

    results = client.get(f"/experiments/{experiment_id}/results").json()
    assert results["summary"]["succeeded"] == 20
    assert results["aggregate"]["valid_json_rate"] == 1
    assert results["comparisons"]

    run = results["runs"][0]
    assert run["request_payload"]["hash"] == run["rendered_prompt_hash"]
    assert run["token_usage"]["total_tokens"] > 0
    assert run["latency_ms"] is not None

    judge = client.post(
        f"/experiments/{experiment_id}/evaluate",
        json={"evaluation_type": "judge", "judge_model_id": "model-mock-json-extractor", "max_pairs": 2},
    ).json()
    assert judge["judged"] == 2
    judged_results = client.get(f"/experiments/{experiment_id}/judge-results").json()
    assert len(judged_results) == 2
    assert judged_results[0]["preference"] in {"A", "B", "tie"}
    refreshed = client.get(f"/experiments/{experiment_id}/results").json()
    assert refreshed["judge_summary"]["judge_result_count"] == 2
    assert refreshed["comparisons"][0]["judge_result"] is not None


def test_invalid_json_and_mock_error_are_stored_and_rerunnable(client: TestClient):
    case_id = client.get("/bootstrap").json()["default_research_case_id"]
    task_set = client.post("/task-sets", json={"name": "Failure Modes"}).json()
    for external_id, text in [("bad-json", "MOCK_INVALID_JSON"), ("provider-error", "MOCK_ERROR")]:
        client.post(
            f"/task-sets/{task_set['id']}/items",
            json={
                "external_id": external_id,
                "input_payload": {"input_text": text},
                "expected_output": {
                    "person_name": None,
                    "company": None,
                    "date": None,
                    "requested_action": None,
                    "urgency": "unknown",
                },
            },
        )
    experiment = client.post(
        "/experiments",
        json={
            "research_case_id": case_id,
            "name": "Failure behavior",
            "task_set_id": task_set["id"],
            "model_ids": ["model-mock-json-extractor"],
        },
    ).json()
    variant = client.post(
        f"/experiments/{experiment['id']}/prompt-variants",
        json={
            "name": "failure_prompt",
            "technique_type": "zero_shot",
            "system_message": "Extract data.",
            "developer_message": "Return JSON.",
            "user_message_template": "{{input_text}}",
            "output_schema": SCHEMA,
        },
    ).json()
    assert variant["hash"]

    client.post(f"/experiments/{experiment['id']}/create-run-matrix")
    run_result = client.post(f"/experiments/{experiment['id']}/run").json()
    assert run_result["completed"] == 1
    assert run_result["failed"] == 1

    results = client.get(f"/experiments/{experiment['id']}/results").json()
    invalid = next(run for run in results["runs"] if run["status"] == "succeeded")
    assert invalid["evaluation"]["metrics"]["valid_json"] is False
    failed = next(run for run in results["runs"] if run["status"] == "failed")
    assert failed["error"]["message"]

    rerun = client.post(f"/runs/{failed['id']}/rerun").json()
    assert rerun["rerun"] is True
    assert rerun["run"]["status"] == "failed"


def test_live_provider_run_is_blocked_without_explicit_gate(client: TestClient):
    case_id = client.get("/bootstrap").json()["default_research_case_id"]
    task_set = client.post("/task-sets", json={"name": "Live Blocked"}).json()
    client.post(
        f"/task-sets/{task_set['id']}/items",
        json={
            "external_id": "live-1",
            "input_payload": {"input_text": "Ari from Delta needs the status by Friday"},
            "expected_output": {
                "person_name": "Ari",
                "company": "Delta",
                "date": "Friday",
                "requested_action": "send the status",
                "urgency": "medium",
            },
        },
    )
    experiment = client.post(
        "/experiments",
        json={
            "research_case_id": case_id,
            "name": "Live provider blocked",
            "task_set_id": task_set["id"],
            "model_ids": ["model-openai-gpt-55-low"],
        },
    ).json()
    client.post(
        f"/experiments/{experiment['id']}/prompt-variants",
        json={
            "name": "zero",
            "technique_type": "zero_shot",
            "system_message": "Extract data.",
            "developer_message": "Return JSON.",
            "user_message_template": "{{input_text}}",
            "output_schema": SCHEMA,
        },
    )
    client.post(f"/experiments/{experiment['id']}/create-run-matrix")
    run_result = client.post(f"/experiments/{experiment['id']}/run").json()
    assert run_result["completed"] == 0
    assert run_result["failed"] == 1
    failed = client.get(f"/experiments/{experiment['id']}/runs").json()[0]
    assert failed["error"]["error_type"] == "LiveProviderConfigurationError"
    assert "PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS" in failed["error"]["message"]


def test_exports_create_jsonl_csv_and_markdown(client: TestClient):
    experiment_id = client.get("/bootstrap").json()["default_experiment_id"]
    client.post(f"/experiments/{experiment_id}/create-run-matrix")
    client.post(f"/experiments/{experiment_id}/run")

    jsonl = client.post(f"/experiments/{experiment_id}/export/jsonl").json()
    csv = client.post(f"/experiments/{experiment_id}/export/csv").json()
    md = client.post(f"/experiments/{experiment_id}/export/markdown").json()

    for artifact in [jsonl, csv, md]:
        path = Path(artifact["path"])
        assert path.exists()
        assert artifact["size_bytes"] > 0

    assert "rendered_prompt_hash" in Path(jsonl["path"]).read_text(encoding="utf-8")
    assert "field_accuracy" in Path(csv["path"]).read_text(encoding="utf-8")
    assert "Caveats" in Path(md["path"]).read_text(encoding="utf-8")
