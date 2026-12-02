# DQC Qualification Report — CAI1612ED

**Station:** CAI  
**Period:** December 2016  
**Type:** ED — solarimetric, 1-min data  
**Rows:** 44,640  **Reference coverage:** 85% (37,806 rows with a real DQC value)  
**Input:** `CAI1612ED.csv`  **Reference:** `CAI1612ED_DQC.csv`

## Match Summary

| Variable | Match % | Valid rows | Divergences |
|----------|--------:|-----------:|------------:|
| `glo` | 99.1% | 37,806 | 354 |
| `dir` | 94.6% | 37,806 | 2,051 |
| `dif` | 94.7% | 37,806 | 2,004 |
| `lw` | 99.8% | 37,806 | 82 |
| `temp` | 99.3% | 37,806 | 261 |
| `rh` | 100.0% | 37,806 | 0 |
| `press` | 99.7% | 37,806 | 126 |

## Divergence Breakdown (top patterns)

### `glo` — 354 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `299→999` | 148 | we over-flag (2); ref passes |
| `999→299` | 136 | ref flags (2); we pass |
| `599→999` | 63 | we mark insufficient/boundary (5); ref passes |
| `599→529` | 6 | cascade/threshold difference (both flag, differ) |
| `999→599` | 1 | ref flags (2); we pass |

### `dir` — 2,051 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→552` | 1,979 | ref flags w/ its cascade (5xx/x2x); we pass |
| `999→299` | 31 | ref flags (2); we pass |
| `529→552` | 21 | cascade/threshold difference (both flag, differ) |
| `299→999` | 14 | we over-flag (2); ref passes |
| `999→599` | 4 | ref flags (2); we pass |
| `299→552` | 2 | cascade/threshold difference (both flag, differ) |

### `dif` — 2,004 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→552` | 1,451 | ref flags w/ its cascade (5xx/x2x); we pass |
| `529→552` | 549 | cascade/threshold difference (both flag, differ) |
| `599→529` | 4 | cascade/threshold difference (both flag, differ) |

### `lw` — 82 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→599` | 82 | ref flags (2); we pass |

### `temp` — 261 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 137 | we mark insufficient/boundary (5); ref passes |
| `999→529` | 82 | ref flags w/ its cascade (5xx/x2x); we pass |
| `559→999` | 42 | we mark insufficient/boundary (5); ref passes |

### `press` — 126 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `059→099` | 126 | cascade/threshold difference (both flag, differ) |

## Unique DQC Values (our vs reference)

| Variable | Our | Reference |
|----------|-----|-----------|
| `glo` | 299, 529, 552, 599, 999 | 299, 529, 552, 599, 999 |
| `dir` | 299, 529, 552, 599, 999 | 299, 529, 552, 599, 999 |
| `dif` | 299, 529, 552, 599, 999 | 299, 529, 552, 599, 999 |
| `lw` | 999 | 599, 999 |
| `temp` | 559, 599, 999 | 529, 999 |
| `rh` | 009 | 009 |
| `press` | 059, 099 | 099 |

## Notes

Divergence root causes follow the taxonomy established for CPA in `data/DQC/report.md` (boundary NULL-LAG `5`, within-interval std-Alg2 cap, cascade philosophy `992→552`, overcast high-diffuse, low-light guard). Per-row divergences: `divergences_CAI1612ED.csv`.
