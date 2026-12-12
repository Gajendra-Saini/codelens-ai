# CodeLens AI — Project Plan

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| P0 | Housekeeping (clean repo, branch/git hygiene, pytest config, docs sync) | in progress |
| P1 | Generation reliability + gate check | todo |
| P2 | Evaluation harness + baseline | todo |
| P3 | Code-aware chunking (Python AST, Markdown headings, router + fallback, path header, symbol metadata) | todo |
| P4 | Retrieval tuning using the eval | todo |
| P5 | Delivery (docker compose, README with eval table, CI, UI polish) | todo |
| P6 | Agent layer (optional) | todo |
| P7 | Final regression | todo |

## Phase Rules
- **Branching & Workflow**: One branch per phase. Plan first and get approval; then implement one task at a time (code + tests, `pytest` green, one commit per task).
- **Git Safety**: Never commit `.env`, `storage/`, or `qdrant_storage/`. Run `git status` and `git diff --stat` before each commit.
- **Change Discipline**: Small diffs, no unrelated changes, explain every change in simple words.
- **Handoff**: At the end of every phase, update `PROJECT_PLAN.md`, stop, and deliver a Handoff Report (what changed, files, `pytest` summary line, anything unsure, anything not done). Wait for go-ahead before the next phase.
