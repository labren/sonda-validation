"""
Tests for auxFunctions.preprocess_conversion_data_fill_time (production time fill).

Rows inserted to fill gaps must keep the station's acronym: the validators window
by PARTITION BY acronym, so a filled row with a NULL acronym leaves the station's
partition and the coverage rules (temp/press Alg2, ws/wd persistence) stop seeing
the gap.
"""
from datetime import datetime

import duckdb
import pandas as pd
import pytest

from core.sondaUtils import auxFunctions
from core.sondaValidator import MeteoValidator
from tests.conftest import meteo_row


def _fill(con, df, freq="10min"):
    con.register("_raw", df)
    con.execute("CREATE OR REPLACE TABLE raw_t AS SELECT * FROM _raw")
    return auxFunctions.preprocess_conversion_data_fill_time(con, "raw_t", "filled", freq=freq)


def _series(acronym, start, n, gap=(), value=20.0):
    """n readings every 10 min, minus the indices in gap (rows absent, not NULL)."""
    ts = pd.date_range(start, periods=n, freq="10min")
    keep = [i for i in range(n) if i not in set(gap)]
    return pd.DataFrame({"timestamp": ts[keep], "acronym": acronym,
                         "tp_sfc": [value] * len(keep)})


def test_filled_rows_keep_acronym():
    con = duckdb.connect(":memory:")
    out = _fill(con, _series("BRB", "2024-01-01", 30, gap=range(10, 22)))
    assert len(out) == 30
    assert out["acronym"].notna().all()
    assert (out["acronym"] == "BRB").all()
    assert out["tp_sfc"].isna().sum() == 12


def test_each_station_filled_on_its_own_range():
    # Two stations with different spans: no cross-station rows, no duplicates.
    con = duckdb.connect(":memory:")
    df = pd.concat([_series("BRB", "2024-01-01 00:00", 6, gap=[3]),
                    _series("ORN", "2024-01-01 02:00", 4)])
    out = _fill(con, df)
    assert out["acronym"].notna().all()
    assert not out.duplicated(["acronym", "timestamp"]).any()
    assert (out["acronym"] == "BRB").sum() == 6
    assert (out["acronym"] == "ORN").sum() == 4


def test_gap_reaches_temp_coverage_rule():
    # 2 h gap at 10 min: after the fill, the row right after the gap has no valid
    # reading in its previous hour → temp Alg2 = 5 (needs ≥ 70%).
    con = duckdb.connect(":memory:")
    out = _fill(con, _series("BRB", "2024-01-01", 30, gap=range(10, 22)))
    base = {k: v for k, v in meteo_row().items() if k not in ("timestamp", "acronym", "tp_sfc")}
    for k, v in base.items():
        out[k] = v
    con.register("_v", out)
    con.execute("CREATE OR REPLACE TABLE solar_with_meta AS SELECT * FROM _v")
    MeteoValidator(con, "solar_with_meta", "meteo_out").run_all()
    res = con.execute("SELECT timestamp, temp_avg_dqc FROM meteo_out "
                      "WHERE acronym = 'BRB' ORDER BY timestamp").df()
    assert len(res) == 30
    assert str(res["temp_avg_dqc"].iloc[22])[1] == "5"
