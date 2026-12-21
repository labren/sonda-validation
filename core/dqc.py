"""DQC code mechanics, shared by the solar and meteorological validators.

The code of a variable has 3 characters, read as Alg3 | Alg2 | Alg1 (Alg k is the k-th digit
from the right). Each digit is a flag:
    9 = passed
    2 = failed
    5 = not evaluated: missing data, too little history, or an earlier algorithm failed
    0 = the variable has no such algorithm

Examples: 999 = all passed; 299 = only Alg3 failed; 552 = Alg1 failed.

This module does not know the rules of any variable: they are in core/sonda_validator.py,
which describes each one as a Variable and calls create_dqc_table.
"""

from collections.abc import Iterable
from dataclasses import dataclass

import duckdb

OK = 9
FAIL = 2
NOT_EVALUATED = 5

# Time columns of every output, with the meaning they have in INPE's files. They are copied
# from the input; one that is missing there is computed from timestamp (UTC).
TIME_COLUMNS = {
    "year": "YEAR(timestamp)",
    "day": "DAYOFYEAR(timestamp)",  # day of the year (1-366)
    "min": "HOUR(timestamp) * 60 + MINUTE(timestamp)",  # minute of the day (0-1439)
}


@dataclass(frozen=True)
class Variable:
    """A validated variable: where it is read, where it is written and how it is tested.

    Each algorithm is a SQL expression, usually built by rule(), that returns 9, 2 or 5. The
    default "0" means that the variable does not have that algorithm. The expressions give the
    result of each algorithm on its own; the cascade is applied later, by dqc_code().

    Attributes:
        source: input column.
        output: output column; its code goes to <output>_dqc.
        alg1: physically possible limits.
        alg2: extremely rare limits, or a test against the recent readings.
        alg3: consistency with other variables, or a test over a longer period.
    """

    source: str  # input column
    output: str  # output column (its code goes to <output>_dqc)
    alg1: str
    alg2: str = "0"
    alg3: str = "0"


def rule(*conditions: tuple[str, int]) -> str:
    """Build the SQL expression of one algorithm from its conditions.

    The conditions are tested in order and the first true one sets the flag; if none is true,
    the flag is 9 (passed). A condition that evaluates to NULL is not true, so missing data must
    be tested first, otherwise it would pass.

    Args:
        conditions: pairs (SQL condition, flag).

    Returns:
        A SQL CASE expression.

    Example:
        rule(("x IS NULL", NOT_EVALUATED), ("x > 10", FAIL))
        -> CASE WHEN x IS NULL THEN 5 WHEN x > 10 THEN 2 ELSE 9 END
    """
    whens = " ".join(f"WHEN {condition} THEN {flag}" for condition, flag in conditions)
    return f"CASE {whens} ELSE {OK} END"


def dqc_code(r1: str, r2: str = "0", r3: str = "0") -> str:
    """Build the SQL expression of the 3-character code, applying the cascade.

    Cascade: after the first algorithm that fails (2), the later ones are written 5, as in INPE's
    reference files. A 0 placeholder also becomes 5, and a 5 does not cascade:
        Alg1 fails                -> 552
        Alg2 fails                -> 529
        Alg1 is 5, the others 9   -> 995

    Args:
        r1: SQL of the Alg1 flag (rightmost digit).
        r2: SQL of the Alg2 flag; "0" if the variable does not have it.
        r3: SQL of the Alg3 flag; "0" if the variable does not have it.

    Returns:
        A SQL expression that evaluates to the code, as text.
    """
    return (
        f"CAST(CASE WHEN {r1} = 2 OR {r2} = 2 THEN 5 ELSE {r3} END AS VARCHAR) || "
        f"CAST(CASE WHEN {r1} = 2 THEN 5 ELSE {r2} END AS VARCHAR) || "
        f"CAST({r1} AS VARCHAR)"
    )


def table_columns(con: duckdb.DuckDBPyConnection, table: str) -> set[str]:
    """Return the names of the columns of a table.

    Used to validate only the variables that exist in the input.

    Args:
        con: connection that holds the table.
        table: name of the table.
    """
    return {row[1] for row in con.execute(f"PRAGMA table_info('{table}')").fetchall()}


def create_dqc_table(
    con: duckdb.DuckDBPyConnection,
    source_table: str,
    target_table: str,
    variables: Iterable[Variable],
) -> None:
    """Create the table with the value and the DQC code of each variable.

    The output has acronym, timestamp, the TIME_COLUMNS and, for each variable, the columns
    <output> and <output>_dqc. A first step computes the flag of each algorithm and a second one
    joins them into the code, so all the variables are validated in a single query.

    Args:
        con: connection that holds the source table.
        source_table: table with acronym, timestamp and every column used by the algorithms.
        target_table: table to create; replaced if it exists.
        variables: variables to validate; at least one.
    """
    present = table_columns(con, source_table)
    time_columns = ", ".join(
        name if name in present else f"{sql} AS {name}" for name, sql in TIME_COLUMNS.items()
    )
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
        SELECT acronym, timestamp, {", ".join(TIME_COLUMNS)}, {results}
        FROM flags
    """)
