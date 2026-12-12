from eval.metrics import (
    compute_metrics,
    doc_share_at_k,
    hit_at_k,
    reciprocal_rank,
    symbol_hit_at_k,
)


def test_hit_at_k_and_mrr():
    chunks = [
        {"path": "README.md", "symbol": "README.md", "structure_type": "lines"},
        {"path": "app/a.py", "symbol": "a.py", "structure_type": "lines"},
        {"path": "app/b.py", "symbol": "b.py", "structure_type": "lines"},
    ]

    assert hit_at_k(chunks, ["app/a.py", "app/b.py"], 1) == 0.0
    assert hit_at_k(chunks, ["app/a.py", "app/b.py"], 3) == 1.0
    assert reciprocal_rank(chunks, ["app/a.py", "app/b.py"]) == 0.5
    assert reciprocal_rank(chunks, ["missing.py"]) == 0.0


def test_symbol_hit_na_for_line_chunks_and_hits_for_ast_chunks():
    line_chunks = [
        {"path": "app/a.py", "symbol": "a.py", "structure_type": "lines"},
    ]
    assert symbol_hit_at_k(line_chunks, "my_func", 5) is None

    ast_chunks = [
        {"path": "app/a.py", "symbol": "MyClass.my_func", "structure_type": "method"},
    ]
    assert symbol_hit_at_k(ast_chunks, "my_func", 5) == 1.0
    assert symbol_hit_at_k(ast_chunks, "other_func", 5) == 0.0


def test_doc_share_at_k():
    chunks = [
        {"path": "README.md"},
        {"path": "ARCHITECTURE.md"},
        {"path": "app/a.py"},
        {"path": "app/b.py"},
        {"path": "notes.txt"},
    ]
    assert doc_share_at_k(chunks, 5) == 0.6


def test_compute_metrics_refusal_and_breakdowns():
    records = [
        {
            "id": "q1",
            "answerable": True,
            "category": "indexing",
            "style": "natural",
            "expected_files": ["app/a.py"],
            "expected_symbol": "fn_a",
            "sufficient": True,
            "chunks": [
                {"path": "app/a.py", "symbol": "a.py", "structure_type": "lines"},
                {"path": "README.md", "symbol": "README.md", "structure_type": "lines"},
            ],
        },
        {
            "id": "q2",
            "answerable": False,
            "difficulty": "easy",
            "category": "infra",
            "style": "natural",
            "expected_files": [],
            "expected_symbol": None,
            "sufficient": False,
            "chunks": [],
        },
        {
            "id": "q3",
            "answerable": False,
            "difficulty": "hard",
            "category": "retrieval",
            "style": "natural",
            "expected_files": [],
            "expected_symbol": None,
            "sufficient": True,
            "chunks": [],
        },
    ]

    with_rerank = compute_metrics(records, has_reranker=True)
    assert with_rerank["hit@1"] == {"hits": 1, "total": 1, "pct": 100.0}
    assert with_rerank["symbol_hit@5"] == "n/a"
    assert with_rerank["doc_share@5"] == 0.5
    assert with_rerank["refusal_accuracy"]["overall"] == {"hits": 2, "total": 3, "pct": 66.7}
    assert with_rerank["refusal_accuracy"]["by_difficulty"]["easy"] == {"hits": 1, "total": 1, "pct": 100.0}
    assert with_rerank["refusal_accuracy"]["by_difficulty"]["hard"] == {"hits": 0, "total": 1, "pct": 0.0}

    without_rerank = compute_metrics(records, has_reranker=False)
    assert without_rerank["refusal_accuracy"] == "n/a"
