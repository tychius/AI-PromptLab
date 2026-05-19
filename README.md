# AI PromptLab

Local-first research workbench for prompt and context engineering experiments.

The MVP focuses on one controlled experiment: comparing zero-shot and few-shot prompt variants for structured JSON extraction from messy request emails. It runs without live provider keys by using a deterministic mock provider.

## Architecture

- `apps/api`: FastAPI, Pydantic v2, SQLAlchemy, SQLite/WAL.
- `apps/web`: React, TypeScript, Vite.
- `data/exports`: generated JSONL, CSV, and Markdown reports.
- `data/artifacts`: local screenshots and UI reference artifacts.
- `docs/GOAL_CONTEXT_ENGINEERING_LAB.md`: source-of-truth MVP guide.
- `docs/PROGRESS_LOG.md`: checkpoint log.

## Local-First And Security Notes

- Backend binds to `127.0.0.1` by default.
- Mock provider works without API keys.
- OpenAI, Google, Anthropic, xAI, and Ollama are seeded as provider/model configuration rows, but live calls are disabled for MVP automation.
- API keys are read only from environment variables and are never stored in SQLite, logs, or exports.
- Do not commit `.env`.

## Setup

Install backend dependencies:

```bash
python -m pip install -e "apps/api[dev]"
```

Install frontend dependencies:

```bash
npm install
```

Optional local environment:

```bash
copy .env.example .env
```

## Run Backend

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --app-dir apps/api
```

Health check:

```bash
curl http://127.0.0.1:8001/health
```

The backend creates and seeds `data/promptlab.db` on startup.

The API uses port `8001` to avoid stale or unrelated local listeners on `8000`.

## Run Frontend

```bash
npm run dev:web
```

Open:

```text
http://127.0.0.1:5174
```

The frontend is pinned to port `5174` so it does not collide with other local Vite projects using the default `5173`.

## Tests

Backend:

```bash
npm run test:api
```

Frontend:

```bash
npm run test:web
```

All tests:

```bash
npm test
```

Backend tests use `data/promptlab_test.db` and do not require live provider keys.

## Mock Experiment Walkthrough

1. Start the backend.
2. Start the frontend.
3. Open the Dashboard.
4. Use Cases to create a research case.
5. Use Task Sets to import JSONL tasks or inspect the seeded task set.
6. Use Builder to create an experiment and create the run matrix.
7. Use Prompts to create two prompt variants.
8. Use Run mock from the top bar or Monitor screen.
9. Inspect aggregate metrics in Results.
10. Inspect exact rendered prompt payloads in Compare.
11. Inspect structured logs in Logs.
12. Generate JSONL, CSV, and Markdown artifacts in Export.

## Judge Evaluation

Use the Judge screen to select a model for pairwise evaluation. The evaluator compares successful runs with the same task item, model, and repetition, then stores rubric scores, preference, confidence, concise reasoning summary, latency, token usage, and estimated cost.

Default safe option:

```text
Mock JSON Extractor
```

Typical live judge option:

```text
Google Gemini 3.1 Pro Preview - thinking medium
```

Judge results are not ground truth. Treat them as one additional measurement alongside deterministic metrics and human review.

## Harder Task Sets

Additional stress-test tasks are available at:

```text
data/sample_task_sets/hard_role_context_tasks.jsonl
```

These include ambiguity, negation, stale dates, internal/external entity ambiguity, and conditional urgency cases for testing whether role prompts actually help.

## Exports

Generated exports are written to:

```text
data/exports
```

Supported:

- JSONL run export.
- CSV metric export.
- Markdown report.

## Provider Configuration

The seeded provider/model rows include:

- Mock Provider / Mock JSON Extractor.
- OpenAI GPT-5.5 with reasoning levels `none`, `low`, `medium`, `high`, and `xhigh`.
- Google Gemini 3.1 Pro Preview with thinking levels `low`, `medium`, and `high`.
- Google Gemini 3 Flash Preview with thinking levels `minimal`, `low`, `medium`, and `high`.
- Anthropic Claude Sonnet 4.6 with standard plus thinking budget variants.
- Anthropic Claude Opus 4.7 as the single Opus option.
- xAI Grok 4.3 with reasoning levels `none`, `low`, `medium`, and `high`.
- Ollama local model placeholder.

Live adapters are implemented for OpenAI, Google/Gemini, Anthropic, and xAI. Set keys in `.env` only; never paste them into committed files, logs, issue text, or database rows.

```bash
OPENAI_API_KEY=
GOOGLE_API_KEY=
GEMINI_API_KEY=
ANTHROPIC_API_KEY=
XAI_API_KEY=
PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS=false
```

Keep `PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS=false` for mock-only work. Change it to `true` only when you intentionally want selected live models to run and accept provider billing/data-transfer risk. The UI shows configured/missing key status but never displays key values.

Model IDs and pricing were checked against official provider docs on 2026-05-19:

- OpenAI models: <https://developers.openai.com/api/docs/models>
- OpenAI GPT-5.5 guide: <https://developers.openai.com/api/docs/guides/latest-model>
- Google Gemini 3 guide: <https://ai.google.dev/gemini-api/docs/gemini-3>
- Anthropic model overview: <https://platform.claude.com/docs/en/about-claude/models/overview>
- Anthropic model ID versioning: <https://platform.claude.com/docs/en/about-claude/models/model-ids-and-versions>
- xAI Grok 4.3: <https://docs.x.ai/developers/models/grok-4.3>
- xAI reasoning: <https://docs.x.ai/developers/model-capabilities/text/reasoning>

## Limitations

- Live provider calls are gated by `PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS`; automated tests still never call paid APIs.
- Job execution is synchronous for MVP.
- Alembic migration files are deferred; the local MVP creates tables at startup.
- Judge evaluator shape exists in the database model, but deterministic evaluation is the implemented MVP evaluator.
- No auth, team workspaces, cloud sync, or billing.
