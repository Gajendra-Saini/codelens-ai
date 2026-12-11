# CodeLens AI Architecture

## `app/` Folders
- `api/` — FastAPI routes (`/repositories/index`, `/query`), schemas, and DI wiring.
- `core/` — Settings loaded from `.env` (`GEMINI_API_KEY`, `QDRANT_URL`) and custom exceptions.
- `repositories/` — GitHub URL validation, `git clone`, `.txt` file discovery, and chunking.
- `embeddings/` — SentenceTransformer (`all-MiniLM-L6-v2`) vector embeddings.
- `vectorstore/` — Qdrant client wrapper for upserting, searching, and deleting vectors.
- `indexing/` — Incremental file-level indexing and metadata tracking (`storage/index_metadata.json`).
- `retrieval/` — Hybrid search (Qdrant dense + BM25), RRF fusion, cross-encoder reranking, and relevance gate.
- `context/` — Formats top reranked chunks into context for the LLM.
- `generation/` — Grounded prompt builder, Gemini LLM client, and `QueryService`.

## Flows
- **Indexing (`POST /repositories/index`)**: Validate URL -> clone repo to `storage/repositories/<id>` -> discover & chunk `.txt` files -> embed chunks -> upsert into Qdrant (`codelens_chunks`) + save metadata.
- **Querying (`POST /query`)**: Check repo exists -> build/cache `RetrievalPipeline` -> dense (Qdrant) + BM25 search -> RRF fusion -> cross-encoder rerank -> relevance gate (`score >= 0.0`) -> build context -> Gemini answer.

## Commands
- **Qdrant (Docker)**:
  `docker run -d --name codelens-qdrant -p 6333:6333 -v "$(pwd)/qdrant_storage:/qdrant/storage" qdrant/qdrant`
- **Backend**:
  `cd codelens-ai && .venv/bin/uvicorn app.main:app --reload --port 8000`
- **Frontend**:
  `cd codelens-ai/frontend && npm run dev`
- **Tests**:
  Backend: `.venv/bin/python -m pytest` (requires `pip install -e ".[dev]"` and `tests/`)
  Frontend: `cd codelens-ai/frontend && npm test`
