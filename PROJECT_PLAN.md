# CodeLens AI — Project Plan

## Roadmap

| Phase | Scope & Done When | Status |
|---|---|---|
| P0 | Housekeeping (repo cleanup, pytest config, README sync) — **Done when**: `pytest tests` green on `main` | done |
| P1 | Generation reliability + gate check (timeouts, retries, startup checks, configurable threshold, input & token limits) — **Done when**: fake-client tests pass; `pytest` green | in progress |
| P2 | Evaluation harness + baseline (`eval/questions.jsonl`, `eval/run_eval.py`, `eval/results/baseline.md`, metric unit tests) — **Done when**: one command reproduces baseline table | todo |
| P3 | Multi-language code-aware chunking (tree-sitter AST, Markdown/RST headings, line fallback, payload/header, skip rules, `chunker_version` bump) — **Done when**: every listed language has a passing test + before/after eval saved | todo |
| P4 | Retrieval tuning using the eval (configs, doc/code balance, identifier-aware BM25, path/symbol boost, calibrated k & gate) — **Done when**: results table shows each change's effect; defaults updated | todo |
| P5 | Product & API (repo list/status/delete, async job 202 + `/jobs/{id}`, commit SHA + GitHub links, frontend UI, bounded LRU cache) — **Done when**: API + frontend tests pass; works E2E in browser | todo |
| P6 | Hardening (`/health` & `/ready`, structured logs + timings, CORS/rate-limit/auth, startup checks & warmup, embedding & clone leftovers) — **Done when**: tests for each item; no secrets in logs | todo |
| P7 | Delivery (multi-stage backend Dockerfile, frontend Dockerfile, `.dockerignore`, `docker-compose.yml`) — **Done when**: fresh clone + `GEMINI_API_KEY` runs with `docker compose up` | todo |

## Phase Rules
- **Branching & Workflow**: One branch per phase. Plan first and show me; then one task at a time (code + tests, `pytest` green, one commit per task).
- **Git Safety**: Never commit `.env`, `storage/`, or `qdrant_storage/`. Run `git status` and `git diff --stat` before each commit.
- **Change Discipline**: Small diffs, no unrelated changes, explain in simple words.
- **Handoff**: At the end of every phase, update `PROJECT_PLAN.md`, stop, and deliver a Handoff Report. Wait for "go" before starting the next phase.
