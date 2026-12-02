from astral import Observer, sun
from timezonefinder import TimezoneFinder
import pandas as pd
import numpy as np
import math

# Minimum share of valid readings a trailing window must hold for a step test
# (temp Alg2, 1 h; press Alg2, 3 h) to run; below it the flag is 5 (user decision
# 2026-11-26).
MIN_COVERAGE = 0.7


def min_readings(n_rows, share=MIN_COVERAGE):
    """Smallest count of valid readings that is >= share of an n_rows window."""
    return math.ceil(round(share * n_rows, 9))


def dqc_code(r1, r2="0", r3="0"):
    """SQL for the 3-char DQC string Alg3|Alg2|Alg1 from raw algorithm flags.

    After the first failing algorithm (2), every later one is written 5 (not
    evaluated), as in INPE's reference files: Alg1 fail -> 552, Alg2 fail -> 529,
    rh 009 -> 552. A '0' placeholder (algorithm not implemented) becomes 5 too.
    """
    return (f"CAST(CASE WHEN {r1} = 2 OR {r2} = 2 THEN 5 ELSE {r3} END AS VARCHAR) || "
            f"CAST(CASE WHEN {r1} = 2 THEN 5 ELSE {r2} END AS VARCHAR) || "
            f"CAST({r1} AS VARCHAR)")


def temp_r2_r3_sql(freq_min, suffix=""):
    """SQL for the raw temperature Alg2 (step) and Alg3 (12 h persistence) flags.

    Shared by MeteoValidator (temp_avg_dqc) and SolarimetricValidator (the temp
    flags behind lw Alg3), so the two cannot drift apart.

    Alg2: |tp − last valid reading within the previous hour| >= 5 C -> 2.
          Runs only when the previous hour holds >= 70% valid readings
          (MIN_COVERAGE; 42 of 60 at 1 min); fewer -> 5 until it can run.
    Alg3: MAX − MIN of the valid readings in the trailing 12 h window <= 0.5 C -> 2,
          evaluated when the window holds at least 3 h of valid readings
          (fewer -> 5). A single missing minute no longer blocks the test, and the
          3 h minimum keeps short calm windows (night) from failing.
    Windows are row-based: one row per freq_min interval.
    """
    lag_1h, lag_3h, lag_12h = (round(m / freq_min) for m in (60, 180, 720))
    part = "PARTITION BY acronym ORDER BY timestamp"
    w1 = f"OVER ({part} ROWS BETWEEN {lag_1h} PRECEDING AND 1 PRECEDING)"
    prev = f"LAST_VALUE(tp_sfc IGNORE NULLS) {w1}"
    w12 = f"OVER ({part} ROWS BETWEEN {lag_12h} PRECEDING AND CURRENT ROW)"
    return f"""
        CASE WHEN tp_sfc IS NULL OR COUNT(tp_sfc) {w1} < {min_readings(lag_1h)} THEN 5
             WHEN ABS(tp_sfc - {prev}) >= 5 THEN 2
             ELSE 9 END AS tp_r2{suffix},
        CASE WHEN tp_sfc IS NULL OR COUNT(tp_sfc) {w12} < {lag_3h} THEN 5
             WHEN (MAX(tp_sfc) {w12} - MIN(tp_sfc) {w12}) <= 0.5 THEN 2
             ELSE 9 END AS tp_r3{suffix}"""


class SolarimetricValidator:
    def __init__(self, con, tabela_origem: str, tabela_destino: str, freq_min: int = 10):
        self.con = con
        self.tabela_origem = tabela_origem
        self.tabela_destino = tabela_destino
        self.freq_min = freq_min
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
    def add_sa_sum(con,table_name="solar_with_meta", S0=1367, UA=None):
        """Sa = S0/UA²: solar constant at the day's Earth-Sun distance (UA, in AU).
        UA=None derives it from the day of year (perihelion ~4 Jan, e = 0.01672), as
        INPE's reference does: Sa ≈ S0·1.034 in January, S0·0.967 in July. A fixed
        1361 with UA=1 made every Sa limit ~4% tighter in December; S0 = 1367 (the
        value in INPE's table) matches its dif Alg2 best (report.md, R7)."""
        ua = (UA if UA is not None else
              "(1 - 0.01672 * COS(RADIANS(0.9856 * (DAYOFYEAR(timestamp) - 4))))")
        sql = f"""
        CREATE OR REPLACE TABLE "{table_name}" AS
        SELECT *,
            {S0} / POWER({ua}, 2) AS Sa, --Constante solar ajustada dist terra sol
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

        After the first failing algorithm (2), the later ones are written 5 (not
        evaluated), as in INPE's reference: Alg1 fail -> 552, Alg2 fail -> 529.
        See dqc_code().
        """
        print("=== INICIANDO VALIDAÇÕES SOLARES OTIMIZADAS ===")

        colunas_existentes = self.con.execute(
            f"PRAGMA table_info('{self.tabela_origem}')"
        ).fetch_df()['name'].tolist()

        cte_cols = []   # raw algorithm columns computed inside the CTE
        sel_cols = []   # final DQC strings, assembled in the outer SELECT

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
                     WHEN Sum IS NULL OR Sum < 50 THEN 5
                     WHEN azs < 75 AND ABS(glo_avg / Sum - 1) > 0.10 THEN 2
                     WHEN azs >= 75 AND azs < 93 AND ABS(glo_avg / Sum - 1) > 0.15 THEN 2
                     ELSE 9 END AS glo_r3
            """)
            sel_cols.append(f"""
                glo_avg,
                {dqc_code("glo_r1", "glo_r2", "glo_r3")} AS glo_avg_dqc
            """)

        if "dir_avg" in colunas_existentes:
            has_dif = "dif_avg" in colunas_existentes and "glo_avg" in colunas_existentes
            # Closure test as specified in the INPE/SONDA documentation:
            #   Direta × mu0 − 50 ≤ direta horizontal (Global − Difusa) ≤ Direta × mu0 + 50
            # i.e. |glo − dif − dir·mu0| ≤ 50 W/m², at any irradiance.
            # Not evaluable (5) when glo or dif is below its -2 floor; otherwise low
            # light passes (9), even without dif (there is no diffuse at night).
            # Matches INPE's night-time dir Alg3 in 99.9% of rows.
            dir_r3_sql = (
                """CASE WHEN dir_avg IS NULL OR glo_avg IS NULL THEN 5
                     WHEN glo_avg < -2 OR dif_avg < -2 THEN 5
                     WHEN dir_avg <= 0 THEN 9
                     WHEN glo_avg < 50 THEN 9
                     WHEN dif_avg IS NULL THEN 5
                     WHEN ABS(glo_avg - dif_avg - dir_avg * mu0) > 50 THEN 2
                     ELSE 9 END AS dir_r3"""
                if has_dif else "5 AS dir_r3"
            )
            cte_cols.append(f"""
                dir_avg,
                CASE WHEN dir_avg IS NULL OR dir_std IS NULL THEN 5
                     WHEN dir_std = 0 THEN 2
                     WHEN dir_avg < -4 OR dir_avg > Sa THEN 2
                     ELSE 9 END AS dir_r1,
                CASE WHEN dir_avg IS NULL THEN 5
                     WHEN dir_avg < -2 OR dir_avg > (Sa * 0.95 * POWER(mu0, 0.2) + 10) THEN 2
                     ELSE 9 END AS dir_r2,
                {dir_r3_sql}
            """)
            sel_cols.append(f"""
                dir_avg,
                {dqc_code("dir_r1", "dir_r2", "dir_r3")} AS dir_avg_dqc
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
                     WHEN glo_avg IS NULL OR glo_avg < 50 THEN 5
                     WHEN azs < 75 AND dif_avg / glo_avg > 1.05 THEN 2
                     WHEN azs >= 75 AND azs < 93 AND dif_avg / glo_avg > 1.10 THEN 2
                     ELSE 9 END AS dif_r3
            """)
            sel_cols.append(f"""
                dif_avg,
                {dqc_code("dif_r1", "dif_r2", "dif_r3")} AS dif_avg_dqc
            """)

        if "lw_avg" in colunas_existentes:
            if "tp_sfc" in colunas_existentes:
                # Raw temp flags (mirror the meteo temp algorithms) — used by lw
                # Alg3 (Stefan-Boltzmann consistency): lw Alg3 = 5 when the temp
                # reading is itself flagged by any algorithm (temp unreliable).
                cte_cols.append(f"""
                    CASE WHEN tp_sfc IS NULL THEN 5
                         WHEN tp_sfc < tp_min OR tp_sfc > tp_max THEN 2
                         ELSE 9 END AS tp_r1_lw,
                    {temp_r2_r3_sql(self.freq_min, "_lw")}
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
                # Alg3 = 5 when any temp algorithm fires (temp reference unreliable);
                # it never returns 2.
                LW_R3 = ("(CASE WHEN lw_avg IS NULL THEN 5 "
                         "WHEN tp_r1_lw = 2 OR tp_r2_lw = 2 OR tp_r3_lw = 2 THEN 5 "
                         "ELSE 9 END)")
                sel_cols.append(f"""
                    lw_avg,
                    {dqc_code("lw_r1", "lw_r2", LW_R3)} AS lw_avg_dqc
                """)
            else:
                # 2-algorithm fallback when tp_sfc not available: leading '0' placeholder
                sel_cols.append(f"""
                    lw_avg,
                    {dqc_code("lw_r1", "lw_r2")} AS lw_avg_dqc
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
            sel_cols.append(f"""
                par_avg,
                {dqc_code("par_r1", "par_r2")} AS par_avg_dqc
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
            sel_cols.append(f"""
                lux_avg,
                {dqc_code("lux_r1", "lux_r2")} AS lux_avg_dqc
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
        self.freq_min     = freq_min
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
        """Meteo validation; DQC strings are 3 chars, Alg k = k-th digit from the right.

        DQC digit layout (per variable):
          temp, ws, wd, rain: Alg3 | Alg2 | Alg1
          press:              '0'  | Alg2 | Alg1
          humid:              '0'  | '0'  | Alg1

        After the first failing algorithm (2), the later ones (placeholders
        included) are written 5, as in INPE's reference: rh 009 -> 552. See dqc_code().
        """
        print("=== INICIANDO VALIDAÇÕES METEOROLÓGICAS OTIMIZADAS ===")

        colunas_existentes = self.con.execute(
            f"PRAGMA table_info('{self.tabela_origem}')"
        ).fetch_df()['name'].tolist()

        cte_cols = []   # raw algorithm columns computed inside the CTE
        sel_cols = []   # final DQC strings, assembled in the outer SELECT

        if "tp_sfc" in colunas_existentes:
            # 3 algorithms, digit order Alg3|Alg2|Alg1:
            #   Alg1 (range)       : tp outside [tp_min, tp_max] -> 2
            #   Alg2 (step)        : |tp - last valid reading in the previous hour|
            #                        >= 5 C -> 2 (user decision 2026-11-20: LEAD
            #                        removed; nulls skipped). Needs >= 70% valid
            #                        readings in that hour, else 5 (2026-11-26)
            #   Alg3 (12h persist) : MAX-MIN of the valid readings in the trailing
            #                        12h window <= 0.5 C -> 2  [stuck sensor];
            #                        needs >= 3h of valid readings, else 5
            # Alg3 tests window-constancy, not the two endpoints (an endpoint diff
            # fires twice a day on a diurnal signal). SQL in temp_r2_r3_sql().
            # These temporal checks are retained as legitimate QC even though the
            # reference DQC differs (see R10 in data/DQC/report.md).
            cte_cols.append(f"""
                CAST(tp_sfc AS DOUBLE) AS temp_avg,
                CASE WHEN tp_sfc IS NULL THEN 5
                     WHEN tp_sfc < tp_min OR tp_sfc > tp_max THEN 2
                     ELSE 9 END AS tp_r1,
                {temp_r2_r3_sql(self.freq_min)}
            """)
            sel_cols.append(f"""
                temp_avg,
                {dqc_code("tp_r1", "tp_r2", "tp_r3")} AS temp_avg_dqc
            """)

        if "humid" in colunas_existentes:
            cte_cols.append("""
                humid AS rh_avg,
                CASE WHEN humid IS NULL THEN 5
                     -- 0% is not physical: INPE fails it (report.md, R12)
                     WHEN humid <= 0 OR humid > 100 THEN 2
                     ELSE 9 END AS rh_r1
            """)
            sel_cols.append(f"""
                rh_avg,
                {dqc_code("rh_r1")} AS rh_avg_dqc
            """)

        if "press" in colunas_existentes:
            w3 = ("OVER (PARTITION BY acronym ORDER BY timestamp "
                  f"ROWS BETWEEN {self.lag_3h} PRECEDING AND 1 PRECEDING)")
            cte_cols.append(f"""
                CAST(press AS DOUBLE) AS press_avg,
                CASE WHEN press IS NULL THEN 5
                     WHEN press < press_min OR press > press_max THEN 2
                     ELSE 9 END AS press_r1,
                -- Alg2: |press − first valid reading in the previous 3 h| > 6 hPa -> 2.
                -- Runs only with >= 70% valid readings in the previous 3 h; fewer
                -- (file start, gaps) -> 5 until it can run (user decision 2026-11-26;
                -- was 9 to match the reference, Run 7 Issue 6).
                CASE WHEN press IS NULL OR COUNT(press) {w3} < {min_readings(self.lag_3h)} THEN 5
                     WHEN ABS(press - FIRST_VALUE(press IGNORE NULLS) {w3}) > 6 THEN 2
                     ELSE 9 END AS press_r2
            """)
            sel_cols.append(f"""
                press_avg,
                {dqc_code("press_r1", "press_r2")} AS press_avg_dqc
            """)

        if "ws10_avg" in colunas_existentes:
            # r2/r3 are stuck-sensor persistence checks. Use window-constancy
            # (MAX-MIN over the trailing window), NOT an endpoint diff: an endpoint
            # comparison fires on a diurnal-like signal when the value returns to its
            # earlier level, even though it varied in between. See temp Issue 8 in
            # data/DQC/report.md. Evaluated only with >= 70% valid readings in the
            # window (MIN_COVERAGE, as temp/press Alg2), else 5: a missing reading
            # at the window start does not block the test, and a few equal readings
            # in a mostly empty window do not count as a stuck sensor.
            w3 = (f"OVER (PARTITION BY acronym ORDER BY timestamp "
                  f"ROWS BETWEEN {self.lag_3h} PRECEDING AND CURRENT ROW)")
            w12 = (f"OVER (PARTITION BY acronym ORDER BY timestamp "
                   f"ROWS BETWEEN {self.lag_12h} PRECEDING AND CURRENT ROW)")
            cte_cols.append(f"""
                CAST(ws10_avg AS DOUBLE) AS ws_avg,
                CASE WHEN ws10_avg IS NULL THEN 5
                     WHEN ws10_avg < 0 OR ws10_avg > 25 THEN 2
                     ELSE 9 END AS ws_r1,
                CASE WHEN ws10_avg IS NULL OR COUNT(ws10_avg) {w3} < {min_readings(self.lag_3h + 1)} THEN 5
                     WHEN (MAX(ws10_avg) {w3} - MIN(ws10_avg) {w3}) <= 0.1 THEN 2
                     ELSE 9 END AS ws_r2,
                CASE WHEN ws10_avg IS NULL OR COUNT(ws10_avg) {w12} < {min_readings(self.lag_12h + 1)} THEN 5
                     WHEN (MAX(ws10_avg) {w12} - MIN(ws10_avg) {w12}) <= 0.5 THEN 2
                     ELSE 9 END AS ws_r3
            """)
            sel_cols.append(f"""
                ws_avg,
                {dqc_code("ws_r1", "ws_r2", "ws_r3")} AS ws_avg_dqc
            """)

        if "wd10_avg" in colunas_existentes:
            # r2/r3 stuck-vane checks via window-constancy (see ws note above).
            # Direction is circular; MAX-MIN over the window is safe for detecting a
            # stuck vane (spread ~0) and only under-detects a vane oscillating across
            # 0/360, which is not stuck anyway. Same 70% coverage rule as ws.
            w3 = (f"OVER (PARTITION BY acronym ORDER BY timestamp "
                  f"ROWS BETWEEN {self.lag_3h} PRECEDING AND CURRENT ROW)")
            w18 = (f"OVER (PARTITION BY acronym ORDER BY timestamp "
                   f"ROWS BETWEEN {self.lag_18h} PRECEDING AND CURRENT ROW)")
            cte_cols.append(f"""
                CAST(wd10_avg AS DOUBLE) AS wd_avg,
                CASE WHEN wd10_avg IS NULL THEN 5
                     WHEN wd10_avg < 0 OR wd10_avg > 360 THEN 2
                     ELSE 9 END AS wd_r1,
                CASE WHEN wd10_avg IS NULL OR COUNT(wd10_avg) {w3} < {min_readings(self.lag_3h + 1)} THEN 5
                     WHEN (MAX(wd10_avg) {w3} - MIN(wd10_avg) {w3}) <= 1 THEN 2
                     ELSE 9 END AS wd_r2,
                CASE WHEN wd10_avg IS NULL OR COUNT(wd10_avg) {w18} < {min_readings(self.lag_18h + 1)} THEN 5
                     WHEN (MAX(wd10_avg) {w18} - MIN(wd10_avg) {w18}) <= 10 THEN 2
                     ELSE 9 END AS wd_r3
            """)
            sel_cols.append(f"""
                wd_avg,
                {dqc_code("wd_r1", "wd_r2", "wd_r3")} AS wd_avg_dqc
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
            sel_cols.append(f"""
                rain,
                {dqc_code("rain_r1", "rain_r2", "rain_r3")} AS rain_dqc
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

