# CodeLens AI Retrieval Evaluation (dev split)

- **Pinned Commit**: `d5953c6635313ccf3e4283e11a3bf8370b3863a8`
- **Chunker Version**: `v3-ast-headings-lines`
- **Embedding Model**: `all-MiniLM-L6-v2`

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) |
|---|---|---|---|---|---|---|---|---|
| dense | 5/16 (31.2%) | 9/16 (56.2%) | 11/16 (68.8%) | 0.465 | 6/15 (40.0%) | 0.463 | n/a | n/a |
| bm25 | 6/16 (37.5%) | 8/16 (50.0%) | 10/16 (62.5%) | 0.458 | 3/15 (20.0%) | 0.500 | n/a | n/a |
| hybrid | 10/16 (62.5%) | 12/16 (75.0%) | 14/16 (87.5%) | 0.716 | 6/15 (40.0%) | 0.062 | n/a | n/a |
| hybrid+rerank | 6/16 (37.5%) | 10/16 (62.5%) | 10/16 (62.5%) | 0.479 | 5/14 (35.7%) | 0.310 | 18/20 (90.0%) | 3/3 (100.0%) / 0/1 (0.0%) |

## Breakdown by Style & Category (`hybrid+rerank` if present)

| Style | Hit@5 | MRR |
|---|---|---|
| identifier | 3/4 (75.0%) | 0.458 |
| natural | 7/12 (58.3%) | 0.486 |

| Category | Hit@5 | MRR |
|---|---|---|
| api | 2/2 (100.0%) | 0.750 |
| config | 1/1 (100.0%) | 0.333 |
| frontend | 0/1 (0.0%) | 0.000 |
| indexing | 5/8 (62.5%) | 0.542 |
| retrieval | 1/3 (33.3%) | 0.167 |
| tests | 1/1 (100.0%) | 1.000 |
