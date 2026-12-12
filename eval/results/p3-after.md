# CodeLens AI Retrieval Evaluation (dev split)

- **Pinned Commit**: `d5953c6635313ccf3e4283e11a3bf8370b3863a8`
- **Chunker Version**: `v3-ast-headings-lines`
- **Embedding Model**: `all-MiniLM-L6-v2`

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) |
|---|---|---|---|---|---|---|---|---|
| dense | 5/16 (31.2%) | 9/16 (56.2%) | 11/16 (68.8%) | 0.465 | 6/15 (40.0%) | 0.463 | n/a | n/a |
| bm25 | 1/16 (6.2%) | 2/16 (12.5%) | 3/16 (18.8%) | 0.118 | 0/15 (0.0%) | 0.700 | n/a | n/a |
| hybrid | 6/16 (37.5%) | 8/16 (50.0%) | 10/16 (62.5%) | 0.481 | 2/15 (13.3%) | 0.613 | n/a | n/a |
| hybrid+rerank | 1/16 (6.2%) | 4/16 (25.0%) | 7/16 (43.8%) | 0.193 | 3/14 (21.4%) | 0.500 | 16/20 (80.0%) | 1/3 (33.3%) / 0/1 (0.0%) |

## Breakdown by Style & Category (`hybrid+rerank` if present)

| Style | Hit@5 | MRR |
|---|---|---|
| identifier | 3/4 (75.0%) | 0.350 |
| natural | 4/12 (33.3%) | 0.140 |

| Category | Hit@5 | MRR |
|---|---|---|
| api | 1/2 (50.0%) | 0.100 |
| config | 1/1 (100.0%) | 0.200 |
| frontend | 0/1 (0.0%) | 0.000 |
| indexing | 4/8 (50.0%) | 0.210 |
| retrieval | 0/3 (0.0%) | 0.000 |
| tests | 1/1 (100.0%) | 1.000 |
