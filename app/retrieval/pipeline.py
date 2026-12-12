class RetrievalPipeline:

    def __init__(
        self,
        retriever,
        relevance_gate,
        context_builder,
        mode: str = "hybrid+gate",
    ):
        self.retriever = retriever
        self.relevance_gate = relevance_gate
        self.context_builder = context_builder
        self.mode = mode

    def run(
        self,
        query: str,
        limit: int = 5,
    ):

        # 1. Retrieve candidates
        retrieve_kwargs = {
            "query": query,
            "limit": limit,
        }
        if self.mode != "hybrid+rerank":
            retrieve_kwargs["mode"] = self.mode

        results = self.retriever.retrieve(**retrieve_kwargs)

        # 2. Check evidence (reranker-gated modes only)
        if self.mode in {"hybrid+rerank", "hybrid+gate", "hybrid+blend"}:
            decision = self.relevance_gate.filter(results)
        else:
            decision = {
                "sufficient": len(results) > 0,
                "results": results,
            }

        # 3. Stop if evidence is insufficient
        if not decision["sufficient"]:
            return {
                "sufficient": False,
                "context": None,
                "results": [],
            }

        # 4. Build context within token budget
        if hasattr(self.context_builder, "build_with_results"):
            context, kept_results = (
                self.context_builder.build_with_results(
                    decision["results"]
                )
            )
        else:
            kept_results = decision["results"]
            context = self.context_builder.build(
                kept_results
            )

        return {
            "sufficient": True,
            "context": context,
            "results": kept_results,
        }