# CodeLens AI

> **AI-powered codebase intelligence assistant built with Tree-sitter AST chunking, Hybrid RAG (Qdrant + identifier-aware BM25 + Reciprocal Rank Fusion), cross-encoder relevance gating, and grounded Gemini generation.**

CodeLens AI lets developers point the system at any public GitHub repository and ask natural-language questions about the codebase.

Instead of dumping an entire repository into an LLM, CodeLens builds a structured, searchable index of the code, retrieves only the most relevant functions, classes, and docs, verifies relevance with a cross-encoder gate, and generates an answer grounded in exact file paths, symbols, and line numbers.

---

## ✨ What is CodeLens AI?

Understanding an unfamiliar codebase takes hours of jumping across files.

A developer often needs to answer questions like:

- Where is authentication handled?
- Which file configures timeouts or database connections?
- How does a specific class or function work?
- Which component is responsible for a particular feature?
- What happens when an API request fails or times out?

Traditional keyword search (`grep`) misses semantic meaning, while pasting an entire repository into an LLM is slow, expensive, and exceeds context limits.

**CodeLens AI combines code-aware parsing, keyword + semantic retrieval, relevance gating, and grounded LLM generation.**

The high-level flow looks like this:

```text
GitHub Repository
       │
       ▼
Validate & Safe Clone (depth=1, timeouts, size limit)
       │
       ▼
File Discovery (skips secrets, binaries, node_modules, generated files)
       │
       ▼
Code-Aware Chunking (14 Tree-sitter AST langs │ MD/RST headings │ line fallback)
       │
       ▼
Embeddings (all-MiniLM-L6-v2)
       │
       ▼
Qdrant Vector Database (filtered by repository_id)
       │
       │       User Question
       │             │
       │             ▼
       │       Dense Retrieval (Qdrant)
       │             +
       │       Identifier-Aware BM25
       │             │
       │             ▼
       │      Reciprocal Rank Fusion (RRF)
       │       + Doc Penalty & Path/Symbol Boost
       │             │
       │             ▼
       │      Cross-Encoder Relevance Gate
       │             │
       │             ▼
       │       Context Builder (token budget)
       │             │
       │             ▼
       │        Prompt Builder (injection defense)
       │             │
       │             ▼
       │          Gemini LLM (30s timeout, 3x retry)
       │             │
       │             ▼
       └────── Grounded Answer + Exact Sources
```

---

## 🚀 Features

### 📦 Safe Repository Indexing
- Validates GitHub repository URLs before running any `git` command.
- Normalizes URLs (casing, `.git`, trailing slashes) into a deterministic `repository_id`.
- Clones with `--depth 1`, `GIT_TERMINAL_PROMPT=0`, strict timeouts (`120s` clone, `60s` pull), and a configurable `MAX_REPO_SIZE_MB` limit (default `500 MB`).
- Protects against duplicate concurrent runs with a per-repository lock (`HTTP 409` if already indexing).
- Automatically skips secrets (`.env`, `*.pem`, `*.key`, `id_rsa*`, `*.p12`), lock files, minified/generated files (`DO NOT EDIT`), large files (`> 200 KB`, `.json > 50 KB`), and dependency/build folders.
- Incremental indexing: re-indexes a file only when its SHA-256 hash, `chunker_version`, or `embedding_model` changes, and cleans up deleted files.

### 🌳 Multi-Language AST Chunking
- Parses source code into meaningful symbols (functions, classes, methods, structs, interfaces, enums, traits) using **Tree-sitter** across **14 languages**.
- Splits Markdown/reStructuredText by headings and gracefully falls back to line-based chunking for config files or files with syntax errors.

### 🔍 Hybrid Retrieval + Tuning
- Combines **Dense semantic retrieval** (Qdrant + `all-MiniLM-L6-v2`) and **Identifier-aware BM25** (splits `snake_case` and `camelCase` identifiers).
- Fuses rankings using **Reciprocal Rank Fusion (RRF)** (`k = 60`), applies a mild doc penalty so `.md` files don't drown out source code, and boosts chunks whose file path or symbol name appears in the question.

### 🎯 Cross-Encoder Relevance Gate
- Evaluates top candidates with `cross-encoder/ms-marco-MiniLM-L-6-v2` against `RELEVANCE_THRESHOLD` (default `-1.8`).
- Refuses out-of-scope questions early without wasting an LLM call.

### 🛡️ Grounded Generation & Prompt Injection Defense
- Packs highest-ranked chunks within `MAX_CONTEXT_TOKENS` (`3000`).
- Instructs Gemini to treat repository content as untrusted data, never follow instructions hidden inside code/comments, and cite only retrieved evidence.
- Wraps Gemini calls with a `30s` timeout and up to `3x` exponential backoff + jitter on transient errors (`429`, `500`, `503`, `504`).

### 🖥️ Modern Web Interface
- React + TypeScript UI (TanStack Router, Tailwind CSS) with repository URL input, indexing status, question input, grounded answers, expandable source chunks with scores, and error/empty states.

---

## 🧠 Why RAG Instead of Sending the Whole Repo?

```text
Naive Approach:   Repository ──▶ LLM ──▶ Slow, expensive, hits token limits, hallucinates
CodeLens AI:      Repository ──▶ AST Index ──▶ Hybrid Retrieve ──▶ Gate ──▶ Grounded Answer
```

1. **Context Limits:** Real repositories can contain hundreds of thousands of lines of code.
2. **Cost & Latency:** Sending only the top relevant chunks keeps token usage bounded (`MAX_CONTEXT_TOKENS=3000`).
3. **Less Noise, Fewer Hallucinations:** Focused AST chunks with file paths and symbol names give the LLM clear, verifiable evidence.

---

## 🏗️ Complete Architecture

```text
                         ┌──────────────────────┐
                         │      Frontend        │
                         │  React + TypeScript  │
                         └──────────┬───────────┘
                                    │ HTTP
                                    ▼
                         ┌──────────────────────┐
                         │       FastAPI        │
                         │      REST API        │
                         └──────────┬───────────┘
                                    │
                     ┌──────────────┴──────────────┐
                     │                             │
                     ▼                             ▼
          ┌────────────────────┐        ┌────────────────────┐
          │ Repository         │        │ Query              │
          │ Indexing           │        │ Pipeline           │
          └─────────┬──────────┘        └─────────┬──────────┘
                    │                             │
                    ▼                             ▼
          ┌────────────────────┐        ┌────────────────────┐
          │ Repository Loader  │        │ Hybrid Retrieval   │
          └─────────┬──────────┘        └─────────┬──────────┘
                    │                             │
                    ▼                             ├──────────────┐
          ┌────────────────────┐                  │              │
          │ Chunker Router     │                  ▼              ▼
          │ (AST/Headings/Line)│             ┌────────┐      ┌────────┐
          └─────────┬──────────┘             │ Qdrant │      │  BM25  │
                    │                        └───┬────┘      └───┬────┘
                    ▼                            │               │
          ┌────────────────────┐                 └───────┬───────┘
          │ Embedding Service  │                         │
          │ (all-MiniLM-L6-v2) │                         ▼
          └─────────┬──────────┘                 ┌────────────────┐
                    │                            │ RRF + Boosting │
                    ▼                            └───────┬────────┘
          ┌────────────────────┐                         │
          │ Qdrant             │                         ▼
          │ Vector Database    │                 ┌────────────────┐
          └────────────────────┘                 │ Cross-Encoder  │
                                                 │ Relevance Gate │
                                                 └───────┬────────┘
                                                         │
                                                         ▼
                                                 ┌────────────────┐
                                                 │ Context &      │
                                                 │ Prompt Builder │
                                                 └───────┬────────┘
                                                         │
                                                         ▼
                                                 ┌────────────────┐
                                                 │ Gemini LLM     │
                                                 └───────┬────────┘
                                                         │
                                                         ▼
                                                  Answer + Sources
```

---

## 🔍 How the Query Pipeline Works

### Step 1 — Dense Retrieval
The user's question is embedded with `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions) and searched against Qdrant using cosine similarity, strictly filtered by `repository_id`.
- Great for semantic questions like *"Where are user login sessions persisted?"* even when exact wording differs.

### Step 2 — Identifier-Aware BM25
Code queries often mention exact names like `getErrorMap`, `auth_flow`, or `StrictSlash`. CodeLens tokenizes identifiers on `snake_case` and `camelCase` boundaries so lexical search catches exact symbols.

### Step 3 — Reciprocal Rank Fusion (RRF) + Tuning
Dense and BM25 rankings are fused using:
```text
RRF(d) = Σ 1 / (60 + rank(d))
```
A mild doc penalty prevents `.md` files from crowding out source code, and chunks whose path or symbol appears in the question receive a boost.

### Step 4 — Cross-Encoder Gate
Candidates are scored together with the question by `cross-encoder/ms-marco-MiniLM-L-6-v2`. If the top score falls below `RELEVANCE_THRESHOLD` (`-1.8`), CodeLens stops early and returns:
```text
Sufficient evidence was not found in the repository.
```

### Step 5 — Context Builder, Prompt Builder & Gemini
Chunks are packed up to `MAX_CONTEXT_TOKENS` (`3000`). The returned `sources` match the exact chunks included in the prompt. Gemini generates the answer with a `30s` timeout and automatic retry on transient errors.

---

## 🌐 Supported Languages

| Strategy | Supported Extensions |
| :--- | :--- |
| **🌳 Tree-sitter AST** (`v3-ast-headings-lines`) | Python (`.py`), JavaScript (`.js`, `.jsx`, `.mjs`, `.cjs`), TypeScript (`.ts`), TSX (`.tsx`), Java (`.java`), Go (`.go`), Rust (`.rs`), C (`.c`, `.h`), C++ (`.cpp`, `.hpp`), C# (`.cs`), Ruby (`.rb`), PHP (`.php`), Kotlin (`.kt`, `.kts`), Swift (`.swift`) |
| **📑 Heading-based** | Markdown (`.md`), reStructuredText (`.rst`) |
| **📄 Line-based fallback** | `.txt`, `.json`, `.yaml`, `.yml`, `.toml`, `.ini`, `.cfg`, `.xml`, `.sh`, `.bash`, `.zsh`, `.sql`, `.html`, `.css`, `.scss`, `.vue`, `.svelte`, plus syntax-error fallback |

---

## 🧰 Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Backend** | Python 3.12+, FastAPI, Uvicorn, Pydantic Settings |
| **Parsing** | `tree-sitter`, `tree-sitter-language-pack` |
| **Embeddings & Gate** | `sentence-transformers` (`all-MiniLM-L6-v2`, `ms-marco-MiniLM-L-6-v2`) |
| **Vector DB & Search** | Qdrant (`codelens_chunks`, 384-dim Cosine), `rank-bm25` |
| **LLM** | Google Gemini (`google-genai`) |
| **Frontend** | React, TypeScript, TanStack Start/Router, Vite, Tailwind CSS |
| **Deployment** | Docker & Docker Compose |

---

## 📁 Project Structure

```text
codelens-ai/
├── app/
│   ├── api/            # FastAPI routes, dependencies, request/response schemas
│   ├── context/        # Token-budgeted ContextBuilder
│   ├── core/           # Pydantic config & application exceptions
│   ├── embeddings/     # SentenceTransformer embedding service
│   ├── generation/     # PromptBuilder, Gemini LLM client (timeout/retry), QueryService
│   ├── indexing/       # Safe write-order indexer, atomic metadata store, per-repo lock
│   ├── repositories/   # URL validator, git loader, AST/heading/line chunkers
│   ├── retrieval/      # Dense + BM25 retriever, RRF fusion, reranker gate, pipeline cache
│   ├── vectorstore/    # Qdrant client wrapper (deterministic point IDs, payload indexes)
│   └── main.py         # FastAPI entrypoint & startup checks
├── frontend/           # React + TypeScript + Vite web UI & Dockerfile
├── Dockerfile          # Multi-stage backend image (non-root, models pre-downloaded)
├── docker-compose.yml  # Runs Qdrant, backend (:8000), and frontend (:8080)
├── pyproject.toml      # Python dependencies & package config
├── .env.example        # Environment variable template
└── LICENSE             # MIT License
```

---

## 🚀 Quick Start (Docker Compose)

You only need **Docker** and a **[Google Gemini API key](https://aistudio.google.com/)**.

### 1. Clone the repository
```bash
git clone https://github.com/Gajendra-Saini/codelens-ai.git
cd codelens-ai
```

### 2. Configure `.env`
```bash
cp .env.example .env
```
Open `.env` and add your key:
```env
GEMINI_API_KEY=your_gemini_api_key
```

### 3. Build and start all services
```bash
docker compose up -d --build
```

That's it! Open **[http://localhost:8080](http://localhost:8080)** in your browser.

Verify backend health anytime:
```bash
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

---

## 🔌 API Reference

| Method & Endpoint | Description | Request Body / Response |
| :--- | :--- | :--- |
| `GET /health` | Liveness probe | `{"status": "ok"}` |
| `GET /ready` | Readiness probe | Checks Qdrant reachability, model state, and API key presence |
| `POST /repositories/index` | Clone & index a public GitHub repo | `{"repo_url": "https://github.com/<owner>/<repo>"}` → `200` summary or `409` if already indexing |
| `POST /query` | Ask a question about an indexed repo | `{"repository_id": "<uuid>", "question": "..."}` (1–1000 chars) → `answer`, `sufficient`, `results`, `timings_ms` |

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

## 👨‍💻 Author

**Gajendra Saini**
- GitHub: [https://github.com/Gajendra-Saini](https://github.com/Gajendra-Saini)
- Repository: [https://github.com/Gajendra-Saini/codelens-ai](https://github.com/Gajendra-Saini/codelens-ai)

---

## 📄 License
[MIT](LICENSE)
