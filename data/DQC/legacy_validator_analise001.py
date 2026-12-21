# Frozen copy of core/sondaValidator.py as used for reports/Analise_001.pdf (2026-10-20,
# after the azs = zenith fix, before the INPE flag convention / dir Alg3 refit of Run 8).
# build_antes_depois.py runs it with the azimuth bug reinserted to reproduce the original
# deck as "antes". Do not edit: it is a reference snapshot, not production code.

from astral import Observer, sun
from timezonefinder import TimezoneFinder
import pandas as pd
import numpy as np


class SolarimetricValidator:
    def __init__(self, con, tabela_origem: str, tabela_destino: str, freq_min: int = 10):
        self.con = con
        self.tabela_origem = tabela_origem
        self.tabela_destino = tabela_destino
        self.lag_1h  = round(60  / freq_min)
        self.lag_12h = round(720 / freq_min)

    def coluna_existe(self, coluna: str) -> bool:
        colunas = {c[1].lower() for c in self.con.execute(f"PRAGMA table_info('{self.tabela_origem}')").fetchall()}
        return coluna.lower() in colunas
    
    @staticmethod
    def calc_mu0_azs(timestamp, lat, lon):
        """Returns (mu0, azs) where azs is the solar ZENITH angle in degrees
        (AZS = ângulo do zênite solar), not the compass azimuth: the glo/dif Alg3
        horizon gates (azs < 75, 75 <= azs < 93) are defined on the zenith."""
        try:
            if isinstance(timestamp, str):
                timestamp = pd.to_datetime(timestamp)
            obs = Observer(latitude=lat, longitude=lon)
            solar_elev = sun.elevation(obs, timestamp)
            theta_z = 90 - solar_elev
            mu0 = np.cos(np.radians(theta_z)) if 0 <= solar_elev <= 90 else 0.0
            return mu0, theta_z
        except Exception as e:
            print(f"Erro em calc_mu0_azs: {e}")
            return None, None


    @staticmethod 
    def add_sa_sum(con,table_name="solar_with_meta", S0=1361, UA=1.0):
        sql = f"""
        CREATE OR REPLACE TABLE "{table_name}" AS 
        SELECT *,
            {S0} / POWER({UA}, 2) AS Sa, --Constante solar ajustada dist terra sol
            COALESCE(dif_avg, 0) + dir_avg * COALESCE(mu0, 0) as Sum
        FROM "{table_name}";
        """
        con.execute(sql)
        print(f"Colunas 'Sa' e 'Sum' adicionadas à tabela '{table_name}' com sucesso!")
   

    def add_mu0_to_duckdb(self, con, table_name="solar_with_meta", tz=None):
        # Process in chunks to avoid memory issues - adaptive chunk size
        total_rows = con.execute(f'SELECT COUNT(*) FROM "{table_name}" WHERE latitude IS NOT NULL AND longitude IS NOT NULL').fetchone()[0]
        
        # Adaptive chunk size based on dataset size to prevent memory issues
        if total_rows > 1000000:  # Large datasets
            chunk_size = 25000
        elif total_rows > 500000:  # Medium datasets
            chunk_size = 50000
        else:  # Small datasets
            chunk_size = 100000
        
        # First, get a sample to determine timezone
        sample_df = con.execute(f'SELECT latitude, longitude FROM "{table_name}" WHERE latitude IS NOT NULL AND longitude IS NOT NULL LIMIT 1').fetchdf()
        
        if sample_df.empty:
            raise ValueError("Sem latitude/longitude após o join. Verifique se 'acronym' casa com 'station' no CSV.")
        
        if tz is None:
            tf = TimezoneFinder()
            first_row = sample_df.iloc[0]
            tz = tf.timezone_at(lat=float(first_row["latitude"]), lng=float(first_row["longitude"]))
            if tz is None:
                raise ValueError("Não foi possível determinar o timezone automaticamente. Forneça 'tz'.")

        # Add mu0 and azs columns with NULL values first
        con.execute(f'ALTER TABLE "{table_name}" ADD COLUMN mu0 DOUBLE')
        con.execute(f'ALTER TABLE "{table_name}" ADD COLUMN azs DOUBLE')
        
        # Process in chunks - optimized
        print(f"Processing {total_rows} rows with coordinates in chunks of {chunk_size}")
        
        for offset in range(0, total_rows, chunk_size):
            chunk_num = offset//chunk_size + 1
            total_chunks = (total_rows + chunk_size - 1)//chunk_size
            if chunk_num % 10 == 0 or chunk_num == total_chunks:  # Reduce print frequency
                print(f"Processing chunk {chunk_num}/{total_chunks}")
            
            # Get chunk with optimized query
            chunk_df = con.execute(f'''
                SELECT timestamp, latitude, longitude, rowid 
                FROM "{table_name}" 
                WHERE latitude IS NOT NULL AND longitude IS NOT NULL 
                ORDER BY rowid 
                LIMIT {chunk_size} OFFSET {offset}
            ''').fetchdf()
            
            if chunk_df.empty:
                break
                
            # Convert timezone - optimized
            if chunk_df["timestamp"].dt.tz is None:
                chunk_df["timestamp"] = chunk_df["timestamp"].dt.tz_localize("UTC").dt.tz_convert(tz)
            else:
                chunk_df["timestamp"] = chunk_df["timestamp"].dt.tz_convert(tz)

            # Calculate mu0 and azs - optimized with vectorization
            chunk_df[["mu0", "azs"]] = chunk_df.apply(
                lambda row: pd.Series(self.calc_mu0_azs(row["timestamp"], row["latitude"], row["longitude"])),
                axis=1
            )
            
            # Batch update for better performance - optimized
            update_data = [(row["mu0"], row["azs"], row["rowid"]) for _, row in chunk_df.iterrows()]
            con.executemany(f'''
                    UPDATE "{table_name}" 
                SET mu0 = ?, azs = ? 
                WHERE rowid = ?
            ''', update_data)
            
            # Clear memory after each chunk to prevent accumulation
            del chunk_df, update_data
            import gc
            gc.collect()
        
        print(f"Colunas 'mu0' e 'azs' adicionadas à tabela '{table_name}' com sucesso!")



    # -------------------------
    # Execução das validações solarimétricas
    # -------------------------
    def run_solar_validation(self):
        """Solar validation; DQC strings are 3 chars, Alg k = k-th digit from the right.

        DQC digit layout (per variable):
          glo, dir, dif:  Alg3 | Alg2 | Alg1
          lw:             Alg3 | Alg2 | Alg1   (Alg3 = '0' without tp_sfc)
          par, lux:       '0'  | Alg2 | Alg1

        Carry-over: flag=2 in Alg1 forces Alg2 and Alg3 to 2; flag=2 in Alg2
        forces Alg3 to 2. A target already at 5 stays 5, and 5 never carries.
        """
        print("=== INICIANDO VALIDAÇÕES SOLARES OTIMIZADAS ===")

        colunas_existentes = self.con.execute(
            f"PRAGMA table_info('{self.tabela_origem}')"
        ).fetch_df()['name'].tolist()

        cte_cols = []   # raw algorithm columns computed inside the CTE
        sel_cols = []   # final DQC columns with cascade in the outer SELECT

        if "glo_avg" in colunas_existentes:
            cte_cols.append("""
                glo_avg,
                CASE WHEN glo_avg IS NULL OR glo_std IS NULL THEN 5
                     WHEN glo_std = 0 THEN 2
                     WHEN glo_avg < -4 OR glo_avg > (Sa * 1.5 * POWER(mu0, 1.2) + 100) THEN 2
                     ELSE 9 END AS glo_r1,
                CASE WHEN glo_avg IS NULL THEN 5
                     WHEN glo_avg < -2 OR glo_avg > (Sa * 1.2 * POWER(mu0, 1.2) + 50) THEN 2
                     ELSE 9 END AS glo_r2,
                CASE WHEN glo_avg IS NULL THEN 5
                     WHEN Sum IS NULL OR Sum <= 50 THEN 5
                     WHEN azs < 75 AND ABS(glo_avg / Sum - 1) > 0.10 THEN 2
                     WHEN azs >= 75 AND azs < 93 AND ABS(glo_avg / Sum - 1) > 0.15 THEN 2
                     ELSE 9 END AS glo_r3
            """)
            sel_cols.append("""
                glo_avg,
                CAST(CASE WHEN (glo_r1 = 2 OR glo_r2 = 2) AND glo_r3 != 5 THEN 2 ELSE glo_r3 END AS VARCHAR) ||
                CAST(CASE WHEN glo_r1 = 2 AND glo_r2 != 5 THEN 2 ELSE glo_r2 END AS VARCHAR) ||
                CAST(glo_r1 AS VARCHAR) AS glo_avg_dqc
            """)

        if "dir_avg" in colunas_existentes:
            has_dif = "dif_avg" in colunas_existentes and "glo_avg" in colunas_existentes
            dir_r3_sql = (
                """CASE WHEN dir_avg IS NULL OR glo_avg IS NULL THEN 5
                     WHEN dir_avg <= 0 THEN 9
                     WHEN glo_avg <= 50 THEN 5
                     WHEN dif_avg IS NULL THEN 5
                     WHEN ABS(glo_avg - dir_avg * mu0 - dif_avg) / glo_avg > 0.10 THEN 2
                     ELSE 9 END AS dir_r3"""
                if has_dif else "5 AS dir_r3"
            )
            cte_cols.append(f"""
                dir_avg,
                CASE WHEN dir_avg IS NULL OR dir_std IS NULL THEN 5
                     WHEN dir_std = 0 THEN 2
                     WHEN dir_avg < -2 OR dir_avg > Sa THEN 2
                     ELSE 9 END AS dir_r1,
                CASE WHEN dir_avg IS NULL THEN 5
                     WHEN dir_avg < -2 OR dir_avg > (Sa * 0.95 * POWER(mu0, 0.2) + 10) THEN 2
                     ELSE 9 END AS dir_r2,
                {dir_r3_sql}
            """)
            sel_cols.append("""
                dir_avg,
                CAST(CASE WHEN (dir_r1 = 2 OR dir_r2 = 2) AND dir_r3 != 5 THEN 2 ELSE dir_r3 END AS VARCHAR) ||
                CAST(CASE WHEN dir_r1 = 2 AND dir_r2 != 5 THEN 2 ELSE dir_r2 END AS VARCHAR) ||
                CAST(dir_r1 AS VARCHAR) AS dir_avg_dqc
            """)

        if "dif_avg" in colunas_existentes:
            cte_cols.append("""
                dif_avg,
                CASE WHEN dif_avg IS NULL OR dif_std IS NULL THEN 5
                     WHEN dif_std = 0 THEN 2
                     WHEN dif_avg < -4 OR dif_avg > (Sa * 0.95 * POWER(mu0, 1.2) + 50) THEN 2
                     ELSE 9 END AS dif_r1,
                CASE WHEN dif_avg IS NULL THEN 5
                     WHEN dif_avg < -2 OR dif_avg > (Sa * 0.75 * POWER(mu0, 1.2) + 30) THEN 2
                     ELSE 9 END AS dif_r2,
                CASE WHEN dif_avg IS NULL THEN 5
                     WHEN glo_avg IS NULL OR glo_avg <= 50 THEN 5
                     WHEN azs < 75 AND dif_avg / glo_avg > 1.05 THEN 2
                     WHEN azs >= 75 AND azs < 93 AND dif_avg / glo_avg > 1.10 THEN 2
                     ELSE 9 END AS dif_r3
            """)
            sel_cols.append("""
                dif_avg,
                CAST(CASE WHEN (dif_r1 = 2 OR dif_r2 = 2) AND dif_r3 != 5 THEN 2 ELSE dif_r3 END AS VARCHAR) ||
                CAST(CASE WHEN dif_r1 = 2 AND dif_r2 != 5 THEN 2 ELSE dif_r2 END AS VARCHAR) ||
                CAST(dif_r1 AS VARCHAR) AS dif_avg_dqc
            """)

        if "lw_avg" in colunas_existentes:
            if "tp_sfc" in colunas_existentes:
                # Raw temp flags (mirror the meteo temp algorithms) — used by lw
                # Alg3 (Stefan-Boltzmann consistency): lw Alg3 = 5 when the temp
                # reading is itself flagged by any algorithm (temp unreliable).
                ow_lw = "OVER (PARTITION BY acronym ORDER BY timestamp)"
                w12_lw = (f"OVER (PARTITION BY acronym ORDER BY timestamp "
                          f"ROWS BETWEEN {self.lag_12h} PRECEDING AND CURRENT ROW)")
                prev1_lw, next1_lw = f"LAG(tp_sfc, 1) {ow_lw}", f"LEAD(tp_sfc, 1) {ow_lw}"
                lag12_lw = f"LAG(tp_sfc, {self.lag_12h}) {ow_lw}"
                cte_cols.append(f"""
                    CASE WHEN tp_sfc IS NULL THEN 5
                         WHEN tp_sfc < tp_min OR tp_sfc > tp_max THEN 2
                         ELSE 9 END AS tp_r1_lw,
                    CASE WHEN tp_sfc IS NULL OR {prev1_lw} IS NULL OR {next1_lw} IS NULL THEN 5
                         WHEN (tp_sfc - {prev1_lw}) >=  5 AND (tp_sfc - {next1_lw}) >=  5 THEN 2
                         WHEN (tp_sfc - {prev1_lw}) <= -5 AND (tp_sfc - {next1_lw}) <= -5 THEN 2
                         ELSE 9 END AS tp_r2_lw,
                    CASE WHEN tp_sfc IS NULL OR {lag12_lw} IS NULL THEN 5
                         WHEN (MAX(tp_sfc) {w12_lw} - MIN(tp_sfc) {w12_lw}) <= 0.5 THEN 2
                         ELSE 9 END AS tp_r3_lw
                """)
            cte_cols.append("""
                lw_avg,
                CASE WHEN lw_avg IS NULL OR lw_std IS NULL THEN 5
                     WHEN lw_std = 0 THEN 2
                     WHEN lw_avg < 40 OR lw_avg > 700 THEN 2
                     ELSE 9 END AS lw_r1,
                CASE WHEN lw_avg IS NULL THEN 5
                     WHEN lw_avg < 60 OR lw_avg > 500 THEN 2
                     ELSE 9 END AS lw_r2
            """)
            if "tp_sfc" in colunas_existentes:
                # 3-algorithm: Alg3 (S-B temp consistency) || Alg2 || Alg1
                # Alg3 = 5 when any temp algorithm fires (temp reference unreliable)
                # Alg3 never = 2, so no cascade from Alg3 into Alg2
                sel_cols.append("""
                    lw_avg,
                    CAST(
                        CASE WHEN lw_avg IS NULL THEN 5
                             WHEN tp_r1_lw = 2 OR tp_r2_lw = 2 OR tp_r3_lw = 2 THEN 5
                             ELSE 9 END
                    AS VARCHAR) ||
                    CAST(CASE WHEN lw_r1 = 2 AND lw_r2 != 5 THEN 2 ELSE lw_r2 END AS VARCHAR) ||
                    CAST(lw_r1 AS VARCHAR) AS lw_avg_dqc
                """)
            else:
                # 2-algorithm fallback when tp_sfc not available: leading '0' placeholder
                sel_cols.append("""
                    lw_avg,
                    '0' ||
                    CAST(CASE WHEN lw_r1 = 2 AND lw_r2 != 5 THEN 2 ELSE lw_r2 END AS VARCHAR) ||
                    CAST(lw_r1 AS VARCHAR) AS lw_avg_dqc
                """)

        if "par_avg" in colunas_existentes:
            cte_cols.append("""
                par_avg,
                CASE WHEN par_avg IS NULL OR par_std IS NULL THEN 5
                     WHEN par_std = 0 THEN 2
                     WHEN par_avg < -4 OR par_avg > (2.07 * (Sa * 1.5 * POWER(mu0, 1.2) + 100)) THEN 2
                     ELSE 9 END AS par_r1,
                CASE WHEN par_avg IS NULL THEN 5
                     WHEN par_avg < -2 OR par_avg > (2.07 * (Sa * 1.2 * POWER(mu0, 1.2) + 50)) THEN 2
                     ELSE 9 END AS par_r2
            """)
            sel_cols.append("""
                par_avg,
                '0' ||
                CAST(CASE WHEN par_r1 = 2 AND par_r2 != 5 THEN 2 ELSE par_r2 END AS VARCHAR) ||
                CAST(par_r1 AS VARCHAR) AS par_avg_dqc
            """)

        if "lux_avg" in colunas_existentes:
            cte_cols.append("""
                lux_avg,
                CASE WHEN lux_avg IS NULL OR lux_std IS NULL THEN 5
                     WHEN lux_std = 0 THEN 2
                     WHEN lux_avg < -4 OR lux_avg > (0.1125 * (Sa * 1.5 * POWER(mu0, 1.2) + 100)) THEN 2
                     ELSE 9 END AS lux_r1,
                CASE WHEN lux_avg IS NULL THEN 5
                     WHEN lux_avg < -2 OR lux_avg > (0.1125 * (Sa * 0.95 * POWER(mu0, 1.2) + 50)) THEN 2
                     ELSE 9 END AS lux_r2
            """)
            sel_cols.append("""
                lux_avg,
                '0' ||
                CAST(CASE WHEN lux_r1 = 2 AND lux_r2 != 5 THEN 2 ELSE lux_r2 END AS VARCHAR) ||
                CAST(lux_r1 AS VARCHAR) AS lux_avg_dqc
            """)

        if not cte_cols:
            print("Nenhuma coluna solar encontrada para validação")
            return

        sql = f"""
        CREATE OR REPLACE TABLE {self.tabela_destino} AS
        WITH raw AS (
            SELECT
                acronym, timestamp, year, day, min,
                {", ".join(cte_cols)}
            FROM {self.tabela_origem}
        )
        SELECT
            acronym, timestamp, year, day, min,
            {", ".join(sel_cols)}
        FROM raw
        """

        print("Executando validação solarimétrica otimizada...")
        self.con.execute(sql)
        print(f"Validação solarimétrica concluída. Resultados salvos em {self.tabela_destino}")



# -------------------------
# CLASSE COMPLETA DE VALIDAÇÃO METEOROLÓGICA
# -------------------------
class MeteoValidator:
    def __init__(self, con, tabela_origem: str, tabela_destino: str, freq_min: int = 10):
        self.con = con
        self.tabela_origem = tabela_origem
        self.tabela_destino = tabela_destino
        self.lag_1h       = round(60   / freq_min)
        self.lag_3h       = round(180  / freq_min)
        self.lag_12h      = round(720  / freq_min)
        self.lag_18h      = round(1080 / freq_min)
        self.lag_1h_rain  = self.lag_1h - 1
        self.lag_24h_rain = round(1440 / freq_min) - 1

    def coluna_existe(self, coluna: str) -> bool:
        colunas = {c[1].lower() for c in self.con.execute(f"PRAGMA table_info('{self.tabela_origem}')").fetchall()}
        return coluna.lower() in colunas

    # -------------------------
    # Execução das validações
    # -------------------------
    def run_all(self):
        """Meteo validation with reversed DQC order, cascade, and '0' placeholder.

        DQC digit layout (per variable):
          3-alg (temp, ws, wd, rain): pos1=Alg3 | pos2=Alg2 | pos3=Alg1 | pos4='0'
          2-alg (press):              pos1=Alg2 | pos2=Alg1 | pos3='0'
          1-alg (humid):              pos1=Alg1 | pos2='0'

        Cascade: flag=2 at position N forces position N+1 to 2.
                 flag=5 does NOT cascade.
        """
        print("=== INICIANDO VALIDAÇÕES METEOROLÓGICAS OTIMIZADAS ===")

        colunas_existentes = self.con.execute(
            f"PRAGMA table_info('{self.tabela_origem}')"
        ).fetch_df()['name'].tolist()

        cte_cols = []   # raw algorithm columns computed inside the CTE
        sel_cols = []   # final DQC columns with cascade in the outer SELECT

        if "tp_sfc" in colunas_existentes:
            # 3 algorithms, digit order Alg3|Alg2|Alg1:
            #   Alg1 (range)       : tp outside [tp_min, tp_max] -> 2
            #   Alg2 (spike)       : single reading >= 5 C from BOTH neighbours, same
            #                        direction (jumps and snaps back) -> 2  [glitch]
            #   Alg3 (12h persist) : tp constant across the trailing 12h window
            #                        (MAX-MIN <= 0.5 C) -> 2  [stuck sensor]
            # Alg2 is a spike detector, not a 1h jump: a |tp[t]-tp[t-1h]| jump fires
            # on sustained, real rapid-cooling weather (afternoon storms), which is
            # good data; requiring deviation from both neighbours isolates true
            # single-point instrument glitches. Alg3 tests window-constancy, not the
            # two endpoints (an endpoint diff fires twice a day on a diurnal signal).
            # NULL LAG/LEAD (file edges, first 12h, gaps) -> 5 (insufficient):
            # expected boundary. These temporal checks are retained as legitimate QC
            # even though the reference DQC omits them (it uses a within-interval std
            # check we cannot reproduce from 1-min input). See data/DQC/report.md.
            ow = "OVER (PARTITION BY acronym ORDER BY timestamp)"
            w12 = (f"OVER (PARTITION BY acronym ORDER BY timestamp "
                   f"ROWS BETWEEN {self.lag_12h} PRECEDING AND CURRENT ROW)")
            prev1, next1 = f"LAG(tp_sfc, 1) {ow}", f"LEAD(tp_sfc, 1) {ow}"
            lag12 = f"LAG(tp_sfc, {self.lag_12h}) {ow}"
            cte_cols.append(f"""
                CAST(tp_sfc AS DOUBLE) AS temp_avg,
                CASE WHEN tp_sfc IS NULL THEN 5
                     WHEN tp_sfc < tp_min OR tp_sfc > tp_max THEN 2
                     ELSE 9 END AS tp_r1,
                CASE WHEN tp_sfc IS NULL OR {prev1} IS NULL OR {next1} IS NULL THEN 5
                     WHEN (tp_sfc - {prev1}) >=  5 AND (tp_sfc - {next1}) >=  5 THEN 2
                     WHEN (tp_sfc - {prev1}) <= -5 AND (tp_sfc - {next1}) <= -5 THEN 2
                     ELSE 9 END AS tp_r2,
                CASE WHEN tp_sfc IS NULL OR {lag12} IS NULL THEN 5
                     WHEN (MAX(tp_sfc) {w12} - MIN(tp_sfc) {w12}) <= 0.5 THEN 2
                     ELSE 9 END AS tp_r3
            """)
            sel_cols.append("""
                temp_avg,
                CAST(CASE WHEN (tp_r1 = 2 OR tp_r2 = 2) AND tp_r3 != 5 THEN 2 ELSE tp_r3 END AS VARCHAR) ||
                CAST(CASE WHEN tp_r1 = 2 AND tp_r2 != 5 THEN 2 ELSE tp_r2 END AS VARCHAR) ||
                CAST(tp_r1 AS VARCHAR) AS temp_avg_dqc
            """)

        if "humid" in colunas_existentes:
            cte_cols.append("""
                humid AS rh_avg,
                CASE WHEN humid IS NULL THEN 5
                     WHEN humid < 0 OR humid > 100 THEN 2
                     ELSE 9 END AS rh_r1
            """)
            sel_cols.append("""
                rh_avg,
                '00' || CAST(rh_r1 AS VARCHAR) AS rh_avg_dqc
            """)

        if "press" in colunas_existentes:
            cte_cols.append(f"""
                CAST(press AS DOUBLE) AS press_avg,
                CASE WHEN press IS NULL THEN 5
                     WHEN press < press_min OR press > press_max THEN 2
                     ELSE 9 END AS press_r1,
                CASE WHEN ABS(press - LAG(press, {self.lag_3h}) OVER (PARTITION BY acronym ORDER BY timestamp)) IS NULL THEN 5
                     WHEN ABS(press - LAG(press, {self.lag_3h}) OVER (PARTITION BY acronym ORDER BY timestamp)) > 6 THEN 2
                     ELSE 9 END AS press_r2
            """)
            sel_cols.append("""
                press_avg,
                '0' ||
                CAST(CASE WHEN press_r1 = 2 AND press_r2 != 5 THEN 2 ELSE press_r2 END AS VARCHAR) ||
                CAST(press_r1 AS VARCHAR) AS press_avg_dqc
            """)

        if "ws10_avg" in colunas_existentes:
            # r2/r3 are stuck-sensor persistence checks. Use window-constancy
            # (MAX-MIN over the trailing window), NOT an endpoint diff: an endpoint
            # comparison fires on a diurnal-like signal when the value returns to its
            # earlier level, even though it varied in between. See temp Issue 8 in
            # data/DQC/report.md.
            ow = "OVER (PARTITION BY acronym ORDER BY timestamp)"
            w3 = (f"OVER (PARTITION BY acronym ORDER BY timestamp "
                  f"ROWS BETWEEN {self.lag_3h} PRECEDING AND CURRENT ROW)")
            w12 = (f"OVER (PARTITION BY acronym ORDER BY timestamp "
                   f"ROWS BETWEEN {self.lag_12h} PRECEDING AND CURRENT ROW)")
            cte_cols.append(f"""
                CAST(ws10_avg AS DOUBLE) AS ws_avg,
                CASE WHEN ws10_avg IS NULL THEN 5
                     WHEN ws10_avg < 0 OR ws10_avg > 25 THEN 2
                     ELSE 9 END AS ws_r1,
                CASE WHEN ws10_avg IS NULL OR LAG(ws10_avg, {self.lag_3h}) {ow} IS NULL THEN 5
                     WHEN (MAX(ws10_avg) {w3} - MIN(ws10_avg) {w3}) <= 0.1 THEN 2
                     ELSE 9 END AS ws_r2,
                CASE WHEN ws10_avg IS NULL OR LAG(ws10_avg, {self.lag_12h}) {ow} IS NULL THEN 5
                     WHEN (MAX(ws10_avg) {w12} - MIN(ws10_avg) {w12}) <= 0.5 THEN 2
                     ELSE 9 END AS ws_r3
            """)
            sel_cols.append("""
                ws_avg,
                CAST(CASE WHEN (ws_r1 = 2 OR ws_r2 = 2) AND ws_r3 != 5 THEN 2 ELSE ws_r3 END AS VARCHAR) ||
                CAST(CASE WHEN ws_r1 = 2 AND ws_r2 != 5 THEN 2 ELSE ws_r2 END AS VARCHAR) ||
                CAST(ws_r1 AS VARCHAR) AS ws_avg_dqc
            """)

        if "wd10_avg" in colunas_existentes:
            # r2/r3 stuck-vane checks via window-constancy (see ws note above).
            # Direction is circular; MAX-MIN over the window is safe for detecting a
            # stuck vane (spread ~0) and only under-detects a vane oscillating across
            # 0/360, which is not stuck anyway.
            ow = "OVER (PARTITION BY acronym ORDER BY timestamp)"
            w3 = (f"OVER (PARTITION BY acronym ORDER BY timestamp "
                  f"ROWS BETWEEN {self.lag_3h} PRECEDING AND CURRENT ROW)")
            w18 = (f"OVER (PARTITION BY acronym ORDER BY timestamp "
                   f"ROWS BETWEEN {self.lag_18h} PRECEDING AND CURRENT ROW)")
            cte_cols.append(f"""
                CAST(wd10_avg AS DOUBLE) AS wd_avg,
                CASE WHEN wd10_avg IS NULL THEN 5
                     WHEN wd10_avg < 0 OR wd10_avg > 360 THEN 2
                     ELSE 9 END AS wd_r1,
                CASE WHEN wd10_avg IS NULL OR LAG(wd10_avg, {self.lag_3h}) {ow} IS NULL THEN 5
                     WHEN (MAX(wd10_avg) {w3} - MIN(wd10_avg) {w3}) <= 1 THEN 2
                     ELSE 9 END AS wd_r2,
                CASE WHEN wd10_avg IS NULL OR LAG(wd10_avg, {self.lag_18h}) {ow} IS NULL THEN 5
                     WHEN (MAX(wd10_avg) {w18} - MIN(wd10_avg) {w18}) <= 10 THEN 2
                     ELSE 9 END AS wd_r3
            """)
            sel_cols.append("""
                wd_avg,
                CAST(CASE WHEN (wd_r1 = 2 OR wd_r2 = 2) AND wd_r3 != 5 THEN 2 ELSE wd_r3 END AS VARCHAR) ||
                CAST(CASE WHEN wd_r1 = 2 AND wd_r2 != 5 THEN 2 ELSE wd_r2 END AS VARCHAR) ||
                CAST(wd_r1 AS VARCHAR) AS wd_avg_dqc
            """)

        if "rain" in colunas_existentes:
            cte_cols.append(f"""
                CAST(rain AS DOUBLE) AS rain,
                CASE WHEN rain IS NULL THEN 5
                     WHEN rain < 0 OR rain > rain_max THEN 2
                     ELSE 9 END AS rain_r1,
                CASE WHEN SUM(rain) OVER (PARTITION BY acronym ORDER BY timestamp ROWS BETWEEN {self.lag_1h_rain} PRECEDING AND CURRENT ROW) IS NULL THEN 5
                     WHEN SUM(rain) OVER (PARTITION BY acronym ORDER BY timestamp ROWS BETWEEN {self.lag_1h_rain} PRECEDING AND CURRENT ROW) > 25 THEN 2
                     ELSE 9 END AS rain_r2,
                CASE WHEN SUM(rain) OVER (PARTITION BY acronym ORDER BY timestamp ROWS BETWEEN {self.lag_24h_rain} PRECEDING AND CURRENT ROW) IS NULL THEN 5
                     WHEN SUM(rain) OVER (PARTITION BY acronym ORDER BY timestamp ROWS BETWEEN {self.lag_24h_rain} PRECEDING AND CURRENT ROW) > 100 THEN 2
                     ELSE 9 END AS rain_r3
            """)
            sel_cols.append("""
                rain,
                CAST(CASE WHEN (rain_r1 = 2 OR rain_r2 = 2) AND rain_r3 != 5 THEN 2 ELSE rain_r3 END AS VARCHAR) ||
                CAST(CASE WHEN rain_r1 = 2 AND rain_r2 != 5 THEN 2 ELSE rain_r2 END AS VARCHAR) ||
                CAST(rain_r1 AS VARCHAR) AS rain_dqc
            """)

        if not cte_cols:
            print("Nenhuma coluna meteorológica encontrada para validação")
            return

        sql = f"""
        CREATE OR REPLACE TABLE {self.tabela_destino} AS
        WITH raw AS (
            SELECT
                acronym,
                timestamp,
                EXTRACT(year FROM timestamp) AS year,
                EXTRACT(day FROM timestamp) AS day,
                EXTRACT(minute FROM timestamp) AS min,
                {", ".join(cte_cols)}
            FROM {self.tabela_origem}
        )
        SELECT
            acronym, timestamp, year, day, min,
            {", ".join(sel_cols)}
        FROM raw
        """

        print("Executando validação meteorológica otimizada...")
        self.con.execute(sql)
        print(f"Validação meteorológica concluída. Resultados salvos em {self.tabela_destino}")
        return pd.DataFrame()

