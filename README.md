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

## Evaluation Results (Pinned `d5953c6`)

> Note: Evaluation set is small (20 `dev` questions: 16 answerable, 4 unanswerable; 10 `holdout` questions: 8 answerable, 2 unanswerable). Default production mode is **`hybrid+gate`** (RRF ordering + cross-encoder refusal gate at `RELEVANCE_THRESHOLD=-1.8`).

### `dev` Split (Baseline vs. P3 AST-Only vs. P4 Final)

| Stage / Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) |
|---|---|---|---|---|---|---|---|
| P2 Baseline (`hybrid+rerank`, `v2-lines-40-5`) | 3/16 (18.8%) | 5/16 (31.2%) | 8/16 (50.0%) | 0.302 | n/a | 0.544 | 16/20 (80.0%) |
| P3 AST-Only (`hybrid`, `v3-ast-headings-lines`) | 6/16 (37.5%) | 8/16 (50.0%) | 10/16 (62.5%) | 0.481 | 2/15 (13.3%) | 0.613 | n/a |
| P3 AST-Only (`hybrid+rerank`, `v3-ast-headings-lines`) | 1/16 (6.2%) | 4/16 (25.0%) | 7/16 (43.8%) | 0.193 | 3/14 (21.4%) | 0.500 | 16/20 (80.0%) |
| **P4 Final (`hybrid+gate`, default)** | **9/16 (56.2%)** | **11/16 (68.8%)** | **13/16 (81.2%)** | **0.653** | **6/14 (42.9%)** | **0.062** | **18/20 (90.0%)** |

### `holdout` Split (`hybrid+gate`, second holdout look)

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Ans. Wrongly Refused |
|---|---|---|---|---|---|---|---|---|
| `hybrid+gate` | 5/8 (62.5%) | 6/8 (75.0%) | 6/8 (75.0%) | 0.688 | 3/4 (75.0%) | 0.057 | 6/10 (60.0%) | 2 |

## API Reference

- `GET /health` — liveness probe (`{"status": "ok"}`)
- `GET /ready` — readiness probe (checks Qdrant reachability, model state, API key presence)
- `POST /repositories/index` — body `{"repo_url": "https://github.com/<owner>/<repo>"}`; returns `200` summary or `409` if already indexing
- `POST /query` — body `{"repository_id": "<uuid>", "question": "..."}` (1–1000 chars); returns answer, `sufficient`, `results`, and `timings_ms`

## Limitations
- **Single instance**: Per-repository locking and pipeline caching live in single-process memory.
- **Public repositories only**: `GIT_TERMINAL_PROMPT=0` prevents hangs; private GitHub auth is not implemented.
- **Small evaluation set**: 30 total questions (20 dev / 10 holdout).
- **Hard-negative refusal is weak**: `ms-marco-MiniLM-L-6-v2` can score plausible but absent feature queries above `-1.8`.
- **Unimplemented P5/P6 items**: Async `202` indexing jobs, repo list/delete endpoints, GitHub blob links, CORS from env, rate limiting, and API key auth header are not implemented yet.

## License
[MIT](LICENSE)
