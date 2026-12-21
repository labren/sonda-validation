"""
Tests for MeteoValidator.

Describes the NEW desired behaviour:
  - DQC digit order is REVERSED: position 1 = Alg3, pos 2 = Alg2, pos 3 = Alg1
  - After the first failing algorithm (2), every later one is written 5
    (not evaluated), as in the INPE reference: Alg1=2 → 552, Alg2=2 → 529
  - flag=5 (missing/NULL LAG) does not affect the other algorithms
  - A '0' placeholder fills unimplemented algorithms; it becomes 5 after a
    failure (rh 009 → 552)

DQC width by variable:
  temp_avg, ws_avg, wd_avg, rain  →  4 digits  (3 algs + placeholder)
  press_avg                        →  3 digits  (2 algs + placeholder)
  rh_avg                           →  2 digits  (1 alg  + placeholder)

LAG / window notes (10-minute data):
  LAG(6)   = 1 h back      LAG(18)  = 3 h back
  LAG(72)  = 12 h back     LAG(108) = 18 h back
  SUM(5 preceding)  = last 6 rows  ≈ 1 h
  SUM(143 preceding)= last 144 rows ≈ 24 h
"""

from tests.conftest import dqc, make_timeseries, meteo_row, run_meteo

# ===========================================================================
# temp_avg  (tp_sfc → temp_avg)  — 3 algorithms → 3-digit DQC (Alg3|Alg2|Alg1)
#
# pos 1 (Alg3): 12h persistence  MAX(tp)−MIN(tp) over trailing 12h ≤ 0.5°C → 2
# pos 2 (Alg2): step             |tp − previous reading| ≥ 5°C            → 2
# pos 3 (Alg1): climatic normals tp < tp_min  OR  tp > tp_max              → 2
#
# Only flag=2 cascades forward; flag=5 (NULL LAG at file edges) does not.
# Alg2 compares with the previous reading only (LEAD removed, user decision
# 2026-11-20), so a sustained step of ≥ 5°C also fails. Alg3 tests window-constancy,
# NOT the two endpoints (an endpoint diff fires twice a day on a diurnal signal).
# Both temporal checks are retained as legitimate QC even though the reference
# DQC omits them (it uses a within-interval std check we cannot reproduce from
# 1-min input); the resulting divergences are expected — see data/DQC/report.md.
# ===========================================================================


class TestTempAvg:
    def test_all_pass(self, con):
        # Gentle 12h trend (not stuck, no step, in range) at a row with full
        # 12h history and a previous reading → all algorithms pass.
        rows = make_timeseries(
            meteo_row(tp_sfc=20.0),
            n=80,
            overrides={i: {"tp_sfc": 20.0 + i * 0.05} for i in range(80)},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=75) == "999"

    def test_null_input(self, con):
        # NULL tp_sfc → every algorithm reports 5 (cannot evaluate)
        row = meteo_row(tp_sfc=None)
        df = run_meteo(con, [row])
        assert dqc(df, "temp_avg_dqc") == "555"

    def test_pos1_fails_persistence(self, con):
        # 73 rows at constant tp=25.0 → MAX−MIN over 12h window = 0 ≤ 0.5
        # → Alg3=2 (stuck sensor). Alg1=9 (range OK). Alg2=9 at the last row
        # (previous reading equal, no LEAD needed). Alg3 is last → "299".
        rows = make_timeseries(meteo_row(tp_sfc=25.0), n=73)
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=-1) == "299"

    def test_pos2_fails_spike(self, con):
        # Row 75 jumps to 26 (+6 from row 74) → Alg2=2. Alg1=9 (range OK).
        # Alg2=2 → Alg3 not evaluated → "529". Row 76 drops back to 20
        # (−6 from row 75), so without LEAD it fails too.
        rows = make_timeseries(meteo_row(tp_sfc=20.0), n=80, overrides={75: {"tp_sfc": 26.0}})
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=75) == "529"
        assert dqc(df, "temp_avg_dqc", row=76) == "529"

    def test_sustained_step_of_5_fails(self, con):
        # Step from 20 to 25 that stays there (no return): |Δ| = 5 ≥ 5 → Alg2=2
        # at the step only; the next row (Δ = 0) passes.
        rows = make_timeseries(
            meteo_row(tp_sfc=20.0), n=80, overrides={i: {"tp_sfc": 25.0} for i in range(75, 80)}
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=75) == "529"
        assert dqc(df, "temp_avg_dqc", row=76) == "999"

    def test_step_just_below_5_passes(self, con):
        # |Δ| = 4.9 < 5 → Alg2=9
        rows = make_timeseries(
            meteo_row(tp_sfc=20.0), n=80, overrides={i: {"tp_sfc": 24.9} for i in range(75, 80)}
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=75) == "999"

    def test_sustained_change_not_flagged(self, con):
        # A steep but gradual drop (3°C/step) stays below the 5°C step limit
        # → Alg2=9.
        rows = make_timeseries(
            meteo_row(tp_sfc=30.0),
            n=80,
            overrides={
                73: {"tp_sfc": 27.0},
                74: {"tp_sfc": 24.0},
                75: {"tp_sfc": 21.0},
                76: {"tp_sfc": 18.0},
            },
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=74) == "999"

    def test_pos3_fails_normals(self, con):
        # Single row: tp=45 > tp_max=40 → Alg1=2
        # Alg1=2 → Alg2 and Alg3 not evaluated (5) → "552"
        row = meteo_row(tp_sfc=45.0)
        df = run_meteo(con, [row])
        assert dqc(df, "temp_avg_dqc") == "552"

    def test_no_cascade_from_5(self, con):
        # Single row: no previous reading → pos2=5, < 3h of readings → pos1=5
        # tp_sfc in normals range → pos3=9 independently; 5 must NOT cascade
        row = meteo_row(tp_sfc=25.0)
        df = run_meteo(con, [row])
        assert dqc(df, "temp_avg_dqc") == "559"

    # --- Alg2 uses the last valid reading within 1 h (6 rows at 10 min) ---

    def test_pos2_skips_null_previous_reading(self, con):
        # Row 74 is NULL; row 75 (26) is compared with row 73 (20): |Δ| = 6 → 2.
        rows = make_timeseries(
            meteo_row(tp_sfc=20.0),
            n=80,
            overrides={i: {"tp_sfc": 20.0 + i * 0.05} for i in range(73)}
            | {73: {"tp_sfc": 20.0}, 74: {"tp_sfc": None}, 75: {"tp_sfc": 26.0}},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=75) == "529"

    def test_pos2_null_previous_reading_small_step_passes(self, con):
        # Same gap, but row 75 = 21 → |Δ| = 1 < 5 → 9 (was 5 with plain LAG).
        rows = make_timeseries(
            meteo_row(tp_sfc=20.0),
            n=80,
            overrides={i: {"tp_sfc": 20.0 + i * 0.05} for i in range(73)}
            | {73: {"tp_sfc": 20.0}, 74: {"tp_sfc": None}, 75: {"tp_sfc": 21.0}},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=75)[1] == "9"

    def test_pos2_no_valid_reading_within_1h(self, con):
        # Rows 69–74 (the 6 rows = 1 h before row 75) are NULL → nothing to
        # compare with → Alg2 = 5, even though row 68 exists.
        rows = make_timeseries(
            meteo_row(tp_sfc=20.0),
            n=80,
            overrides={i: {"tp_sfc": 20.0 + i * 0.05} for i in range(69)}
            | {i: {"tp_sfc": None} for i in range(69, 75)},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=75)[1] == "5"

    # --- Alg2 runs only when the previous hour holds ≥ 70% valid readings ---
    # (user decision 2026-11-26). At 10 min: 6 rows in the hour, ≥ 5 needed.

    def test_pos2_single_valid_reading_in_hour_is_not_enough(self, con):
        # Rows 70–74 NULL, only row 69 valid: 1 of 6 readings (17%) < 70% → 5.
        rows = make_timeseries(
            meteo_row(tp_sfc=20.0),
            n=80,
            overrides={i: {"tp_sfc": 20.0 + i * 0.05} for i in range(70)}
            | {i: {"tp_sfc": None} for i in range(70, 75)},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=75)[1] == "5"

    def test_pos2_coverage_boundary_70pct(self, con):
        # Row 75's hour is rows 69–74. One NULL → 5 of 6 (83%) → evaluated;
        # two NULLs → 4 of 6 (67%) → 5.
        base = {i: {"tp_sfc": 20.0 + i * 0.05} for i in range(80)}
        ok = run_meteo(
            con,
            make_timeseries(meteo_row(tp_sfc=20.0), n=80, overrides=base | {72: {"tp_sfc": None}}),
        )
        assert dqc(ok, "temp_avg_dqc", row=75)[1] == "9"
        low = run_meteo(
            con,
            make_timeseries(
                meteo_row(tp_sfc=20.0),
                n=80,
                overrides=base | {72: {"tp_sfc": None}, 73: {"tp_sfc": None}},
            ),
        )
        assert dqc(low, "temp_avg_dqc", row=75)[1] == "5"

    def test_pos2_file_start_is_5_until_hour_covered(self, con):
        # Rows 0–4 have fewer than 5 previous readings → 5; row 5 has 5 → 9.
        df = run_meteo(con, make_timeseries(meteo_row(tp_sfc=20.0), n=8))
        assert [dqc(df, "temp_avg_dqc", row=i)[1] for i in range(7)] == [
            "5",
            "5",
            "5",
            "5",
            "5",
            "9",
            "9",
        ]

    def test_pos2_coverage_ok_still_detects_step(self, con):
        # Enough coverage (5 of 6) and a ≥ 5 °C step from the last valid reading → 2.
        rows = make_timeseries(
            meteo_row(tp_sfc=20.0), n=80, overrides={74: {"tp_sfc": None}, 75: {"tp_sfc": 26.0}}
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=75) == "529"

    # --- Alg3 needs ≥ 3 h of valid readings (18 rows) in the 12 h window ---

    def test_pos1_missing_reading_12h_back_still_evaluated(self, con):
        # Constant 25 °C for 73 rows, but row 0 (exactly 12 h before the last
        # row) is NULL. The window still has 72 valid readings → evaluated →
        # stuck sensor → Alg3 = 2 (plain LAG would have written 5).
        rows = make_timeseries(meteo_row(tp_sfc=25.0), n=73, overrides={0: {"tp_sfc": None}})
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=-1) == "299"

    def test_pos1_partial_window_from_file_start(self, con):
        # File starts 20 rows (> 3 h) before: varying temperature → evaluated → 9.
        rows = make_timeseries(
            meteo_row(tp_sfc=20.0),
            n=20,
            overrides={i: {"tp_sfc": 20.0 + i * 0.1} for i in range(20)},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=-1) == "999"

    def test_pos1_min_readings_boundary(self, con):
        # Constant series: row 16 has 17 readings in its window (< 18) → 5;
        # row 17 has 18 readings → evaluated → stuck → 2.
        rows = make_timeseries(meteo_row(tp_sfc=25.0), n=18)
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=16) == "599"
        assert dqc(df, "temp_avg_dqc", row=17) == "299"

    def test_pos1_nulls_do_not_count_as_readings(self, con):
        # 30 rows, only the last 10 valid → 10 readings < 18 → Alg3 = 5.
        rows = make_timeseries(
            meteo_row(tp_sfc=25.0), n=30, overrides={i: {"tp_sfc": None} for i in range(20)}
        )
        df = run_meteo(con, rows)
        assert dqc(df, "temp_avg_dqc", row=-1)[0] == "5"


# ===========================================================================
# rh_avg  (humid → rh_avg)  — 1 algorithm → 2-digit DQC
#
# pos 1 (Alg1): physical range  0 < humid ≤ 100  → 9, else 2 (0% fails, as in INPE)
# pos 2:        placeholder     '0', or '5' after a failure
# ===========================================================================


class TestRhAvg:
    def test_pass(self, con):
        row = meteo_row(humid=60.0)
        df = run_meteo(con, [row])
        assert dqc(df, "rh_avg_dqc") == "009"

    def test_out_of_range_high(self, con):
        row = meteo_row(humid=110.0)
        df = run_meteo(con, [row])
        assert dqc(df, "rh_avg_dqc") == "552"

    def test_out_of_range_low(self, con):
        row = meteo_row(humid=-5.0)
        df = run_meteo(con, [row])
        assert dqc(df, "rh_avg_dqc") == "552"

    def test_zero_fails(self, con):
        # rh = 0% is not physical; INPE's reference fails it in Alg1
        df = run_meteo(con, [meteo_row(humid=0.0)])
        assert dqc(df, "rh_avg_dqc") == "552"

    def test_upper_bound_100_passes(self, con):
        df = run_meteo(con, [meteo_row(humid=100.0)])
        assert dqc(df, "rh_avg_dqc") == "009"

    def test_placeholder_zero_unless_failed(self, con):
        # placeholders are '0' on a pass and '5' (not evaluated) after a failure
        for humid, lead in [(60.0, "0"), (110.0, "5"), (-5.0, "5")]:
            df = run_meteo(con, [meteo_row(humid=humid)])
            assert str(df["rh_avg_dqc"].iloc[0])[0] == lead


# ===========================================================================
# press_avg  (press → press_avg)  — 2 algorithms → 3-digit DQC ('0'|Alg2|Alg1)
#
# pos 1:        placeholder        always '0'
# pos 2 (Alg2): 3-hour jump        |press − first valid reading in the previous 3 h| > 6 hPa → 2
#               runs only when the previous 3 h hold ≥ 70% valid readings (13 of 18
#               at 10 min), else 5 (user decision 2026-11-26; was 9 to match the
#               reference, Run 7). Small/no variation is normal → 9.
# pos 3 (Alg1): climatic normals   press < press_min OR > press_max → 2
# ===========================================================================


class TestPressAvg:
    def test_all_pass(self, con):
        # 19 rows at steady press=950 (|Δ18|=0 ≤ 6 → Alg2 pass; in range) → "099"
        rows = make_timeseries(meteo_row(press=950.0), n=19)
        df = run_meteo(con, rows)
        assert dqc(df, "press_avg_dqc", row=-1) == "099"

    def test_no_history_is_5(self, con):
        # Single row, press in range: no readings in the previous 3 h → Alg2=5 → "059"
        df = run_meteo(con, [meteo_row(press=950.0)])
        assert dqc(df, "press_avg_dqc") == "059"

    def test_file_start_is_5_until_3h_covered(self, con):
        # Row 12 has 12 previous readings (< 13) → 5; row 13 has 13 → 9.
        df = run_meteo(con, make_timeseries(meteo_row(press=950.0), n=14))
        assert dqc(df, "press_avg_dqc", row=12) == "059"
        assert dqc(df, "press_avg_dqc", row=13) == "099"

    def test_coverage_boundary_70pct(self, con):
        # Row 18's 3 h window is rows 0–17. 5 NULLs → 13 of 18 (72%) → evaluated;
        # 6 NULLs → 12 of 18 (67%) → 5.
        five = {i: {"press": None} for i in range(5, 10)}
        ok = run_meteo(con, make_timeseries(meteo_row(press=950.0), n=19, overrides=five))
        assert dqc(ok, "press_avg_dqc", row=-1) == "099"
        six = {i: {"press": None} for i in range(5, 11)}
        low = run_meteo(con, make_timeseries(meteo_row(press=950.0), n=19, overrides=six))
        assert dqc(low, "press_avg_dqc", row=-1) == "059"

    def test_missing_reading_3h_back_uses_first_valid(self, con):
        # Row 0 (exactly 3 h back) is NULL; coverage 17 of 18 → evaluated against
        # the first valid reading (row 1 = 950): 960 − 950 = 10 > 6 → 2.
        rows = make_timeseries(
            meteo_row(press=950.0), n=19, overrides={0: {"press": None}, 18: {"press": 960.0}}
        )
        df = run_meteo(con, rows)
        assert dqc(df, "press_avg_dqc", row=-1) == "529"

    def test_null_input(self, con):
        # NULL press → Alg1=5 (range not checkable); Alg2=5 (nothing to compare)
        row = meteo_row(press=None)
        df = run_meteo(con, [row])
        assert dqc(df, "press_avg_dqc") == "055"

    def test_pos2_fails_large_jump(self, con):
        # 19 rows press=950 with a 10 hPa jump at row 18 → |Δ18|=10 > 6 → Alg2=2.
        # Alg1=9 (960 within range). No backward cascade → "529".
        rows = make_timeseries(meteo_row(press=950.0), n=19, overrides={18: {"press": 960.0}})
        df = run_meteo(con, rows)
        assert dqc(df, "press_avg_dqc", row=-1) == "529"

    def test_pos3_fails_normals(self, con):
        # Single row: press=800 < press_min=900 → Alg1=2
        # Alg1=2 → Alg2 and the placeholder not evaluated (5) → "552"
        row = meteo_row(press=800.0)
        df = run_meteo(con, [row])
        assert dqc(df, "press_avg_dqc") == "552"


# ===========================================================================
# ws_avg  (ws10_avg → ws_avg)  — 3 algorithms → 4-digit DQC
#
# pos 1 (Alg3): 12h persistence  MAX(ws)−MIN(ws) over trailing 12h ≤ 0.5 → 2
# Both persistence checks run only with ≥ 70% valid readings in the window, else 5.
# pos 2 (Alg2): 3h persistence    MAX(ws)−MIN(ws) over trailing 3h  ≤ 0.1 → 2
# pos 3 (Alg1): physical range    ws < 0  OR  ws > 25                     → 2
# Persistence = window-constancy (stuck sensor), not an endpoint diff — see temp.
# ===========================================================================


class TestWsAvg:
    def test_all_pass(self, con):
        # Row 0 different, rows 1–72 constant → LAG(72) differs by >0.5
        # 3-hour change also present
        rows = make_timeseries(meteo_row(ws10_avg=5.0), n=73, overrides={0: {"ws10_avg": 2.0}})
        df = run_meteo(con, rows)
        # Δ12h = |5.0 − 2.0| = 3.0 > 0.5 → pos1=9
        # Δ3h  = |5.0 − 5.0| = 0.0 ≤ 0.1 → pos2=2 ...
        # → actually need rows 1–72 to also have variation within 3h window
        # Use a cleaner setup: 73-row gradient
        rows = make_timeseries(
            meteo_row(ws10_avg=3.0),
            n=73,
            overrides={i: {"ws10_avg": 3.0 + i * (4.0 / 72)} for i in range(73)},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "ws_avg_dqc", row=-1) == "999"

    def test_null_input(self, con):
        row = meteo_row(ws10_avg=None)
        df = run_meteo(con, [row])
        assert dqc(df, "ws_avg_dqc") == "555"

    def test_pos1_fails_persistence_12h(self, con):
        # 73 rows constant ws=5.0. 3h window also constant → Alg2=2, Alg3=2.
        # Alg1=9 (range OK). Alg2=2 → Alg3 not evaluated → "529".
        rows = make_timeseries(meteo_row(ws10_avg=5.0), n=73)
        df = run_meteo(con, rows)
        assert dqc(df, "ws_avg_dqc", row=-1) == "529"

    def test_pos2_fails_persistence_3h(self, con):
        # Row 0: ws=4.0 (makes 12h window vary → Alg3=9).
        # Rows 1–72: ws=5.0 (3h window constant → Alg2=2). Alg1=9 (range OK).
        # Alg2=2 → Alg3 not evaluated → "529".
        rows = make_timeseries(meteo_row(ws10_avg=5.0), n=73, overrides={0: {"ws10_avg": 4.0}})
        df = run_meteo(con, rows)
        assert dqc(df, "ws_avg_dqc", row=-1) == "529"

    def test_pos3_fails_range(self, con):
        # Single row: ws=30 > 25 → Alg1=2; LAG=NULL → pos1=5, pos2=5
        row = meteo_row(ws10_avg=30.0)
        df = run_meteo(con, [row])
        assert dqc(df, "ws_avg_dqc") == "552"

    def test_pos1_fails_alone_12h(self, con):
        # ws alternates 5.0 / 5.3: 3 h spread 0.3 > 0.1 → Alg2=9; 12 h spread
        # 0.3 ≤ 0.5 → Alg3=2 → "299".
        rows = make_timeseries(
            meteo_row(ws10_avg=5.0),
            n=73,
            overrides={i: {"ws10_avg": 5.3} for i in range(1, 73, 2)},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "ws_avg_dqc", row=-1) == "299"

    # --- persistence needs ≥ 70% valid readings in the window (as temp/press) ---
    # At 10 min: 3 h window = 19 rows (≥ 14), 12 h window = 73 rows (≥ 52).

    def test_missing_reading_3h_back_still_evaluated(self, con):
        # Row 54 (exactly 3 h before row 72) is NULL; the window keeps 18 of 19
        # readings → evaluated (a plain LAG check would have written 5).
        rows = make_timeseries(
            meteo_row(ws10_avg=5.0),
            n=73,
            overrides={i: {"ws10_avg": 5.3} for i in range(1, 73, 2)} | {54: {"ws10_avg": None}},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "ws_avg_dqc", row=-1) == "299"

    def test_sparse_3h_window_is_5(self, con):
        # Rows 54–66 NULL: the 3 h window of row 72 holds 6 of 19 readings → 5,
        # even though the few readings left are equal (no "stuck" on thin evidence).
        rows = make_timeseries(
            meteo_row(ws10_avg=5.0), n=73, overrides={i: {"ws10_avg": None} for i in range(54, 67)}
        )
        df = run_meteo(con, rows)
        assert dqc(df, "ws_avg_dqc", row=-1)[1] == "5"

    def test_file_start_is_5_until_3h_covered(self, con):
        # Varying ws: row 12 has 13 readings in its window (< 14) → 5; row 13 → 9.
        rows = make_timeseries(
            meteo_row(ws10_avg=5.0),
            n=14,
            overrides={i: {"ws10_avg": 5.0 + i * 0.2} for i in range(14)},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "ws_avg_dqc", row=12)[1] == "5"
        assert dqc(df, "ws_avg_dqc", row=13)[1] == "9"


# ===========================================================================
# wd_avg  (wd10_avg → wd_avg)  — 3 algorithms → 4-digit DQC
#
# pos 1 (Alg3): 18h persistence  MAX(wd)−MIN(wd) over trailing 18h ≤ 10° → 2
# Both persistence checks run only with ≥ 70% valid readings in the window, else 5.
# pos 2 (Alg2): 3h persistence    MAX(wd)−MIN(wd) over trailing 3h  ≤ 1°  → 2
# pos 3 (Alg1): physical range    wd < 0  OR  wd > 360                    → 2
# Persistence = window-constancy (stuck vane), not an endpoint diff — see temp.
# ===========================================================================


class TestWdAvg:
    def test_null_input(self, con):
        row = meteo_row(wd10_avg=None)
        df = run_meteo(con, [row])
        assert dqc(df, "wd_avg_dqc") == "555"

    def test_pos1_fails_persistence_18h(self, con):
        # 109 rows constant wd=180. 3h window also constant → Alg2=2, Alg3=2.
        # Alg1=9 (range OK). Alg2=2 → Alg3 not evaluated → "529".
        rows = make_timeseries(meteo_row(wd10_avg=180.0), n=109)
        df = run_meteo(con, rows)
        assert dqc(df, "wd_avg_dqc", row=-1) == "529"

    def test_pos2_fails_persistence_3h(self, con):
        # Row 0: wd=90 (makes 18h window vary → Alg3=9).
        # Rows 1–108: wd=180 (3h window constant → Alg2=2). Alg1=9 (range OK).
        # Alg2=2 → Alg3 not evaluated → "529".
        rows = make_timeseries(meteo_row(wd10_avg=180.0), n=109, overrides={0: {"wd10_avg": 90.0}})
        df = run_meteo(con, rows)
        assert dqc(df, "wd_avg_dqc", row=-1) == "529"

    def test_pos3_fails_range(self, con):
        # Single row: wd=400 > 360 → Alg1=2; LAG=NULL → pos1=5, pos2=5
        row = meteo_row(wd10_avg=400.0)
        df = run_meteo(con, [row])
        assert dqc(df, "wd_avg_dqc") == "552"

    def test_pos1_fails_alone_18h(self, con):
        # wd alternates 180 / 185: 3 h spread 5 > 1 → Alg2=9; 18 h spread
        # 5 ≤ 10 → Alg3=2 → "299".
        rows = make_timeseries(
            meteo_row(wd10_avg=180.0),
            n=109,
            overrides={i: {"wd10_avg": 185.0} for i in range(1, 109, 2)},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "wd_avg_dqc", row=-1) == "299"

    def test_sparse_18h_window_is_5(self, con):
        # 18 h window = 109 rows (≥ 77 needed). Rows 0–39 NULL → 69 readings → Alg3=5.
        rows = make_timeseries(
            meteo_row(wd10_avg=180.0),
            n=109,
            overrides={i: {"wd10_avg": 185.0} for i in range(1, 109, 2)}
            | {i: {"wd10_avg": None} for i in range(40)},
        )
        df = run_meteo(con, rows)
        assert dqc(df, "wd_avg_dqc", row=-1) == "599"

    def test_all_pass(self, con):
        # Row 0: wd=90 → provides 18h variation; rows vary slightly within 3h
        rows = make_timeseries(
            meteo_row(wd10_avg=180.0),
            n=109,
            overrides={
                0: {"wd10_avg": 90.0},
                # introduce small 3h variation at the last few rows
                **{i: {"wd10_avg": 180.0 + (i - 90) * 0.5} for i in range(91, 109)},
            },
        )
        df = run_meteo(con, rows)
        # Δ18h at row 108: |last_wd − row0_wd| = |180+18*0.5−90| = |189−90|=99 > 10 → pos1=9
        # Δ3h  at row 108: |last_wd − row90_wd| = |189−180|=9 > 1 → pos2=9
        # range: 189 ≤ 360 → pos3=9
        assert dqc(df, "wd_avg_dqc", row=-1) == "999"


# ===========================================================================
# rain  — 3 algorithms → 4-digit DQC
#
# pos 1 (Alg3): 24-hour accumulation  SUM(143 preceding+current) > 100 → 2
# pos 2 (Alg2): 1-hour accumulation   SUM(5 preceding+current)   > 25  → 2
# pos 3 (Alg1): climatic normals      rain < 0 OR rain > rain_max      → 2
# ===========================================================================


class TestRain:
    def test_all_pass(self, con):
        # Small rain, single row: 1h sum=0.5 ≤ 25, 24h sum=0.5 ≤ 100, 0.5 ≤ 150
        row = meteo_row(rain=0.5)
        df = run_meteo(con, [row])
        # LAG-based SUM with 1 row → partial windows → still ≤ thresholds
        assert dqc(df, "rain_dqc") == "999"

    def test_null_input(self, con):
        row = meteo_row(rain=None)
        df = run_meteo(con, [row])
        assert dqc(df, "rain_dqc") == "555"

    def test_pos1_fails_24h_accumulation(self, con):
        # 144 rows × rain=1.0: 24h SUM=144 > 100 → Alg3=2.
        # 1h SUM at last row = 6 ≤ 25 → Alg2=9. Alg1=9 (rain in range).
        # No forward cascade from Alg3 → "299".
        rows = make_timeseries(meteo_row(rain=1.0), n=144)
        df = run_meteo(con, rows)
        assert dqc(df, "rain_dqc", row=-1) == "299"

    def test_pos2_fails_1h_accumulation(self, con):
        # 6 rows × rain=5.0: 1h SUM=30 > 25 → Alg2=2. Alg1=9 (range OK).
        # 24h SUM=30 ≤ 100 → Alg3=9. Alg2=2 → Alg3 not evaluated → "529".
        rows = make_timeseries(meteo_row(rain=5.0), n=6)
        df = run_meteo(con, rows)
        assert dqc(df, "rain_dqc", row=-1) == "529"

    def test_pos3_fails_normals(self, con):
        # rain=15 > rain_max=10 → Alg1=2.
        # 1h SUM=15 ≤ 25 → Alg2=9; 24h SUM=15 ≤ 100 → Alg3=9.
        # Alg1=2 → Alg2, Alg3 not evaluated → "552".
        row = meteo_row(rain=15.0, rain_max=10.0)
        df = run_meteo(con, [row])
        assert dqc(df, "rain_dqc") == "552"

    def test_no_cascade_from_5(self, con):
        # Single row: SUM windows have 1 row, both ≤ thresholds → pos1=9, pos2=9
        # rain in range → pos3=9
        row = meteo_row(rain=0.5)
        df = run_meteo(con, [row])
        assert dqc(df, "rain_dqc") == "999"


# ===========================================================================
# Structural tests
# ===========================================================================


class TestMeteoStructure:
    def test_output_has_expected_dqc_columns(self, con):
        df = run_meteo(con, [meteo_row()])
        for col in [
            "temp_avg_dqc",
            "rh_avg_dqc",
            "press_avg_dqc",
            "ws_avg_dqc",
            "wd_avg_dqc",
            "rain_dqc",
        ]:
            assert col in df.columns, f"Missing DQC column: {col}"

    def test_all_placeholders_are_zero(self, con):
        # 2-alg (press) and 1-alg (rh) variables carry a leading '0' placeholder.
        # 3-alg variables (temp, ws, wd, rain) have no placeholder digit.
        one_alg = {"rh_avg_dqc"}
        two_alg = {"press_avg_dqc"}
        rows_pass = [meteo_row()]
        rows_fail = make_timeseries(meteo_row(tp_sfc=25.0), n=73)
        df_pass = run_meteo(con, rows_pass)
        df_fail = run_meteo(con, rows_fail)
        for df in [df_pass, df_fail]:
            for col in [c for c in df.columns if c.endswith("_dqc")]:
                if col in one_alg or col in two_alg:
                    for val in df[col]:
                        assert str(val)[0] == "0", (
                            f"Leading placeholder not '0' in {col}: got '{val}'"
                        )
                else:
                    for val in df[col]:
                        assert len(str(val)) == 3, f"Expected 3 digits in {col}: got '{val}'"

    def test_missing_variable_columns_not_validated(self, con):
        # Table with only base columns (no tp_sfc, humid, etc.)
        from datetime import datetime

        bare = {
            "acronym": "TST",
            "timestamp": datetime(2024, 6, 15, 12, 0),
            "year": 2024,
            "day": 167,
            "min": 720,
            "latitude": -15.0,
            "longitude": -47.0,
            "tp_min": 10.0,
            "tp_max": 40.0,
            "press_min": 900.0,
            "press_max": 1020.0,
            "rain_max": 150.0,
        }
        df = run_meteo(con, [bare])
        for col in [
            "temp_avg_dqc",
            "rh_avg_dqc",
            "press_avg_dqc",
            "ws_avg_dqc",
            "wd_avg_dqc",
            "rain_dqc",
        ]:
            assert col not in df.columns, f"Unexpected column: {col}"
