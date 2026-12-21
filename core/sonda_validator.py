"""Validation rules (DQC) for the solarimetric and meteorological variables.

Each variable has one method, which returns a Variable with up to three algorithms. The
algorithms are SQL expressions, so DuckDB evaluates whole columns at once. The file has:
    constants               limits shared by several rules
    SQL building blocks     windows and conditions
    common algorithms       checks used by several variables
    SolarimetricValidator   radiation, PAR and illuminance
    MeteoValidator          temperature, humidity, pressure, wind and rain

The 3-digit code and its cascade are in core/dqc.py. The history behind each rule is in
data/DQC/report.md.
"""

import math
from collections.abc import Callable
from datetime import datetime

import duckdb
import numpy as np
from astral import Observer, sun

from core.dqc import FAIL, NOT_EVALUATED, Variable, create_dqc_table, rule, table_columns

# Minimum share of valid readings a window must hold for a temporal test to run
MIN_COVERAGE = 0.7

# Solar zenith limits (degrees) of the glo/dif consistency tests
ZENITH_HIGH_SUN = 75
ZENITH_LOW_SUN = 93

LOW_LIGHT = 50  # W/m²: below this the glo and dif consistency tests do not apply
CLOSURE_LIMIT = 50  # W/m²: tolerance of the dir closure test

PAR_PER_WM2 = 2.07  # µmol/m²/s per W/m²
LUX_PER_WM2 = 0.1125  # klux per W/m²

# Builds a variable's algorithms, given the columns present in the source
type Rules = Callable[[set[str]], Variable]


# ---------------- SQL building blocks ----------------
def min_readings(n_rows: int, share: float = MIN_COVERAGE) -> int:
    """Return how many valid readings a window needs for a temporal test to run.

    It is the smallest count that is at least share of the rows. The product is rounded first
    because of floating point: 0.7 * 180 gives 125.99999999999999.

    Args:
        n_rows: rows in the window.
        share: minimum share of valid readings, from 0 to 1.
    """
    return math.ceil(round(share * n_rows, 9))


def rows_window(first: str, last: str) -> str:
    """Build a SQL window over the rows of the same station, in time order.

    Args:
        first: first row of the window, in SQL (for example "18 PRECEDING").
        last: last row of the window, in SQL (for example "CURRENT ROW").
    """
    return f"OVER (PARTITION BY acronym ORDER BY timestamp ROWS BETWEEN {first} AND {last})"


def previous_rows(n: int) -> str:
    """Build the window of the n rows before the current one, without it.

    Used to compare a reading with the ones that came before.
    """
    return rows_window(f"{n} PRECEDING", "1 PRECEDING")


def trailing_rows(n: int) -> str:
    """Build the window of the n rows before the current one, plus the current one.

    It has n + 1 rows.
    """
    return rows_window(f"{n} PRECEDING", "CURRENT ROW")


def outside(col: str, low: str | float, high: str | float) -> str:
    """Build the condition for a value outside [low, high]; the limits themselves pass.

    Args:
        col: column to test.
        low: lower limit, a number or a SQL expression.
        high: upper limit, a number or a SQL expression.
    """
    return f"{col} < {low} OR {col} > {high}"


def by_zenith(deviation: str, high_sun_limit: float, low_sun_limit: float) -> str:
    """Build the condition for a deviation above a limit that depends on the sun's height.

    The limit for low sun is meant to be the looser one. From ZENITH_LOW_SUN on the condition is
    never true.

    Args:
        deviation: SQL expression to compare with the limit.
        high_sun_limit: limit for azs below ZENITH_HIGH_SUN.
        low_sun_limit: limit for azs from ZENITH_HIGH_SUN up to ZENITH_LOW_SUN.
    """
    return (
        f"(azs < {ZENITH_HIGH_SUN} AND {deviation} > {high_sun_limit}) OR "
        f"(azs >= {ZENITH_HIGH_SUN} AND azs < {ZENITH_LOW_SUN} AND {deviation} > {low_sun_limit})"
    )


# ---------------- algorithms used by several variables ----------------
def range_rule(col: str, low: str | float, high: str | float) -> str:
    """Build the algorithm that fails a value outside [low, high].

    Flags: 5 if the value or a limit is missing, 2 if it is outside, 9 otherwise. A value beyond
    one limit fails even if the other limit is missing.

    Args:
        col: column to test.
        low: lower limit, a number or a SQL expression.
        high: upper limit, a number or a SQL expression.
    """
    failed = outside(col, low, high)
    return rule((f"({failed}) IS NULL", NOT_EVALUATED), (failed, FAIL))


def range_std_rule(col: str, std: str, low: str | float, high: str | float) -> str:
    """Build the algorithm that tests the limits and the standard deviation.

    A standard deviation of zero means that the sensor did not vary within the interval, so it
    is taken as stuck. Flags: 5 if the value, its standard deviation or a limit is missing, 2 if
    the standard deviation is zero or the value is outside [low, high], 9 otherwise.

    Args:
        col: column to test.
        std: column with its standard deviation.
        low: lower limit, a number or a SQL expression.
        high: upper limit, a number or a SQL expression.
    """
    failed = outside(col, low, high)
    return rule(
        (f"{std} IS NULL OR ({failed}) IS NULL", NOT_EVALUATED),
        (f"{std} = 0", FAIL),
        (failed, FAIL),
    )


def step_rule(col: str, n_rows: int, reference: str, limit: str) -> str:
    """Build the algorithm that fails a sudden change in relation to an earlier reading.

    Compares the value with one valid reading of the previous n_rows. Flags: 5 if the value is
    missing or the window has less than MIN_COVERAGE of valid readings, 2 if the difference
    reaches the limit, 9 otherwise.

    Args:
        col: column to test.
        n_rows: rows before the current one to look at.
        reference: "FIRST_VALUE" to compare with the oldest valid reading of the window,
            "LAST_VALUE" for the most recent one.
        limit: limit of the absolute difference, with its operator (for example ">= 5").
    """
    window = previous_rows(n_rows)
    return rule(
        (f"{col} IS NULL OR COUNT({col}) {window} < {min_readings(n_rows)}", NOT_EVALUATED),
        (f"ABS({col} - {reference}({col} IGNORE NULLS) {window}) {limit}", FAIL),
    )


def persistence_rule(
    col: str, n_rows: int, max_spread: float, min_count: int | None = None
) -> str:
    """Build the algorithm that fails a value that barely changes for a long time.

    Detects a stuck sensor by the MAX - MIN of the window. The difference between its two ends
    would not do: a value can vary and come back to where it was. Flags: 5 if the value is
    missing or there are too few valid readings, 2 if MAX - MIN is at most max_spread, 9
    otherwise.

    Args:
        col: column to test.
        n_rows: rows before the current one to look at; the current one is included.
        max_spread: largest variation that still counts as stuck, in the unit of the column.
        min_count: minimum of valid readings (None = MIN_COVERAGE of the window).
    """
    window = trailing_rows(n_rows)
    min_count = min_count or min_readings(n_rows + 1)
    return rule(
        (f"{col} IS NULL OR COUNT({col}) {window} < {min_count}", NOT_EVALUATED),
        (f"MAX({col}) {window} - MIN({col}) {window} <= {max_spread}", FAIL),
    )


def accumulation_rule(col: str, n_rows: int, limit: float) -> str:
    """Build the algorithm that fails when the accumulated value exceeds a limit.

    Adds up the last n_rows, including the current one. Earlier readings that are missing are
    skipped, so the sum of a window with gaps is partial. Flags: 5 if the current reading is
    missing, 2 if the sum is above the limit, 9 otherwise.

    Args:
        col: column to add up.
        n_rows: rows in the window, including the current one.
        limit: largest accepted sum, in the unit of the column.
    """
    total = f"SUM({col}) {trailing_rows(n_rows - 1)}"
    return rule((f"{col} IS NULL", NOT_EVALUATED), (f"{total} > {limit}", FAIL))


class _Validator:
    """Base of the validators.

    Keeps the source and target tables, converts hours into rows and creates the target table.

    Attributes:
        con: connection that holds the tables.
        tabela_origem: table with the measurements and everything the rules use.
        tabela_destino: table to create, with the values and the DQC codes.
        freq_min: interval between rows, in minutes (10 in production, 1 in data/DQC).
    """

    def __init__(
        self,
        con: duckdb.DuckDBPyConnection,
        tabela_origem: str,
        tabela_destino: str,
        freq_min: int = 10,
    ) -> None:
        """Keep the connection, the names of the tables and the interval between rows."""
        self.con = con
        self.tabela_origem = tabela_origem
        self.tabela_destino = tabela_destino
        self.freq_min = freq_min

    def _rows(self, hours: int) -> int:
        """Return how many rows cover a period, given one row per freq_min minutes."""
        return round(hours * 60 / self.freq_min)

    def _temperature_rules(self) -> tuple[str, str, str]:
        """Return the three algorithms of the air temperature (tp_sfc).

        They are here because both validators use them: MeteoValidator for temp_avg, and
        SolarimetricValidator for Alg3 of lw_avg, which needs a reliable temperature.

            Alg1: outside the climatic limits of the station
            Alg2: changed 5 °C or more since the last valid reading of the previous hour
            Alg3: varied 0.5 °C or less in 12 h (stuck sensor)

        Returns:
            SQL expressions of Alg1, Alg2 and Alg3.
        """
        return (
            range_rule("tp_sfc", "tp_min", "tp_max"),
            step_rule("tp_sfc", self._rows(1), "LAST_VALUE", ">= 5"),
            # 3 h of readings are enough: a gap must not block the 12 h test
            persistence_rule("tp_sfc", self._rows(12), 0.5, min_count=self._rows(3)),
        )

    def _validate(self, rules: dict[str, Rules]) -> bool:
        """Validate the variables that exist in the source table.

        Args:
            rules: method that describes each variable, by input column.

        Returns:
            True if the target table was created, False if the source has none of the variables.
        """
        columns = table_columns(self.con, self.tabela_origem)
        variables = [build(columns) for source, build in rules.items() if source in columns]
        if not variables:
            return False
        create_dqc_table(self.con, self.tabela_origem, self.tabela_destino, variables)
        return True


class SolarimetricValidator(_Validator):
    """Validates radiation, PAR and illuminance.

    Before run_solar_validation(), the source table must go through add_mu0_to_duckdb() and
    add_sa_sum(), which add the columns used by the limits:
        mu0  cosine of the solar zenith angle
        azs  solar zenith angle (degrees)
        Sa   irradiance at the top of the atmosphere (W/m²)
        Sum  global irradiance computed from direct and diffuse (W/m²)

    Each measurement needs its standard deviation (glo_avg and glo_std, for example).
    """

    # ---------------- preparation ----------------
    @staticmethod
    def calc_mu0_azs(timestamp: datetime, lat: float, lon: float) -> tuple[float, float]:
        """Compute the position of the sun for one time and place.

        Args:
            timestamp: time in UTC, with time zone.
            lat: latitude in degrees, negative in the south.
            lon: longitude in degrees, negative in the west.

        Returns:
            (mu0, azs). azs is the solar ZENITH angle in DEGREES, not the azimuth: 0 with the sun
            overhead, 90 at the horizon, more than 90 at night. mu0 is the cosine of azs, or 0 when
            the sun is below the horizon.
        """
        elevation = sun.elevation(Observer(latitude=lat, longitude=lon), timestamp)
        azs = 90 - elevation
        mu0 = np.cos(np.radians(azs)) if elevation >= 0 else 0.0
        return mu0, azs

    def add_mu0_to_duckdb(
        self, con: duckdb.DuckDBPyConnection, table_name: str = "solar_with_meta"
    ) -> None:
        """Add the columns mu0 and azs to a table.

        The position of the sun is computed once for each distinct time and place. Rows without
        coordinates get empty values. The timestamp is read as UTC when it has no time zone.

        Args:
            con: connection that holds the table.
            table_name: table to change; must have timestamp, latitude and longitude.

        Raises:
            ValueError: if no row has coordinates, which usually means that the station is not in
                INPESONDA_stations.csv.
        """
        points = con.execute(f"""
            SELECT DISTINCT timestamp, latitude, longitude FROM {table_name}
            WHERE latitude IS NOT NULL AND longitude IS NOT NULL
        """).df()
        if points.empty:
            raise ValueError(
                "Sem latitude/longitude. O 'acronym' existe em INPESONDA_stations.csv?"
            )

        utc = points["timestamp"]
        utc = utc.dt.tz_localize("UTC") if utc.dt.tz is None else utc.dt.tz_convert("UTC")
        points[["mu0", "azs"]] = np.array(
            [
                self.calc_mu0_azs(t, lat, lon)
                for t, lat, lon in zip(utc, points["latitude"], points["longitude"])
            ]
        )

        con.register("solar_points", points)
        con.execute(f"""
            CREATE OR REPLACE TABLE {table_name} AS
            SELECT t.*, p.mu0, p.azs
            FROM {table_name} t
            LEFT JOIN solar_points p USING (timestamp, latitude, longitude)
        """)
        con.unregister("solar_points")

    @staticmethod
    def add_sa_sum(
        con: duckdb.DuckDBPyConnection,
        table_name: str = "solar_with_meta",
        s0: float = 1367,
        ua: float | str | None = None,
    ) -> None:
        """Add the columns Sa and Sum to a table.

        Sa = s0 / ua² is the irradiance at the top of the atmosphere, base of the solar limits.
        Sum = dif_avg + dir_avg * mu0 is the global irradiance expected from its components,
        compared with the measured one in Alg3 of glo_avg. If one of them is missing, Sum is
        empty: a missing diffuse is not the same as a diffuse of zero.

        Args:
            con: connection that holds the table.
            table_name: table to change; must have timestamp, dif_avg, dir_avg and mu0.
            s0: solar constant (W/m²).
            ua: Earth-Sun distance in astronomical units, a number or a SQL expression. None
                computes it from the day of the year (closest around 4 January, eccentricity
                0.01672).
        """
        if ua is None:
            ua = "(1 - 0.01672 * COS(RADIANS(0.9856 * (DAYOFYEAR(timestamp) - 4))))"
        con.execute(f"""
            CREATE OR REPLACE TABLE {table_name} AS
            SELECT *,
                   {s0} / POWER({ua}, 2) AS Sa,
                   dif_avg + dir_avg * mu0 AS Sum
            FROM {table_name}
        """)

    # ---------------- rules ----------------
    def _global(self, columns: set[str]) -> Variable:
        """Global horizontal irradiance (glo_avg, W/m²).

        Alg1: physically possible limits and standard deviation
        Alg2: extremely rare limits
        Alg3: differs from Sum by more than 10%, or 15% with low sun; not evaluated when Sum is
              below LOW_LIGHT or empty (direct or diffuse missing)
        """
        return Variable(
            "glo_avg",
            "glo_avg",
            alg1=range_std_rule("glo_avg", "glo_std", -4, "Sa * 1.5 * POWER(mu0, 1.2) + 100"),
            alg2=range_rule("glo_avg", -2, "Sa * 1.2 * POWER(mu0, 1.2) + 50"),
            # measured global against the sum of its components
            alg3=rule(
                (f"glo_avg IS NULL OR Sum IS NULL OR Sum < {LOW_LIGHT}", NOT_EVALUATED),
                (by_zenith("ABS(glo_avg / Sum - 1)", 0.10, 0.15), FAIL),
            ),
        )

    def _direct(self, columns: set[str]) -> Variable:
        """Direct normal irradiance (dir_avg, W/m²).

        Alg1: physically possible limits and standard deviation; the maximum is Sa
        Alg2: extremely rare limits
        Alg3: closure documented by INPE: the measured direct on the horizontal plane
              (dir * mu0) must match the one expected from the other sensors (glo - dif),
              within CLOSURE_LIMIT. Not evaluated when one of the three is missing, or when
              global or diffuse is below -2. At night it passes, since all are close to zero
        """
        closure = rule(
            (
                "dir_avg IS NULL OR glo_avg IS NULL OR dif_avg IS NULL OR mu0 IS NULL",
                NOT_EVALUATED,
            ),
            ("glo_avg < -2 OR dif_avg < -2", NOT_EVALUATED),
            (f"ABS(glo_avg - dif_avg - dir_avg * mu0) > {CLOSURE_LIMIT}", FAIL),
        )
        return Variable(
            "dir_avg",
            "dir_avg",
            alg1=range_std_rule("dir_avg", "dir_std", -4, "Sa"),
            alg2=range_rule("dir_avg", -2, "Sa * 0.95 * POWER(mu0, 0.2) + 10"),
            alg3=closure if {"glo_avg", "dif_avg"} <= columns else str(NOT_EVALUATED),
        )

    def _diffuse(self, columns: set[str]) -> Variable:
        """Diffuse horizontal irradiance (dif_avg, W/m²).

        Alg1: physically possible limits and standard deviation
        Alg2: extremely rare limits
        Alg3: exceeds the global by more than 5%, or 10% with low sun; not evaluated when the
              global is below LOW_LIGHT
        """
        return Variable(
            "dif_avg",
            "dif_avg",
            alg1=range_std_rule("dif_avg", "dif_std", -4, "Sa * 0.95 * POWER(mu0, 1.2) + 50"),
            alg2=range_rule("dif_avg", -2, "Sa * 0.75 * POWER(mu0, 1.2) + 30"),
            # diffuse cannot exceed global
            alg3=rule(
                ("dif_avg IS NULL OR glo_avg IS NULL OR azs IS NULL", NOT_EVALUATED),
                (f"glo_avg < {LOW_LIGHT}", NOT_EVALUATED),
                (by_zenith("dif_avg / glo_avg", 1.05, 1.10), FAIL),
            ),
        )

    def _longwave(self, columns: set[str]) -> Variable:
        # needs a reliable temperature: 5 if it is missing or any of its algorithms fails, never 2
        """Longwave radiation (lw_avg, W/m²).

        Alg1: outside 40 to 700, and standard deviation
        Alg2: outside 60 to 500
        Alg3: only tells whether the temperature is reliable: 5 if the reading is missing or any
              of its algorithms fails, 9 otherwise, never 2; 0 when the input has no temperature
              column
        """
        temperature_failed = " OR ".join(f"({alg}) = {FAIL}" for alg in self._temperature_rules())
        consistency = rule(
            (f"lw_avg IS NULL OR tp_sfc IS NULL OR {temperature_failed}", NOT_EVALUATED)
        )
        return Variable(
            "lw_avg",
            "lw_avg",
            alg1=range_std_rule("lw_avg", "lw_std", 40, 700),
            alg2=range_rule("lw_avg", 60, 500),
            alg3=consistency if "tp_sfc" in columns else "0",
        )

    def _par(self, columns: set[str]) -> Variable:
        """Photosynthetically active radiation (par_avg, µmol/m²/s).

        Alg1 and Alg2 use the limits of the global irradiance, converted by PAR_PER_WM2. There is
        no Alg3.
        """
        return Variable(
            "par_avg",
            "par_avg",
            alg1=range_std_rule(
                "par_avg", "par_std", -4, f"{PAR_PER_WM2} * (Sa * 1.5 * POWER(mu0, 1.2) + 100)"
            ),
            alg2=range_rule("par_avg", -2, f"{PAR_PER_WM2} * (Sa * 1.2 * POWER(mu0, 1.2) + 50)"),
        )

    def _illuminance(self, columns: set[str]) -> Variable:
        """Illuminance (lux_avg, klux).

        Alg1 and Alg2 use limits in W/m² converted by LUX_PER_WM2: Alg1 those of the global, Alg2 a
        maximum with the factor 0.95. There is no Alg3.
        """
        return Variable(
            "lux_avg",
            "lux_avg",
            alg1=range_std_rule(
                "lux_avg", "lux_std", -4, f"{LUX_PER_WM2} * (Sa * 1.5 * POWER(mu0, 1.2) + 100)"
            ),
            alg2=range_rule("lux_avg", -2, f"{LUX_PER_WM2} * (Sa * 0.95 * POWER(mu0, 1.2) + 50)"),
        )

    def run_solar_validation(self) -> bool:
        """Validate the solar variables that exist in the source table.

        Returns:
            True if the target table was created, False if there is no solar variable.
        """
        return self._validate(
            {
                "glo_avg": self._global,
                "dir_avg": self._direct,
                "dif_avg": self._diffuse,
                "lw_avg": self._longwave,
                "par_avg": self._par,
                "lux_avg": self._illuminance,
            }
        )


class MeteoValidator(_Validator):
    """Validates temperature, humidity, pressure, wind and rain.

    The source table must have the climatic limits of the station (tp_min, tp_max, press_min,
    press_max and rain_max) for the variables that use them. Some output names differ from the
    input: tp_sfc becomes temp_avg, humid rh_avg, press press_avg, ws10_avg ws_avg and wd10_avg
    wd_avg.
    """

    # ---------------- rules ----------------
    def _temperature(self, columns: set[str]) -> Variable:
        """Air temperature (tp_sfc, °C); the algorithms are in _temperature_rules()."""
        climatology, step, persistence = self._temperature_rules()
        return Variable("tp_sfc", "temp_avg", alg1=climatology, alg2=step, alg3=persistence)

    def _humidity(self, columns: set[str]) -> Variable:
        # 0% is not physical
        """Relative humidity (humid, %).

        Alg1: above 100, or 0 or less, since 0% is not physical. There is no Alg2 nor Alg3.
        """
        return Variable(
            "humid",
            "rh_avg",
            alg1=rule(("humid IS NULL", NOT_EVALUATED), ("humid <= 0 OR humid > 100", FAIL)),
        )

    def _pressure(self, columns: set[str]) -> Variable:
        """Atmospheric pressure (press, hPa).

        Alg1: outside the climatic limits of the station
        Alg2: changed more than 6 hPa since the oldest valid reading of the previous 3 h
        There is no Alg3.
        """
        return Variable(
            "press",
            "press_avg",
            alg1=range_rule("press", "press_min", "press_max"),
            alg2=step_rule("press", self._rows(3), "FIRST_VALUE", "> 6"),
        )

    def _wind_speed(self, columns: set[str]) -> Variable:
        """Wind speed at 10 m (ws10_avg, m/s).

        Alg1: outside 0 to 25
        Alg2: varied 0.1 or less in 3 h (stuck sensor)
        Alg3: varied 0.5 or less in 12 h
        """
        return Variable(
            "ws10_avg",
            "ws_avg",
            alg1=range_rule("ws10_avg", 0, 25),
            alg2=persistence_rule("ws10_avg", self._rows(3), 0.1),
            alg3=persistence_rule("ws10_avg", self._rows(12), 0.5),
        )

    def _wind_direction(self, columns: set[str]) -> Variable:
        """Wind direction at 10 m (wd10_avg, degrees).

        Alg1: outside 0 to 360
        Alg2: varied 1 degree or less in 3 h (stuck sensor)
        Alg3: varied 10 degrees or less in 18 h
        """
        return Variable(
            "wd10_avg",
            "wd_avg",
            alg1=range_rule("wd10_avg", 0, 360),
            alg2=persistence_rule("wd10_avg", self._rows(3), 1),
            alg3=persistence_rule("wd10_avg", self._rows(18), 10),
        )

    def _rain(self, columns: set[str]) -> Variable:
        """Precipitation (rain, mm).

        Alg1: negative or above the climatic limit of the station
        Alg2: more than 25 mm in 1 h
        Alg3: more than 100 mm in 24 h
        """
        return Variable(
            "rain",
            "rain",
            alg1=range_rule("rain", 0, "rain_max"),
            alg2=accumulation_rule("rain", self._rows(1), 25),
            alg3=accumulation_rule("rain", self._rows(24), 100),
        )

    def run_all(self) -> bool:
        """Validate the meteorological variables that exist in the source table.

        Returns:
            True if the target table was created, False if there is no meteorological variable.
        """
        return self._validate(
            {
                "tp_sfc": self._temperature,
                "humid": self._humidity,
                "press": self._pressure,
                "ws10_avg": self._wind_speed,
                "wd10_avg": self._wind_direction,
                "rain": self._rain,
            }
        )
