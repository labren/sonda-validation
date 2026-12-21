"""Validate every station of the Parquet file.

Reads PARQUET_FILE, validates one station at a time and writes one CSV per station and
month to OUTPUT_DIR. Run it with `python main.py`; to change the input, the output or the
number of rows, edit the constants below.
"""

import time
from pathlib import Path

import pandas as pd

from core.sonda_utils import AuxFunctions

PROJECT_DIR = Path(__file__).resolve().parent
PARQUET_FILE = PROJECT_DIR / "data" / "raw" / "Solarimetrica-001.parquet"
OUTPUT_DIR = PROJECT_DIR / "data" / "output"
N_ROWS = None  # limits the rows per station, for tests (None = all)


def main() -> None:
    """Validate all the stations found in PARQUET_FILE, one by one.

    An error in one station is printed and does not stop the others. At the end, prints how
    many stations were validated, the total time and the stations that failed.
    """
    start = time.time()
    acronyms = pd.read_parquet(PARQUET_FILE, columns=["acronym"])["acronym"]
    stations = acronyms.dropna().unique().tolist()
    print(f"{len(stations)} estações em {PARQUET_FILE}")

    aux = AuxFunctions()
    failed = []
    for i, station in enumerate(stations, 1):
        print(f"\n[{i}/{len(stations)}] ", end="")
        try:
            aux.rodar_validacao(str(PARQUET_FILE), str(OUTPUT_DIR), n_rows=N_ROWS, station=station)
        except Exception as error:
            print(f"Erro na estação {station}: {error}")
            failed.append(station)

    print(f"\n{len(stations) - len(failed)} de {len(stations)} estações validadas", end=" ")
    print(f"em {aux.format_time(time.time() - start)}. Saída: {OUTPUT_DIR}")
    if failed:
        print(f"Com erro: {', '.join(failed)}")


if __name__ == "__main__":
    main()
