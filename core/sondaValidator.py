"""Validation rules (DQC) for the solarimetric and meteorological variables.

One method per variable returns its algorithms; the 3-digit code and its cascade
are assembled in core/dqc.py. The history behind each rule is in data/DQC/report.md.
"""
import math

import numpy as np
from astral import Observer, sun

from core.dqc import FAIL, NOT_EVALUATED, OK, Variable, create_dqc_table, rule, table_columns

# Minimum share of valid readings a window must hold for a temporal test to run
MIN_COVERAGE = 0.7

# Solar zenith limits (degrees) of the glo/dif consistency tests
ZENITH_HIGH_SUN = 75
ZENITH_LOW_SUN = 93

LOW_LIGHT = 50          # W/m²: below this the consistency tests do not apply
CLOSURE_LIMIT = 50      # W/m²: tolerance of the dir closure test

PAR_PER_WM2 = 2.07      # µmol/m²/s per W/m²
LUX_PER_WM2 = 0.1125    # klux per W/m²


# ---------------- SQL building blocks ----------------
def min_readings(n_rows, share=MIN_COVERAGE):
    """Smallest count of valid readings that is >= share of an n_rows window."""
    return math.ceil(round(share * n_rows, 9))


def rows_window(first, last):
    return ("OVER (PARTITION BY acronym ORDER BY timestamp "
            f"ROWS BETWEEN {first} AND {last})")


def previous_rows(n):
    """The n rows before the current one."""
    return rows_window(f"{n} PRECEDING", "1 PRECEDING")


def trailing_rows(n):
    """The n rows before the current one, plus the current one."""
    return rows_window(f"{n} PRECEDING", "CURRENT ROW")


def outside(col, low, high):
    return f"{col} < {low} OR {col} > {high}"


def by_zenith(deviation, high_sun_limit, low_sun_limit):
    """Deviation above its limit, which is looser when the sun is low."""
    return (
        f"(azs < {ZENITH_HIGH_SUN} AND {deviation} > {high_sun_limit}) OR "
        f"(azs >= {ZENITH_HIGH_SUN} AND azs < {ZENITH_LOW_SUN} AND {deviation} > {low_sun_limit})"
    )


# ---------------- algorithms used by several variables ----------------
def range_rule(col, low, high):
    return rule((f"{col} IS NULL", NOT_EVALUATED), (outside(col, low, high), FAIL))


def range_std_rule(col, std, low, high):
    """Range plus standard deviation: missing std -> 5, zero std (stuck sensor) -> 2."""
    return rule(
        (f"{col} IS NULL OR {std} IS NULL", NOT_EVALUATED),
        (f"{std} = 0", FAIL),
        (outside(col, low, high), FAIL),
    )


def step_rule(col, n_rows, reference, limit):
    """Change relative to a valid reading (FIRST_VALUE or LAST_VALUE) of the previous n_rows."""
    window = previous_rows(n_rows)
    return rule(
        (f"{col} IS NULL OR COUNT({col}) {window} < {min_readings(n_rows)}", NOT_EVALUATED),
        (f"ABS({col} - {reference}({col} IGNORE NULLS) {window}) {limit}", FAIL),
    )


def persistence_rule(col, n_rows, max_spread, min_count=None):
    """Stuck sensor: MAX - MIN over the whole window, not the difference of its ends."""
    window = trailing_rows(n_rows)
    min_count = min_count or min_readings(n_rows + 1)
    return rule(
        (f"{col} IS NULL OR COUNT({col}) {window} < {min_count}", NOT_EVALUATED),
        (f"MAX({col}) {window} - MIN({col}) {window} <= {max_spread}", FAIL),
    )


def accumulation_rule(col, n_rows, limit):
    total = f"SUM({col}) {trailing_rows(n_rows - 1)}"
    return rule((f"{total} IS NULL", NOT_EVALUATED), (f"{total} > {limit}", FAIL))


class _Validator:
    TIME_COLUMNS = "year, day, min"

    def __init__(self, con, tabela_origem: str, tabela_destino: str, freq_min: int = 10):
        self.con = con
        self.tabela_origem = tabela_origem
        self.tabela_destino = tabela_destino
        self.freq_min = freq_min

    def _rows(self, hours):
        """Number of rows in a period; there is one row per freq_min interval."""
        return round(hours * 60 / self.freq_min)

    def _temperature_rules(self):
        """Used by temp_avg and by lw_avg (Alg3)."""
        return (
            range_rule("tp_sfc", "tp_min", "tp_max"),
            step_rule("tp_sfc", self._rows(1), "LAST_VALUE", ">= 5"),
            # 3 h of readings are enough: a gap must not block the 12 h test
            persistence_rule("tp_sfc", self._rows(12), 0.5, min_count=self._rows(3)),
        )

    def _validate(self, rules):
        """Validates the variables present in the source. Returns False if there are none."""
        columns = table_columns(self.con, self.tabela_origem)
        variables = [build(columns) for source, build in rules.items() if source in columns]
        if not variables:
            return False
        create_dqc_table(self.con, self.tabela_origem, self.tabela_destino,
                         variables, self.TIME_COLUMNS)
        return True


class SolarimetricValidator(_Validator):

    # ---------------- preparation ----------------
    @staticmethod
    def calc_mu0_azs(timestamp, lat, lon):
        """Returns (mu0, azs) for a UTC timestamp.

        azs = solar ZENITH angle in DEGREES (0 = overhead, 90 = horizon), not the azimuth
        mu0 = cosine of azs; 0 when the sun is below the horizon
        """
        elevation = sun.elevation(Observer(latitude=lat, longitude=lon), timestamp)
        azs = 90 - elevation
        mu0 = np.cos(np.radians(azs)) if elevation >= 0 else 0.0
        return mu0, azs

    def add_mu0_to_duckdb(self, con, table_name="solar_with_meta"):
        """Adds mu0 and azs, computed from timestamp (UTC), latitude and longitude."""
        points = con.execute(f"""
            SELECT DISTINCT timestamp, latitude, longitude FROM {table_name}
            WHERE latitude IS NOT NULL AND longitude IS NOT NULL
        """).df()
        if points.empty:
            raise ValueError("Sem latitude/longitude. O 'acronym' existe em INPESONDA_stations.csv?")

        utc = points["timestamp"]
        utc = utc.dt.tz_localize("UTC") if utc.dt.tz is None else utc.dt.tz_convert("UTC")
        points[["mu0", "azs"]] = np.array(
            [self.calc_mu0_azs(t, lat, lon)
             for t, lat, lon in zip(utc, points["latitude"], points["longitude"])])

        con.register("solar_points", points)
        con.execute(f"""
            CREATE OR REPLACE TABLE {table_name} AS
            SELECT t.*, p.mu0, p.azs
            FROM {table_name} t
            LEFT JOIN solar_points p USING (timestamp, latitude, longitude)
        """)
        con.unregister("solar_points")

    @staticmethod
    def add_sa_sum(con, table_name="solar_with_meta", S0=1367, UA=None):
        """Adds Sa (extraterrestrial irradiance) and Sum (global from its components).

        Sa = S0/UA². UA is the Earth-Sun distance (AU); None derives it from the day of
        year (perihelion ~4 Jan, e = 0.01672).
        """
        if UA is None:
            UA = "(1 - 0.01672 * COS(RADIANS(0.9856 * (DAYOFYEAR(timestamp) - 4))))"
        con.execute(f"""
            CREATE OR REPLACE TABLE {table_name} AS
            SELECT *,
                   {S0} / POWER({UA}, 2) AS Sa,
                   COALESCE(dif_avg, 0) + dir_avg * COALESCE(mu0, 0) AS Sum
            FROM {table_name}
        """)

    # ---------------- rules ----------------
    def _global(self, columns):
        return Variable(
            "glo_avg", "glo_avg",
            alg1=range_std_rule("glo_avg", "glo_std", -4, "Sa * 1.5 * POWER(mu0, 1.2) + 100"),
            alg2=range_rule("glo_avg", -2, "Sa * 1.2 * POWER(mu0, 1.2) + 50"),
            # measured global against the sum of its components
            alg3=rule(
                (f"glo_avg IS NULL OR Sum IS NULL OR Sum < {LOW_LIGHT}", NOT_EVALUATED),
                (by_zenith("ABS(glo_avg / Sum - 1)", 0.10, 0.15), FAIL),
            ),
        )

    def _direct(self, columns):
        # INPE's documented closure: dir * mu0 = glo - dif, within ±50 W/m²
        closure = rule(
            ("dir_avg IS NULL OR glo_avg IS NULL", NOT_EVALUATED),
            ("glo_avg < -2 OR dif_avg < -2", NOT_EVALUATED),
            (f"dir_avg <= 0 OR glo_avg < {LOW_LIGHT}", OK),
            ("dif_avg IS NULL", NOT_EVALUATED),
            (f"ABS(glo_avg - dif_avg - dir_avg * mu0) > {CLOSURE_LIMIT}", FAIL),
        )
        return Variable(
            "dir_avg", "dir_avg",
            alg1=range_std_rule("dir_avg", "dir_std", -4, "Sa"),
            alg2=range_rule("dir_avg", -2, "Sa * 0.95 * POWER(mu0, 0.2) + 10"),
            alg3=closure if {"glo_avg", "dif_avg"} <= columns else str(NOT_EVALUATED),
        )

    def _diffuse(self, columns):
        return Variable(
            "dif_avg", "dif_avg",
            alg1=range_std_rule("dif_avg", "dif_std", -4, "Sa * 0.95 * POWER(mu0, 1.2) + 50"),
            alg2=range_rule("dif_avg", -2, "Sa * 0.75 * POWER(mu0, 1.2) + 30"),
            # diffuse cannot exceed global
            alg3=rule(
                (f"dif_avg IS NULL OR glo_avg IS NULL OR glo_avg < {LOW_LIGHT}", NOT_EVALUATED),
                (by_zenith("dif_avg / glo_avg", 1.05, 1.10), FAIL),
            ),
        )

    def _longwave(self, columns):
        # needs a reliable temperature: 5 if any temperature algorithm fails, never 2
        temperature_failed = " OR ".join(f"({alg}) = {FAIL}" for alg in self._temperature_rules())
        consistency = rule((f"lw_avg IS NULL OR {temperature_failed}", NOT_EVALUATED))
        return Variable(
            "lw_avg", "lw_avg",
            alg1=range_std_rule("lw_avg", "lw_std", 40, 700),
            alg2=range_rule("lw_avg", 60, 500),
            alg3=consistency if "tp_sfc" in columns else "0",
        )

    def _par(self, columns):
        return Variable(
            "par_avg", "par_avg",
            alg1=range_std_rule("par_avg", "par_std", -4,
                                f"{PAR_PER_WM2} * (Sa * 1.5 * POWER(mu0, 1.2) + 100)"),
            alg2=range_rule("par_avg", -2, f"{PAR_PER_WM2} * (Sa * 1.2 * POWER(mu0, 1.2) + 50)"),
        )

    def _illuminance(self, columns):
        return Variable(
            "lux_avg", "lux_avg",
            alg1=range_std_rule("lux_avg", "lux_std", -4,
                                f"{LUX_PER_WM2} * (Sa * 1.5 * POWER(mu0, 1.2) + 100)"),
            alg2=range_rule("lux_avg", -2, f"{LUX_PER_WM2} * (Sa * 0.95 * POWER(mu0, 1.2) + 50)"),
        )

    def run_solar_validation(self):
        return self._validate({
            "glo_avg": self._global,
            "dir_avg": self._direct,
            "dif_avg": self._diffuse,
            "lw_avg": self._longwave,
            "par_avg": self._par,
            "lux_avg": self._illuminance,
        })


class MeteoValidator(_Validator):
    TIME_COLUMNS = """EXTRACT(year FROM timestamp) AS year,
                      EXTRACT(day FROM timestamp) AS day,
                      EXTRACT(minute FROM timestamp) AS min"""

    # ---------------- rules ----------------
    def _temperature(self, columns):
        climatology, step, persistence = self._temperature_rules()
        return Variable("tp_sfc", "temp_avg", alg1=climatology, alg2=step, alg3=persistence)

    def _humidity(self, columns):
        # 0% is not physical
        return Variable("humid", "rh_avg",
                        alg1=rule(("humid IS NULL", NOT_EVALUATED),
                                  ("humid <= 0 OR humid > 100", FAIL)))

    def _pressure(self, columns):
        return Variable(
            "press", "press_avg",
            alg1=range_rule("press", "press_min", "press_max"),
            alg2=step_rule("press", self._rows(3), "FIRST_VALUE", "> 6"),
        )

    def _wind_speed(self, columns):
        return Variable(
            "ws10_avg", "ws_avg",
            alg1=range_rule("ws10_avg", 0, 25),
            alg2=persistence_rule("ws10_avg", self._rows(3), 0.1),
            alg3=persistence_rule("ws10_avg", self._rows(12), 0.5),
        )

    def _wind_direction(self, columns):
        return Variable(
            "wd10_avg", "wd_avg",
            alg1=range_rule("wd10_avg", 0, 360),
            alg2=persistence_rule("wd10_avg", self._rows(3), 1),
            alg3=persistence_rule("wd10_avg", self._rows(18), 10),
        )

    def _rain(self, columns):
        return Variable(
            "rain", "rain",
            alg1=range_rule("rain", 0, "rain_max"),
            alg2=accumulation_rule("rain", self._rows(1), 25),
            alg3=accumulation_rule("rain", self._rows(24), 100),
        )

    def run_all(self):
        return self._validate({
            "tp_sfc": self._temperature,
            "humid": self._humidity,
            "press": self._pressure,
            "ws10_avg": self._wind_speed,
            "wd10_avg": self._wind_direction,
            "rain": self._rain,
        })
