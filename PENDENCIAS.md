# Pendências

Pontos separados para investigação posterior. Cada item diz o que se sabe, o que
falta confirmar e a correção proposta.

---

## F-002 — Consolidação solar + meteo não grava os CSVs de produção

**Status:** corrigido em 2026-12-21 (registrado em 2026-10-21). As colunas saem das
tabelas validadas, os erros são propagados e `tests/test_pipeline.py` cobre o caso.
O texto abaixo descreve o código anterior à correção.
**Origem:** revisão `data-deploy-reviewer` do Run 8 (`data/DQC/report.md`), achado F-002, severidade Major.
**Anterior ao Run 8:** o problema já existia no commit `50c44ed`.

### O que acontece

`rodar_validacao` (`core/sondaUtils.py`, chamada por `main.py`) tem três etapas:

1. `SolarimetricValidator` gera a tabela `solar_validated_solar`.
2. `MeteoValidator.run_all` gera `solar_validated_meteo`, se a entrada tiver colunas
   meteorológicas (`tp_sfc`, `humid`, `press`, `ws10_avg`, `wd10_avg`, `rain`).
3. A consolidação junta as duas em `final_consolidated`, a tabela exportada para CSV.

Na etapa 3, os ramos "solar + meteo" (`core/sondaUtils.py:283-286`) e "apenas meteo"
(`core/sondaUtils.py:329-331`) selecionam `temp_max`, `temp_max_dqc`, `temp_min` e
`temp_min_dqc`. O `MeteoValidator` só gera `temp_avg` / `temp_avg_dqc`: nenhuma
ocorrência de `temp_max` em `core/sondaValidator.py`.

Consequências:
- O DuckDB levanta erro de coluna inexistente.
- O `except` só imprime `❌ Error creating consolidated table ...` e segue sem a tabela.
- Depois aparece `No consolidated table available` e **nenhum CSV é gravado**.

### Quando ocorre

Só quando a entrada tem colunas meteorológicas. O único dado bruto atual,
`data/raw/Solarimetrica-001.parquet`, só tem colunas solares. Nesse caso
`MeteoValidator.run_all` sai sem criar a tabela e a consolidação usa o ramo
"apenas solar", que monta as colunas com `PRAGMA table_info` e funciona. Por isso
os CSVs atuais de `data/output` foram gerados. O problema está latente: aparece com
arquivos ED ou com um parquet meteorológico.

### A confirmar

- [ ] Reproduzir: rodar `rodar_validacao` sobre um parquet pequeno com colunas solares
      e meteorológicas, por exemplo um dia de `data/DQC/stations/CPA1812ED/CPA1812ED.csv`
      convertido para o esquema do parquet. Confirmar a mensagem de erro e que nenhum
      CSV é gravado.
- [ ] Verificar se `temp_max`/`temp_min` existiram em versões antigas do validador
      (`git log -S temp_max -- core/`) e se algum consumidor dos CSVs espera essas colunas.

### Correção proposta

1. Nos ramos "solar + meteo" e "apenas meteo", montar a lista de colunas com
   `PRAGMA table_info`, como o ramo "apenas solar" já faz, sem nomes fixos.
2. Trocar o `print` dos `except` da consolidação por `raise`, para a falha não passar
   em silêncio.
3. Teste de ponta a ponta: `rodar_validacao` sobre um parquet mínimo com colunas
   solares e meteorológicas; checar que `final_consolidated` existe e que ao menos um
   CSV é gravado.

---

## F-003 — Margens das normais climáticas

**Status:** temperatura e pressão resolvidas em 2026-12-21; chuva em aberto.

O `INPESONDA_normais.csv`, removido por ter valores iguais para todas as estações,
trazia a anotação "usar climatologia mais delta 20% temp e 10% pressao, prec mantém
climatologia". As margens foram medidas contra o INPE nos 8 meses de arquivos ED:

- [x] `tp_max`: fica em × 1,35 (99,98% igual ao INPE no Alg1). Com × 1,2, reprovaria 3.463
      leituras que o INPE aprova.
- [x] Pressão: fica em ± 20% (100% igual). A tabela traz a pressão ao nível do mar; com 10%,
      `CTB`, `BRB`, `LEB` e `TRI` ficariam abaixo do mínimo com tempo normal.
- [x] `tp_min`: −2 × |recorde de frio| nas estações mais frias, climatologia × 0,8 nas demais
      (Run 15). `LEB`, `CPN` e `CPA` têm valor definido pela equipe, por falta do recorde.

Falta a chuva, para perguntar ao INPE:

- [ ] `rain_max` é o acumulado anual, mas o Alg1 o compara com cada leitura de 10 min, então o
      limite superior nunca reprova.
- [ ] Alg2 (mais de 25 mm em 1 h): 340 registros nesses meses, todos aprovados pelo INPE.
- [ ] Alg3 (mais de 100 mm em 24 h): 970 registros, 969 aprovados pelo INPE.
