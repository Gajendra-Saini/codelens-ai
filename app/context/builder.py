from app.core.config import settings


def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


class ContextBuilder:

    def __init__(self, max_tokens: int | None = None):
        self.max_tokens = (
            settings.max_context_tokens
            if max_tokens is None
            else max_tokens
        )

    def _format_source(self, rank: int, result: dict) -> str:
        chunk = result["chunk"]
        score = result["score"]
        return f"""===== SOURCE {rank} =====
File: {chunk.path}
Language: {chunk.language}
Relevance score: {score:.4f}

{chunk.content}
"""

    def build_with_results(self, results):
        context_parts = []
        kept_results = []
        used_tokens = 0

        for rank, result in enumerate(results, start=1):
            source = self._format_source(rank, result)
            source_tokens = estimate_tokens(source)

            if used_tokens + source_tokens > self.max_tokens:
                if not kept_results and self.max_tokens > 0:
                    max_chars = self.max_tokens * 4
                    context_parts.append(source[:max_chars])
                    kept_results.append(result)
                break

            context_parts.append(source)
            kept_results.append(result)
            used_tokens += source_tokens

        return "\n".join(context_parts), kept_results

    def build(self, results):
        context, _ = self.build_with_results(results)
        return context
