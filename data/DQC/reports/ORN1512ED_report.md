# DQC Qualification Report — ORN1512ED

**Station:** ORN  
**Period:** December 2015  
**Type:** ED — solarimetric, 1-min data  
**Rows:** 44,640  **Reference coverage:** 25% (11,290 rows with a real DQC value)  
**Input:** `ORN1512ED.csv`  **Reference:** `ORN1512ED_DQC.csv`

> ⚠️ Low reference coverage (25%) — match rates are computed on a small sample and should be read with caution.

## Match Summary

| Variable | Match % | Valid rows | Divergences |
|----------|--------:|-----------:|------------:|
| `glo` | 99.2% | 11,290 | 87 |
| `dir` | 93.7% | 11,290 | 714 |
| `dif` | 94.2% | 11,290 | 653 |
| `lw` | 100.0% | 11,290 | 0 |
| `temp` | 98.4% | 11,290 | 179 |
| `rh` | 100.0% | 11,290 | 0 |
| `press` | 98.9% | 11,290 | 126 |

## Divergence Breakdown (top patterns)

### `glo` — 87 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 86 | we mark insufficient/boundary (5); ref passes |
| `999→299` | 1 | ref flags (2); we pass |

### `dir` — 714 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→552` | 704 | ref flags w/ its cascade (5xx/x2x); we pass |
| `299→552` | 9 | cascade/threshold difference (both flag, differ) |
| `999→299` | 1 | ref flags (2); we pass |

### `dif` — 653 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `999→552` | 653 | ref flags w/ its cascade (5xx/x2x); we pass |

### `temp` — 179 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `599→999` | 137 | we mark insufficient/boundary (5); ref passes |
| `559→999` | 42 | we mark insufficient/boundary (5); ref passes |

### `press` — 126 divergences

| our→ref | count | root-cause bucket |
|---------|------:|-------------------|
| `059→099` | 126 | cascade/threshold difference (both flag, differ) |

## Unique DQC Values (our vs reference)

| Variable | Our | Reference |
|----------|-----|-----------|
| `glo` | 299, 529, 599, 999 | 299, 529, 599, 999 |
| `dir` | 299, 599, 999 | 299, 552, 599, 999 |
| `dif` | 529, 599, 999 | 529, 552, 599, 999 |
| `lw` | 999 | 999 |
| `temp` | 559, 599, 999 | 999 |
| `rh` | 009 | 009 |
| `press` | 059, 099 | 099 |

## Notes

Divergence root causes follow the taxonomy established for CPA in `data/DQC/report.md` (boundary NULL-LAG `5`, within-interval std-Alg2 cap, cascade philosophy `992→552`, overcast high-diffuse, low-light guard). Per-row divergences: `divergences_ORN1512ED.csv`.
