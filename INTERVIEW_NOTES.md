# CodeLens AI — Interview & Revision Notes

## 1. 30-Second Elevator Pitch
**CodeLens AI** is a full-stack Hybrid RAG application for codebase intelligence. You give it a public GitHub repository URL, and it clones the repo safely, parses source code using **Tree-sitter AST chunking** (14 languages) + heading/line fallbacks, embeds chunks with `all-MiniLM-L6-v2` into **Qdrant**, and answers questions using **Hybrid Retrieval** (Dense + identifier-aware BM25 + Reciprocal Rank Fusion + path/symbol boosting), a **Cross-Encoder relevance gate** (`ms-marco-MiniLM-L-6-v2`), and **Gemini** generation with strict citation grounding and retry/timeout handling.

---

## 2. End-to-End Architecture

### A. Indexing Pipeline (`POST /repositories/index`)
1. **URL Validation & Normalization (`app/repositories/validator.py`, `app/repositories/loader.py`)**:
   - Validates GitHub `https://github.com/<owner>/<repo>` URLs and normalizes casing/trailing `.git`/slashes to generate a deterministic `repository_id`.
2. **Concurrency Lock (`app/indexing/repository_indexer_service.py`)**:
   - Acquires an in-memory per-repository lock before any git operation. A second concurrent request for the same repo immediately returns **HTTP 409**, while different repos can index in parallel.
3. **Safe Cloning & Discovery (`app/repositories/loader.py`)**:
   - Shallow clone (`git clone --depth 1`) with `GIT_TERMINAL_PROMPT=0` and explicit timeouts (clone `120s`, pull `60s`).
   - Enforces `MAX_REPO_SIZE_MB` (default `500` MB).
   - Skips ignored directories (`.git`, `node_modules`, `.venv`, `venv`, `__pycache__`, `dist`, `build`, `storage`, `vendor`, `third_party`, `Pods`, `target`, `bin`, `obj`), lock files, secret files (`.env`, `.env.*`, `*.pem`, `*.key`, `id_rsa*`, `*.p12`), minified/source-map/snapshot/generated files (`DO NOT EDIT`), files over `200 KB` (`.json` over `50 KB`), and non-UTF-8 binaries.
4. **Code-Aware Chunking (`app/repositories/chunker_router.py`, `ast_chunker.py`, `heading_chunker.py`, `text_chunker.py`)**:
   - Routes by file language (`chunker_version = v3-ast-headings-lines`):
     - **14 Tree-sitter AST languages**: Python, JavaScript, TypeScript, TSX, Java, Go, Rust, C, C++, C#, Ruby, PHP, Kotlin, Swift. Extracts functions, classes, methods, interfaces, structs, enums, impls, and traits with leading comments/decorators/docstrings and `parent.name` metadata.
     - **Heading-based**: Markdown (`.md`) and reStructuredText (`.rst`).
     - **Line-based fallback**: Config/markup/other supported text files (`.txt`, `.json`, `.yaml`, `.yml`, `.toml`, `.ini`, `.cfg`, `.xml`, `.sh`, `.bash`, `.zsh`, `.sql`, `.html`, `.css`, `.scss`, `.vue`, `.svelte`), and any file with syntax/parser errors.
   - Embeddings use a structured header (`path | language | parent.name` + code) while keeping clean display code separate.
5. **Safe Write Order & Incremental Metadata (`app/indexing/repository_indexer.py`, `app/indexing/metadata.py`, `app/vectorstore/qdrant.py`)**:
   - **Incremental check**: Re-indexes a file only if its content hash, `chunker_version`, or `embedding_model` changed; removes vectors for deleted files.
   - **Safe write order**: `chunk -> embed -> upsert deterministic point IDs -> delete stale tail chunks -> mark_indexed`. If embedding or Qdrant upsert fails midway, old vectors and metadata remain intact.
   - **Atomic metadata**: `index_metadata.json` is protected by a lock and written atomically via temp file + `os.replace` (corrupt JSON is quarantined instead of crashing).

### B. Query Pipeline (`POST /query`)
1. **Input Validation**: Question is whitespace-stripped and must be `1–1000` characters (`422` otherwise).
2. **Hybrid Retrieval (`app/retrieval/retriever.py`, `rrf.py`, `pipeline.py`)**:
   - Runs **Dense search** in Qdrant (filtered strictly by `repository_id`) and **identifier-aware BM25** (splits `snake_case` and `camelCase` identifiers).
   - Merges rankings with **Reciprocal Rank Fusion (RRF)**, applies a mild doc penalty so documentation does not crowd out source code, and boosts chunks whose file path or symbol name appears in the question.
3. **Cross-Encoder Relevance Gate (`app/retrieval/reranker.py`, `relevance.py`)**:
   - Scores top candidates with `ms-marco-MiniLM-L-6-v2` and checks against `RELEVANCE_THRESHOLD` (default `-1.8`) in `hybrid+gate` mode.
   - If insufficient, refuses early (`sufficient=False`, `"Sufficient evidence was not found in the repository."`) without calling Gemini.
4. **Token-Budgeted Prompt & Grounded Generation (`app/context/builder.py`, `app/generation/prompt_builder.py`, `llm.py`)**:
   - Packs highest-ranked chunks within `MAX_CONTEXT_TOKENS` (default `3000`); returned `sources` match the exact chunks sent to the LLM.
   - `llm.py` calls Gemini with a `30s` timeout and retries up to `3x` with exponential backoff (`1s, 2s, 4s` + jitter) on `429`, `500`, `503`, and `504` (no retry on `400`, `401`, `403`). Maps `GenerationUnavailable` to HTTP `503`.
5. **Observability (`app/api/routes.py`, `app/generation/query_service.py`)**:
   - `GET /health` (liveness) and `GET /ready` (Qdrant reachability, model state, API key check).
   - Logs request IDs and per-stage timings (`retrieve`, `generate`, `total` in `timings_ms`).

---

## 3. Evaluation Summary (from `README.md`, pinned commit `d5953c66`)

- **P2 Baseline (`v2-lines-40-5`, `dev` split)**:
  - `hybrid`: Hit@1 `5/16 (31.2%)`, Hit@5 `9/16 (56.2%)`, MRR `0.429`, DocShare@5 `0.700`
- **P3 AST-Only (`v3-ast-headings-lines`, `dev` split)**:
  - `hybrid`: Hit@1 `6/16 (37.5%)`, Hit@5 `10/16 (62.5%)`, MRR `0.481`, DocShare@5 `0.613`
- **P4 Tuned (`v3-ast-headings-lines`, `dev` split)**:
  - `hybrid`: Hit@1 `10/16 (62.5%)`, Hit@5 `14/16 (87.5%)`, MRR `0.716`, DocShare@5 `0.062`
  - `hybrid+gate` (default): Hit@1 `9/16 (56.2%)`, Hit@5 `13/16 (81.2%)`, MRR `0.653`, Symbol@5 `6/14 (42.9%)`, DocShare@5 `0.062`, Refusal `18/20 (90.0%)` (1 answerable wrongly refused)
- **`holdout` split (`hybrid+gate`)**:
  - Hit@1 `5/8 (62.5%)`, Hit@5 `6/8 (75.0%)`, MRR `0.688`, Symbol@5 `3/4 (75.0%)`, Refusal `6/10 (60.0%)` (0/2 negatives refused, 2 answerable wrongly refused)

---

## 4. Likely Interview Questions & Crisp Answers

1. **Why Hybrid Search (Dense + BM25) instead of vector search alone?**
   - Dense embeddings capture semantic meaning ("how is auth handled?"), while code queries often contain exact identifiers (`_auth.py`, `StrictSlash`, `ZodError`, `409`). Splitting `snake_case`/`camelCase` tokens in BM25 and fusing via RRF raised `dev` Hit@5 from `68.8%` (dense-only) to `87.5%` (tuned hybrid).
2. **Why did AST chunking alone only move Hit@5 slightly, while P4 tuning gave the big jump?**
   - AST chunking improved structure and symbol metadata, but `.md` documentation files were still outranking code (`DocShare@5` was `0.613`). Adding a mild doc penalty, identifier-aware BM25 tokenization, and path/symbol boosting dropped `DocShare@5` to `0.062` and drove most of the Hit@5 gain.
3. **Why did you use `hybrid+gate` instead of `hybrid+rerank` for ordering?**
   - In evaluation, reordering top-K with the cross-encoder (`hybrid+rerank`) hurt Hit@5 (`10/16` vs `14/16` for `hybrid`), whereas keeping RRF's ranking order and using the cross-encoder *only* as a sufficiency gate (`hybrid+gate`) preserved strong retrieval (`13/16` Hit@5) while adding out-of-scope refusal.
4. **How do you make indexing safe against crashes and concurrent requests?**
   - Per-repo lock returns `409` on concurrent indexing of the same repo; deterministic point IDs are upserted *before* deleting stale tail chunks; `index_metadata.json` is updated atomically with `os.replace` only after Qdrant succeeds.
5. **What are the honest limitations and next steps?**
   - Evaluation set is small (30 questions: 24 answerable, 6 unanswerable), and the `-1.8` gate threshold over-refused 2 answerable questions on `holdout` while missing 2 holdout negatives.
   - Indexing is synchronous (`POST /repositories/index`), so large repos like `colinhacks/zod` (603 files) take several minutes on CPU; async `202` background jobs, repo delete/list APIs, and distributed locks (for multi-worker scaling) are the next production steps.
