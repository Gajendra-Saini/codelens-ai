# CodeLens AI Evaluation Harness

## Pinned Snapshot Policy
- **Pinned Commit SHA**: `d5953c6635313ccf3e4283e11a3bf8370b3863a8` (`d5953c6`)
- **Rule**: Never move the pinned commit to a commit that contains `eval/`. If `eval/` were present in the indexed snapshot, `eval/questions.jsonl` and `eval/results/` would be indexed into Qdrant and leak ground-truth file paths and answers into retrieval.

## Files
- `questions.jsonl`: 30 evaluation questions (20 `dev`, 10 `holdout`; 24 answerable, 6 unanswerable).
- `check_questions.py`: Validates `expected_files`, `expected_symbol`, and unanswerable keyword collisions against the pinned snapshot.
- `metrics.py`: Retrieval and refusal metric calculations (`hit@1`, `hit@3`, `hit@5`, `MRR`, `symbol_hit@5`, `doc_share@5`, `refusal_accuracy`).
- `run_eval.py`: Indexes the pinned snapshot into a separate Qdrant collection (`codelens_eval`) under a dedicated `repository_id` and evaluates retrieval without calling Gemini.
