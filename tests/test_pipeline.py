"""Metadata and full pipeline (Parquet → monthly CSVs)."""
import pandas as pd
import pytest

from core.sondaUtils import auxFunctions
from tests.conftest import run_solar, solar_row, dqc

SOLAR = {"glo": 400, "dir": 300, "dif": 150, "lw": 380, "par": 800, "lux": 40}
METEO = {"tp_sfc": 22, "humid": 70, "press": 947, "ws10_avg": 3, "wd10_avg": 180, "rain": 0}


def station_data(acronym="CPA", solar=True, meteo=True):
    """Two days across a month change, every 10 min, with a 1 h gap (rows absent)."""
    t = pd.date_range("2018-11-30", periods=288, freq="10min")
    df = pd.DataFrame({"acronym": acronym, "timestamp": t, "year": t.year,
                       "day": t.dayofyear, "min": t.hour * 60 + t.minute})
    for name, value in (SOLAR if solar else {}).items():
        df[f"{name}_avg"], df[f"{name}_std"] = float(value), 2.0
    for name, value in (METEO if meteo else {}).items():
        df[name] = float(value)
    return df.drop(index=range(60, 66))


def run_pipeline(tmp_path, df, station="CPA"):
    df.to_parquet(tmp_path / "in.parquet")
    paths = auxFunctions().rodar_validacao(
        str(tmp_path / "in.parquet"), str(tmp_path / "out"), station=station)
    return paths, pd.concat(pd.read_csv(p, sep=";", dtype=str) for p in paths)


@pytest.mark.parametrize("solar, meteo", [(True, True), (True, False), (False, True)])
def test_saves_one_row_per_timestamp(tmp_path, solar, meteo):
    # F-002: with meteo columns the consolidation failed and no CSV was written.
    paths, df = run_pipeline(tmp_path, station_data(solar=solar, meteo=meteo))
    assert [p[-11:] for p in paths] == ["2018-11.csv", "2018-12.csv"]
    assert len(df) == 288                       # gap filled, nothing duplicated
    assert df["timestamp"].is_unique
    assert ("glo_avg_dqc" in df) == solar
    assert ("temp_avg_dqc" in df) == meteo


def test_production_uses_station_specific_limits(tmp_path):
    # 947 hPa and 22 °C are normal at CPA (574 m); the old uniform sea-level
    # limits (1011.9–1015.7 hPa) failed every pressure reading.
    _, df = run_pipeline(tmp_path, station_data())
    measured = df["press_avg"].notna()
    assert (df.loc[measured, "press_avg_dqc"].str[-1] == "9").all()
    assert (df.loc[measured, "temp_avg_dqc"].str[-1] == "9").all()


def test_all_stations_when_none_is_given(tmp_path):
    df = pd.concat([station_data("CPA"), station_data("BRB")])
    paths, _ = run_pipeline(tmp_path, df, station=None)
    assert len(paths) == 4
    assert {p.split("/")[-2] for p in paths} == {"CPA", "BRB"}


def test_errors_are_raised(tmp_path):
    with pytest.raises(FileNotFoundError):
        auxFunctions().rodar_validacao("missing.parquet", str(tmp_path), station="CPA")
    with pytest.raises(ValueError, match="latitude"):
        run_pipeline(tmp_path, station_data("XXX"), station="XXX")


def test_normals_cover_every_station():
    normais = auxFunctions.load_normais_climaticas().set_index("acronym")
    stations = auxFunctions.load_station_metadata()["station"]
    assert stations.is_unique
    assert set(stations) <= set(normais.index)
    assert normais.loc["CPA", "tp_max"] != normais.loc["BAB", "tp_max"]


@pytest.mark.parametrize("azs, expected", [
    (74.9, "299"),   # high sun: 12% deviation > 10%
    (75.0, "999"),   # low sun: 15% tolerance
    (93.0, "999"),   # below the horizon: not tested
])
def test_glo_tolerance_changes_at_75_degrees(con, azs, expected):
    df = run_solar(con, [solar_row(glo_avg=672.0, Sum=600.0, azs=azs)])
    assert dqc(df, "glo_avg_dqc") == expected


def test_null_std_leaves_only_alg1_unevaluated(con):
    df = run_solar(con, [solar_row(glo_std=None, Sum=600.0)])
    assert dqc(df, "glo_avg_dqc") == "995"
