# Agent Instructions

## Project

This repo is a local-first research platform for prompt and context engineering experiments.

## Priorities

1. Reproducibility.
2. Local-first execution.
3. Mock-provider functionality before live-provider functionality.
4. Secure API-key handling.
5. Clear experiment metadata.
6. Deterministic evaluators before subjective judges.
7. Simple, readable UI.
8. Tests before polish.

## Do Not

- Do not run live paid LLM calls without explicit user approval.
- Do not store API keys in the database.
- Do not commit `.env`.
- Do not log secrets.
- Do not paste user-provided API keys into commands, logs, fixtures, docs, or patches.
- Do not implement cloud auth or multi-user SaaS features during MVP.
- Do not silently repair invalid JSON and score it as valid.
- Do not claim statistical certainty from tiny samples.
- Do not automate user credential entry for ChatGPT or any third-party service.

## Required Validation

- Run backend tests.
- Run frontend tests.
- Run a mock experiment.
- Confirm exports work.
- Confirm app starts locally.
- Confirm README commands are accurate.
- Update `docs/PROGRESS_LOG.md`.

## Local Ports

- Backend: `http://127.0.0.1:8001`.
- Frontend dev server: `http://127.0.0.1:5174`.
- Keep `5173` free for the user's other local Vite project.

## Live Providers

- Live adapters exist for OpenAI, Google/Gemini, Anthropic, and xAI.
- Keys must come from `.env` or process environment only.
- Live calls require `PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS=true`; tests must keep this disabled.
- Default live model rows include GPT-5.5 reasoning levels, Gemini 3.1 Pro / Gemini 3 Flash thinking levels, Claude Sonnet 4.6 thinking variants, Claude Opus 4.7, and Grok 4.3 reasoning levels.

## UI Direction

Use a near-black, restrained research interface. Avoid glossy SaaS gradients, neon colors, playful styling, excessive animation, and bloated dashboards.
