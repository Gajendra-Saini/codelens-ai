import logging
import time
from uuid import uuid4


logger = logging.getLogger(__name__)


class QueryService:

    def __init__(
        self,
        retrieval_pipeline,
        prompt_builder,
        llm_service,
    ):
        self.retrieval_pipeline = retrieval_pipeline
        self.prompt_builder = prompt_builder
        self.llm_service = llm_service

    def answer(
        self,
        query: str,
        history: list[dict[str, str]] | None = None,
    ):
        request_id = uuid4().hex[:8]
        t0 = time.perf_counter()

        retrieval_result = self.retrieval_pipeline.run(
            query=query,
        )
        retrieve_ms = round((time.perf_counter() - t0) * 1000, 2)

        if not retrieval_result["sufficient"]:
            total_ms = round((time.perf_counter() - t0) * 1000, 2)
            logger.info(
                "query request_id=%s sufficient=False retrieve_ms=%.2f generate_ms=0.00 total_ms=%.2f",
                request_id,
                retrieve_ms,
                total_ms,
            )
            return {
                "answer": (
                    "Sufficient evidence was not found "
                    "in the repository."
                ),
                "sufficient": False,
                "results": [],
                "timings_ms": {
                    "retrieve": retrieve_ms,
                    "generate": 0.0,
                    "total": total_ms,
                },
            }

        prompts = self.prompt_builder.build(
            query=query,
            context=retrieval_result["context"],
            history=history,
        )

        t_gen = time.perf_counter()
        answer = self.llm_service.generate(
            system_prompt=prompts["system"],
            user_prompt=prompts["user"],
        )
        generate_ms = round((time.perf_counter() - t_gen) * 1000, 2)
        total_ms = round((time.perf_counter() - t0) * 1000, 2)

        logger.info(
            "query request_id=%s sufficient=True retrieve_ms=%.2f generate_ms=%.2f total_ms=%.2f",
            request_id,
            retrieve_ms,
            generate_ms,
            total_ms,
        )

        return {
            "answer": answer,
            "sufficient": True,
            "results": retrieval_result["results"],
            "timings_ms": {
                "retrieve": retrieve_ms,
                "generate": generate_ms,
                "total": total_ms,
            },
        }
