# DQC Qualification Report — BJD0412WD

**Station:** BJD  
**Period:** December 2004  
**Type:** WD — anemometric (2 heights: a, b), 10-min data  
**Rows:** 4,464  **Reference coverage:** 100% (4,464 rows with a real DQC value)  
**Input:** `BJD0412WD.csv`  **Reference:** `BJD0412WD_DQC.csv`

## Match Summary

| Variable | Match % | Valid rows | Divergences |
|----------|--------:|-----------:|------------:|
| `ws@a` | 98.9% | 4,464 | 51 |
| `wd@a` | 98.3% | 4,464 | 76 |
| `temp@a` | 99.5% | 4,464 | 21 |
| `ws@b` | 98.9% | 4,464 | 51 |
| `wd@b` | 98.3% | 4,464 | 76 |
| `temp@b` | 99.4% | 4,464 | 25 |

## Divergence Breakdown (top patterns)

### `ws@a` — 51 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 38 | we mark insufficient/boundary (5); ref passes |
| `559→999` | 13 | we mark insufficient/boundary (5); ref passes |

### `wd@a` — 76 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 63 | we mark insufficient/boundary (5); ref passes |
| `559→999` | 13 | we mark insufficient/boundary (5); ref passes |

### `temp@a` — 21 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 12 | we mark insufficient/boundary (5); ref passes |
| `559→999` | 5 | we mark insufficient/boundary (5); ref passes |
| `999→529` | 4 | ref flags w/ its cascade (5xx/x2x); we pass |

### `ws@b` — 51 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 38 | we mark insufficient/boundary (5); ref passes |
| `559→999` | 13 | we mark insufficient/boundary (5); ref passes |

### `wd@b` — 76 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 63 | we mark insufficient/boundary (5); ref passes |
| `559→999` | 13 | we mark insufficient/boundary (5); ref passes |

### `temp@b` — 25 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 12 | we mark insufficient/boundary (5); ref passes |
| `999→529` | 8 | ref flags w/ its cascade (5xx/x2x); we pass |
| `559→999` | 5 | we mark insufficient/boundary (5); ref passes |

## Unique DQC Values (our vs reference)

| Variable | Our | Reference |
|----------|-----|-----------|
| `ws@a` | 559, 599, 999 | 999 |
| `wd@a` | 559, 599, 999 | 999 |
| `temp@a` | 559, 599, 999 | 529, 999 |
| `ws@b` | 559, 599, 999 | 999 |
| `wd@b` | 559, 599, 999 | 999 |
| `temp@b` | 559, 599, 999 | 529, 999 |

## Notes

Divergence root causes follow the taxonomy established for CPA in `data/DQC/report.md` (boundary NULL-LAG `5`, within-interval std-Alg2 cap, cascade philosophy `992→552`, overcast high-diffuse, low-light guard). Per-row divergences: `divergences_BJD0412WD.csv`.
