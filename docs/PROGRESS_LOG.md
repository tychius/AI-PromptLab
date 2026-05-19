# Progress Log

## 2026-05-19 - Corrected Goal Intake

- User clarified the original acceptance criteria require a real local backend, SQLite persistence, provider/model configuration status, run matrix creation, deterministic evaluation, logs, reruns, and JSONL/CSV/Markdown exports.
- Previous implementation was a single frontend local-storage mock workbench and does not satisfy the corrected source-of-truth acceptance criteria.
- Replaced `docs/GOAL_CONTEXT_ENGINEERING_LAB.md` with the corrected MVP guide.
- Stopped the old root Vite dev server and moved the existing frontend into `apps/web` as a visual baseline to preserve the preferred UI direction.

Next checkpoint: repo/tooling structure with FastAPI backend scaffold, frontend workspace commands, `.env.example`, `AGENTS.md`, and runnable tests.

## 2026-05-19 - Checkpoint 1: Repo, Tooling, Backend Core

- Created the requested `apps/web` and `apps/api` structure.
- Added root workspace scripts plus `.env.example`, `AGENTS.md`, data artifact/export folders, and repo ignore rules.
- Implemented FastAPI backend with SQLite/WAL, SQLAlchemy models, seed data, provider/model/tool config rows, and endpoint groups for health, research cases, task sets, experiments, prompt variants, providers/models, runs, evaluations, logs, exports, and artifacts.
- Seeded mock plus OpenAI, Google, Anthropic, xAI, and Ollama provider/model configuration placeholders. API key status is read from environment only and not persisted.
- Added deterministic prompt rendering, stable prompt hashing, run matrix expansion, mock provider execution, token/cost/latency capture, structured-output evaluation, logs, rerun endpoints, and JSONL/CSV/Markdown export artifacts.
- Added backend acceptance-path pytest coverage for CRUD, import, rendering/hash stability, matrix count, mock success, invalid JSON, mock errors, rerun, cost estimate, and all exports.
- Verification: `python -m compileall apps\api\app` passed; `python -m pytest apps\api\app\tests -q` passed with 7 tests.

Next checkpoint: frontend connected to the local backend with the dark restrained research UI.

## 2026-05-19 - Checkpoint 2: Backend-Connected Frontend

- Replaced the obsolete browser-local mock engine with a backend-connected React UI.
- Preserved the workbench layout direction but converted the visual language to the required near-black restrained research style.
- Added screens/tabs for dashboard, research cases, experiment builder, task sets, prompt variants, models, run monitor, side-by-side comparison, results dashboard, logs, exports, and settings.
- UI now calls the local FastAPI backend for bootstrap data, research case creation, task imports, experiment creation, prompt variants, run matrix creation, mock experiment execution, failed-run rerun, logs, results, and exports.
- Added frontend tests with mocked API responses for page rendering, research case creation, matrix creation, and JSONL export action.
- Verification: `npm run test:web` passed with 2 tests; `npm run build:web` passed.

Next checkpoint: UI reference generation, screenshot verification, and final README/acceptance validation.

## 2026-05-19 - Checkpoint 3: UI References And Browser Smoke

- Generated a dark near-black research workbench UI reference with image-generation tooling.
- Saved the reference image at `data/artifacts/ui-references/dark-workbench-reference.png`.
- Replaced the earlier light UI reference doc with `docs/UI_REFERENCES.md`.
- Ran a real Playwright smoke flow against local FastAPI and Vite servers:
  - created a research case
  - imported a task set
  - created an experiment
  - created two prompt variants
  - created a run matrix
  - ran the mock provider
  - inspected results, side-by-side comparison, and logs
  - exported JSONL, CSV, and Markdown artifacts
- Smoke screenshot saved to ignored local artifact path `artifacts/e2e-mvp.png`.

## 2026-05-19 - Checkpoint 4: Final Acceptance

- Updated README with backend, frontend, tests, mock walkthrough, provider notes, export paths, security notes, and limitations.
- Moved backend tests to `data/promptlab_test.db` so tests do not wipe the local app database.
- Final verification:
  - `npm test` passed: 2 frontend tests and 7 backend tests.
  - `npm run build:web` passed.
  - `npm audit --omit=dev` found 0 production vulnerabilities.
  - Local backend health check returned 200.
  - Local frontend returned 200.
- MVP acceptance criteria pass for the local mock-provider scope.

Remaining limitations:

- Live OpenAI, Google, Anthropic, and xAI calls are not implemented in the default flow; provider/model rows and environment-key status are present for the next phase.
- Alembic migration files are deferred; the MVP creates tables at startup.
- Job execution is synchronous for MVP rather than a separate worker.
- Judge evaluator schema is modeled, but deterministic structured-output evaluation is the implemented evaluator.

## 2026-05-19 - Follow-Up: Frontend Port

- User noted they usually run another project on Vite's default `localhost:5173`.
- Pinned the PromptLab frontend dev server to `127.0.0.1:5174` with `strictPort` enabled.
- Updated README and AGENTS.md to document the local port convention.

## 2026-05-19 - Follow-Up: Live Provider Adapters

- User clarified that live model execution is core functionality, not just provider placeholders.
- Added real backend adapter code paths for OpenAI Responses API, Google Gemini generateContent, Anthropic Messages API, and xAI Responses API.
- Added model picker rows for:
  - OpenAI GPT-5.5 with reasoning `none`, `low`, `medium`, `high`, `xhigh`.
  - Google Gemini 3.1 Pro Preview with thinking `low`, `medium`, `high`.
  - Google Gemini 3 Flash Preview with thinking `minimal`, `low`, `medium`, `high`.
  - Anthropic Claude Sonnet 4.6 standard plus thinking budget variants.
  - Anthropic Claude Opus 4.7.
  - xAI Grok 4.3 with reasoning `none`, `low`, `medium`, `high`.
- Kept live calls behind `PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS=true` so tests and accidental runs do not create paid calls.
- API keys are still environment-only and are not persisted to SQLite, request payloads, exports, or logs.
- Updated frontend model picker, README, AGENTS.md, `.env.example`, CORS for port `5174`, and secret-redaction patterns.
- Verification:
  - `python -m compileall apps\api\app` passed.
  - `npm test` passed: 2 frontend tests and 8 backend tests.
  - `npm run build:web` passed.
  - Local API and frontend restarted successfully.
  - Browser smoke confirmed the model picker displays GPT-5.5, Gemini 3.1 Pro, Sonnet 4.6, and Grok 4.3 rows.

## 2026-05-19 - Follow-Up: Local Live-Key Runtime

- User provided live provider keys for local use and confirmed they want this machine configured.
- Wrote keys only to local `.env`; `.env` remains gitignored and key values are not committed.
- Changed the active backend port to `8001` because an old/stale local listener continued serving on `8000`.
- Updated frontend API default, README, and AGENTS.md to use `http://127.0.0.1:8001`.
- Added explicit dotenv loading from repo root and test isolation via `PROMPTLAB_SKIP_DOTENV` so automated tests do not read live keys or make paid calls.

## 2026-05-19 - Follow-Up: Judge Evaluator And Hard Tasks

- Implemented pairwise judge evaluation as a backend service using the existing `JudgeResult` and `TokenUsage` tables.
- Judge evaluation now:
  - groups comparable successful runs by task item, model, and repetition
  - blinds outputs as A/B
  - uses a selected judge model
  - requests strict JSON rubric output
  - parses and validates judge JSON
  - stores rubric scores, overall score, preference, confidence, concise reasoning summary, raw judge response metadata, latency, token usage, reasoning tokens, and estimated cost
  - prevents duplicate judge rows for the same evaluation/model/run pair
- Added API support:
  - `POST /experiments/{id}/evaluate` with `evaluation_type=judge`
  - `GET /experiments/{id}/judge-results`
  - `GET /runs/{id}/judge-results`
  - judge summaries embedded in experiment results and run summaries
- Added a frontend Judge tab with model selector, max-pair limit, run button, judge summary metrics, and recent judge decisions.
- Added judge results into side-by-side comparison context and exports.
- Added `data/sample_task_sets/hard_role_context_tasks.jsonl` for harder role-context stress testing.
- Fixed cost estimate reporting so `run_count` includes selected model count.
- Live validation:
  - Ran Gemini 3.1 Pro Preview thinking medium as judge on one role-vs-no-role pair.
  - Stored one judge result with preference `tie`, confidence `1.0`, total judge tokens `1336`, estimated judge cost `$0.003632`.
- Verification:
  - `python -m compileall apps\api\app` passed.
  - `npm test` passed: 2 frontend tests and 8 backend tests.
  - `npm run build:web` passed.
  - Browser smoke confirmed the Judge tab and Gemini judge model selector render.
