import argparse
import json
from pathlib import Path
import subprocess
from uuid import NAMESPACE_URL, UUID, uuid5

from app.embeddings.service import EmbeddingService
from app.indexing.indexer import Indexer
from app.indexing.metadata import IndexMetadataStore
from app.indexing.repository_indexer import RepositoryIndexer
from app.indexing.repository_indexer_service import RepositoryIndexingService
from app.repositories.loader import RepositoryLoader
from app.repositories.models import Repository
from app.repositories.chunker_router import ChunkerRouter
from app.retrieval.service import RetrievalService
from app.vectorstore.qdrant import QdrantVectorStore
from eval.metrics import compute_metrics


DEFAULT_REPO_URL = "https://github.com/Gajendra-Saini/codelens-ai"
DEFAULT_COMMIT = "d5953c6635313ccf3e4283e11a3bf8370b3863a8"
QUESTIONS_PATH = Path(__file__).parent / "questions.jsonl"
RESULTS_DIR = Path(__file__).parent / "results"
ALL_CONFIGS = ["dense", "bm25", "hybrid", "hybrid+rerank", "hybrid+gate", "hybrid+blend"]


class SnapshotLoader(RepositoryLoader):
    def __init__(self, storage_dir: Path, repo_url: str, commit_sha: str):
        super().__init__(storage_dir=str(storage_dir))
        self.repo_url = repo_url
        self.commit_sha = commit_sha

    def _get_repository_id(self, repo_url: str) -> UUID:
        return uuid5(NAMESPACE_URL, f"eval:{repo_url}:{self.commit_sha}")

    def clone(self, repo_url: str) -> Repository:
        repo_id = self._get_repository_id(repo_url)
        dest = self.storage_dir / str(repo_id)
        if not dest.exists() or not any(dest.iterdir()):
            dest.mkdir(parents=True, exist_ok=True)
            proc = subprocess.Popen(
                ["git", "archive", self.commit_sha],
                stdout=subprocess.PIPE,
            )
            subprocess.check_call(["tar", "-x", "-C", str(dest)], stdin=proc.stdout)
            proc.wait()
        return Repository(id=repo_id, path=dest)


def _format_symbol(chunk) -> str:
    if chunk.parent:
        return f"{chunk.parent}.{chunk.name}"
    return chunk.name


def _format_pct(metric) -> str:
    if isinstance(metric, str):
        return metric
    return f"{metric['hits']}/{metric['total']} ({metric['pct']}%)"


def render_markdown_table(
    split: str,
    commit_sha: str,
    chunker_version: str,
    embedding_model: str,
    results_by_config: dict[str, dict],
) -> str:
    lines = [
        f"# CodeLens AI Retrieval Evaluation ({split} split)",
        "",
        f"- **Pinned Commit**: `{commit_sha}`",
        f"- **Chunker Version**: `{chunker_version}`",
        f"- **Embedding Model**: `{embedding_model}`",
        "",
        "| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) | Ans. Wrongly Refused |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for cfg, data in results_by_config.items():
        m = data["metrics"]
        ref = m["refusal_accuracy"]
        if ref == "n/a":
            ref_overall = "n/a"
            ref_diff = "n/a"
            wrong_ref = "n/a"
        else:
            ref_overall = _format_pct(ref["overall"])
            easy = _format_pct(ref["by_difficulty"].get("easy", "n/a"))
            hard = _format_pct(ref["by_difficulty"].get("hard", "n/a"))
            ref_diff = f"{easy} / {hard}"
            wrong_ref = str(ref.get("answerable_wrongly_refused", 0))

        lines.append(
            f"| {cfg} | {_format_pct(m['hit@1'])} | {_format_pct(m['hit@3'])} | "
            f"{_format_pct(m['hit@5'])} | {m['mrr']:.3f} | "
            f"{_format_pct(m['symbol_hit@5'])} | {m['doc_share@5']:.3f} | "
            f"{ref_overall} | {ref_diff} | {wrong_ref} |"
        )

    lines.append("")
    lines.append("## Breakdown by Style & Category")
    target_cfg = (
        "hybrid+gate"
        if "hybrid+gate" in results_by_config
        else ("hybrid+rerank" if "hybrid+rerank" in results_by_config else next(iter(results_by_config)))
    )
    tm = results_by_config[target_cfg]["metrics"]
    lines.append("")
    lines.append("| Style | Hit@5 | MRR |")
    lines.append("|---|---|---|")
    for style, sm in tm["by_style"].items():
        lines.append(f"| {style} | {_format_pct(sm['hit@5'])} | {sm['mrr']:.3f} |")

    lines.append("")
    lines.append("| Category | Hit@5 | MRR |")
    lines.append("|---|---|---|")
    for cat, cm in tm["by_category"].items():
        lines.append(f"| {cat} | {_format_pct(cm['hit@5'])} | {cm['mrr']:.3f} |")

    return "\n".join(lines) + "\n"


def run_evaluation(
    repo_url: str,
    commit_sha: str,
    configs: list[str],
    top_k: int,
    split: str,
    collection_name: str,
    output_md: Path,
) -> dict:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    eval_storage = Path("storage/eval_repos")
    eval_meta = Path("storage/eval_index_metadata.json")

    loader = SnapshotLoader(
        storage_dir=eval_storage,
        repo_url=repo_url,
        commit_sha=commit_sha,
    )
    embedding_service = EmbeddingService()
    vector_store = QdrantVectorStore(collection_name=collection_name)
    chunker = ChunkerRouter()
    indexer = Indexer(metadata_store=IndexMetadataStore(metadata_path=str(eval_meta)))
    repo_indexer = RepositoryIndexer(
        indexer=indexer,
        chunker=chunker,
        embedding_service=embedding_service,
        vector_store=vector_store,
    )
    indexing_service = RepositoryIndexingService(
        repository_loader=loader,
        repository_indexer=repo_indexer,
    )

    index_summary = indexing_service.index_repository(repo_url)
    repository = loader.clone(repo_url)

    all_questions = [
        json.loads(line)
        for line in QUESTIONS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    questions = [q for q in all_questions if q["split"] == split]

    results_by_config = {}
    for cfg in configs:
        retrieval_service = RetrievalService(
            repository_loader=loader,
            embedding_service=embedding_service,
            vector_store=vector_store,
            collection_name=collection_name,
            mode=cfg,
        )
        pipeline = retrieval_service.build_pipeline(repository)

        records = []
        for q in questions:
            out = pipeline.run(query=q["question"], limit=top_k)
            raw_chunks = [
                {
                    "path": str(item["chunk"].path),
                    "symbol": _format_symbol(item["chunk"]),
                    "structure_type": item["chunk"].structure_type,
                    "start_line": item["chunk"].start_line,
                    "end_line": item["chunk"].end_line,
                    "score": round(float(item["score"]), 4),
                }
                for item in out["results"]
            ]
            records.append(
                {
                    "id": q["id"],
                    "split": q["split"],
                    "author": q["author"],
                    "style": q["style"],
                    "category": q["category"],
                    "answerable": q["answerable"],
                    "difficulty": q.get("difficulty"),
                    "expected_files": q["expected_files"],
                    "expected_symbol": q.get("expected_symbol"),
                    "sufficient": out["sufficient"],
                    "chunks": raw_chunks,
                }
            )

        metrics = compute_metrics(
            records=records,
            has_reranker=(cfg in {"hybrid+rerank", "hybrid+gate", "hybrid+blend"}),
        )
        results_by_config[cfg] = {
            "metrics": metrics,
            "questions": records,
        }

    payload = {
        "commit_sha": commit_sha,
        "repository_id": index_summary["repository_id"],
        "chunker_version": getattr(chunker, "VERSION", "unknown"),
        "embedding_model": embedding_service.model_name,
        "collection_name": collection_name,
        "split": split,
        "top_k": top_k,
        "configs": results_by_config,
    }

    json_path = output_md.with_suffix(".json")
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md_text = render_markdown_table(
        split=split,
        commit_sha=commit_sha,
        chunker_version=payload["chunker_version"],
        embedding_model=payload["embedding_model"],
        results_by_config=results_by_config,
    )
    output_md.write_text(md_text, encoding="utf-8")
    return payload


def main():
    parser = argparse.ArgumentParser(description="Run CodeLens AI retrieval evaluation")
    parser.add_argument("--repo-url", default=DEFAULT_REPO_URL)
    parser.add_argument("--commit", default=DEFAULT_COMMIT)
    parser.add_argument(
        "--config",
        default="all",
        choices=["all", *ALL_CONFIGS],
    )
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--split", default="dev", choices=["dev", "holdout"])
    parser.add_argument("--collection", default="codelens_eval")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    configs = ALL_CONFIGS if args.config == "all" else [args.config]
    output_md = (
        Path(args.output)
        if args.output
        else RESULTS_DIR / ("baseline.md" if args.split == "dev" and args.config == "all" else f"{args.split}-{args.config}.md")
    )

    run_evaluation(
        repo_url=args.repo_url,
        commit_sha=args.commit,
        configs=configs,
        top_k=args.top_k,
        split=args.split,
        collection_name=args.collection,
        output_md=output_md,
    )
    print(output_md.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
