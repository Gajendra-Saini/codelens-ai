# This file handles hybrid retrieval.
# It combines dense vector search and BM25 search,
# fuses their rankings with RRF, and reranks candidates.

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

    def retrieve(
        self,
        query: str,
        limit: int = 5,
        candidate_limit: int = 20,
        mode: str = "hybrid+rerank",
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
        #    (chunk_id, chunk) pairs

        candidates = [
            (
                chunk_id,
                self.chunk_lookup[chunk_id],
            )
            for chunk_id, score in rrf_results
            if chunk_id in self.chunk_lookup
        ]

        if mode == "hybrid":
            score_map = dict(rrf_results)
            return [
                {
                    "id": chunk_id,
                    "score": float(score_map[chunk_id]),
                    "chunk": chunk,
                }
                for chunk_id, chunk in candidates[:limit]
            ]

        # 5. Cross-encoder reranking

        reranked_results = self.reranker.rerank(
            query=query,
            candidates=candidates,
            limit=limit,
        )

        return reranked_results