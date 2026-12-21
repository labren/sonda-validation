"""Writing of the validated data to CSV.

The only place that defines the name, the folder and the format of the output files. The
columns are the ones of the table received: they are defined by the validators.
"""

import os

import duckdb


def save_in_web_format(con: duckdb.DuckDBPyConnection, table: str, output_dir: str) -> list[str]:
    """Write the validated table to one CSV per station and month.

    The files are <output_dir>/<station>/solar_validated_<station>_<YYYY-MM>.csv, separated by
    semicolons, with a header and the rows in time order. Folders are created when missing and
    existing files are overwritten.

    Args:
        con: connection that holds the table.
        table: validated table; must have the columns acronym and timestamp.
        output_dir: root folder of the output.

    Returns:
        Paths of the files written, ordered by station and month.
    """
    months = con.execute(f"""
        SELECT DISTINCT acronym, strftime(timestamp, '%Y-%m') AS month
        FROM {table} ORDER BY ALL
    """).fetchall()

    paths = []
    for acronym, month in months:
        folder = os.path.join(output_dir, acronym)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"solar_validated_{acronym}_{month}.csv")
        con.execute(f"""
            COPY (
                SELECT * FROM {table}
                WHERE acronym = '{acronym}' AND strftime(timestamp, '%Y-%m') = '{month}'
                ORDER BY timestamp
            ) TO '{path}' (FORMAT CSV, HEADER, DELIMITER ';')
        """)
        paths.append(path)
    return paths
