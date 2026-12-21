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

Parte dos valores não veio da estação climatológica: foi estimada para preencher lacunas.
A lista está em `FILLS`, no `fill_climatology.py`.

## Como atualizar os limites

O `transform_climatology.py` aplica estas margens:

| Limite | Cálculo |
|---|---|
| `tp_min`, `press_min` | valor × 0,8 |
| `tp_max` | valor × 1,35 |
| `press_max` | valor × 1,2 |
| `rain_max` | igual a `prec_cum` |

Para mudar uma margem, altere o script e rode, na raiz do projeto:

```bash
python transform_climatology.py
```

Para incluir uma estação:

1. Acrescente-a em `INPESONDA_stations.csv` e em `sonda_climatology.csv`.
2. Se faltar algum valor climatológico, inclua a estimativa em `FILLS` e rode
   `python fill_climatology.py`.
3. Rode `python transform_climatology.py`.
