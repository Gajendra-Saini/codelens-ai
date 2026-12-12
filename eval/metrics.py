from pathlib import Path


DOC_EXTENSIONS = {".md", ".rst", ".txt"}


def is_doc_file(path: str) -> bool:
    return Path(path).suffix.lower() in DOC_EXTENSIONS


def first_hit_rank(
    retrieved: list[dict],
    expected_files: list[str],
) -> int | None:
    expected_set = set(expected_files)
    for idx, item in enumerate(retrieved, start=1):
        if item.get("path") in expected_set:
            return idx
    return None


def hit_at_k(
    retrieved: list[dict],
    expected_files: list[str],
    k: int,
) -> float:
    rank = first_hit_rank(retrieved[:k], expected_files)
    return 1.0 if rank is not None else 0.0


def reciprocal_rank(
    retrieved: list[dict],
    expected_files: list[str],
) -> float:
    rank = first_hit_rank(retrieved, expected_files)
    return 1.0 / rank if rank is not None else 0.0


def symbol_hit_at_k(
    retrieved: list[dict],
    expected_symbol: str | None,
    k: int = 5,
) -> float | None:
    if not expected_symbol:
        return None
    top_k = retrieved[:k]
    has_symbol_metadata = any(
        item.get("structure_type") not in (None, "lines", "text")
        and item.get("symbol")
        for item in top_k
    )
    if not has_symbol_metadata:
        return None
    for item in top_k:
        sym = item.get("symbol") or ""
        if sym == expected_symbol or sym.endswith(f".{expected_symbol}"):
            return 1.0
    return 0.0


def doc_share_at_k(
    retrieved: list[dict],
    k: int = 5,
) -> float:
    top_k = retrieved[:k]
    if not top_k:
        return 0.0
    doc_count = sum(1 for item in top_k if is_doc_file(item.get("path", "")))
    return doc_count / len(top_k)


def _fmt_ratio(hits: int, total: int) -> dict:
    pct = (100.0 * hits / total) if total else 0.0
    return {"hits": hits, "total": total, "pct": round(pct, 1)}


def compute_metrics(
    records: list[dict],
    has_reranker: bool,
) -> dict:
    answerable = [r for r in records if r["answerable"]]
    unanswerable = [r for r in records if not r["answerable"]]

    n_ans = len(answerable)
    h1 = sum(int(hit_at_k(r["chunks"], r["expected_files"], 1)) for r in answerable)
    h3 = sum(int(hit_at_k(r["chunks"], r["expected_files"], 3)) for r in answerable)
    h5 = sum(int(hit_at_k(r["chunks"], r["expected_files"], 5)) for r in answerable)
    mrr_sum = sum(reciprocal_rank(r["chunks"], r["expected_files"]) for r in answerable)

    sym_scores = [
        s
        for r in answerable
        if (s := symbol_hit_at_k(r["chunks"], r.get("expected_symbol"), 5)) is not None
    ]
    if sym_scores:
        sym_hits = sum(int(s) for s in sym_scores)
        symbol_hit_5 = _fmt_ratio(sym_hits, len(sym_scores))
    else:
        symbol_hit_5 = "n/a"

    code_expected = [
        r
        for r in answerable
        if r["expected_files"] and not any(is_doc_file(f) for f in r["expected_files"])
    ]
    if code_expected:
        doc_share_5 = round(
            sum(doc_share_at_k(r["chunks"], 5) for r in code_expected)
            / len(code_expected),
            3,
        )
    else:
        doc_share_5 = 0.0

    if has_reranker:
        ans_not_refused = sum(1 for r in answerable if r["sufficient"])
        unans_refused = sum(1 for r in unanswerable if not r["sufficient"])
        total_refusal = _fmt_ratio(
            ans_not_refused + unans_refused,
            len(records),
        )
        by_difficulty = {}
        for diff in ("easy", "hard"):
            subset = [r for r in unanswerable if r.get("difficulty") == diff]
            if subset:
                refused = sum(1 for r in subset if not r["sufficient"])
                by_difficulty[diff] = _fmt_ratio(refused, len(subset))
        refusal = {
            "overall": total_refusal,
            "answerable_not_refused": _fmt_ratio(ans_not_refused, n_ans),
            "answerable_wrongly_refused": n_ans - ans_not_refused,
            "unanswerable_refused": _fmt_ratio(unans_refused, len(unanswerable)),
            "by_difficulty": by_difficulty,
        }
    else:
        refusal = "n/a"

    by_category = {}
    for cat in sorted({r["category"] for r in answerable}):
        sub = [r for r in answerable if r["category"] == cat]
        ch5 = sum(int(hit_at_k(r["chunks"], r["expected_files"], 5)) for r in sub)
        cmrr = sum(reciprocal_rank(r["chunks"], r["expected_files"]) for r in sub)
        by_category[cat] = {
            "hit@5": _fmt_ratio(ch5, len(sub)),
            "mrr": round(cmrr / len(sub), 3),
        }

    by_style = {}
    for style in sorted({r["style"] for r in answerable}):
        sub = [r for r in answerable if r["style"] == style]
        sh5 = sum(int(hit_at_k(r["chunks"], r["expected_files"], 5)) for r in sub)
        smrr = sum(reciprocal_rank(r["chunks"], r["expected_files"]) for r in sub)
        by_style[style] = {
            "hit@5": _fmt_ratio(sh5, len(sub)),
            "mrr": round(smrr / len(sub), 3),
        }

    return {
        "total_questions": len(records),
        "answerable_count": n_ans,
        "unanswerable_count": len(unanswerable),
        "hit@1": _fmt_ratio(h1, n_ans),
        "hit@3": _fmt_ratio(h3, n_ans),
        "hit@5": _fmt_ratio(h5, n_ans),
        "mrr": round(mrr_sum / n_ans, 3) if n_ans else 0.0,
        "symbol_hit@5": symbol_hit_5,
        "doc_share@5": doc_share_5,
        "refusal_accuracy": refusal,
        "by_category": by_category,
        "by_style": by_style,
    }
