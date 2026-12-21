# Metadados do validador

Dados de referência das estações SONDA, com uma linha por estação.

| Arquivo | Para que serve | Lido pelo validador? |
|---|---|---|
| `INPESONDA_stations.csv` | Coordenadas das estações | Sim |
| `INPESONDA_normais_climatology.csv` | Limites de temperatura, pressão e chuva | Sim |
| `sonda_climatology.csv` | Origem dos limites acima | Não |

## `INPESONDA_stations.csv`

Separado por vírgula: `station,latitude,longitude,altitude`.

A latitude e a longitude, em graus, servem para calcular a posição do Sol, usada nos
testes de radiação. A altitude, em metros, não é usada.

Uma estação que não está neste arquivo não é validada: o `main.py` mostra o erro e segue
para a próxima.

## `INPESONDA_normais_climatology.csv`

Separado por ponto e vírgula: `acronym;tp_min;tp_max;press_min;press_max;rain_max`.

São os limites do Alg1 (valor possível) de cada estação: temperatura em °C, pressão em
hPa e chuva em mm. Uma leitura fora deles é reprovada.

- **Não edite à mão.** O arquivo é gerado pelo `transform_climatology.py`.
- Uma estação que não está neste arquivo fica sem limites, e o Alg1 dessas variáveis dá 5
  (não avaliado). Na chuva, os negativos ainda são reprovados.
- As margens e o `rain_max` ainda estão em revisão: veja F-003 em `PENDENCIAS.md`.

## `sonda_climatology.csv`

Separado por vírgula. Traz os valores climatológicos sem margem, antes de virarem limites:

| Colunas | Conteúdo |
|---|---|
| `station`, `latitude`, `longitude`, `altitude` | Estação SONDA |
| Código, Nome da Estação, `dist_km` | Estação climatológica de onde vêm os valores e a distância até ela |
| `press_min`, `press_max` | Pressão reduzida ao nível do mar (hPa) |
| `tp_min`, `tp_max` | Temperatura (°C) |
| `prec_cum` | Chuva acumulada no ano (mm) |

### Valores estimados

71 valores, de 20 estações, não vieram da estação climatológica: ela não tinha o dado, e
eles foram estimados à mão. Fontes: estações próximas da própria tabela, normais do INMET
(1981–2010 e 1991–2020), mapas de chuva do IBGE e da ANA e interpolação por altitude e
latitude. Se aparecer uma medida melhor, estes são os primeiros a trocar.

| Estação | `press_min` | `press_max` | `tp_min` | `tp_max` | `prec_cum` |
|---|---:|---:|---:|---:|---:|
| `BJD` | 1011 | 1017 | 18 | 30 | 620 |
| `CAI` | 1008 | 1013 | 22 | 36 | 550 |
| `CBA` | 1008 | 1015 | — | — | — |
| `CGR` | 1010,5 | 1017,5 | 20 | 32 | — |
| `CGR*` | 1010,5 | 1017,5 | 20 | 32 | 1400 |
| `CHP` | 1015 | 1024 | — | — | — |
| `CMS` | — | — | — | 26,5 | — |
| `CPA` | 1012 | 1019 | 12 | 27 | 1580 |
| `JOI` | 1011,5 | 1019,5 | 16 | 26,5 | — |
| `MDS` | — | — | — | 27 | — |
| `OPO` | 1007,5 | 1013 | 23 | 34 | 2400 |
| `ORN` | — | — | 15 | 30 | 1500 |
| `ORN*` | — | — | 15 | 30 | 1500 |
| `PIR` | 1010,5 | 1016,5 | 22 | 34 | 500 |
| `PMA` | 1008,5 | 1016,5 | — | — | — |
| `RLM` | 1007,5 | 1012,5 | 22,5 | 34 | 2200 |
| `SCR` | — | — | 17 | 30 | 450 |
| `TLG` | — | — | 19 | — | — |
| `TMA` | 1011 | 1016 | 23 | 31 | 700 |
| `TRI` | 1011 | 1017 | 14 | 28 | 950 |

"—" indica que o valor da tabela não é estimado. As demais estações não têm estimativas.

## Como atualizar os limites

O `transform_climatology.py` aplica estas margens:

| Limite | Cálculo |
|---|---|
| `tp_min` | valor × 0,8, exceto nas 15 estações mais frias (abaixo) |
| `press_min` | valor × 0,8 |
| `tp_max` | valor × 1,35 |
| `press_max` | valor × 1,2 |
| `rain_max` | igual a `prec_cum` |

### Temperatura mínima das estações mais frias

No Sul e em São Paulo, a climatologia com margem (10 a 14 °C) reprovaria noites normais de
inverno. Nessas estações, o `tp_min` é o dobro do recorde de frio da referência, sempre com
sinal negativo (`−2 × |recorde|`): um recorde de 1,6 °C dá −3,2 °C.

| Estações | Referência | Recorde (°C) | `tp_min` (°C) |
|---|---|---:|---:|
| `SMS` | Santa Maria | −2,6 | −5,2 |
| `SBR` | Torres | 1,6 | −3,2 |
| `FLN`, `SPK` | Florianópolis | 1,3 | −2,6 |
| `CHP` | Chapecó | −4,4 | −8,8 |
| `JOI` | Indaial | −3,4 | −6,8 |
| `CTB`, `CTS` | Curitiba | −5,2 | −10,4 |
| `CMS`, `MDS` | Campo Mourão | −7,1 | −14,2 |
| `ORN`, `ORN*` | Londrina | −3,5 | −7,0 |
| `LEB` | sem recorde encontrado | — | −20 |
| `CPN` | sem recorde encontrado | — | −15 |
| `CPA` | sem recorde encontrado | — | −10 |

Fonte dos recordes: Embrapa, temperatura mínima absoluta de 1961 a 1990
([PR](https://agromet.cpact.embrapa.br/tab/temp_min_absoluta_7_12_PR.pdf),
[SC](https://agromet.cpact.embrapa.br/tab/temp_min_absoluta_7_12_SC.pdf) e
[RS](https://agromet.cpact.embrapa.br/tab/temp_min_absoluta_7_12_RS.pdf)). Os valores de `LEB`,
`CPN` e `CPA` foram definidos pela equipe. Tudo isso está em `RECORD_LOW` e `COLD_TP_MIN`, no
`transform_climatology.py`.

### Atualização

Para mudar uma margem, altere o script e rode, na raiz do projeto:

```bash
python transform_climatology.py
```

Para incluir uma estação:

1. Acrescente-a em `INPESONDA_stations.csv` e em `sonda_climatology.csv`.
2. Se faltar algum valor climatológico, escreva a estimativa em `sonda_climatology.csv` e
   registre-a na tabela "Valores estimados".
3. Rode `python transform_climatology.py`.
