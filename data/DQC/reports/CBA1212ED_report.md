# DQC Qualification Report — CBA1212ED

**Station:** CBA  
**Period:** December 2012  
**Type:** ED — solarimetric, 1-min data  
**Rows:** 44,640  **Reference coverage:** 83% (37,084 rows with a real DQC value)  
**Input:** `CBA1212ED.csv`  **Reference:** `CBA1212ED_DQC.csv`

## Match Summary

| Variable | Match % | Valid rows | Divergences |
|----------|--------:|-----------:|------------:|
| `glo` | 42.3% | 37,084 | 21,397 |
| `dir` | n/a | 0 | 0 |
| `dif` | 53.8% | 37,084 | 17,116 |
| `lw` | n/a | 0 | 0 |
| `temp` | 100.0% | 37,084 | 0 |
| `rh` | 100.0% | 37,084 | 0 |
| `press` | 99.7% | 36,964 | 126 |

## Divergence Breakdown (top patterns)

### `glo` — 21,397 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 14,851 | we mark insufficient/boundary (5); ref passes |
| `599→299` | 5,027 | cascade/threshold difference (both flag, differ) |
| `529→599` | 1,407 | cascade/threshold difference (both flag, differ) |
| `552→599` | 112 | cascade/threshold difference (both flag, differ) |

### `dif` — 17,116 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→299` | 13,410 | ref flags (2); we pass |
| `529→299` | 2,287 | cascade/threshold difference (both flag, differ) |
| `599→299` | 1,370 | cascade/threshold difference (both flag, differ) |
| `552→299` | 49 | cascade/threshold difference (both flag, differ) |

### `press` — 126 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `059→099` | 126 | cascade/threshold difference (both flag, differ) |

## Unique DQC Values (our vs reference)

| Variable | Our | Reference |
|----------|-----|-----------|
| `glo` | 529, 552, 599 | 299, 599, 999 |
| `dir` |  |  |
| `dif` | 299, 529, 552, 599, 999 | 299, 529, 552, 599, 999 |
| `lw` |  |  |
| `temp` | 552 | 552 |
| `rh` | 552 | 552 |
| `press` | 059, 099 | 099 |

## Notes

Divergence root causes follow the taxonomy established for CPA in `data/DQC/report.md` (boundary NULL-LAG `5`, within-interval std-Alg2 cap, cascade philosophy `992→552`, overcast high-diffuse, low-light guard). Per-row divergences: `divergences_CBA1212ED.csv`.
