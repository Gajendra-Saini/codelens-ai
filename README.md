# CodeLens AI

> AI-powered codebase intelligence assistant built with AST-aware chunking, Hybrid RAG (Qdrant + identifier-aware BM25 + RRF), cross-encoder gating, and grounded Gemini generation.

## Architecture

```text
GitHub Repo ─▶ RepositoryLoader (depth=1, timeouts, secret/generated/size filters)
                    │
                    ▼
             ChunkerRouter (14 Tree-sitter AST langs │ MD/RST headings │ line fallback)
                    │
                    ▼
             EmbeddingService (all-MiniLM-L6-v2) ──▶ Qdrant (codelens_chunks, filtered by repository_id)
                                                            │
User Question ─▶ Hybrid Retrieval (Dense + BM25 + RRF + doc penalty + path/symbol boost)
                    │
                    ▼
             Cross-Encoder Gate (ms-marco-MiniLM-L-6-v2, RELEVANCE_THRESHOLD=-1.8)
                    │
                    ▼
             ContextBuilder (token budget) ─▶ Gemini (30s timeout, 3x retry) ─▶ Grounded Answer + Sources
```

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` and set `GEMINI_API_KEY=<your-key>`:
   ```bash
   cp .env.example .env
   ```
2. Build and start Qdrant, backend (`:8000`), and frontend (`:8080`):
   ```bash
   docker compose build
   docker compose up -d
   ```
3. Verify health and readiness:
   ```bash
   curl http://localhost:8000/health
   curl http://localhost:8000/ready
   ```

## Supported Languages (Tested)

| Strategy | Languages |
|---|---|
| Tree-sitter AST (`v3-ast-headings-lines`) | Python (`.py`), JavaScript (`.js`, `.jsx`, `.mjs`, `.cjs`), TypeScript (`.ts`), TSX (`.tsx`), Java (`.java`), Go (`.go`), Rust (`.rs`), C (`.c`, `.h`), C++ (`.cpp`, `.hpp`), C# (`.cs`), Ruby (`.rb`), PHP (`.php`), Kotlin (`.kt`, `.kts`), Swift (`.swift`) |
| Heading-based | Markdown (`.md`), reStructuredText (`.rst`) |
| Line-based fallback | `.txt`, `.json`, `.yaml`, `.yml`, `.toml`, `.ini`, `.cfg`, `.xml`, `.sh`, `.bash`, `.zsh`, `.sql`, `.html`, `.css`, `.scss`, `.vue`, `.svelte`, plus syntax-error fallback |

## Evaluation Results (Pinned `d5953c6635313ccf3e4283e11a3bf8370b3863a8`)

Default production retrieval mode: **`hybrid+gate`** (`RELEVANCE_THRESHOLD=-1.8`).

### P2 Baseline (`dev` split, `v2-lines-40-5`, `eval/results/baseline.md`)

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) |
|---|---|---|---|---|---|---|---|---|
| dense | 4/16 (25.0%) | 7/16 (43.8%) | 11/16 (68.8%) | 0.382 | n/a | 0.562 | n/a | n/a |
| bm25 | 2/16 (12.5%) | 3/16 (18.8%) | 4/16 (25.0%) | 0.193 | n/a | 0.738 | n/a | n/a |
| hybrid | 5/16 (31.2%) | 8/16 (50.0%) | 9/16 (56.2%) | 0.429 | n/a | 0.700 | n/a | n/a |
| hybrid+rerank | 3/16 (18.8%) | 5/16 (31.2%) | 8/16 (50.0%) | 0.302 | n/a | 0.544 | 16/20 (80.0%) | 1/3 (33.3%) / 0/1 (0.0%) |

### P3 AST-Only (`dev` split, `v3-ast-headings-lines`, `eval/results/p3-after.md`)

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) |
|---|---|---|---|---|---|---|---|---|
| dense | 5/16 (31.2%) | 9/16 (56.2%) | 11/16 (68.8%) | 0.465 | 6/15 (40.0%) | 0.463 | n/a | n/a |
| bm25 | 1/16 (6.2%) | 2/16 (12.5%) | 3/16 (18.8%) | 0.118 | 0/15 (0.0%) | 0.700 | n/a | n/a |
| hybrid | 6/16 (37.5%) | 8/16 (50.0%) | 10/16 (62.5%) | 0.481 | 2/15 (13.3%) | 0.613 | n/a | n/a |
| hybrid+rerank | 1/16 (6.2%) | 4/16 (25.0%) | 7/16 (43.8%) | 0.193 | 3/14 (21.4%) | 0.500 | 16/20 (80.0%) | 1/3 (33.3%) / 0/1 (0.0%) |

### P4 Final (`dev` split, `v3-ast-headings-lines`, `eval/results/final-comparison.md`)

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) | Ans. Wrongly Refused |
|---|---|---|---|---|---|---|---|---|---|
| dense | 5/16 (31.2%) | 9/16 (56.2%) | 11/16 (68.8%) | 0.465 | 6/15 (40.0%) | 0.463 | n/a | n/a | n/a |
| bm25 | 6/16 (37.5%) | 8/16 (50.0%) | 10/16 (62.5%) | 0.458 | 3/15 (20.0%) | 0.500 | n/a | n/a | n/a |
| hybrid | 10/16 (62.5%) | 12/16 (75.0%) | 14/16 (87.5%) | 0.716 | 6/15 (40.0%) | 0.062 | n/a | n/a | n/a |
| hybrid+rerank | 6/16 (37.5%) | 10/16 (62.5%) | 10/16 (62.5%) | 0.479 | 5/14 (35.7%) | 0.310 | 18/20 (90.0%) | 3/3 (100.0%) / 0/1 (0.0%) | 1 |
| hybrid+gate | 9/16 (56.2%) | 11/16 (68.8%) | 13/16 (81.2%) | 0.653 | 6/14 (42.9%) | 0.062 | 18/20 (90.0%) | 3/3 (100.0%) / 0/1 (0.0%) | 1 |
| hybrid+blend | 6/16 (37.5%) | 9/16 (56.2%) | 9/16 (56.2%) | 0.458 | 4/14 (28.6%) | 0.360 | 18/20 (90.0%) | 3/3 (100.0%) / 0/1 (0.0%) | 1 |

### `holdout` Split (`hybrid+gate`, `eval/results/holdout-gate.md`)

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) | Ans. Wrongly Refused |
|---|---|---|---|---|---|---|---|---|---|
| hybrid+gate | 5/8 (62.5%) | 6/8 (75.0%) | 6/8 (75.0%) | 0.688 | 3/4 (75.0%) | 0.057 | 6/10 (60.0%) | 0/1 (0.0%) / 0/1 (0.0%) | 2 |

## API Reference

- `GET /health` — liveness probe (`{"status": "ok"}`)
- `GET /ready` — readiness probe (checks Qdrant reachability, model state, API key presence)
- `POST /repositories/index` — body `{"repo_url": "https://github.com/<owner>/<repo>"}`; returns `200` summary or `409` if already indexing
- `POST /query` — body `{"repository_id": "<uuid>", "question": "..."}` (1–1000 chars); returns answer, `sufficient`, `results`, and `timings_ms`

## Limitations and evaluation notes
- **Small evaluation set**: 30 total questions (24 answerable + 6 unanswerable across `dev` and `holdout`).
- **Holdout inspected twice**: `holdout` was evaluated once at the end of P4 (`eval/results/holdout-final.md`) and a second time after adding `hybrid+gate` (`eval/results/holdout-gate.md`).
- **Refusal gate behavior**: The threshold (`-1.8`) was tuned on 4 `dev` negatives; on `holdout`, `hybrid+gate` refused 0 of 2 unanswerable questions and wrongly refused 2 answerable questions.
- **Attribution of gains**: AST chunking alone (P3) moved `dev` `hybrid` Hit@5 from `9/16` to `10/16` (and `hybrid+rerank` from `8/16` to `7/16`); most retrieval gain came from P4 retrieval tuning (doc penalty, identifier-aware BM25, path/symbol boost, and `hybrid+gate`).
- **Live smoke query status**: Go (`gorilla/mux`) and TypeScript (`nanostores/nanostores`) returned `sufficient=True` with 5 sources; Java (`perwendel/spark`) indexed 197 files with AST symbols in Qdrant, and both Java `/query` calls timed out on upstream Gemini (`504`).
- **Single instance & public repos only**: Per-repo lock and pipeline cache live in single-process memory; `GIT_TERMINAL_PROMPT=0` prevents hangs, and private repo authentication is not implemented.
- **Unimplemented scope**: P5 (async `202` jobs, repo list/delete endpoints, GitHub blob links), P8 (agent layer), and P6 extras (CORS from env, rate limiting, API key auth header, model warmup, embedding normalization/truncation warning, clone-size-after-pull) are not implemented.
- **CI**: `.github/workflows/ci.yml` has been added, but has not run on GitHub Actions yet.

## License
[MIT](LICENSE)
