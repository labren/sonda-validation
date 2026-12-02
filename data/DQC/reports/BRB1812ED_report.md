# DQC Qualification Report — BRB1812ED

**Station:** BRB  
**Period:** December 2018  
**Type:** ED — solarimetric, 1-min data  
**Rows:** 44,640  **Reference coverage:** 100% (44,637 rows with a real DQC value)  
**Input:** `BRB1812ED.csv`  **Reference:** `BRB1812ED_DQC.csv`

## Match Summary

| Variable | Match % | Valid rows | Divergences |
|----------|--------:|-----------:|------------:|
| `glo` | 95.3% | 44,637 | 2,081 |
| `dir` | 94.6% | 44,637 | 2,406 |
| `dif` | 96.9% | 44,637 | 1,375 |
| `lw` | 97.5% | 44,637 | 1,117 |
| `temp` | 97.1% | 44,637 | 1,296 |
| `rh` | 100.0% | 44,637 | 0 |
| `press` | 99.7% | 44,637 | 135 |

## Divergence Breakdown (top patterns)

### `glo` — 2,081 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→599` | 1,233 | ref flags (2); we pass |
| `599→999` | 656 | we mark insufficient/boundary (5); ref passes |
| `299→599` | 86 | cascade/threshold difference (both flag, differ) |
| `999→299` | 72 | ref flags (2); we pass |
| `299→999` | 18 | we over-flag (2); ref passes |
| `599→552` | 14 | cascade/threshold difference (both flag, differ) |

### `dir` — 2,406 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→552` | 2,259 | ref flags w/ its cascade (5xx/x2x); we pass |
| `999→599` | 126 | ref flags (2); we pass |
| `299→552` | 8 | cascade/threshold difference (both flag, differ) |
| `999→529` | 6 | ref flags w/ its cascade (5xx/x2x); we pass |
| `999→299` | 4 | ref flags (2); we pass |
| `529→552` | 2 | cascade/threshold difference (both flag, differ) |

### `dif` — 1,375 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→552` | 1,312 | ref flags w/ its cascade (5xx/x2x); we pass |
| `599→552` | 42 | cascade/threshold difference (both flag, differ) |
| `999→599` | 21 | ref flags (2); we pass |

### `lw` — 1,117 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→599` | 1,112 | ref flags (2); we pass |
| `599→999` | 5 | we mark insufficient/boundary (5); ref passes |

### `temp` — 1,296 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→529` | 1,048 | ref flags w/ its cascade (5xx/x2x); we pass |
| `599→999` | 137 | we mark insufficient/boundary (5); ref passes |
| `999→552` | 64 | ref flags w/ its cascade (5xx/x2x); we pass |
| `559→999` | 42 | we mark insufficient/boundary (5); ref passes |
| `529→999` | 5 | we mark insufficient/boundary (5); ref passes |

### `press` — 135 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `059→099` | 126 | cascade/threshold difference (both flag, differ) |
| `529→099` | 9 | cascade/threshold difference (both flag, differ) |

## Unique DQC Values (our vs reference)

| Variable | Our | Reference |
|----------|-----|-----------|
| `glo` | 299, 529, 552, 599, 999 | 299, 529, 552, 599, 999 |
| `dir` | 299, 529, 552, 599, 999 | 299, 529, 552, 599, 999 |
| `dif` | 529, 599, 999 | 529, 552, 599, 999 |
| `lw` | 552, 599, 999 | 552, 599, 999 |
| `temp` | 529, 552, 559, 599, 999 | 529, 552, 999 |
| `rh` | 009, 552 | 009, 552 |
| `press` | 059, 099, 529, 552 | 099, 552 |

## Notes

Divergence root causes follow the taxonomy established for CPA in `data/DQC/report.md` (boundary NULL-LAG `5`, within-interval std-Alg2 cap, cascade philosophy `992→552`, overcast high-diffuse, low-light guard). Per-row divergences: `divergences_BRB1812ED.csv`.
