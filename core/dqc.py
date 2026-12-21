"""DQC code mechanics, shared by the solar and meteorological validators.

The code has 3 characters, Alg3 | Alg2 | Alg1 (Alg k = k-th digit from the right):
    9 = passed    2 = failed    5 = not evaluated    0 = no such algorithm
"""
from dataclasses import dataclass

OK = 9
FAIL = 2
NOT_EVALUATED = 5


@dataclass(frozen=True)
class Variable:
    """A validated variable. Each algorithm is a SQL expression returning 9, 2 or 5."""
    source: str                # input column
    output: str                # output column (its code goes to <output>_dqc)
    alg1: str
    alg2: str = "0"
    alg3: str = "0"


def rule(*conditions):
    """SQL for one algorithm: the first true condition sets the flag; none -> 9.

    rule(("x IS NULL", NOT_EVALUATED), ("x > 10", FAIL))
    """
    whens = " ".join(f"WHEN {condition} THEN {flag}" for condition, flag in conditions)
    return f"CASE {whens} ELSE {OK} END"


def dqc_code(r1, r2="0", r3="0"):
    """SQL for the 3-char DQC string Alg3|Alg2|Alg1 from raw algorithm flags.

    Cascade: after the first failing algorithm (2), every later one is written 5
    (not evaluated), as in INPE's reference files: Alg1 fail -> 552, Alg2 fail -> 529,
    rh 009 -> 552. A '0' placeholder becomes 5 too. A 5 does not cascade.
    """
    return (f"CAST(CASE WHEN {r1} = 2 OR {r2} = 2 THEN 5 ELSE {r3} END AS VARCHAR) || "
            f"CAST(CASE WHEN {r1} = 2 THEN 5 ELSE {r2} END AS VARCHAR) || "
            f"CAST({r1} AS VARCHAR)")


def table_columns(con, table):
    return {row[1] for row in con.execute(f"PRAGMA table_info('{table}')").fetchall()}


def create_dqc_table(con, source_table, target_table, variables, time_columns):
    """Creates target_table with the value and the DQC code of each variable."""
    flags = ", ".join(
        f"""CAST({v.source} AS DOUBLE) AS {v.output}_value,
            {v.alg1} AS {v.output}_r1,
            {v.alg2} AS {v.output}_r2,
            {v.alg3} AS {v.output}_r3"""
        for v in variables
    )
    results = ", ".join(
        f"""{v.output}_value AS {v.output},
            {dqc_code(f"{v.output}_r1", f"{v.output}_r2", f"{v.output}_r3")} AS {v.output}_dqc"""
        for v in variables
    )
    con.execute(f"""
        CREATE OR REPLACE TABLE {target_table} AS
        WITH flags AS (
            SELECT acronym, timestamp, {time_columns}, {flags}
            FROM {source_table}
        )
        SELECT acronym, timestamp, year, day, min, {results}
        FROM flags
    """)
