# DQC Qualification Report — CPA1812ED

**Station:** CPA  
**Period:** December 2018  
**Type:** ED — solarimetric, 1-min data  
**Rows:** 44,640  **Reference coverage:** 99% (44,406 rows with a real DQC value)  
**Input:** `CPA1812ED.csv`  **Reference:** `CPA1812ED_DQC.csv`

## Match Summary

| Variable | Match % | Valid rows | Divergences |
|----------|--------:|-----------:|------------:|
| `glo` | 99.4% | 44,406 | 269 |
| `dir` | 96.8% | 44,406 | 1,405 |
| `dif` | 97.7% | 44,406 | 1,007 |
| `lw` | 98.5% | 44,406 | 648 |
| `temp` | 97.8% | 44,406 | 995 |
| `rh` | 100.0% | 44,406 | 0 |
| `press` | 99.0% | 44,406 | 446 |

## Divergence Breakdown (top patterns)

### `glo` — 269 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 251 | we mark insufficient/boundary (5); ref passes |
| `299→999` | 8 | we over-flag (2); ref passes |
| `999→299` | 6 | ref flags (2); we pass |
| `599→552` | 3 | cascade/threshold difference (both flag, differ) |
| `999→599` | 1 | ref flags (2); we pass |

### `dir` — 1,405 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→552` | 1,355 | ref flags w/ its cascade (5xx/x2x); we pass |
| `999→599` | 50 | ref flags (2); we pass |

### `dif` — 1,007 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→552` | 996 | ref flags w/ its cascade (5xx/x2x); we pass |
| `599→552` | 9 | cascade/threshold difference (both flag, differ) |
| `599→529` | 2 | cascade/threshold difference (both flag, differ) |

### `lw` — 648 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→599` | 648 | ref flags (2); we pass |

### `temp` — 995 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→529` | 648 | ref flags w/ its cascade (5xx/x2x); we pass |
| `959→999` | 168 | we mark insufficient/boundary (5); ref passes |
| `599→999` | 137 | we mark insufficient/boundary (5); ref passes |
| `559→999` | 42 | we mark insufficient/boundary (5); ref passes |

### `press` — 446 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `059→099` | 446 | cascade/threshold difference (both flag, differ) |

## Unique DQC Values (our vs reference)

| Variable | Our | Reference |
|----------|-----|-----------|
| `glo` | 299, 599, 999 | 299, 552, 599, 999 |
| `dir` | 299, 529, 599, 999 | 299, 529, 552, 599, 999 |
| `dif` | 299, 529, 599, 999 | 299, 529, 552, 599, 999 |
| `lw` | 599, 999 | 599, 999 |
| `temp` | 552, 559, 599, 959, 999 | 529, 552, 999 |
| `rh` | 009 | 009 |
| `press` | 059, 099 | 099 |

## Notes

Divergence root causes follow the taxonomy established for CPA in `data/DQC/report.md` (boundary NULL-LAG `5`, within-interval std-Alg2 cap, cascade philosophy `992→552`, overcast high-diffuse, low-light guard). Per-row divergences: `divergences_CPA1812ED.csv`.
