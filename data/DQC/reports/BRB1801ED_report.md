# DQC Qualification Report — BRB1801ED

**Station:** BRB  
**Period:** January 2018  
**Type:** ED — solarimetric, 1-min data  
**Rows:** 44,640  **Reference coverage:** 8% (3,667 rows with a real DQC value)  
**Input:** `BRB1801ED.csv`  **Reference:** `BRB1801ED_DQC.csv`

> ⚠️ Low reference coverage (8%) — match rates are computed on a small sample and should be read with caution.

## Match Summary

| Variable | Match % | Valid rows | Divergences |
|----------|--------:|-----------:|------------:|
| `glo` | 75.8% | 3,666 | 889 |
| `dir` | 88.0% | 3,667 | 439 |
| `dif` | 93.6% | 3,666 | 234 |
| `lw` | 99.9% | 3,667 | 2 |
| `temp` | 93.9% | 3,667 | 222 |
| `rh` | 100.0% | 3,667 | 0 |
| `press` | 93.1% | 3,667 | 252 |

## Divergence Breakdown (top patterns)

### `glo` — 889 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 585 | we mark insufficient/boundary (5); ref passes |
| `999→599` | 303 | ref flags (2); we pass |
| `999→552` | 1 | ref flags w/ its cascade (5xx/x2x); we pass |

### `dir` — 439 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→552` | 426 | ref flags w/ its cascade (5xx/x2x); we pass |
| `999→599` | 7 | ref flags (2); we pass |
| `599→552` | 4 | cascade/threshold difference (both flag, differ) |
| `529→552` | 2 | cascade/threshold difference (both flag, differ) |

### `dif` — 234 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→552` | 228 | ref flags w/ its cascade (5xx/x2x); we pass |
| `529→552` | 3 | cascade/threshold difference (both flag, differ) |
| `599→529` | 2 | cascade/threshold difference (both flag, differ) |
| `999→599` | 1 | ref flags (2); we pass |

### `lw` — 2 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→599` | 2 | ref flags (2); we pass |

### `temp` — 222 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 137 | we mark insufficient/boundary (5); ref passes |
| `559→999` | 42 | we mark insufficient/boundary (5); ref passes |
| `959→999` | 41 | we mark insufficient/boundary (5); ref passes |
| `959→529` | 1 | cascade/threshold difference (both flag, differ) |
| `999→529` | 1 | ref flags w/ its cascade (5xx/x2x); we pass |

### `press` — 252 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `059→099` | 252 | cascade/threshold difference (both flag, differ) |

## Unique DQC Values (our vs reference)

| Variable | Our | Reference |
|----------|-----|-----------|
| `glo` | 299, 529, 599, 999 | 299, 529, 552, 599, 999 |
| `dir` | 299, 529, 599, 999 | 299, 529, 552, 599, 999 |
| `dif` | 529, 552, 599, 999 | 529, 552, 599, 999 |
| `lw` | 999 | 599, 999 |
| `temp` | 559, 599, 959, 999 | 529, 999 |
| `rh` | 009 | 009 |
| `press` | 059, 099 | 099 |

## Notes

Divergence root causes follow the taxonomy established for CPA in `data/DQC/report.md` (boundary NULL-LAG `5`, within-interval std-Alg2 cap, cascade philosophy `992→552`, overcast high-diffuse, low-light guard). Per-row divergences: `divergences_BRB1801ED.csv`.
