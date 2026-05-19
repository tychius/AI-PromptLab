import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const bootstrap = {
  health: { status: "ok", database: "connected", local_only: true, provider_key_status: { openai: false }, live_provider_calls_allowed: false },
  research_cases: [
    {
      id: "case-1",
      title: "Few-shot vs zero-shot",
      research_question: "Do examples improve JSON extraction?",
      hypothesis: "Few-shot improves compliance.",
      motivation: "Research",
      status: "active",
      conclusion_summary: "",
      limitations: ""
    }
  ],
  task_sets: [
    {
      id: "taskset-1",
      name: "Structured JSON Extraction",
      description: "Seed",
      task_category: "structured_extraction",
      source_type: "seed",
      version: "1",
      hash: "hash",
      task_count: 10
    }
  ],
  experiments: [
    {
      id: "exp-1",
      research_case_id: "case-1",
      name: "Messy request email extraction",
      design_type: "few_shot_vs_zero_shot",
      hypothesis: "Few-shot improves compliance.",
      status: "draft",
      task_set_id: "taskset-1",
      repeats_per_cell: 1,
      budget_limit_usd: 5,
      estimated_cost_usd: 0,
      actual_cost_usd: 0,
      model_ids: ["model-mock-json-extractor"]
    }
  ],
  providers: [
    {
      id: "provider-mock",
      name: "Mock Provider",
      adapter_type: "mock",
      base_url: "",
      enabled: true,
      privacy_notes: "Local deterministic mock provider.",
      api_key_configured: true,
      configuration_status: "configured",
      live_calls_allowed: false
    },
    {
      id: "provider-openai",
      name: "OpenAI",
      adapter_type: "openai",
      base_url: "https://api.openai.com/v1",
      enabled: false,
      privacy_notes: "External provider.",
      api_key_configured: false,
      configuration_status: "missing",
      live_calls_allowed: false
    }
  ],
  models: [
    {
      id: "model-mock-json-extractor",
      provider_id: "provider-mock",
      model_name: "mock-json-extractor",
      display_name: "Mock JSON Extractor",
      context_window_tokens: 8192,
      supports_tools: true,
      supports_json_schema: true,
      supports_seed: true,
      input_cost_per_million: 0,
      output_cost_per_million: 0,
      pricing_effective_date: "local",
      enabled: true
    }
  ],
  default_research_case_id: "case-1",
  default_experiment_id: "exp-1"
};

const taskItems = [
  {
    id: "item-1",
    task_set_id: "taskset-1",
    external_id: "task-001",
    input_payload: { input_text: "Maya from Northwind needs the contract Friday" },
    expected_output: { person_name: "Maya", company: "Northwind", date: "Friday", requested_action: "send contract", urgency: "high" },
    rubric_notes: "score fields",
    difficulty: "medium",
    tags: ["seed"]
  }
];

const variants = [
  {
    id: "variant-a",
    experiment_id: "exp-1",
    name: "zero_shot_baseline",
    technique_type: "zero_shot",
    system_message: "extract",
    developer_message: "json",
    user_message_template: "{{input_text}}",
    examples: [],
    output_schema: {},
    notes: "",
    version: "1",
    hash: "abc1234567890"
  },
  {
    id: "variant-b",
    experiment_id: "exp-1",
    name: "few_shot_3_examples",
    technique_type: "few_shot",
    system_message: "extract",
    developer_message: "json",
    user_message_template: "examples {{input_text}}",
    examples: [],
    output_schema: {},
    notes: "",
    version: "1",
    hash: "def1234567890"
  }
];

const run = {
  id: "run-1",
  experiment_id: "exp-1",
  task_item_id: "item-1",
  prompt_variant_id: "variant-a",
  provider_id: "provider-mock",
  model_id: "model-mock-json-extractor",
  status: "succeeded",
  rendered_prompt_hash: "hash",
  request_payload: { hash: "hash", messages: [{ role: "user", content: "rendered" }] },
  response_payload: { mock: true },
  repetition_index: 0,
  latency_ms: 12,
  task_item: taskItems[0],
  prompt_variant: variants[0],
  model: bootstrap.models[0],
  output: { raw_text: "{\"person_name\":\"Maya\"}", parsed_json: { person_name: "Maya" }, refusal_detected: false },
  token_usage: { input_tokens: 10, output_tokens: 7, total_tokens: 17, estimated_cost_usd: 0 },
  evaluation: { id: "evalres-1", metrics: { overall_score: 1, valid_json: true, schema_compliant: true }, overall_score: 1 },
  error: null
};

const results = {
  experiment: bootstrap.experiments[0],
  summary: { total: 2, pending: 0, running: 0, succeeded: 2, failed: 0, canceled: 0, total_tokens: 34, cost_so_far: 0 },
  aggregate: { valid_json_rate: 1, schema_compliance_rate: 1, field_accuracy: 0.9, overall_score: 0.95 },
  by_variant: { "variant-a": { valid_json_rate: 1, schema_compliance_rate: 1, field_accuracy: 0.9, missing_field_count: 0, extra_field_count: 0 } },
  judge_summary: { judge_result_count: 1, average_overall_score: 0.9, average_confidence: 0.7, preference_counts: { A: 1, B: 0, tie: 0 }, estimated_cost_usd: 0, total_tokens: 20 },
  judge_results: [
    {
      id: "judge-1",
      evaluation_id: "eval-judge",
      run_id: null,
      compared_run_a_id: "run-1",
      compared_run_b_id: "run-2",
      judge_provider_id: "provider-mock",
      judge_model_id: "model-mock-json-extractor",
      blinded_labels: { A: "run-1", B: "run-2" },
      rubric_scores: { correctness: 0.9, completeness: 0.9, format_compliance: 1, ambiguity_handling: 0.8, conciseness: 1 },
      overall_score: 0.9,
      preference: "A",
      confidence: 0.7,
      reasoning_summary: "Mock judge prefers A.",
      latency_ms: 1,
      token_usage: { input_tokens: 10, output_tokens: 10, total_tokens: 20, estimated_cost_usd: 0 },
      judge_model: bootstrap.models[0]
    }
  ],
  runs: [run],
  comparisons: [{ task_item_id: "item-1", task_input: taskItems[0].input_payload, left: run, right: { ...run, id: "run-2", prompt_variant: variants[1], prompt_variant_id: "variant-b" }, judge_result: null }]
};

function setupFetch() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    if (url.endsWith("/bootstrap")) return jsonResponse(bootstrap);
    if (url.endsWith("/task-sets/taskset-1/items")) return jsonResponse(taskItems);
    if (url.endsWith("/experiments/exp-1/prompt-variants")) return jsonResponse(method === "POST" ? variants[0] : variants);
    if (url.endsWith("/experiments/exp-1/results")) return jsonResponse(results);
    if (url.endsWith("/experiments/exp-1/evaluate")) return jsonResponse({ judged: 1, skipped: 0, failed: 0, summary: results.judge_summary });
    if (url.endsWith("/experiments/exp-1/logs")) return jsonResponse([{ id: "log-1", entity_type: "run", entity_id: "run-1", level: "info", message: "Mock run succeeded.", metadata: {}, created_at: "now" }]);
    if (url.endsWith("/artifacts")) return jsonResponse([{ id: "artifact-1", artifact_type: "jsonl", path: "data/exports/exp-1.jsonl", size_bytes: 100, created_at: "now" }]);
    if (url.endsWith("/research-cases") && method === "POST") return jsonResponse({ ...bootstrap.research_cases[0], id: "case-new" });
    if (url.includes("/create-run-matrix")) return jsonResponse({ created: 2, skipped: 0, total_runs: 2 });
    if (url.endsWith("/experiments/exp-1/run")) return jsonResponse({ attempted: 2, completed: 2, failed: 0, remaining: 0 });
    if (url.includes("/export/")) return jsonResponse({ id: "artifact-new", artifact_type: "jsonl", path: "data/exports/file", size_bytes: 10, created_at: "now" });
    if (url.endsWith("/experiments")) return jsonResponse(bootstrap.experiments[0]);
    if (url.endsWith("/task-sets/import")) return jsonResponse({ task_set: bootstrap.task_sets[0], imported_items: 1 });
    return jsonResponse({});
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
}

describe("App", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setupFetch();
  });

  it("renders dashboard and core research screens from the backend", async () => {
    render(<App />);
    expect((await screen.findAllByRole("heading", { name: /messy request email extraction/i })).length).toBeGreaterThan(0);

    await userEvent.click(screen.getByRole("button", { name: /builder/i }));
    expect(screen.getByRole("heading", { name: /create experiment/i })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /prompts/i }));
    expect(screen.getByRole("heading", { name: /create controlled variant/i })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /monitor/i }));
    expect(screen.getByRole("heading", { name: /100% complete/i })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /compare/i }));
    expect(screen.getAllByText(/rendered prompt and metadata/i).length).toBeGreaterThan(0);

    await userEvent.click(screen.getByRole("button", { name: /judge/i }));
    expect(screen.getByRole("heading", { name: /pairwise output judging/i })).toBeInTheDocument();
  });

  it("creates a research case and triggers matrix/run/export actions", async () => {
    const fetchMock = setupFetch();
    render(<App />);
    await screen.findByText(/Backend connected/i);

    await userEvent.click(screen.getByRole("button", { name: /cases/i }));
    fireEvent.submit(screen.getByRole("button", { name: /create case/i }).closest("form")!);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/research-cases"), expect.objectContaining({ method: "POST" })));

    await userEvent.click(screen.getByRole("button", { name: /builder/i }));
    await userEvent.click(screen.getByRole("button", { name: /create run matrix/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/create-run-matrix"), expect.anything()));

    await userEvent.click(screen.getByRole("button", { name: /export/i }));
    await userEvent.click(screen.getByRole("button", { name: /jsonl run export/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/export/jsonl"), expect.anything()));

    await userEvent.click(screen.getByRole("button", { name: /judge/i }));
    await userEvent.click(screen.getByRole("button", { name: /run judge evaluator/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/evaluate"), expect.objectContaining({ method: "POST" })));
  });
});
