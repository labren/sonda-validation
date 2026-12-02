# General DQC Qualification Report

Generated 2026-12-02. 9 station-months qualified.

## ED stations — match-% matrix (station × variable)

| Station | Period | rows | glo | dir | dif | lw | temp | rh | press |
|---------|--------|-----:|----:|----:|----:|----:|----:|----:|----:|
| BRB ⚠️ | Jan 2018 | 44,640 | 75.8% | 88.0% | 93.6% | 99.9% | 93.9% | 100.0% | 93.1% |
| BRB | Dec 2018 | 44,640 | 95.3% | 94.6% | 96.9% | 97.5% | 97.1% | 100.0% | 99.7% |
| CAI | Dec 2016 | 44,640 | 99.1% | 94.6% | 94.7% | 99.8% | 99.3% | 100.0% | 99.7% |
| CBA | Dec 2012 | 44,640 | 42.3% | n/a | 53.8% | n/a | 100.0% | 100.0% | 99.7% |
| CGR | Dec 2015 | 44,640 | 3.8% | n/a | 99.7% | n/a | 97.4% | 100.0% | 99.7% |
| CPA | Dec 2018 | 44,640 | 99.4% | 96.8% | 97.7% | 98.5% | 97.8% | 100.0% | 99.0% |
| ORN ⚠️ | Dec 2015 | 44,640 | 99.2% | 93.7% | 94.2% | 100.0% | 98.4% | 100.0% | 98.9% |
| PMA | Dec 2015 | 44,640 | 51.8% | n/a | 99.9% | n/a | 97.6% | 100.0% | 99.3% |

## WD stations — match-% matrix (station × height/variable)

| Station | Period | rows | ws@a | wd@a | temp@a | ws@b | wd@b | temp@b |
|---------|--------|-----:|----:|----:|----:|----:|----:|----:|
| BJD | Dec 2004 | 4,464 | 98.9% | 98.3% | 99.5% | 98.9% | 98.3% | 99.4% |

## Aggregate divergences per variable (summed across stations)

| Variable | Total divergences |
|----------|------------------:|
| `glo` | 89,521 |
| `dif` | 22,594 |
| `dir` | 7,015 |
| `temp` | 5,195 |
| `lw` | 1,849 |
| `press` | 1,664 |
| `wd@a` | 76 |
| `wd@b` | 76 |
| `ws@a` | 51 |
| `ws@b` | 51 |
| `temp@b` | 25 |
| `temp@a` | 21 |
| `rh` | 0 |

## Data-quality caveats

These stations have input/reference issues that make some match rates **not** a fair measure of validator accuracy — read them with the caveat, not as regressions:

- **BRB Jan 2018**: low reference coverage (8%)
- **CBA Dec 2012**: no reference data (all N/S) for dir, lw; glo consistency degraded — no `dir` channel, so `Sum = dif + dir·mu0` loses its direct-beam term (glo 42%)
- **CGR Dec 2015**: no reference data (all N/S) for dir, lw; glo consistency degraded — no `dir` channel, so `Sum = dif + dir·mu0` loses its direct-beam term (glo 4%)
- **ORN Dec 2015**: low reference coverage (25%)
- **PMA Dec 2015**: no reference data (all N/S) for dir, lw; glo consistency degraded — no `dir` channel, so `Sum = dif + dir·mu0` loses its direct-beam term (glo 52%)

## Root causes

Remaining divergences are classified by cause (R1–R13) in the closing section of `reports/Analise_001_antes_depois_run12.pdf` and in `reports/divergencias_motivos.csv`; the history is in `data/DQC/report.md` (Runs 9–12). The main ones: glo Alg3 without dir (CGR, CBA, PMA: no Sum, we write 5, INPE 9); dir/dif failed by INPE with no cause in the ED data; temp and press Alg2 without 70% of readings in their window (file start and gaps: we write 5, INPE 9); and INPE's temp Alg2, which the 1-minute input cannot reproduce. Per-station detail in `reports/{STEM}_report.md`; per-row divergences in `divergences_{STEM}.csv`.

> **ws/wd (WD stations):** persistence is window-constancy (MAX − MIN over the trailing window), evaluated only with ≥ 70% valid readings in the window, as for temp and press.
