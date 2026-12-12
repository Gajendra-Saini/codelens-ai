# CodeLens AI Retrieval Evaluation (dev split)

- **Pinned Commit**: `d5953c6635313ccf3e4283e11a3bf8370b3863a8`
- **Chunker Version**: `v2-lines-40-5`
- **Embedding Model**: `all-MiniLM-L6-v2`

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) |
|---|---|---|---|---|---|---|---|---|
| dense | 4/16 (25.0%) | 7/16 (43.8%) | 11/16 (68.8%) | 0.382 | n/a | 0.562 | n/a | n/a |
| bm25 | 2/16 (12.5%) | 3/16 (18.8%) | 4/16 (25.0%) | 0.193 | n/a | 0.738 | n/a | n/a |
| hybrid | 5/16 (31.2%) | 8/16 (50.0%) | 9/16 (56.2%) | 0.429 | n/a | 0.700 | n/a | n/a |
| hybrid+rerank | 3/16 (18.8%) | 5/16 (31.2%) | 8/16 (50.0%) | 0.302 | n/a | 0.544 | 16/20 (80.0%) | 1/3 (33.3%) / 0/1 (0.0%) |

## Breakdown by Style & Category (`hybrid+rerank` if present)

| Style | Hit@5 | MRR |
|---|---|---|
| identifier | 3/4 (75.0%) | 0.362 |
| natural | 5/12 (41.7%) | 0.281 |

| Category | Hit@5 | MRR |
|---|---|---|
| api | 1/2 (50.0%) | 0.100 |
| config | 1/1 (100.0%) | 0.250 |
| frontend | 0/1 (0.0%) | 0.000 |
| indexing | 5/8 (62.5%) | 0.422 |
| retrieval | 0/3 (0.0%) | 0.000 |
| tests | 1/1 (100.0%) | 1.000 |
