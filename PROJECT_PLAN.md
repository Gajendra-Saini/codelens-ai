# CodeLens AI — Project Plan

## Roadmap

| Phase | Scope & Done When | Status |
|---|---|---|
| P0 | Housekeeping (repo cleanup, pytest config, README sync) — **Done when**: `pytest tests` green on `main` | done |
| P1 | Generation reliability + gate check (timeouts, retries, startup checks, configurable threshold, input & token limits) — **Done when**: fake-client tests pass; `pytest` green | done |
| P2 | Evaluation harness + baseline (`eval/questions.jsonl`, `eval/check_questions.py`, `eval/run_eval.py`, `eval/results/baseline.md`, metric unit tests) — **Done when**: one command reproduces baseline table | done |
| P3 | Multi-language code-aware chunking (tree-sitter AST, Markdown/RST headings, line fallback, payload/header, skip rules, `chunker_version` bump) — **Done when**: every listed language has a passing test + before/after eval saved | done |
| P4 | Retrieval tuning using the eval (configs, doc/code balance, identifier-aware BM25, path/symbol boost, calibrated k & gate) — **Done when**: results table shows each change's effect; defaults updated | done |
| P5 | Product & API (repo list/status/delete, async job 202 + `/jobs/{id}`, commit SHA + GitHub links, frontend UI, bounded LRU cache) — **Done when**: API + frontend tests pass; works E2E in browser | skipped |
| P6 | Hardening (`/health` & `/ready`, structured logs + timings, startup Qdrant check) — **Done when**: tests for each item; no secrets in logs | done |
| P7 | Delivery (multi-stage backend Dockerfile, frontend Dockerfile, `.dockerignore`, `docker-compose.yml`) — **Done when**: fresh clone + `GEMINI_API_KEY` runs with `docker compose up` | in progress |
| P8 | Agent layer (optional) — **Done when**: agent tool-use loop tested end-to-end | skipped |
| P9 | Final regression — **Done when**: full backend `pytest` and frontend `npm test` suites pass | in progress |

## Phase Rules
- **Branching & Workflow**: One branch per phase. Plan first; one commit per task, `pytest` green.
- **Git Safety**: Never commit `.env`, `storage/`, or `qdrant_storage/`. Run `git status` and `git diff --stat` before each commit.
- **Handoff**: At the end of every phase, update `PROJECT_PLAN.md` and deliver a Handoff Report.
