# CodeLens AI Retrieval Evaluation (holdout split)

- **Pinned Commit**: `d5953c6635313ccf3e4283e11a3bf8370b3863a8`
- **Chunker Version**: `v3-ast-headings-lines`
- **Embedding Model**: `all-MiniLM-L6-v2`

| Config | Hit@1 | Hit@3 | Hit@5 | MRR | Symbol@5 | DocShare@5 | Refusal (Overall) | Refusal (Easy / Hard) | Ans. Wrongly Refused |
|---|---|---|---|---|---|---|---|---|---|
| hybrid+gate | 5/8 (62.5%) | 6/8 (75.0%) | 6/8 (75.0%) | 0.688 | 3/4 (75.0%) | 0.057 | 6/10 (60.0%) | 0/1 (0.0%) / 0/1 (0.0%) | 2 |

## Breakdown by Style & Category

| Style | Hit@5 | MRR |
|---|---|---|
| identifier | 4/4 (100.0%) | 1.000 |
| natural | 2/4 (50.0%) | 0.375 |

| Category | Hit@5 | MRR |
|---|---|---|
| docs | 1/1 (100.0%) | 1.000 |
| frontend | 1/1 (100.0%) | 1.000 |
| generation | 1/1 (100.0%) | 0.500 |
| indexing | 1/2 (50.0%) | 0.500 |
| retrieval | 1/2 (50.0%) | 0.500 |
| tests | 1/1 (100.0%) | 1.000 |
