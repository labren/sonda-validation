# DQC Qualification Report — CGR1512ED

**Station:** CGR  
**Period:** December 2015  
**Type:** ED — solarimetric, 1-min data  
**Rows:** 44,640  **Reference coverage:** 100% (44,640 rows with a real DQC value)  
**Input:** `CGR1512ED.csv`  **Reference:** `CGR1512ED_DQC.csv`

## Match Summary

| Variable | Match % | Valid rows | Divergences |
|----------|--------:|-----------:|------------:|
| `glo` | 3.8% | 44,640 | 42,956 |
| `dir` | n/a | 0 | 0 |
| `dif` | 99.7% | 44,640 | 140 |
| `lw` | n/a | 0 | 0 |
| `temp` | 97.4% | 44,640 | 1,160 |
| `rh` | 100.0% | 44,640 | 0 |
| `press` | 99.7% | 44,640 | 146 |

## Divergence Breakdown (top patterns)

### `glo` — 42,956 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 42,838 | we mark insufficient/boundary (5); ref passes |
| `599→552` | 118 | cascade/threshold difference (both flag, differ) |

### `dif` — 140 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `529→999` | 69 | we mark insufficient/boundary (5); ref passes |
| `999→599` | 35 | ref flags (2); we pass |
| `999→529` | 29 | ref flags w/ its cascade (5xx/x2x); we pass |
| `529→552` | 5 | cascade/threshold difference (both flag, differ) |
| `599→529` | 2 | cascade/threshold difference (both flag, differ) |

### `temp` — 1,160 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→529` | 981 | ref flags w/ its cascade (5xx/x2x); we pass |
| `599→999` | 137 | we mark insufficient/boundary (5); ref passes |
| `559→999` | 42 | we mark insufficient/boundary (5); ref passes |

### `press` — 146 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `059→099` | 126 | cascade/threshold difference (both flag, differ) |
| `099→529` | 20 | cascade/threshold difference (both flag, differ) |

## Unique DQC Values (our vs reference)

| Variable | Our | Reference |
|----------|-----|-----------|
| `glo` | 599 | 552, 599, 999 |
| `dir` |  |  |
| `dif` | 299, 529, 552, 599, 999 | 299, 529, 552, 599, 999 |
| `lw` |  |  |
| `temp` | 559, 599, 999 | 529, 999 |
| `rh` | 009, 552 | 009, 552 |
| `press` | 059, 099 | 099, 529 |

## Notes

Divergence root causes follow the taxonomy established for CPA in `data/DQC/report.md` (boundary NULL-LAG `5`, within-interval std-Alg2 cap, cascade philosophy `992→552`, overcast high-diffuse, low-light guard). Per-row divergences: `divergences_CGR1512ED.csv`.
