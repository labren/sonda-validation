# DQC Qualification Report — PMA1512ED

**Station:** PMA  
**Period:** December 2015  
**Type:** ED — solarimetric, 1-min data  
**Rows:** 44,640  **Reference coverage:** 100% (44,550 rows with a real DQC value)  
**Input:** `PMA1512ED.csv`  **Reference:** `PMA1512ED_DQC.csv`

## Match Summary

| Variable | Match % | Valid rows | Divergences |
|----------|--------:|-----------:|------------:|
| `glo` | 51.8% | 44,550 | 21,488 |
| `dir` | n/a | 0 | 0 |
| `dif` | 99.9% | 44,550 | 65 |
| `lw` | n/a | 0 | 0 |
| `temp` | 97.6% | 44,550 | 1,082 |
| `rh` | 100.0% | 44,550 | 0 |
| `press` | 99.3% | 44,550 | 307 |

## Divergence Breakdown (top patterns)

### `glo` — 21,488 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 21,316 | we mark insufficient/boundary (5); ref passes |
| `599→552` | 172 | cascade/threshold difference (both flag, differ) |

### `dif` — 65 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→552` | 56 | cascade/threshold difference (both flag, differ) |
| `999→599` | 8 | ref flags (2); we pass |
| `999→552` | 1 | ref flags w/ its cascade (5xx/x2x); we pass |

### `temp` — 1,082 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→529` | 853 | ref flags w/ its cascade (5xx/x2x); we pass |
| `599→999` | 137 | we mark insufficient/boundary (5); ref passes |
| `959→999` | 46 | we mark insufficient/boundary (5); ref passes |
| `559→999` | 42 | we mark insufficient/boundary (5); ref passes |
| `999→552` | 2 | ref flags w/ its cascade (5xx/x2x); we pass |
| `529→999` | 2 | we mark insufficient/boundary (5); ref passes |

### `press` — 307 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `099→529` | 133 | cascade/threshold difference (both flag, differ) |
| `059→099` | 126 | cascade/threshold difference (both flag, differ) |
| `529→099` | 48 | cascade/threshold difference (both flag, differ) |

## Unique DQC Values (our vs reference)

| Variable | Our | Reference |
|----------|-----|-----------|
| `glo` | 529, 599 | 529, 552, 599, 999 |
| `dir` |  |  |
| `dif` | 299, 529, 552, 599, 999 | 299, 529, 552, 599, 999 |
| `lw` |  |  |
| `temp` | 529, 552, 559, 599, 959, 999 | 529, 552, 999 |
| `rh` | 009, 552 | 009, 552 |
| `press` | 059, 099, 529, 552 | 099, 529, 552 |

## Notes

Divergence root causes follow the taxonomy established for CPA in `data/DQC/report.md` (boundary NULL-LAG `5`, within-interval std-Alg2 cap, cascade philosophy `992→552`, overcast high-diffuse, low-light guard). Per-row divergences: `divergences_PMA1512ED.csv`.
