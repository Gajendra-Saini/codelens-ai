# Builds and caches the retrieval pipeline for indexed repositories.

from collections import OrderedDict
import logging
import threading

from app.core.config import settings
from app.repositories.loader import RepositoryLoader
from app.repositories.chunker_router import ChunkerRouter
from app.embeddings.service import EmbeddingService
from app.vectorstore.qdrant import QdrantVectorStore

from app.retrieval.retriever import Retriever
from app.retrieval.reranker import CrossEncoderReranker
from app.retrieval.relevance import RelevanceGate
from app.retrieval.pipeline import RetrievalPipeline

from app.context.builder import ContextBuilder


class RetrievalService:

    def __init__(
        self,
        repository_loader=None,
        embedding_service=None,
        vector_store=None,
        retriever=None,
        reranker=None,
        collection_name: str = "codelens_chunks",
        mode: str = "hybrid+gate",
        max_cache_size: int | None = None,
    ):

        self.repository_loader = (
            repository_loader
            or RepositoryLoader(
                storage_dir="storage/repositories"
            )
        )

        self.embedding_service = (
            embedding_service
            or EmbeddingService()
        )

        self.vector_store = (
            vector_store
            or QdrantVectorStore(
                collection_name=collection_name
            )
        )

        self.chunker = ChunkerRouter()

        self.retriever = retriever

        self.reranker = (
            reranker
            or CrossEncoderReranker()
        )

        self.mode = mode

        # Bounded thread-safe LRU cache: repository_id -> RetrievalPipeline
        self._max_cache_size = (
            max_cache_size
            if max_cache_size is not None
            else settings.max_pipeline_cache_size
        )
        self._cache_lock = threading.Lock()
        self._pipeline_cache: OrderedDict[str, RetrievalPipeline] = OrderedDict()

    def _load_chunks(self, repository):

        file_paths = (
            self.repository_loader.discover_files(
                repository
            )
        )

        code_files = (
            self.repository_loader.build_code_files(
                repository,
                file_paths,
            )
        )

        chunks = []

        for code_file in code_files:

            chunks.extend(
                self.chunker.create_chunks(
                    code_file
                )
            )

        return chunks

    def build_pipeline(
        self,
        repository,
    ):

        repository_id = str(
            repository.id
        )

        # Reuse an existing pipeline (thread-safe LRU).
        with self._cache_lock:
            cached_pipeline = self._pipeline_cache.get(repository_id)
            if cached_pipeline is not None:
                self._pipeline_cache.move_to_end(repository_id)
                return cached_pipeline

        # Build retrieval state only once.
        chunks = self._load_chunks(
            repository
        )

        retriever = (
            self.retriever
            or Retriever(
                embedding_service=self.embedding_service,
                vector_store=self.vector_store,
                chunks=chunks,
                reranker=self.reranker,
                repository_id=repository_id,
            )
        )

        relevance_gate = RelevanceGate(
            threshold=settings.relevance_threshold
        )

        context_builder = ContextBuilder()

        pipeline = RetrievalPipeline(
            retriever=retriever,
            relevance_gate=relevance_gate,
            context_builder=context_builder,
            mode=self.mode,
        )

        # Store the completed pipeline with LRU eviction.
        if self._max_cache_size > 0:
            with self._cache_lock:
                self._pipeline_cache[repository_id] = pipeline
                self._pipeline_cache.move_to_end(repository_id)
                while len(self._pipeline_cache) > self._max_cache_size:
                    evicted_id, _ = self._pipeline_cache.popitem(last=False)
                    logging.getLogger(__name__).debug(
                        "Evicted cached retrieval pipeline for repository %s",
                        evicted_id,
                    )

        return pipeline

    def invalidate_repository(
        self,
        repository_id: str,
    ):
        """
        Remove a repository's cached retrieval
        pipeline so it will be rebuilt on the
        next query.
        """
        with self._cache_lock:
            self._pipeline_cache.pop(str(repository_id), None)