# This file handles hybrid retrieval.
# It combines dense vector search and BM25 search,
# fuses their rankings with RRF, and reranks candidates.

from pathlib import Path
import re

from rank_bm25 import BM25Okapi

from app.retrieval.rrf import ReciprocalRankFusion
from app.retrieval.reranker import CrossEncoderReranker


class Retriever:

    def __init__(
        self,
        embedding_service,
        vector_store,
        chunks,
        rrf=None,
        reranker=None,
        repository_id: str | None = None,
    ):
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.chunks = chunks
        self.repository_id = repository_id

        self.rrf = rrf or ReciprocalRankFusion()
        self.reranker = reranker or CrossEncoderReranker()

        # Create a stable ID for every chunk.
        #
        # Format:
        # ("path/to/file.txt", chunk_index)

        self.chunk_ids = []

        path_counters = {}

        for chunk in self.chunks:
            path = str(chunk.path)

            chunk_index = path_counters.get(
                path,
                0,
            )

            chunk_id = (
                path,
                chunk_index,
            )

            self.chunk_ids.append(chunk_id)

            path_counters[path] = (
                chunk_index + 1
            )

        self.chunk_lookup = {
            chunk_id: chunk
            for chunk_id, chunk in zip(
                self.chunk_ids,
                self.chunks,
            )
        }

        # -----------------------------
        # BM25 index
        # -----------------------------

        self.documents = [
            raw
            if isinstance(
                (raw := getattr(chunk, "embedding_text", None)),
                str,
            )
            else chunk.content
            for chunk in self.chunks
        ]

        tokenized_documents = [
            self._tokenize(document)
            for document in self.documents
        ]

        self.bm25 = BM25Okapi(
            tokenized_documents
        )

    # -----------------------------
    # Tokenization
    # -----------------------------

    def _tokenize(
        self,
        text: str,
    ) -> list[str]:
        raw_tokens = re.findall(r"\b\w+\b", text)
        tokens: list[str] = []
        for tok in raw_tokens:
            lower = tok.lower()
            tokens.append(lower)
            parts = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z]|$)|\d+", tok)
            if len(parts) > 1:
                tokens.extend(p.lower() for p in parts)
            elif "_" in tok:
                tokens.extend(p.lower() for p in tok.split("_") if p)
        return tokens

    # -----------------------------
    # Dense retrieval
    # -----------------------------

    def dense_retrieve(
        self,
        query: str,
        limit: int = 20,
    ):

        query_vector = (
            self.embedding_service.embed_text(
                query
            )
        )

        if self.repository_id is not None:
            return self.vector_store.search(
                query_vector,
                limit=limit,
                repository_id=self.repository_id,
            )

        return self.vector_store.search(
            query_vector,
            limit=limit,
        )

    # -----------------------------
    # BM25 retrieval
    # -----------------------------

    def bm25_retrieve(
        self,
        query: str,
        limit: int = 20,
    ):

        tokenized_query = self._tokenize(
            query
        )

        scores = self.bm25.get_scores(
            tokenized_query
        )

        ranked_ids = sorted(
            range(len(scores)),
            key=lambda index: scores[index],
            reverse=True,
        )[:limit]

        return [
            {
                "id": self.chunk_ids[chunk_id],
                "score": scores[chunk_id],
                "chunk": self.chunks[chunk_id],
            }
            for chunk_id in ranked_ids
        ]

    # -----------------------------
    # Full retrieval pipeline
    # -----------------------------

    def _is_doc_path(self, path_str: str) -> bool:
        return Path(path_str).suffix.lower() in {".md", ".rst", ".txt"}

    def _is_doc_query(self, query: str) -> bool:
        q = query.lower()
        return any(
            w in q
            for w in ("readme", "architecture", "documentation", "docs", "markdown")
        )

    def _matches_query_hint(self, query: str, chunk) -> bool:
        q = query.lower()
        path_str = str(getattr(chunk, "path", "")).lower()
        stem = Path(path_str).stem
        if stem and len(stem) >= 3 and stem in q:
            return True
        name = getattr(chunk, "name", None)
        if isinstance(name, str) and len(name) >= 3 and name.lower() in q:
            return True
        parent = getattr(chunk, "parent", None)
        if isinstance(parent, str) and len(parent) >= 3 and parent.lower() in q:
            return True
        return False

    def _rank_rrf_candidates(self, query: str, rrf_results):
        doc_query = self._is_doc_query(query)
        scored = []
        for chunk_id, score in rrf_results:
            if chunk_id not in self.chunk_lookup:
                continue
            chunk = self.chunk_lookup[chunk_id]
            adj = float(score)
            if not doc_query and self._is_doc_path(str(chunk_id[0])):
                adj *= 0.45
            if self._matches_query_hint(query, chunk):
                adj *= 1.5
            scored.append((chunk_id, adj, chunk))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored

    def retrieve(
        self,
        query: str,
        limit: int = 5,
        candidate_limit: int = 30,
        mode: str = "hybrid+gate",
    ):
        if mode == "dense":
            dense_results = self.dense_retrieve(
                query,
                limit=limit,
            )
            return [
                {
                    "id": (
                        result.payload["path"],
                        result.payload["chunk_index"],
                    ),
                    "score": float(getattr(result, "score", 0.0)),
                    "chunk": self.chunk_lookup[
                        (
                            result.payload["path"],
                            result.payload["chunk_index"],
                        )
                    ],
                }
                for result in dense_results
                if (
                    result.payload["path"],
                    result.payload["chunk_index"],
                )
                in self.chunk_lookup
            ][:limit]

        if mode == "bm25":
            bm25_results = self.bm25_retrieve(
                query,
                limit=limit,
            )
            return [
                {
                    "id": result["id"],
                    "score": float(result["score"]),
                    "chunk": self.chunk_lookup[result["id"]],
                }
                for result in bm25_results
                if result["id"] in self.chunk_lookup
            ][:limit]

        # 1. Dense retrieval

        dense_results = self.dense_retrieve(
            query,
            limit=candidate_limit,
        )

        dense_ids = [
            (
                result.payload["path"],
                result.payload["chunk_index"],
            )
            for result in dense_results
        ]

        # 2. BM25 retrieval

        bm25_results = self.bm25_retrieve(
            query,
            limit=candidate_limit,
        )

        bm25_ids = [
            result["id"]
            for result in bm25_results
        ]

        # 3. Reciprocal Rank Fusion

        rrf_results = self.rrf.fuse(
            [
                dense_ids,
                bm25_ids,
            ]
        )

        # 4. Convert RRF IDs into
        #    (chunk_id, chunk) pairs with doc penalty & path/symbol boost

        ranked = self._rank_rrf_candidates(query, rrf_results)
        candidates = [(chunk_id, chunk) for chunk_id, _, chunk in ranked]

        if mode == "hybrid":
            return [
                {
                    "id": chunk_id,
                    "score": adj,
                    "chunk": chunk,
                }
                for chunk_id, adj, chunk in ranked[:limit]
            ]

        # 5. Cross-encoder reranking

        reranked_results = self.reranker.rerank(
            query=query,
            candidates=candidates,
            limit=max(limit, min(len(candidates), 15)),
        )

        if mode == "hybrid+gate":
            max_rerank = max(
                (float(item["score"]) for item in reranked_results),
                default=-10.0,
            )
            return [
                {
                    "id": chunk_id,
                    "score": max_rerank,
                    "rrf_score": adj,
                    "chunk": chunk,
                }
                for chunk_id, adj, chunk in ranked[:limit]
            ]

        if mode == "hybrid+blend":
            rrf_rank = {
                chunk_id: idx
                for idx, (chunk_id, _, _) in enumerate(ranked, start=1)
            }
            rerank_sorted = sorted(
                reranked_results,
                key=lambda x: float(x["score"]),
                reverse=True,
            )
            rerank_rank = {
                item["id"]: idx
                for idx, item in enumerate(rerank_sorted, start=1)
            }
            rerank_scores = {
                item["id"]: float(item["score"])
                for item in reranked_results
            }
            chunk_map = {chunk_id: chunk for chunk_id, _, chunk in ranked}
            blended = []
            for chunk_id in rerank_scores:
                r1 = rrf_rank.get(chunk_id, 50)
                r2 = rerank_rank.get(chunk_id, 50)
                blend = 0.7 * (1.0 / (60 + r1)) + 0.3 * (1.0 / (60 + r2))
                blended.append(
                    {
                        "id": chunk_id,
                        "score": rerank_scores[chunk_id],
                        "blend_score": blend,
                        "chunk": chunk_map[chunk_id],
                    }
                )
            blended.sort(key=lambda x: x["blend_score"], reverse=True)
            return blended[:limit]

        doc_query = self._is_doc_query(query)
        for item in reranked_results:
            chunk = item["chunk"]
            if not doc_query and self._is_doc_path(str(item["id"][0])):
                item["score"] = float(item["score"]) - 2.0
            if self._matches_query_hint(query, chunk):
                item["score"] = float(item["score"]) + 1.5

        reranked_results.sort(key=lambda x: float(x["score"]), reverse=True)
        return reranked_results[:limit]