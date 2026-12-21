# Análise de divergências ref × our — DQC SONDA

Reproduz a análise de `Analise_001.pdf` para todas as estações ED em `data/DQC/stations/`, usando a versão atual do validador. Figuras por estação em `reports/analise_somente_divergentes/{STEM}/`.

**Métricas.** Concordância $C = n_{iguais}/n$ (código completo); κ de Cohen (código completo e por dígito); McNemar por dígito de algoritmo, com $b = \#(ref=9, our=2)$ (our mais restritivo) e $c = \#(ref=2, our=9)$ (our mais permissivo), $H_0: b = c$. Alg. 4 não é executado em nenhum dos lados (dígito `0`).

**Leitura das métricas.**

- κ baixo com C alto (marcado com †: C ≥ 90% e κ < 0,40) é o *paradoxo da prevalência*: quando quase todos os registros têm o mesmo código dos dois lados, a concordância esperada $p_e$ fica perto de 1 e κ desaba mesmo com poucas divergências. Nesses casos leia o PABAK $= (k\,p_o - 1)/(k - 1)$, que remove o efeito de prevalência.
- O teste de McNemar supõe registros independentes. Séries de 1 minuto são fortemente autocorrelacionadas (um evento de nuvem gera dezenas de registros divergentes seguidos), então os p-valores são otimistas: use-os para a *direção* da divergência (b vs c), não como evidência estatística forte.

**População:** apenas registros com ao menos uma variável divergente (como em `Analise_001.pdf`) — C e κ ficam enviesados para baixo.

## Resumo — concordância C por estação × variável

| Estação | Período | dif_avg | dir_avg | glo_avg | lw_avg | press_avg | rh_avg | temp_avg |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| BRB | Jan 2018 | 79.5% | 61.5% | 22.0% | 99.8% | 77.9% | 100.0% | 80.5% |
| BRB | Dec 2018 | 64.2% | 37.4% | 45.9% | 71.0% | 96.5% | 100.0% | 66.3% |
| CAI | Dec 2016 | 24.6% | 22.9% | 86.7% | 96.9% | 95.3% | 100.0% | 90.2% |
| CBA | Dec 2012 | 20.5% | n/a | 0.6% | n/a | 99.4% | 100.0% | 100.0% |
| CGR | Dec 2015 | 99.7% | n/a | 0.1% | n/a | 99.7% | 100.0% | 97.3% |
| CPA | Dec 2018 | 62.1% | 47.1% | 89.9% | 75.6% | 83.2% | 100.0% | 62.6% |
| ORN | Dec 2015 | 29.0% | 22.4% | 90.5% | 100.0% | 86.3% | 100.0% | 80.5% |
| PMA | Dec 2015 | 99.7% | n/a | 4.2% | n/a | 98.6% | 100.0% | 95.2% |

## BRB1801ED — Brasília - DF, January 2018

Registros: 44,640. Figuras: `reports/analise_somente_divergentes/BRB1801ED/`.

| Variável | n | C | κ | PABAK | κ Alg1 | κ Alg2 | κ Alg3 | b/c Alg1 (p) | b/c Alg2 (p) | b/c Alg3 (p) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| `dif_avg` | 1,140 | 79.5% | 0.729 | 0.726 | 0.547 | 0.686 | 0.546 | 0/231 (<0.001) | 0/2 (0.500) | 0/0 (—) |
| `dir_avg` | 1,141 | 61.5% | 0.465 | 0.487 | 0.000 | 0.061 | 0.299 | 0/432 (<0.001) | 0/0 (—) | 0/0 (—) |
| `glo_avg` | 1,140 | 22.0% | -0.474 | -0.170 | 0.000 | 0.000 | -0.475 | 0/1 (1.000) | 0/0 (—) | 0/0 (—) |
| `lw_avg` | 1,141 | 99.8% | 0.000 † | 0.996 | 1.000 | 1.000 | 0.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `press_avg` | 1,141 | 77.9% | 0.000 | 0.558 | 1.000 | 0.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `rh_avg` | 1,141 | 100.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `temp_avg` | 1,141 | 80.5% | 0.003 | 0.757 | 1.000 | 0.010 | -0.003 | 0/0 (—) | 0/1 (1.000) | 0/0 (—) |

Transições mais frequentes (ref → our):

- `glo_avg:  0999 → 0599` — 585
- `dir_avg:  0552 → 0999` — 426
- `glo_avg:  0599 → 0999` — 303
- `press_avg:  0099 → 0059` — 252
- `dif_avg:  0552 → 0999` — 228
- `temp_avg:  0999 → 0599` — 137
- `temp_avg:  0999 → 0559` — 42
- `temp_avg:  0999 → 0959` — 41

## BRB1812ED — Brasília - DF, December 2018

Registros: 44,640. Figuras: `reports/analise_somente_divergentes/BRB1812ED/`.

| Variável | n | C | κ | PABAK | κ Alg1 | κ Alg2 | κ Alg3 | b/c Alg1 (p) | b/c Alg2 (p) | b/c Alg3 (p) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| `dif_avg` | 3,846 | 64.2% | 0.459 | 0.523 | 0.000 | 0.002 | 0.379 | 0/1354 (<0.001) | 0/0 (—) | 0/0 (—) |
| `dir_avg` | 3,846 | 37.4% | 0.074 | 0.218 | 0.012 | 0.072 | 0.048 | 0/2269 (<0.001) | 0/6 (0.031) | 1/4 (0.375) |
| `glo_avg` | 3,846 | 45.9% | 0.007 | 0.324 | 0.000 | 0.702 | 0.005 | 0/14 (<0.001) | 0/2 (0.500) | 18/72 (<0.001) |
| `lw_avg` | 3,846 | 71.0% | 0.000 | 0.564 | 1.000 | 1.000 | -0.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `press_avg` | 3,846 | 96.5% | 0.014 † | 0.953 | 1.000 | 0.014 | 0.181 | 0/0 (—) | 9/0 (0.004) | 0/0 (—) |
| `rh_avg` | 3,846 | 100.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `temp_avg` | 3,846 | 66.3% | -0.041 | 0.579 | 0.030 | -0.011 | -0.087 | 0/64 (<0.001) | 5/1048 (<0.001) | 0/0 (—) |

Transições mais frequentes (ref → our):

- `dir_avg:  0552 → 0999` — 2,259
- `dif_avg:  0552 → 0999` — 1,312
- `glo_avg:  0599 → 0999` — 1,233
- `lw_avg:  0599 → 0999` — 1,112
- `temp_avg:  0529 → 0999` — 1,048
- `glo_avg:  0999 → 0599` — 656
- `temp_avg:  0999 → 0599` — 137
- `dir_avg:  0599 → 0999` — 126

## CAI1612ED — Caicó - RN, December 2016

Registros: 44,640. Figuras: `reports/analise_somente_divergentes/CAI1612ED/`.

| Variável | n | C | κ | PABAK | κ Alg1 | κ Alg2 | κ Alg3 | b/c Alg1 (p) | b/c Alg2 (p) | b/c Alg3 (p) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| `dif_avg` | 2,659 | 24.6% | 0.146 | -0.005 | 0.000 | 0.083 | 0.144 | 0/2000 (<0.001) | 0/4 (0.125) | 0/0 (—) |
| `dir_avg` | 2,659 | 22.9% | 0.137 | 0.036 | 0.002 | 0.005 | 0.122 | 0/2002 (<0.001) | 0/0 (—) | 14/31 (0.017) |
| `glo_avg` | 2,659 | 86.7% | 0.463 | 0.822 | 1.000 | 0.499 | 0.471 | 0/0 (—) | 0/6 (0.031) | 148/136 (0.514) |
| `lw_avg` | 2,659 | 96.9% | 0.000 † | 0.938 | 1.000 | 1.000 | 0.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `press_avg` | 2,659 | 95.3% | 0.000 † | 0.905 | 1.000 | 0.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `rh_avg` | 2,659 | 100.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `temp_avg` | 2,659 | 90.2% | -0.022 † | 0.869 | 1.000 | -0.011 | -0.044 | 0/0 (—) | 0/82 (<0.001) | 0/0 (—) |

Transições mais frequentes (ref → our):

- `dir_avg:  0552 → 0999` — 1,979
- `dif_avg:  0552 → 0999` — 1,451
- `dif_avg:  0552 → 0529` — 549
- `glo_avg:  0999 → 0299` — 148
- `temp_avg:  0999 → 0599` — 137
- `glo_avg:  0299 → 0999` — 136
- `press_avg:  0099 → 0059` — 126
- `temp_avg:  0529 → 0999` — 82

## CBA1212ED — Cuiabá - MT, December 2012

Registros: 44,640. Figuras: `reports/analise_somente_divergentes/CBA1212ED/`.

| Variável | n | C | κ | PABAK | κ Alg1 | κ Alg2 | κ Alg3 | b/c Alg1 (p) | b/c Alg2 (p) | b/c Alg3 (p) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| `dif_avg` | 21,527 | 20.5% | 0.150 | 0.006 | 0.656 | 0.510 | 0.128 | 49/0 (<0.001) | 2287/0 (<0.001) | 0/13410 (<0.001) |
| `glo_avg` | 21,527 | 0.6% | -0.070 | -0.242 | 0.000 | 0.000 | 0.000 | 112/0 (<0.001) | 1407/0 (<0.001) | 0/0 (—) |
| `press_avg` | 21,407 | 99.4% | 0.000 † | 0.988 | 1.000 | 0.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `rh_avg` | 21,527 | 100.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `temp_avg` | 21,527 | 100.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |

Transições mais frequentes (ref → our):

- `glo_avg:  0999 → 0599` — 14,851
- `dif_avg:  0299 → 0999` — 13,410
- `glo_avg:  0299 → 0599` — 5,027
- `dif_avg:  0299 → 0529` — 2,287
- `glo_avg:  0599 → 0529` — 1,407
- `dif_avg:  0299 → 0599` — 1,370
- `press_avg:  0099 → 0059` — 126
- `glo_avg:  0599 → 0552` — 112

## CGR1512ED — Campo Grande - MS, December 2015

Registros: 44,640. Figuras: `reports/analise_somente_divergentes/CGR1512ED/`.

| Variável | n | C | κ | PABAK | κ Alg1 | κ Alg2 | κ Alg3 | b/c Alg1 (p) | b/c Alg2 (p) | b/c Alg3 (p) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| `dif_avg` | 42,988 | 99.7% | 0.995 | 0.996 | 1.000 | 0.996 | 0.994 | 0/5 (0.062) | 69/31 (<0.001) | 0/0 (—) |
| `glo_avg` | 42,988 | 0.1% | 0.000 | -0.499 | 0.000 | 0.000 | 0.000 | 0/118 (<0.001) | 0/0 (—) | 0/0 (—) |
| `press_avg` | 42,988 | 99.7% | -0.000 † | 0.995 | 1.000 | -0.000 | 0.000 | 0/0 (—) | 0/20 (<0.001) | 0/0 (—) |
| `rh_avg` | 42,988 | 100.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `temp_avg` | 42,988 | 97.3% | -0.004 † | 0.964 | 1.000 | -0.001 | -0.007 | 0/0 (—) | 0/981 (<0.001) | 0/0 (—) |

Transições mais frequentes (ref → our):

- `glo_avg:  0999 → 0599` — 42,838
- `temp_avg:  0529 → 0999` — 981
- `temp_avg:  0999 → 0599` — 137
- `press_avg:  0099 → 0059` — 126
- `glo_avg:  0552 → 0599` — 118
- `dif_avg:  0999 → 0529` — 69
- `temp_avg:  0999 → 0559` — 42
- `dif_avg:  0599 → 0999` — 35

## CPA1812ED — Cachoeira Paulista - SP, December 2018

Registros: 44,640. Figuras: `reports/analise_somente_divergentes/CPA1812ED/`.

| Variável | n | C | κ | PABAK | κ Alg1 | κ Alg2 | κ Alg3 | b/c Alg1 (p) | b/c Alg2 (p) | b/c Alg3 (p) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| `dif_avg` | 2,658 | 62.1% | 0.445 | 0.526 | 0.000 | 0.041 | 0.343 | 0/1005 (<0.001) | 0/2 (0.500) | 0/0 (—) |
| `dir_avg` | 2,658 | 47.1% | 0.069 | 0.295 | 0.000 | 0.056 | 0.044 | 0/1355 (<0.001) | 0/0 (—) | 0/0 (—) |
| `glo_avg` | 2,658 | 89.9% | 0.727 | 0.865 | 0.000 | 0.000 | 0.730 | 0/3 (0.250) | 0/0 (—) | 8/6 (0.791) |
| `lw_avg` | 2,658 | 75.6% | 0.000 | 0.512 | 1.000 | 1.000 | 0.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `press_avg` | 2,658 | 83.2% | 0.000 | 0.664 | 1.000 | 0.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `rh_avg` | 2,658 | 100.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `temp_avg` | 2,658 | 62.6% | -0.093 | 0.532 | 1.000 | -0.063 | -0.118 | 0/0 (—) | 0/648 (<0.001) | 0/0 (—) |

Transições mais frequentes (ref → our):

- `dir_avg:  0552 → 0999` — 1,355
- `dif_avg:  0552 → 0999` — 996
- `temp_avg:  0529 → 0999` — 648
- `lw_avg:  0599 → 0999` — 648
- `press_avg:  0099 → 0059` — 446
- `glo_avg:  0999 → 0599` — 251
- `temp_avg:  0999 → 0959` — 168
- `temp_avg:  0999 → 0599` — 137

## ORN1512ED — Ourinhos - SP, December 2015

Registros: 44,640. Figuras: `reports/analise_somente_divergentes/ORN1512ED/`.

| Variável | n | C | κ | PABAK | κ Alg1 | κ Alg2 | κ Alg3 | b/c Alg1 (p) | b/c Alg2 (p) | b/c Alg3 (p) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| `dif_avg` | 920 | 29.0% | 0.237 | 0.054 | 0.000 | 0.047 | 0.002 | 0/653 (<0.001) | 0/0 (—) | 0/0 (—) |
| `dir_avg` | 920 | 22.4% | 0.044 | -0.035 | 0.000 | 0.000 | 0.018 | 0/713 (<0.001) | 0/0 (—) | 0/1 (1.000) |
| `glo_avg` | 920 | 90.5% | 0.745 | 0.858 | 1.000 | 1.000 | 0.745 | 0/0 (—) | 0/0 (—) | 0/1 (1.000) |
| `lw_avg` | 920 | 100.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `press_avg` | 920 | 86.3% | 0.000 | 0.726 | 1.000 | 0.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `rh_avg` | 920 | 100.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `temp_avg` | 920 | 80.5% | 0.000 | 0.708 | 1.000 | 0.000 | 0.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |

Transições mais frequentes (ref → our):

- `dir_avg:  0552 → 0999` — 704
- `dif_avg:  0552 → 0999` — 653
- `temp_avg:  0999 → 0599` — 137
- `press_avg:  0099 → 0059` — 126
- `glo_avg:  0999 → 0599` — 86
- `temp_avg:  0999 → 0559` — 42
- `dir_avg:  0552 → 0299` — 9
- `glo_avg:  0299 → 0999` — 1

## PMA1512ED — Palmas - TO, December 2015

Registros: 44,640. Figuras: `reports/analise_somente_divergentes/PMA1512ED/`.

| Variável | n | C | κ | PABAK | κ Alg1 | κ Alg2 | κ Alg3 | b/c Alg1 (p) | b/c Alg2 (p) | b/c Alg3 (p) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| `dif_avg` | 22,428 | 99.7% | 0.962 | 0.996 | 0.123 | 0.739 | 0.994 | 0/57 (<0.001) | 0/0 (—) | 0/0 (—) |
| `glo_avg` | 22,428 | 4.2% | 0.000 | -0.277 | 0.000 | 0.023 | 0.000 | 0/172 (<0.001) | 0/0 (—) | 0/0 (—) |
| `press_avg` | 22,428 | 98.6% | -0.004 † | 0.979 | 1.000 | -0.004 | -0.003 | 0/0 (—) | 48/133 (<0.001) | 0/0 (—) |
| `rh_avg` | 22,428 | 100.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| `temp_avg` | 22,428 | 95.2% | -0.008 † | 0.942 | 0.000 | -0.004 | -0.014 | 0/2 (0.500) | 2/853 (<0.001) | 0/0 (—) |

Transições mais frequentes (ref → our):

- `glo_avg:  0999 → 0599` — 21,316
- `temp_avg:  0529 → 0999` — 853
- `glo_avg:  0552 → 0599` — 172
- `temp_avg:  0999 → 0599` — 137
- `press_avg:  0529 → 0099` — 133
- `press_avg:  0099 → 0059` — 126
- `dif_avg:  0552 → 0599` — 56
- `press_avg:  0099 → 0529` — 48
