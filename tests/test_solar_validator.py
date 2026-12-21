"""
Tests for SolarimetricValidator.

DQC digit order: Alg k is the k-th digit from the right
  (pos 1 = Alg3, pos 2 = Alg2, pos 3 = Alg1).
  - After the first failing algorithm (2), every later one is written 5
    (not evaluated), as in the INPE reference files: Alg1=2 → 552,
    Alg2=2 → 529, Alg3=2 → 299. The '0' placeholder becomes 5 too (par 022 → 552).
  - flag=5 (missing) does not affect the other algorithms.

DQC width by variable (always 3 chars):
  glo_avg, dir_avg, dif_avg  →  Alg3 Alg2 Alg1
  lw_avg                     →  Alg3 Alg2 Alg1  (Alg3 needs tp_sfc, else '0')
  par_avg, lux_avg           →  '0'  Alg2 Alg1
"""

import pytest

from core.sonda_validator import SolarimetricValidator
from tests.conftest import (
    DIF_ALG2_UPPER,
    DIR_ALG2_UPPER,
    GLO_ALG2_UPPER,
    LUX_ALG2_UPPER,
    MU0,
    PAR_ALG2_UPPER,
    SA,
    dqc,
    run_solar,
    solar_row,
)

# ===========================================================================
# glo_avg — 3 algorithms → 4-digit DQC
#
# pos 1 (Alg3): component consistency  |glo/Sum − 1| > threshold
# pos 2 (Alg2): extremely rare range   glo > Sa×1.2×mu0^1.2 + 50
# pos 3 (Alg1): physically possible    glo > Sa×1.5×mu0^1.2 + 100  OR  std=0
# pos 4:        placeholder            always '0'
# ===========================================================================


class TestGloAvg:
    def test_all_pass(self, con):
        row = solar_row(glo_avg=600.0, glo_std=30.0, Sum=600.0)
        df = run_solar(con, [row])
        assert dqc(df, "glo_avg_dqc") == "999"

    def test_null_input(self, con):
        # All algorithms independently return 5 for NULL input
        row = solar_row(glo_avg=None, glo_std=None, Sum=None)
        df = run_solar(con, [row])
        assert dqc(df, "glo_avg_dqc") == "555"

    def test_pos1_fails_consistency(self, con):
        # Sum=100 (> 50 so not missing), |600/100 − 1| = 5.0 > 0.10 → Alg3=2
        # Alg3 is the last algorithm, so Alg2/Alg1 keep their own result
        row = solar_row(glo_avg=600.0, glo_std=30.0, Sum=100.0)
        df = run_solar(con, [row])
        assert dqc(df, "glo_avg_dqc") == "299"

    def test_pos2_fails_rare_range(self, con):
        # glo > Alg2 limit but < Alg1 limit; Sum=glo so consistency passes
        # Alg2=2 → Alg3 not evaluated → 529
        glo = round(GLO_ALG2_UPPER + 20.0, 1)  # ≈ 1320
        row = solar_row(glo_avg=glo, glo_std=30.0, Sum=glo)
        df = run_solar(con, [row])
        assert dqc(df, "glo_avg_dqc") == "529"

    def test_pos3_fails_std_zero(self, con):
        # std=0 triggers Alg1; Alg2 and Alg3 not evaluated → 552
        row = solar_row(glo_avg=600.0, glo_std=0.0, Sum=600.0)
        df = run_solar(con, [row])
        assert dqc(df, "glo_avg_dqc") == "552"

    def test_no_cascade_from_5(self, con):
        # Sum ≤ 50 → Alg3 returns 5 (missing context), NOT 2
        # flag=5 must not cascade; Alg2 and Alg1 evaluate independently → 9
        row = solar_row(glo_avg=600.0, glo_std=30.0, Sum=30.0)
        df = run_solar(con, [row])
        assert dqc(df, "glo_avg_dqc") == "599"

    def test_dqc_is_3_digits(self, con):
        # glo_avg is a 3-alg variable — no placeholder digit, always 3 chars
        cases = [
            solar_row(glo_avg=600.0, glo_std=30.0, Sum=600.0),
            solar_row(glo_avg=600.0, glo_std=30.0, Sum=100.0),
            solar_row(
                glo_avg=round(GLO_ALG2_UPPER + 20, 1),
                glo_std=30.0,
                Sum=round(GLO_ALG2_UPPER + 20, 1),
            ),
        ]
        df = run_solar(con, cases)
        for val in df["glo_avg_dqc"]:
            assert len(str(val)) == 3, f"Expected 3 digits, got: {val}"


# ===========================================================================
# dir_avg — 3 algorithms → 4-digit DQC
#
# pos 1 (Alg3): diffuse consistency  (dir×mu0 − 50) > (glo − dir)
#                                  OR (glo − dir) > (dir×mu0 + 50)
# pos 2 (Alg2): extremely rare       dir > Sa×0.95×mu0^0.2 + 10
# pos 3 (Alg1): physically possible  dir > Sa  OR  std=0
#
# Consistency check uses glo_avg, so glo_avg must be in the test table.
# Set Sum=glo_avg to keep glo's own consistency check passing.
# ===========================================================================


class TestDirAvg:
    def _closure_glo(self, dir_v, dif_v=200.0):
        """glo satisfying the dir Alg3 closure  GHI = DHI + DNI·cos(z):
        glo = dif + dir·mu0  (so |glo − dif − dir·mu0| = 0 ≤ 50 W/m²).
        dif_v defaults to the solar_row default (200.0)."""
        return dif_v + dir_v * MU0

    def test_all_pass(self, con):
        dir_v = 500.0
        glo_v = self._closure_glo(dir_v)  # = 200 + 400 = 600.0
        row = solar_row(dir_avg=dir_v, dir_std=20.0, glo_avg=glo_v, Sum=glo_v)
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "999"

    def test_null_input(self, con):
        row = solar_row(dir_avg=None, dir_std=None)
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "555"

    def test_pos1_fails_consistency(self, con):
        # |glo − dif − dir·mu0| = |1000 − 200 − 400| = 400 > 50 W/m² → Alg3=2
        row = solar_row(dir_avg=500.0, dir_std=20.0, glo_avg=1000.0, Sum=1000.0)
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "299"

    def test_pos2_fails_rare_range(self, con):
        # dir > Alg2 limit but < Sa; set glo so the closure (Alg3) passes
        dir_v = round(DIR_ALG2_UPPER + 5.0, 1)  # ≈ 1250.4
        glo_v = self._closure_glo(dir_v)  # ≈ 1200.3
        row = solar_row(dir_avg=dir_v, dir_std=20.0, glo_avg=glo_v, Sum=glo_v)
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "529"

    def test_pos3_fails_std_zero(self, con):
        dir_v = 500.0
        glo_v = self._closure_glo(dir_v)
        row = solar_row(dir_avg=dir_v, dir_std=0.0, glo_avg=glo_v, Sum=glo_v)
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "552"

    def test_alg1_floor_is_minus_4(self, con):
        # Between -4 and -2 only Alg2 ("extremely rare", min -2) fails; Alg1 min is -4
        row = solar_row(dir_avg=-3.0, dir_std=0.1, glo_avg=200.0, Sum=200.0)
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "529"

    def test_alg1_fails_below_minus_4(self, con):
        row = solar_row(dir_avg=-4.5, dir_std=0.1, glo_avg=200.0, Sum=200.0)
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "552"

    def test_negative_dir_passes_consistency(self, con):
        # dir = −1 (sensor noise) under an overcast sky: glo ≈ dif → closure holds → 9
        df = run_solar(con, [solar_row(glo_avg=205.0, dif_avg=200.0, dir_avg=-1.0, dir_std=20.0)])
        assert dqc(df, "dir_avg_dqc") == "999"


# ===========================================================================
# dif_avg — 3 algorithms → 4-digit DQC
#
# pos 1 (Alg3): diffuse fraction  dif/glo > 1.05  (azs < 75°)
# pos 2 (Alg2): extremely rare    dif > Sa×0.75×mu0^1.2 + 30
# pos 3 (Alg1): physically poss.  dif > Sa×0.95×mu0^1.2 + 50  OR  std=0
#
# Consistency check uses glo_avg.
# ===========================================================================


class TestDifAvg:
    def test_all_pass(self, con):
        # 200/600 ≈ 0.33 ≤ 1.05 → pos1 passes
        row = solar_row(dif_avg=200.0, dif_std=10.0, glo_avg=600.0, Sum=600.0)
        df = run_solar(con, [row])
        assert dqc(df, "dif_avg_dqc") == "999"

    def test_null_input(self, con):
        row = solar_row(dif_avg=None, dif_std=None)
        df = run_solar(con, [row])
        assert dqc(df, "dif_avg_dqc") == "555"

    def test_pos1_fails_diffuse_fraction(self, con):
        # 700/600 ≈ 1.167 > 1.05 (azs=45 < 75) → Alg3=2 (Alg3 is the last algorithm)
        row = solar_row(dif_avg=700.0, dif_std=10.0, glo_avg=600.0, Sum=600.0)
        df = run_solar(con, [row])
        assert dqc(df, "dif_avg_dqc") == "299"

    def test_pos2_fails_rare_range(self, con):
        # dif > Alg2 limit; dif/glo ≤ 1.05 so pos1 passes
        dif_v = round(DIF_ALG2_UPPER + 10.0, 1)  # ≈ 820
        glo_v = 900.0  # 820/900 ≈ 0.91
        row = solar_row(dif_avg=dif_v, dif_std=10.0, glo_avg=glo_v, Sum=glo_v)
        df = run_solar(con, [row])
        assert dqc(df, "dif_avg_dqc") == "529"

    def test_pos3_fails_std_zero(self, con):
        row = solar_row(dif_avg=200.0, dif_std=0.0, glo_avg=600.0, Sum=600.0)
        df = run_solar(con, [row])
        assert dqc(df, "dif_avg_dqc") == "552"

    def test_no_cascade_from_5_glo_too_low(self, con):
        # glo_avg ≤ 50 → Alg3 returns 5 (insufficient context, not failure)
        # flag=5 must not cascade; Alg2 and Alg1 evaluate independently
        row = solar_row(dif_avg=200.0, dif_std=10.0, glo_avg=40.0, Sum=40.0)
        df = run_solar(con, [row])
        assert dqc(df, "dif_avg_dqc") == "599"


# ===========================================================================
# lw_avg — 3 algorithms → 3-digit DQC (when tp_sfc is available)
#
# pos 1 (Alg3): S-B temp consistency  returns 5 if any tp algorithm fires
# pos 2 (Alg2): stricter range        lw < 60  OR  lw > 500
# pos 3 (Alg1): physical range        lw < 40  OR  lw > 700  OR  std=0
#
# solar_row() default includes tp_sfc=25.0 (within tp_min=10/tp_max=40),
# so Alg3 = 9 for all passing-temp cases (single row → LAG returns NULL → tp_r2=5,
# which is not 2, so it does not trigger the Alg3=5 condition).
# ===========================================================================


class TestLwAvg:
    def test_all_pass(self, con):
        row = solar_row(lw_avg=350.0, lw_std=5.0)
        df = run_solar(con, [row])
        assert dqc(df, "lw_avg_dqc") == "999"

    def test_null_input(self, con):
        row = solar_row(lw_avg=None, lw_std=None)
        df = run_solar(con, [row])
        assert dqc(df, "lw_avg_dqc") == "555"

    def test_pos1_fails_stricter_range(self, con):
        # 55 < 60 → Alg2=2; Alg1=9 (inside 40–700); Alg3=9 (tp passing —
        # after Alg2=2, Alg3 is not evaluated)
        row = solar_row(lw_avg=55.0, lw_std=5.0)
        df = run_solar(con, [row])
        assert dqc(df, "lw_avg_dqc") == "529"

    def test_pos2_fails_std_zero(self, con):
        # std=0 triggers Alg1 → carries over to Alg2; Alg3 stays 9 (temp-only)
        row = solar_row(lw_avg=350.0, lw_std=0.0)
        df = run_solar(con, [row])
        assert dqc(df, "lw_avg_dqc") == "552"

    def test_alg3_returns_5_when_temp_fails(self, con):
        # tp_sfc < tp_min triggers tp_r1=2 → lw Alg3=5 (S-B reference unreliable)
        # Alg3=5 does NOT cascade into Alg2/Alg1 (only flag=2 cascades)
        row = solar_row(lw_avg=350.0, lw_std=5.0, tp_sfc=5.0)  # below tp_min=10
        df = run_solar(con, [row])
        assert dqc(df, "lw_avg_dqc") == "599"

    def test_dqc_is_3_digits(self, con):
        cases = [
            solar_row(lw_avg=350.0, lw_std=5.0),
            solar_row(lw_avg=55.0, lw_std=5.0),
        ]
        df = run_solar(con, cases)
        for val in df["lw_avg_dqc"]:
            assert len(str(val)) == 3, f"Expected 3 digits, got: {val}"


# ===========================================================================
# par_avg — 2 algorithms → 3-digit DQC
#
# pos 1 (Alg2): extremely rare  par > 2.07×(Sa×1.2×mu0^1.2 + 50)
# pos 2 (Alg1): physically poss par > 2.07×(Sa×1.5×mu0^1.2 + 100)  OR  std=0
# pos 3:        placeholder      always '0'
# ===========================================================================


class TestParAvg:
    def test_all_pass(self, con):
        row = solar_row(par_avg=1000.0, par_std=50.0)
        df = run_solar(con, [row])
        assert dqc(df, "par_avg_dqc") == "099"

    def test_null_input(self, con):
        row = solar_row(par_avg=None, par_std=None)
        df = run_solar(con, [row])
        assert dqc(df, "par_avg_dqc") == "055"

    def test_pos1_fails_rare_range(self, con):
        # par > Alg2 limit but < Alg1 limit → Alg2=2, Alg1=9
        par_v = round(PAR_ALG2_UPPER + 20.0, 1)
        row = solar_row(par_avg=par_v, par_std=50.0)
        df = run_solar(con, [row])
        assert dqc(df, "par_avg_dqc") == "529"

    def test_pos2_fails_std_zero(self, con):
        # std=0 triggers Alg1 → carries over to Alg2
        row = solar_row(par_avg=1000.0, par_std=0.0)
        df = run_solar(con, [row])
        assert dqc(df, "par_avg_dqc") == "552"


# ===========================================================================
# lux_avg — 2 algorithms → 3-digit DQC
#
# pos 1 (Alg2): extremely rare  lux > 0.1125×(Sa×0.95×mu0^1.2 + 50)
# pos 2 (Alg1): physically poss lux > 0.1125×(Sa×1.5×mu0^1.2 + 100)  OR  std=0
# pos 3:        placeholder      always '0'
# ===========================================================================


class TestLuxAvg:
    def test_all_pass(self, con):
        row = solar_row(lux_avg=80.0, lux_std=4.0)
        df = run_solar(con, [row])
        assert dqc(df, "lux_avg_dqc") == "099"

    def test_null_input(self, con):
        row = solar_row(lux_avg=None, lux_std=None)
        df = run_solar(con, [row])
        assert dqc(df, "lux_avg_dqc") == "055"

    def test_pos1_fails_rare_range(self, con):
        lux_v = round(LUX_ALG2_UPPER + 5.0, 1)
        row = solar_row(lux_avg=lux_v, lux_std=4.0)
        df = run_solar(con, [row])
        assert dqc(df, "lux_avg_dqc") == "529"

    def test_pos2_fails_std_zero(self, con):
        row = solar_row(lux_avg=80.0, lux_std=0.0)
        df = run_solar(con, [row])
        assert dqc(df, "lux_avg_dqc") == "552"


# ===========================================================================
# Structural tests
# ===========================================================================


class TestSolarStructure:
    def test_output_has_expected_dqc_columns(self, con):
        df = run_solar(con, [solar_row()])
        for col in [
            "glo_avg_dqc",
            "dir_avg_dqc",
            "dif_avg_dqc",
            "lw_avg_dqc",
            "par_avg_dqc",
            "lux_avg_dqc",
        ]:
            assert col in df.columns, f"Missing DQC column: {col}"

    def test_missing_variable_columns_not_validated(self, con):
        # Table with no solar measurement columns → no DQC columns in output
        from datetime import datetime

        bare = {
            "acronym": "TST",
            "timestamp": datetime(2024, 6, 15, 12, 0),
            "year": 2024,
            "day": 167,
            "min": 720,
            "mu0": MU0,
            "azs": 45.0,
            "Sa": SA,
            "Sum": 0.0,
        }
        df = run_solar(con, [bare])
        for col in [
            "glo_avg_dqc",
            "dir_avg_dqc",
            "dif_avg_dqc",
            "lw_avg_dqc",
            "par_avg_dqc",
            "lux_avg_dqc",
        ]:
            assert col not in df.columns, f"Unexpected column: {col}"

    def test_all_placeholders_are_zero(self, con):
        # 2-alg variables (par, lux) carry a leading '0' placeholder.
        # 3-alg variables (glo, dir, dif, lw) have no placeholder — all 3 digits meaningful.
        two_alg = {"par_avg_dqc", "lux_avg_dqc"}
        rows = [
            solar_row(),  # all pass
            solar_row(glo_avg=600.0, glo_std=30.0, Sum=100.0),  # glo pos1 fails
            solar_row(
                glo_avg=round(GLO_ALG2_UPPER + 20, 1),
                glo_std=30.0,
                Sum=round(GLO_ALG2_UPPER + 20, 1),
            ),  # glo pos2 fails
            solar_row(lw_avg=55.0, lw_std=5.0),  # lw pos1 fails
        ]
        df = run_solar(con, rows)
        dqc_cols = [c for c in df.columns if c.endswith("_dqc")]
        assert dqc_cols, "No DQC columns found"
        for col in dqc_cols:
            if col in two_alg:
                for val in df[col]:
                    assert str(val)[0] == "0", f"Leading placeholder not '0' in {col}: got '{val}'"
            else:
                for val in df[col]:
                    assert len(str(val)) == 3, (
                        f"Expected 3 meaningful digits in {col}: got '{val}'"
                    )


# ===========================================================================
# Solar geometry — azs must be the solar ZENITH angle (AZS), not the azimuth.
# The glo/dif Alg3 horizon gates (azs < 75, 75 <= azs < 93) depend on it.
# Station: CPA (lat=-22.69, lon=-45.006), near the December solstice.
# ===========================================================================


class TestSolarGeometry:
    @staticmethod
    def _azs(ts):
        import pandas as pd

        from core.sonda_validator import SolarimetricValidator

        return SolarimetricValidator.calc_mu0_azs(pd.Timestamp(ts, tz="UTC"), -22.69, -45.006)

    def test_azs_near_zero_at_local_noon(self):
        # Sun is almost overhead at CPA on Dec 21 ~15 UTC; a compass azimuth
        # here was ~210° before the fix, which disabled both Alg3 gates.
        mu0, azs = self._azs("2018-12-21 15:00")
        assert azs < 5
        assert mu0 == pytest.approx(1.0, abs=0.01)

    def test_azs_consistent_with_mu0_in_daytime(self):
        import math

        mu0, azs = self._azs("2018-12-21 09:00")
        assert 75 <= azs < 93  # near-horizon gate
        assert math.cos(math.radians(azs)) == pytest.approx(mu0, abs=1e-9)

    def test_azs_above_90_at_night(self):
        mu0, azs = self._azs("2018-12-21 03:00")
        assert azs > 93
        assert mu0 == 0.0


# ===========================================================================
# dir_avg Alg3 — closure test as in the INPE/SONDA documentation:
#   Direta × mu0 − 50 ≤ direta horizontal (Global − Difusa) ≤ Direta × mu0 + 50
# Rule order in the SQL:
#   dir or glo NULL                      → 5
#   glo < -2 OR dif < -2                 → 5  (not evaluable, even if dir ≤ 0)
#   dir ≤ 0                              → 9
#   glo < 50                             → 9  (night / low light)
#   dif NULL                             → 5
#   |glo − dif − dir·mu0| > 50 W/m²      → 2  (absolute, at any irradiance)
#   otherwise                            → 9
#
# All rows keep dir Alg1/Alg2 passing: −2 ≤ dir ≤ DIR_ALG2_UPPER (≈1245.4) < Sa,
# dir_std ≠ 0. With MU0 = 0.80, dir = 500 → dir·mu0 = 400.
# ===========================================================================


class TestDirAlg3Closure:
    @staticmethod
    def _row(glo, dir_v, dif, **kw):
        return solar_row(glo_avg=glo, dir_avg=dir_v, dir_std=20.0, dif_avg=dif, **kw)

    @staticmethod
    def _diff(glo, dir_v, dif, mu0=MU0):
        """Measured direct horizontal (glo − dif) minus dir·mu0, in W/m²."""
        return (glo - dif) - dir_v * mu0

    # (a) tolerance is absolute: ±50 W/m², not a fraction of glo
    def test_low_glo_error_above_50_fails(self, con):
        # glo − dif = 300 − 200 = 100 vs dir·mu0 = 400 → diff −300 → 2 (no glo > 600 gate)
        assert self._diff(300.0, 500.0, 200.0) == pytest.approx(-300.0)
        df = run_solar(con, [self._row(300.0, 500.0, 200.0)])
        assert dqc(df, "dir_avg_dqc") == "299"

    def test_high_glo_small_relative_error_above_50_fails(self, con):
        # glo = 1200: diff = 1200 − 740 − 400 = 60 → 5 % of glo, but 60 > 50 → 2
        assert self._diff(1200.0, 500.0, 740.0) == pytest.approx(60.0)
        df = run_solar(con, [self._row(1200.0, 500.0, 740.0)])
        assert dqc(df, "dir_avg_dqc") == "299"

    def test_high_glo_large_relative_error_within_50_passes(self, con):
        # glo = 600: diff = 600 − 160 − 400 = 40 → 6.7 % of glo, but 40 ≤ 50 → 9
        assert self._diff(600.0, 500.0, 160.0) == pytest.approx(40.0)
        df = run_solar(con, [self._row(600.0, 500.0, 160.0)])
        assert dqc(df, "dir_avg_dqc") == "999"

    # (b) both sides of the interval
    def test_glo_below_component_sum_fails(self, con):
        # glo − dif = 700 − 356 = 344 < 400 − 50 → diff −56 → 2
        assert self._diff(700.0, 500.0, 356.0) == pytest.approx(-56.0)
        df = run_solar(con, [self._row(700.0, 500.0, 356.0)])
        assert dqc(df, "dir_avg_dqc") == "299"

    # (c) the interval is closed: |diff| = 50 passes
    def test_threshold_boundary(self, con):
        # glo = 1000, dir·mu0 = 400:
        #   dif = 550 → diff +50 → 9 ; dif = 650 → diff −50 → 9
        #   dif = 549 → diff +51 → 2 ; dif = 651 → diff −51 → 2
        df = run_solar(
            con,
            [
                self._row(1000.0, 500.0, 550.0),
                self._row(1000.0, 500.0, 650.0),
                self._row(1000.0, 500.0, 549.0),
                self._row(1000.0, 500.0, 651.0),
            ],
        )
        assert dqc(df, "dir_avg_dqc", row=0) == "999"
        assert dqc(df, "dir_avg_dqc", row=1) == "999"
        assert dqc(df, "dir_avg_dqc", row=2) == "299"
        assert dqc(df, "dir_avg_dqc", row=3) == "299"

    # (d) night / low light: the test runs, and passes because every term is close to zero
    def test_night_low_glo_positive_dir_passes(self, con):
        # mu0 = 0 (sun below horizon): Alg2 limit = Sa·0.95·0 + 10 = 10, dir = 5 passes.
        # diff = (0 − 0) − 5·0 = 0 → 9.
        row = self._row(0.0, 5.0, 0.0, mu0=0.0, azs=120.0)
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "999"

    def test_low_glo_with_strong_dir_fails(self, con):
        # dir·mu0 = 400, dif = 10 → diff = (glo − 10) − 400 ≈ −360, far outside ±50.
        # A low glo is no reason to pass (the old rule wrote 9 below 50 W/m²).
        df = run_solar(con, [self._row(49.9, 500.0, 10.0), self._row(50.0, 500.0, 10.0)])
        assert dqc(df, "dir_avg_dqc", row=0) == "299"
        assert dqc(df, "dir_avg_dqc", row=1) == "299"

    # (e) glo < -2 or dif < -2 → 5, even when dir ≤ 0
    @pytest.mark.parametrize(
        "glo, dir_v, dif",
        [
            (-3.0, 0.0, 0.0),  # glo below floor, dir = 0
            (-3.0, -1.0, 0.0),  # glo below floor, dir < 0 (still ≥ −2 so Alg1/2 pass)
            (-3.0, 5.0, 0.0),  # glo below floor, dir > 0
            (100.0, 0.0, -3.0),  # dif below floor, dir = 0
            (700.0, 500.0, -3.0),  # dif below floor by day
        ],
    )
    def test_negative_floor_not_evaluable(self, con, glo, dir_v, dif):
        row = self._row(glo, dir_v, dif, mu0=0.0 if glo < 0 else MU0)
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "599"

    def test_floor_is_strict_at_minus_2(self, con):
        # glo = −2 and dif = −2 are not < −2; diff = 0 → 9
        df = run_solar(con, [self._row(-2.0, 0.0, -2.0, mu0=0.0)])
        assert dqc(df, "dir_avg_dqc") == "999"

    # (f) dir ≤ 0 by day: the closure decides (the old rule always wrote 9)
    @pytest.mark.parametrize("dir_v", [0.0, -1.5])
    def test_non_positive_dir_by_day_is_tested(self, con, dir_v):
        # glo − dif = 500 with no direct: the direct sensor missed the sun → 2
        # glo − dif = 10 with no direct: overcast sky → 9
        df = run_solar(con, [self._row(700.0, dir_v, 200.0), self._row(300.0, dir_v, 290.0)])
        assert dqc(df, "dir_avg_dqc", row=0) == "299"
        assert dqc(df, "dir_avg_dqc", row=1) == "999"

    # Missing inputs
    def test_dif_null_by_day_not_evaluable(self, con):
        df = run_solar(con, [self._row(700.0, 500.0, None, dif_std=None)])
        assert dqc(df, "dir_avg_dqc") == "599"

    def test_glo_null_not_evaluable(self, con):
        df = run_solar(con, [self._row(None, 500.0, 200.0, glo_std=None)])
        assert dqc(df, "dir_avg_dqc") == "599"

    @pytest.mark.parametrize("glo, dir_v", [(0.0, 5.0), (30.0, 0.0)])
    def test_dif_null_in_low_light_not_evaluable(self, con, glo, dir_v):
        # A missing value is always 5, at night too
        row = self._row(glo, dir_v, None, dif_std=None, mu0=0.0, azs=120.0)
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "599"

    # Interaction with dqc_code: an earlier failure hides the closure failure
    def test_alg1_fail_hides_closure_failure(self, con):
        # dir_std = 0 → Alg1 = 2; closure error 0.08 at glo 700 would be 2 → "552"
        row = self._row(700.0, 500.0, 244.0)
        row["dir_std"] = 0.0
        df = run_solar(con, [row])
        assert dqc(df, "dir_avg_dqc") == "552"

    def test_alg2_fail_hides_closure_failure(self, con):
        # dir = 1250 > DIR_ALG2_UPPER ≈ 1245.4 but < Sa → Alg2 = 2;
        # dir·mu0 = 1000, glo = 1300, dif = 100: |1300 − 1000 − 100|/1300 ≈ 0.154 → "529"
        assert 1250.0 > DIR_ALG2_UPPER
        df = run_solar(con, [self._row(1300.0, 1250.0, 100.0)])
        assert dqc(df, "dir_avg_dqc") == "529"


# ===========================================================================
# Sa = S0/UA² — Earth-Sun distance from the day of year (report.md, R7)
# ===========================================================================


class TestSaEarthSunDistance:
    def _sa(self, con, when, **kw):
        con.execute(
            "CREATE OR REPLACE TABLE t AS SELECT ?::TIMESTAMP AS timestamp, "
            "200.0 AS dif_avg, 500.0 AS dir_avg, 0.8 AS mu0",
            [when],
        )
        SolarimetricValidator.add_sa_sum(con, table_name="t", **kw)
        return con.execute("SELECT Sa FROM t").fetchone()[0]

    def test_perihelion_january(self, con):
        # UA ≈ 0.9833 → Sa = 1367 / 0.9833² ≈ 1413.9
        assert self._sa(con, "2018-01-04 12:00") == pytest.approx(1367 / 0.98328**2, rel=1e-4)

    def test_aphelion_july(self, con):
        assert self._sa(con, "2018-07-04 12:00") == pytest.approx(1367 / 1.01672**2, rel=1e-3)

    def test_december_close_to_inpe_value(self, con):
        # INPE's December limits are reproduced with Sa ≈ 1412 (S0 = 1367)
        assert 1405 < self._sa(con, "2015-12-15 12:00") < 1416

    def test_explicit_ua_overrides(self, con):
        assert self._sa(con, "2018-07-04 12:00", ua=1.0) == pytest.approx(1367.0)
