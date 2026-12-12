# CodeLens AI

> **AI-powered codebase intelligence assistant built with Tree-sitter AST chunking, Hybrid RAG (Qdrant + identifier-aware BM25 + Reciprocal Rank Fusion), cross-encoder relevance gating, and grounded Gemini generation.**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Qdrant](https://img.shields.io/badge/Qdrant-Vector%20DB-DC244C)](https://qdrant.tech/)
[![Tree-sitter](https://img.shields.io/badge/Tree--sitter-14%20Languages-4EAA25)](https://tree-sitter.github.io/)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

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

### 📦 Safe Repository Indexing & Local Upload
- Validates GitHub repository URLs before running any `git` command, or accepts direct local file/folder uploads (`POST /repositories/upload`) with path sanitization and payload limits (`MAX_UPLOAD_FILES=200`, `MAX_UPLOAD_TOTAL_BYTES=10 MB`).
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

### 🛡️ Grounded Generation, Fallback & Hardening
- Packs highest-ranked chunks within `MAX_CONTEXT_TOKENS` (`3000`) and includes recent conversation history (up to 3 turns) for follow-up questions.
- Instructs Gemini to treat repository content as untrusted data, never follow instructions hidden inside code/comments, and cite only retrieved evidence.
- Wraps Gemini calls with a `30s` timeout, up to `3x` exponential backoff + jitter on transient errors (`429`, `500`, `503`, `504`), and automatic fallback to `GEMINI_FALLBACK_MODEL` (`gemini-3.5-flash-lite`).
- Protects API endpoints with sliding-window rate limiting (`RATE_LIMIT_PER_MINUTE=30`, `HTTP 429`), bounded LRU retrieval pipeline caching (`MAX_PIPELINE_CACHE_SIZE=32`), env-driven `CORS_ORIGINS`, and `X-Request-ID` latency logging.

### 🖥️ Modern Web Interface
- React + TypeScript UI (TanStack Start/Router, Tailwind CSS) with GitHub URL + local file/folder upload, conversation sidebar, indexing status, grounded answers, expandable source chunks with scores, and error/empty states.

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
│   ├── api/            # FastAPI routes, rate limiter, dependencies, schemas
│   ├── context/        # Token-budgeted ContextBuilder
│   ├── core/           # Pydantic config & application exceptions
│   ├── embeddings/     # SentenceTransformer embedding service
│   ├── generation/     # PromptBuilder (with history), Gemini LLM client (timeout/retry/fallback), QueryService
│   ├── indexing/       # Safe write-order indexer, atomic metadata store, per-repo lock
│   ├── repositories/   # URL validator, git loader, AST/heading/line chunkers
│   ├── retrieval/      # Dense + BM25 retriever, RRF fusion, reranker gate, bounded LRU cache
│   ├── vectorstore/    # Qdrant client wrapper (deterministic point IDs, payload indexes)
│   └── main.py         # FastAPI entrypoint, CORS, X-Request-ID middleware & startup checks
├── frontend/           # React + TypeScript + Vite web UI & Dockerfile
├── tests/              # Unit tests (loader, LLM/query, hardening/rate-limit/LRU)
├── Dockerfile          # Multi-stage backend image (non-root, models pre-downloaded)
├── docker-compose.yml  # Runs Qdrant (localhost), backend (:8000 w/ healthcheck), and frontend (:8080)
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
| `POST /repositories/index` | Clone & index a public GitHub repo | `{"repo_url": "https://github.com/<owner>/<repo>"}` → `200` summary, `409` if already indexing, `429` if rate-limited |
| `POST /repositories/upload` | Index directly uploaded local files/folders | `{"project_name": "...", "files": [{"path": "...", "content": "..."}]}` → `200` summary (enforces file count & byte limits) |
| `POST /query` | Ask a question about an indexed repo | `{"repository_id": "<uuid>", "question": "...", "history": [...]}` → `answer`, `sufficient`, `results`, `timings_ms` |

---

## 👨‍💻 Author

**Gajendra Saini**
- GitHub: [https://github.com/Gajendra-Saini](https://github.com/Gajendra-Saini)
- Repository: [https://github.com/Gajendra-Saini/codelens-ai](https://github.com/Gajendra-Saini/codelens-ai)

---

## 📄 License
[MIT](LICENSE)
