# Goal Implementation Guide: Local-First Prompt and Context Engineering Experiment Platform

## Mission

Build a local-first research workbench for reproducible prompt and context engineering experiments.

The MVP must answer questions such as:

> Do few-shot examples improve structured output quality compared with zero-shot prompting?

This is not a public SaaS product. It is a robust local experiment platform that can later become production-grade.

## Non-Negotiable Principles

1. Local-first by default.
2. No live paid model calls unless explicitly approved by the user.
3. Mock providers must work before real providers.
4. Exact prompt, model, parameter, output, evaluation, and metadata capture is core functionality.
5. Model-judge results are not ground truth.
6. Use deterministic evaluators wherever possible.
7. Do not overbuild production SaaS features during MVP.
8. Keep the UI dark, restrained, readable, research-oriented, and not glossy.
9. Never store API keys in the database.
10. Never log secrets.
11. Do not collect, observe, save, or automate user credentials.
12. If browser login is needed for image generation, pause and let the human log in manually.

## Technical Defaults

- Frontend: React, TypeScript, Vite.
- Backend: Python, FastAPI, Pydantic v2, SQLAlchemy, SQLite with WAL mode.
- Job execution: SQLite-backed run records and synchronous mock execution for MVP.
- Provider layer: mock provider first; OpenAI, Google, Anthropic, xAI, and Ollama adapters/status stubs must not block local use.
- Testing: pytest for backend, Vitest for frontend, Playwright for E2E when practical.
- Exports: JSONL run export, CSV metric export, Markdown report export.

## Repository Layout

```text
.
├── apps/
│   ├── web/
│   └── api/
├── docs/
├── data/
│   ├── exports/
│   ├── artifacts/
│   └── sample_task_sets/
├── scripts/
├── tests/
├── .env.example
├── README.md
└── AGENTS.md
```

## MVP Scope

Build the first working version that supports:

- Research case creation.
- Experiment creation.
- Task set creation and JSON/JSONL import.
- Prompt variants.
- Model/provider selection.
- Mock provider execution.
- Optional real provider adapter stubs behind explicit approval.
- Run matrix expansion.
- Run execution.
- Output capture.
- Exact rendered prompt capture.
- Token/cost/latency metadata capture where available or placeholder.
- Deterministic JSON/schema evaluation.
- Basic model-judge evaluator structure using mock provider by default.
- Side-by-side output comparison.
- Results dashboard.
- Logs.
- Failed-run rerun.
- Export to Markdown, CSV, and JSONL.

Do not build public auth, cloud deployment, multi-user workspaces, billing, fine-tuning, production monitoring, or PDF export.

## Core Domain Concepts

Implement these concepts in the backend and expose them through the UI where needed for MVP:

- Research Case: title, research question, hypothesis, motivation, status, conclusion, limitations.
- Experiment: research case, design type, task set, repeats per cell, budget, status, timestamps.
- Task Set and Task Item: structured extraction tasks, expected output, rubric notes, difficulty, tags.
- Prompt Variant: system/developer/user template, examples, output schema, technique type, hash.
- Provider and Model: mock plus OpenAI, Google, Anthropic, xAI, and Ollama status/config rows.
- Tool Configuration: MVP default is `no_tools`.
- Run: one task item × prompt variant × model × tool config × repetition.
- Output: raw text, parsed JSON, finish reason, refusal flag, output hash.
- Evaluation: deterministic, judge, pairwise, human, aggregate shapes; MVP implements deterministic and mock judge structure.
- Token Usage, Error, Log, and Artifact records.

## Required API Endpoints

Implement the local backend with these endpoint groups:

- `GET /health`
- Research cases: `POST/GET /research-cases`, `GET/PATCH/DELETE /research-cases/{id}`
- Task sets: `POST/GET /task-sets`, `GET /task-sets/{id}`, `POST /task-sets/{id}/items`, `POST /task-sets/import`, `GET /task-sets/{id}/items`
- Experiments: `POST/GET /experiments`, `GET/PATCH /experiments/{id}`, `POST /experiments/{id}/validate`, `POST /experiments/{id}/estimate-cost`, `POST /experiments/{id}/create-run-matrix`, `POST /experiments/{id}/run-smoke`, `POST /experiments/{id}/run`, `POST /experiments/{id}/pause`, `POST /experiments/{id}/resume`, `POST /experiments/{id}/cancel`, `GET /experiments/{id}/status`, `GET /experiments/{id}/results`
- Prompt variants: `POST/GET /experiments/{id}/prompt-variants`, `GET/PATCH /prompt-variants/{id}`, `POST /prompt-variants/{id}/render-preview`
- Providers/models: `GET/POST /providers`, `PATCH /providers/{id}`, `GET/POST /models`, `PATCH /models/{id}`
- Runs: `GET /runs`, `GET /runs/{id}`, `GET /experiments/{id}/runs`, `POST /runs/{id}/rerun`, `POST /experiments/{id}/rerun-failed`
- Evaluations: `POST/GET /experiments/{id}/evaluations`, `POST /experiments/{id}/evaluate`, `GET /runs/{id}/evaluations`
- Logs: `GET /logs`, `GET /experiments/{id}/logs`, `GET /runs/{id}/logs`
- Exports: `POST /experiments/{id}/export/jsonl`, `POST /experiments/{id}/export/csv`, `POST /experiments/{id}/export/markdown`, `GET /artifacts`, `GET /artifacts/{id}`

## Prompt Rendering

The renderer must safely replace template variables, preserve exact system/developer/user messages, store the rendered payload, hash the rendered prompt with stable JSON serialization, and fail clearly if required variables are missing.

## Run Matrix

Generate runs from:

```text
tasks × prompt_variants × models × tool_configs × repeats
```

Do not create duplicate runs unless explicitly requested.

## Mock Provider

The mock provider is mandatory and must support deterministic JSON output, invalid JSON mode, latency simulation, token usage simulation, error simulation, and refusal simulation.

## Deterministic Evaluators

Required metrics:

- `valid_json`
- `schema_compliant`
- `required_fields_present`
- `hallucinated_extra_fields`
- `field_exact_match_accuracy`
- `missing_field_count`
- `extra_field_count`

Use this MVP schema:

```json
{
  "person_name": "string|null",
  "company": "string|null",
  "date": "string|null",
  "requested_action": "string|null",
  "urgency": "low|medium|high|unknown"
}
```

Do not silently repair invalid JSON and score it as valid.

## Seed Data

Seed a sample task set named `Structured JSON Extraction: Messy Request Emails` with at least 10 tasks, preferably 25 if quick.

Seed two prompt variants:

- `zero_shot_baseline`
- `few_shot_3_examples`

Both must use the same output schema.

## Provider Safety

- Use `.env` for local development.
- Include `.env.example`.
- Never commit `.env`.
- Never store API keys in the database.
- Never display full keys in UI.
- Never log keys.
- Settings should show only configured/missing status.
- External provider calls must require explicit approval and are not required for MVP tests.

## UI Direction

Keep the UI near-black, restrained, research-oriented, dense but readable, and serious. Avoid glossy SaaS gradients, neon colors, playful gamification, heavy shadows, and overly rounded bubbly cards.

Suggested tokens:

```css
--background: #0b0b0a;
--panel: #141412;
--panel-elevated: #1a1916;
--border: #2a2925;
--border-soft: #1f1e1a;
--text: #e8e4d8;
--muted: #9c978a;
--muted-2: #716d63;
--accent: #7f8fb3;
--accent-2: #8a9a7b;
--warning: #c7a15a;
--danger: #b86b63;
--success: #7f9a7b;
```

## UI Image Generation Checkpoint

Before final frontend polish:

1. Create `docs/UI_REFERENCES.md`.
2. Generate UI references if image-generation tooling is available.
3. Save references under `data/artifacts/ui-references/`.
4. Use the references to refine the real React UI.
5. Continue with text wireframes if image generation is unavailable.

## Required Tests

Backend tests must cover research case CRUD, task set import, prompt rendering, prompt hashing, run matrix expansion, mock provider success/invalid JSON/error, deterministic evaluation, cost estimation, JSONL export, CSV export, and Markdown export.

Frontend tests must cover dashboard render, create research case form, experiment builder render, prompt editor render, run monitor render, output comparison render, and results dashboard render.

Automated tests must not require OpenAI, Anthropic, Google, xAI, or other live provider keys.

## Implementation Checkpoints

1. Repo and tooling.
2. Database and domain models.
3. Backend CRUD APIs.
4. Prompt rendering and run matrix.
5. Mock provider and runner.
6. Deterministic evaluators.
7. Export system.
8. Frontend core screens.
9. UI image generation and visual conversion.
10. Optional real provider stubs.
11. Final MVP acceptance.

## MVP Acceptance Criteria

The MVP is done when all of the following are true:

1. App runs locally on Windows-compatible tooling.
2. Backend starts without live provider keys.
3. Frontend starts and connects to backend.
4. User can create a research case.
5. User can create or import a task set.
6. User can create an experiment.
7. User can create two prompt variants.
8. User can create a run matrix.
9. User can run the experiment with mock provider.
10. Outputs are stored.
11. Exact rendered prompts are stored or inspectable.
12. Token/cost/latency placeholders or values are stored.
13. Deterministic structured-output evaluation runs.
14. Aggregate results are displayed.
15. Side-by-side output comparison works.
16. Logs are visible.
17. Failed runs can be rerun.
18. JSONL export works.
19. CSV export works.
20. Markdown report export works.
21. API keys are not stored in the database.
22. No tests require live paid API calls.
23. UI follows the dark, restrained research style.
24. `docs/PROGRESS_LOG.md` explains completed checkpoints and remaining limitations.
25. README explains how to run backend, frontend, tests, and mock experiment.
