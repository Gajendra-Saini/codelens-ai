# CodeLens AI Retrieval Evaluation (holdout split)

- **Pinned Commit**: `d5953c6635313ccf3e4283e11a3bf8370b3863a8`
- **Chunker Version**: `v3-ast-headings-lines`
- **Embedding Model**: `all-MiniLM-L6-v2`

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) |
|---|---|---|---|---|---|---|---|---|
| dense | 3/8 (37.5%) | 3/8 (37.5%) | 3/8 (37.5%) | 0.388 | 1/6 (16.7%) | 0.657 | n/a | n/a |
| bm25 | 3/8 (37.5%) | 4/8 (50.0%) | 5/8 (62.5%) | 0.475 | 2/6 (33.3%) | 0.543 | n/a | n/a |
| hybrid | 5/8 (62.5%) | 6/8 (75.0%) | 7/8 (87.5%) | 0.719 | 3/6 (50.0%) | 0.086 | n/a | n/a |
| hybrid+rerank | 4/8 (50.0%) | 5/8 (62.5%) | 5/8 (62.5%) | 0.562 | 3/4 (75.0%) | 0.400 | 7/10 (70.0%) | 1/1 (100.0%) / 0/1 (0.0%) |

## Breakdown by Style & Category (`hybrid+rerank` if present)

| Style | Hit@5 | MRR |
|---|---|---|
| identifier | 4/4 (100.0%) | 0.875 |
| natural | 1/4 (25.0%) | 0.250 |

| Category | Hit@5 | MRR |
|---|---|---|
| docs | 1/1 (100.0%) | 1.000 |
| frontend | 1/1 (100.0%) | 1.000 |
| generation | 0/1 (0.0%) | 0.000 |
| indexing | 1/2 (50.0%) | 0.500 |
| retrieval | 1/2 (50.0%) | 0.250 |
| tests | 1/1 (100.0%) | 1.000 |
