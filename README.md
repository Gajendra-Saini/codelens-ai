# 🔍 CodeLens AI

> **Chat with any public GitHub repository** — powered by **Tree-sitter AST chunking**, **Hybrid RAG** (Qdrant + identifier-aware BM25 + RRF), **Cross-Encoder relevance gating**, and **grounded Gemini generation** with exact file & symbol citations.

[![Python 3.12+](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Qdrant](https://img.shields.io/badge/Qdrant-Vector%20DB-DC244C)](https://qdrant.tech/)
[![Tree-sitter](https://img.shields.io/badge/Tree--sitter-14%20Languages-4EAA25)](https://tree-sitter.github.io/)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## ✨ What is CodeLens AI?

Reading a new codebase takes hours of jumping across files. **CodeLens AI** lets you paste any public GitHub URL, indexes the repository safely into semantic + keyword search, and answers your questions with **exact file paths, AST symbols, line numbers, and grounded code citations** — or honestly tells you when there isn't enough evidence.

### 🌟 Key Highlights
- **🌳 Code-Aware Chunking:** Uses **Tree-sitter AST** across **14 programming languages** to split code at real functions, classes, methods, structs, and interfaces (plus heading-based Markdown/RST and line-based fallback).
- **⚡ Hybrid Retrieval:** Combines **Dense Vector Search** (`all-MiniLM-L6-v2` + Qdrant) with **Identifier-Aware BM25** (`snake_case` & `camelCase` tokenization) via **Reciprocal Rank Fusion (RRF)**, doc-dominance penalty, and path/symbol boosting.
- **🛡️ Hallucination & Safety Guardrails:** Cross-encoder relevance gate (`ms-marco-MiniLM-L-6-v2`) refuses out-of-scope questions before calling the LLM; prompt instructions defend against prompt injection hidden inside repo files.
- **🔒 Production-Minded Indexing:** Per-repository concurrency lock (`HTTP 409` on duplicate runs), shallow clone timeouts, secret/generated/size filtering, deterministic Qdrant point IDs, and atomic metadata updates.
- **🐳 3-Step Docker Setup:** Single `docker compose up` launches Qdrant, FastAPI backend, and React/Vite frontend.

---

## 🛠️ Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend API** | FastAPI, Uvicorn, Pydantic Settings |
| **AST & Parsing** | `tree-sitter` + `tree-sitter-language-pack` (14 languages) |
| **Embeddings** | `sentence-transformers` (`all-MiniLM-L6-v2`, 384-dim) |
| **Vector Database** | Qdrant (`codelens_chunks`, filtered by `repository_id`) |
| **Keyword Search & Fusion** | `rank-bm25` + Reciprocal Rank Fusion (RRF) |
| **Relevance Gate** | Cross-Encoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) |
| **LLM Generation** | Google Gemini (`google-genai`, configurable `GEMINI_MODEL`) |
| **Frontend** | React, TypeScript, Vite, TanStack Router, Tailwind CSS |
| **Infrastructure** | Docker, Docker Compose |

---

## 🏗️ System Architecture

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│ 1. INDEXING PIPELINE (Once per repo, incremental on re-index)              │
└─────────────────────────────────────────────────────────────────────────────┘
GitHub URL ─▶ Validator & Normalizer ─▶ Per-Repo Lock (409 if busy)
                 │
                 ▼
          RepositoryLoader (git --depth 1, timeouts, secret/size/generated filters)
                 │
                 ▼
          ChunkerRouter (14 Tree-sitter AST langs │ MD/RST headings │ line fallback)
                 │
                 ▼
          EmbeddingService (all-MiniLM-L6-v2) ─▶ Qdrant Upsert ─▶ Atomic Metadata JSON

┌─────────────────────────────────────────────────────────────────────────────┐
│ 2. QUERY PIPELINE (Every user question)                                     │
└─────────────────────────────────────────────────────────────────────────────┘
Question (1–1000 chars) ─▶ Hybrid Retrieval (Dense + BM25 + RRF + Path/Symbol Boost)
                                │
                                ▼
                         Cross-Encoder Gate (RELEVANCE_THRESHOLD = -1.8)
                                │
                ┌───────────────┴───────────────┐
                ▼ (Below threshold)             ▼ (Sufficient)
      Refuse Early (No LLM call)      ContextBuilder (MAX_CONTEXT_TOKENS = 3000)
                                                │
                                                ▼
                                      Gemini LLM (30s timeout, 3x retry)
                                                │
                                                ▼
                                      Grounded Answer + Exact Sources + Timings
```

---

## 🔍 How It Works (Step-by-Step)

### Part A — Indexing Pipeline

#### 1. Validate, Normalize & Lock
📁 `app/repositories/validator.py`, `app/repositories/loader.py`, `app/indexing/repository_indexer_service.py`
- **What happens:** Checks that the input is a valid `https://github.com/<owner>/<repo>` URL, normalizes casing, trailing slashes, and `.git`, and generates a **deterministic UUID v5 `repository_id`**.
- **Why it matters:** Re-indexing the same repo always maps to the same ID instead of creating duplicate data. A per-repository in-memory lock ensures two concurrent index requests for the same repo return **`HTTP 409`** instead of corrupting state, while different repos can index in parallel.

#### 2. Safe Shallow Clone & Pull
📁 `app/repositories/loader.py`
- **What happens:** Runs `git clone --depth 1` (or `git pull --ff-only` if already present) using list args (no shell) with `GIT_TERMINAL_PROMPT=0` and strict timeouts (`120s` clone, `60s` pull). Enforces `MAX_REPO_SIZE_MB` (default `500 MB`).
- **Why it matters:** Prevents hanging on private/bad links or exhausting disk space on huge repositories.

#### 3. Smart File Discovery & Security Filters
📁 `app/repositories/loader.py`
- **What happens:** Walks the repository and automatically skips:
  - Build/vendor folders: `.git`, `node_modules`, `.venv`, `venv`, `__pycache__`, `dist`, `build`, `storage`, `vendor`, `third_party`, `Pods`, `target`, `bin`, `obj`
  - Secrets: `.env`, `.env.*`, `*.pem`, `*.key`, `id_rsa*`, `*.p12`
  - Lock files, minified assets (`*.min.js/css`), source maps, snapshots, generated files (`DO NOT EDIT`), files `> 200 KB` (`.json > 50 KB`), and non-UTF-8 binaries.

#### 4. Code-Aware AST & Heading Chunking
📁 `app/repositories/chunker_router.py`, `ast_chunker.py`, `heading_chunker.py`, `text_chunker.py`, `chunk_config.py`
- **What happens:** Routes each file by language (`chunker_version = v3-ast-headings-lines`):
  - **14 Tree-sitter AST languages:** Extracts functions, classes, methods, interfaces, structs, enums, impls, and traits with leading comments/decorators/docstrings and `parent.name` metadata. Oversized nodes split cleanly; tiny neighbors merge up to the token budget.
  - **Markdown & RST:** Splits by document headings.
  - **Line-based fallback:** Handles config/data formats and gracefully catches any syntax-error files without crashing.
- **Why it matters:** Embedding includes a structured header (`path | language | parent.name` + code) while keeping clean display code separate.

#### 5. Incremental Embeddings & Safe Write Order
📁 `app/embeddings/service.py`, `app/indexing/repository_indexer.py`, `app/indexing/metadata.py`, `app/vectorstore/qdrant.py`
- **What happens:** Checks `index_metadata.json` — files are re-indexed **only** if their content hash, `chunker_version`, or `embedding_model` changed, and deleted files have their vectors removed.
- **Safe write order:** `chunk -> embed -> upsert deterministic point IDs -> delete stale tail chunks -> atomic metadata update (os.replace)`. If embedding or Qdrant fails midway, old vectors remain intact.

---

### Part B — Query Pipeline

#### 6. Hybrid Retrieval & Ranking
📁 `app/retrieval/retriever.py`, `rrf.py`, `pipeline.py`
- **What happens:** Runs **Dense vector search** in Qdrant (filtered by `repository_id`) alongside **Identifier-Aware BM25** (which splits `snake_case` and `camelCase` symbols like `getErrorMap` or `auth_flow`).
- **Fusion & Tuning:** Merges results via **Reciprocal Rank Fusion (RRF)**, applies a mild doc penalty so `.md` files don't drown out source code, and boosts chunks whose file path or symbol name appears in the question.

#### 7. Cross-Encoder Relevance Gate
📁 `app/retrieval/reranker.py`, `relevance.py`
- **What happens:** Scores top candidates with `cross-encoder/ms-marco-MiniLM-L-6-v2` and checks against `RELEVANCE_THRESHOLD` (default `-1.8`).
- **Why it matters:** If the repo doesn't contain relevant evidence, CodeLens returns `"Sufficient evidence was not found in the repository."` immediately without wasting an LLM call.

#### 8. Token-Budgeted Context & Grounded Gemini Generation
📁 `app/context/builder.py`, `app/generation/prompt_builder.py`, `llm.py`, `query_service.py`
- **What happens:** Packs top-ranked chunks up to `MAX_CONTEXT_TOKENS` (default `3000`). Returned `sources` match the exact chunks sent to Gemini.
- **Resilience:** Calls Gemini with a `30s` timeout and retries up to `3x` with exponential backoff + jitter on `429`, `500`, `503`, and `504` (never retrying `400`/`401`/`403`).

---

## 🚀 Quick Start (Docker Compose)

> **Prerequisites:** [Docker](https://docs.docker.com/get-docker/) and a free [Google Gemini API key](https://aistudio.google.com/).

1. **Clone and configure environment:**
   ```bash
   git clone https://github.com/Gajendra-Saini/codelens-ai.git
   cd codelens-ai
   cp .env.example .env
   ```
   Open `.env` and set your `GEMINI_API_KEY`.

2. **Build and start Qdrant, Backend (`:8000`), and Frontend (`:8080`):**
   ```bash
   docker compose up -d --build
   ```

3. **Open the app & verify health:**
   - 🌐 **Web UI:** [http://localhost:8080](http://localhost:8080)
   - ❤️ **Health:** `curl http://localhost:8000/health`
   - ✅ **Ready:** `curl http://localhost:8000/ready`

---

## 🌐 Supported Languages (Tested)

| Strategy | Languages |
| :--- | :--- |
| **🌳 Tree-sitter AST** (`v3-ast-headings-lines`) | Python (`.py`), JavaScript (`.js`, `.jsx`, `.mjs`, `.cjs`), TypeScript (`.ts`), TSX (`.tsx`), Java (`.java`), Go (`.go`), Rust (`.rs`), C (`.c`, `.h`), C++ (`.cpp`, `.hpp`), C# (`.cs`), Ruby (`.rb`), PHP (`.php`), Kotlin (`.kt`, `.kts`), Swift (`.swift`) |
| **📑 Heading-based** | Markdown (`.md`), reStructuredText (`.rst`) |
| **📄 Line-based fallback** | `.txt`, `.json`, `.yaml`, `.yml`, `.toml`, `.ini`, `.cfg`, `.xml`, `.sh`, `.bash`, `.zsh`, `.sql`, `.html`, `.css`, `.scss`, `.vue`, `.svelte`, plus syntax-error fallback |

---

## 📡 API Reference

| Method & Endpoint | Description | Request Body / Notes |
| :--- | :--- | :--- |
| `GET /health` | Liveness probe | Returns `{"status": "ok"}` |
| `GET /ready` | Readiness probe | Verifies Qdrant reachability, model state, and API key presence |
| `POST /repositories/index` | Clone & index a public GitHub repo | `{"repo_url": "https://github.com/<owner>/<repo>"}` (`200` summary or `409` if busy) |
| `POST /query` | Ask a question about an indexed repo | `{"repository_id": "<uuid>", "question": "..."}` (1–1000 chars); returns `answer`, `sufficient`, `results`, `timings_ms` |

---

## 📊 Evaluation Results (Pinned `d5953c6635313ccf3e4283e11a3bf8370b3863a8`)

Default production retrieval mode: **`hybrid+gate`** (`RELEVANCE_THRESHOLD=-1.8`).

### P2 Baseline (`dev` split, `v2-lines-40-5`)

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) |
|---|---|---|---|---|---|---|---|---|
| dense | 4/16 (25.0%) | 7/16 (43.8%) | 11/16 (68.8%) | 0.382 | n/a | 0.562 | n/a | n/a |
| bm25 | 2/16 (12.5%) | 3/16 (18.8%) | 4/16 (25.0%) | 0.193 | n/a | 0.738 | n/a | n/a |
| hybrid | 5/16 (31.2%) | 8/16 (50.0%) | 9/16 (56.2%) | 0.429 | n/a | 0.700 | n/a | n/a |
| hybrid+rerank | 3/16 (18.8%) | 5/16 (31.2%) | 8/16 (50.0%) | 0.302 | n/a | 0.544 | 16/20 (80.0%) | 1/3 (33.3%) / 0/1 (0.0%) |

### P3 AST-Only (`dev` split, `v3-ast-headings-lines`)

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) |
|---|---|---|---|---|---|---|---|---|
| dense | 5/16 (31.2%) | 9/16 (56.2%) | 11/16 (68.8%) | 0.465 | 6/15 (40.0%) | 0.463 | n/a | n/a |
| bm25 | 1/16 (6.2%) | 2/16 (12.5%) | 3/16 (18.8%) | 0.118 | 0/15 (0.0%) | 0.700 | n/a | n/a |
| hybrid | 6/16 (37.5%) | 8/16 (50.0%) | 10/16 (62.5%) | 0.481 | 2/15 (13.3%) | 0.613 | n/a | n/a |
| hybrid+rerank | 1/16 (6.2%) | 4/16 (25.0%) | 7/16 (43.8%) | 0.193 | 3/14 (21.4%) | 0.500 | 16/20 (80.0%) | 1/3 (33.3%) / 0/1 (0.0%) |

### P4 Final (`dev` split, `v3-ast-headings-lines`)

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) | Ans. Wrongly Refused |
|---|---|---|---|---|---|---|---|---|---|
| dense | 5/16 (31.2%) | 9/16 (56.2%) | 11/16 (68.8%) | 0.465 | 6/15 (40.0%) | 0.463 | n/a | n/a | n/a |
| bm25 | 6/16 (37.5%) | 8/16 (50.0%) | 10/16 (62.5%) | 0.458 | 3/15 (20.0%) | 0.500 | n/a | n/a | n/a |
| hybrid | 10/16 (62.5%) | 12/16 (75.0%) | 14/16 (87.5%) | 0.716 | 6/15 (40.0%) | 0.062 | n/a | n/a | n/a |
| hybrid+rerank | 6/16 (37.5%) | 10/16 (62.5%) | 10/16 (62.5%) | 0.479 | 5/14 (35.7%) | 0.310 | 18/20 (90.0%) | 3/3 (100.0%) / 0/1 (0.0%) | 1 |
| hybrid+gate | 9/16 (56.2%) | 11/16 (68.8%) | 13/16 (81.2%) | 0.653 | 6/14 (42.9%) | 0.062 | 18/20 (90.0%) | 3/3 (100.0%) / 0/1 (0.0%) | 1 |
| hybrid+blend | 6/16 (37.5%) | 9/16 (56.2%) | 9/16 (56.2%) | 0.458 | 4/14 (28.6%) | 0.360 | 18/20 (90.0%) | 3/3 (100.0%) / 0/1 (0.0%) | 1 |

### `holdout` Split (`hybrid+gate`)

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) | Ans. Wrongly Refused |
|---|---|---|---|---|---|---|---|---|---|
| hybrid+gate | 5/8 (62.5%) | 6/8 (75.0%) | 6/8 (75.0%) | 0.688 | 3/4 (75.0%) | 0.057 | 6/10 (60.0%) | 0/1 (0.0%) / 0/1 (0.0%) | 2 |

---

## ⚠️ Limitations & Notes

- **Small evaluation set:** 30 total questions (24 answerable + 6 unanswerable across `dev` and `holdout`).
- **Holdout inspected twice:** `holdout` was evaluated once at the end of P4 and a second time after adding `hybrid+gate`.
- **Refusal gate behavior:** The threshold (`-1.8`) was tuned on 4 `dev` negatives; on `holdout`, `hybrid+gate` refused 0 of 2 unanswerable questions and wrongly refused 2 answerable questions.
- **Attribution of gains:** AST chunking alone moved `dev` `hybrid` Hit@5 from `9/16` to `10/16`; most retrieval gain came from retrieval tuning (doc penalty, identifier-aware BM25, path/symbol boost, and `hybrid+gate`).
- **Live smoke query status:** Go (`gorilla/mux`) and TypeScript (`nanostores/nanostores`) returned `sufficient=True` with 5 sources; Java (`perwendel/spark`) indexed 197 files with AST symbols in Qdrant, and both Java `/query` calls timed out on upstream Gemini (`504`).
- **Single instance & public repos only:** Per-repo lock and pipeline cache live in single-process memory; `GIT_TERMINAL_PROMPT=0` prevents hangs, and private repo authentication is not implemented.

---

## 📄 License
[MIT](LICENSE)
