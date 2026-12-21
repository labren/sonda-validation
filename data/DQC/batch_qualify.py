"""Batch DQC qualification across every station in data/DQC/stations/.

For each station-month folder ({STA}{YY}{MM}{ED|WD}/ with an input csv + _DQC csv):
  - runs the validator (ED: solar+meteo @1-min; WD: meteo-only @10-min, per height),
  - writes per-row divergences   -> data/DQC/divergences_{STEM}.csv
  - writes a full report          -> data/DQC/reports/{STEM}_report.md
Then writes an aggregate report   -> data/DQC/reports/GENERAL_report.md

Handles: 16-col (new) and 17-col (old, datetm) ED layouts; 11-col WD (2 heights ×
ws/wd/temp); 3-digit and 4-digit DQC codes (compared on the last 3 digits); N/A and
N/S as missing. Reuses compare_dqc.prepare_input / column defs and the core
validators. Run with the venv python:  .venv/bin/python data/DQC/batch_qualify.py
"""

import glob
import os
import re
import sys
from datetime import datetime
from typing import Any

import duckdb
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.join(SCRIPT_DIR, "..", "..")
sys.path.insert(0, PROJECT_DIR)
sys.path.insert(0, SCRIPT_DIR)

import compare_dqc as cdqc  # noqa: E402

from core.sonda_validator import MeteoValidator  # noqa: E402

STATIONS_DIR = os.path.join(SCRIPT_DIR, "stations")
REPORTS_DIR = os.path.join(SCRIPT_DIR, "reports")

# ── column layouts ──────────────────────────────────────────────────────────────
ED_COLS = cdqc.ED_COLS  # 16-col (new)
DQC_COLS = cdqc.DQC_REF_COLS
# WD (anemometric): 2 heights, each (ws, wd, temp); datetm dropped on load.
WD_COLS = ["id", "year", "day", "min", "ws_a", "wd_a", "tp_a", "ws_b", "wd_b", "tp_b"]
WD_DQC_COLS = [
    "id",
    "year",
    "day",
    "min",
    "ws_a_dqc",
    "wd_a_dqc",
    "tp_a_dqc",
    "ws_b_dqc",
    "wd_b_dqc",
    "tp_b_dqc",
]

ED_VARS = cdqc.COMPARE_VARS  # 7 solar+meteo variables
WD_HEIGHTS = ["a", "b"]

# Raw input columns carried into the divergence csv for context (when present).
CONTEXT_COLS = [
    "glo_avg",
    "dir_avg",
    "dif_avg",
    "lw_avg",
    "temp_avg",
    "press_avg",
    "ws_avg",
    "wd_avg",
]


# ── loading / normalization ─────────────────────────────────────────────────────
def load_raw(path: str) -> pd.DataFrame:
    """Semicolon csv, no header, strings; N/S and N/A -> NaN."""
    return pd.read_csv(
        path,
        sep=";",
        header=None,
        dtype=str,
        na_values=["N/S", "N/A", "N/A ", " N/A"],
        skipinitialspace=True,
    )


def _drop_datetm(raw: pd.DataFrame) -> pd.DataFrame:
    """Old layouts carry a 'datetm' string at position 3 (after id,year,day)."""
    if raw.shape[1] >= 17:
        return raw.drop(columns=3)
    v = raw.iloc[0, 3] if raw.shape[1] > 3 else None
    if isinstance(v, str) and re.search(r"\d{4}-\d{2}-\d{2}", v):
        return raw.drop(columns=3)
    return raw


def norm3(x: object) -> object:
    """Normalize a DQC token to its last 3 digits (0599->599); pass NaN/non-digit."""
    if pd.isna(x):
        return x
    s = str(x).strip()
    return s[-3:] if s.isdigit() else s


def load_ed_input(path: str) -> pd.DataFrame:
    """Load the ED input, old or new layout."""
    raw = _drop_datetm(load_raw(path)).iloc[:, :16].copy()
    raw.columns = ED_COLS
    return raw


def load_ed_ref(path: str) -> pd.DataFrame:
    """Load the ED reference with its codes cut to 3 digits."""
    raw = _drop_datetm(load_raw(path)).iloc[:, :16].copy()
    raw.columns = DQC_COLS
    for c in [x for x in DQC_COLS if x.endswith("_dqc")]:
        raw[c] = raw[c].map(norm3)
    return raw


def load_wd(path: str, names: list[str]) -> pd.DataFrame:
    """Load a WD csv (input or reference)."""
    raw = _drop_datetm(load_raw(path)).iloc[:, : len(names)].copy()
    raw.columns = names
    return raw


# ── validation runners ──────────────────────────────────────────────────────────
def run_ed(df_raw: pd.DataFrame, acronym: str) -> pd.DataFrame:
    """ED: reuse the single-station pipeline (solar+meteo, freq_min=1)."""
    df_input = cdqc.prepare_input(df_raw, acronym)
    return cdqc.run_validation(df_input)


def _station_meta(acronym: str) -> tuple[pd.Series, pd.Series]:
    st = pd.read_csv(cdqc.STATIONS_CSV)
    row = st[st["station"].str.upper() == acronym.upper()].iloc[0]
    nm = pd.read_csv(cdqc.NORMAIS_CSV, sep=";")
    nrow = nm[nm["acronym"].str.upper() == acronym.upper()].iloc[0]
    return row, nrow


def run_wd_height(
    df_raw: pd.DataFrame, acronym: str, height: str, freq_min: int = 10
) -> pd.DataFrame:
    """WD: meteo-only for one height. Maps ws_{h}/wd_{h}/tp_{h} -> ws10/wd10/tp_sfc."""
    _, nrow = _station_meta(acronym)
    df = pd.DataFrame()
    df["year"] = pd.to_numeric(df_raw["year"])
    df["day"] = pd.to_numeric(df_raw["day"])
    df["min"] = pd.to_numeric(df_raw["min"])
    df["ws10_avg"] = pd.to_numeric(df_raw[f"ws_{height}"], errors="coerce")
    df["wd10_avg"] = pd.to_numeric(df_raw[f"wd_{height}"], errors="coerce")
    df["tp_sfc"] = pd.to_numeric(df_raw[f"tp_{height}"], errors="coerce")
    df["acronym"] = acronym.upper()
    df["timestamp"] = df.apply(cdqc.build_timestamp, axis=1)
    df["tp_min"] = float(nrow["tp_min"]) if pd.notna(nrow["tp_min"]) else None
    df["tp_max"] = float(nrow["tp_max"]) if pd.notna(nrow["tp_max"]) else None

    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE solar_with_meta AS SELECT * FROM df")
    MeteoValidator(con, "solar_with_meta", "meteo_out", freq_min=freq_min).run_all()
    out = con.execute("SELECT * FROM meteo_out").df()
    con.close()
    return out


# ── comparison helpers ──────────────────────────────────────────────────────────
def add_ts(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with the timestamp in the ts column."""
    df = df.copy()
    df["ts"] = df.apply(cdqc.build_timestamp, axis=1)
    return df


def compare_frames(
    df_our: pd.DataFrame, df_ref: pd.DataFrame, pairs: list[tuple[str, str]]
) -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    """Merge ours and the reference on timestamp; return the frame and stats per variable.

    pairs: list of (our_col, ref_col). df_our must carry a 'timestamp' column; df_ref rows are
    keyed by (year,day,min) -> timestamp.
    """
    our = df_our.copy()
    our["ts"] = pd.to_datetime(our["timestamp"])
    ref = add_ts(df_ref)
    ref["ts"] = pd.to_datetime(ref["ts"])

    keep_our = (
        ["ts"]
        + [o for o, _ in pairs if o in our.columns]
        + [c for c in CONTEXT_COLS if c in our.columns]
    )
    keep_ref = ["ts"] + [r for _, r in pairs if r in ref.columns]
    merged = pd.merge(our[keep_our], ref[keep_ref], on="ts", suffixes=("_our", "_ref"))

    stats = {}
    for our_col, ref_col in pairs:
        oc = our_col + ("_our" if our_col == ref_col else "")
        rc = ref_col + ("_ref" if our_col == ref_col else "")
        oc = oc if oc in merged.columns else our_col
        rc = rc if rc in merged.columns else ref_col
        if oc not in merged.columns or rc not in merged.columns:
            continue
        o = merged[oc].astype(str)
        r = merged[rc].astype(str)
        valid = r.notna() & ~r.isin(["nan", "<NA>", "None"])
        n = int(valid.sum())
        match = int((o[valid] == r[valid]).sum())
        patterns = o[valid][o[valid] != r[valid]] + "→" + r[valid][o[valid] != r[valid]]
        stats[our_col] = {
            "n": n,
            "match": match,
            "pct": (100.0 * match / n) if n else float("nan"),
            "patterns": patterns.value_counts(),
            "our_vals": sorted(o[valid].unique())[:8],
            "ref_vals": sorted(r[valid].unique())[:8],
        }
    return merged, stats


def classify(pattern: str) -> str:
    """Bucket a 'our→ref' DQC pattern into the CPA root-cause taxonomy."""
    our, ref = pattern.split("→")
    if ref == "999" and our != "999":
        if "5" in our:
            return "we mark insufficient/boundary (5); ref passes"
        return "we over-flag (2); ref passes"
    if our == "999" and ref != "999":
        if "5" in ref and "2" in ref:
            return "ref flags w/ its cascade (5xx/x2x); we pass"
        return "ref flags (2); we pass"
    return "cascade/threshold difference (both flag, differ)"


# ── per-station orchestration ────────────────────────────────────────────────────
MONTHS = [
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
VAR_LABEL = {
    "glo_avg_dqc": "glo",
    "dir_avg_dqc": "dir",
    "dif_avg_dqc": "dif",
    "lw_avg_dqc": "lw",
    "temp_avg_dqc": "temp",
    "rh_avg_dqc": "rh",
    "press_avg_dqc": "press",
    "ws_a_dqc": "ws@a",
    "wd_a_dqc": "wd@a",
    "tp_a_dqc": "temp@a",
    "ws_b_dqc": "ws@b",
    "wd_b_dqc": "wd@b",
    "tp_b_dqc": "temp@b",
}


def parse_stem(stem: str) -> tuple[str, int, int, str]:
    """Split a folder name into (acronym, year, month, type)."""
    m = re.match(r"([A-Z]+)(\d{2})(\d{2})(ED|WD)$", stem)
    acronym, yy, mm, typ = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
    year = 2000 + yy if yy < 50 else 1900 + yy
    return acronym, year, mm, typ


def _resolve_cols(merged: pd.DataFrame, our_col: str, ref_col: str) -> tuple[str, str]:
    oc = our_col if our_col in merged.columns else our_col + "_our"
    rc = ref_col if ref_col in merged.columns else ref_col + "_ref"
    return oc, rc


def qualify_station(folder: str) -> dict[str, Any]:
    """Validate one station-month and compare it with its reference."""
    stem = os.path.basename(folder)
    acronym, year, month, typ = parse_stem(stem)
    input_csv = os.path.join(folder, f"{stem}.csv")
    ref_csv = os.path.join(folder, f"{stem}_DQC.csv")

    if typ == "ED":
        df_our = run_ed(load_ed_input(input_csv), acronym)
        df_ref = load_ed_ref(ref_csv)
        pairs = [(v, v) for v in ED_VARS]
        merged, stats = compare_frames(df_our, df_ref, pairs)
        freq = "1-min"
    else:  # WD — meteo-only, two heights, 10-min
        df_raw = load_wd(input_csv, WD_COLS)
        ref = load_wd(ref_csv, WD_DQC_COLS)
        for c in [x for x in WD_DQC_COLS if x.endswith("_dqc")]:
            ref[c] = ref[c].map(norm3)
        our = None
        for h in WD_HEIGHTS:
            out_h = run_wd_height(df_raw, acronym, h, freq_min=10)
            out_h = out_h[["timestamp", "ws_avg_dqc", "wd_avg_dqc", "temp_avg_dqc"]].rename(
                columns={
                    "ws_avg_dqc": f"ws_{h}_dqc",
                    "wd_avg_dqc": f"wd_{h}_dqc",
                    "temp_avg_dqc": f"tp_{h}_dqc",
                }
            )
            our = out_h if our is None else our.merge(out_h, on="timestamp")
        pairs = [(f"{v}_{h}_dqc", f"{v}_{h}_dqc") for h in WD_HEIGHTS for v in ["ws", "wd", "tp"]]
        merged, stats = compare_frames(our, ref, pairs)
        freq = "10-min"

    total_rows = int(merged.shape[0])
    coverage = max((s["n"] for s in stats.values()), default=0)
    return {
        "stem": stem,
        "acronym": acronym,
        "year": year,
        "month": month,
        "type": typ,
        "freq": freq,
        "rows": total_rows,
        "coverage": coverage,
        "pairs": pairs,
        "merged": merged,
        "stats": stats,
    }


# ── outputs ──────────────────────────────────────────────────────────────────────
def write_divergences(res: dict[str, Any]) -> tuple[int, str]:
    """Write the divergent rows; return their count and the csv path."""
    merged, pairs = res["merged"], res["pairs"]
    mask = pd.Series(False, index=merged.index)
    for our_col, ref_col in pairs:
        oc, rc = _resolve_cols(merged, our_col, ref_col)
        if oc in merged.columns and rc in merged.columns:
            o, r = merged[oc].astype(str), merged[rc].astype(str)
            valid = r.notna() & ~r.isin(["nan", "<NA>", "None"])
            mask |= valid & (o != r)
    divs = merged[mask].copy()
    ts = pd.to_datetime(divs["ts"])
    divs.insert(0, "year", ts.dt.year)
    divs.insert(1, "day", ts.dt.dayofyear)
    divs.insert(2, "min", ts.dt.hour * 60 + ts.dt.minute)
    divs["timestamp"] = ts.dt.strftime("%Y-%m-%dT%H:%M:%S")
    divs = divs.drop(columns="ts")
    out = os.path.join(SCRIPT_DIR, f"divergences_{res['stem']}.csv")
    divs.to_csv(out, index=False, sep=";")
    return len(divs), out


def _fmt_pct(x: float) -> str:
    return "n/a" if x != x else f"{x:.1f}%"


def write_station_report(res: dict[str, Any]) -> str:
    """Write the Markdown report of one station-month; return its path."""
    s, stats, pairs = res, res["stats"], res["pairs"]
    lines = []
    add = lines.append
    add(f"# DQC Qualification Report — {s['stem']}\n")
    add(f"**Station:** {s['acronym']}  ")
    add(f"**Period:** {MONTHS[s['month']]} {s['year']}  ")
    kind = "ED — solarimetric" if s["type"] == "ED" else "WD — anemometric (2 heights: a, b)"
    add(f"**Type:** {kind}, {s['freq']} data  ")
    cov = (100.0 * s["coverage"] / s["rows"]) if s["rows"] else 0.0
    add(
        f"**Rows:** {s['rows']:,}  **Reference coverage:** {cov:.0f}% "
        f"({s['coverage']:,} rows with a real DQC value)  "
    )
    add(f"**Input:** `{s['stem']}.csv`  **Reference:** `{s['stem']}_DQC.csv`\n")
    if cov < 50:
        add(
            f"> ⚠️ Low reference coverage ({cov:.0f}%) — match rates are computed on a "
            f"small sample and should be read with caution.\n"
        )

    # Match summary
    add("## Match Summary\n")
    add("| Variable | Match % | Valid rows | Divergences |")
    add("|----------|--------:|-----------:|------------:|")
    for our_col, _ in pairs:
        st = stats.get(our_col)
        if not st:
            continue
        label = VAR_LABEL.get(our_col, our_col)
        add(f"| `{label}` | {_fmt_pct(st['pct'])} | {st['n']:,} | {int(st['patterns'].sum()):,} |")
    add("")

    # Divergence breakdown
    add("## Divergence Breakdown (top patterns)\n")
    for our_col, _ in pairs:
        st = stats.get(our_col)
        if not st or st["patterns"].empty:
            continue
        label = VAR_LABEL.get(our_col, our_col)
        add(f"### `{label}` — {int(st['patterns'].sum()):,} divergences\n")
        add("| our→ref | count | root-cause bucket |")
        add("|---------|------:|-------------------|")
        for pat, cnt in st["patterns"].head(6).items():
            add(f"| `{pat}` | {int(cnt):,} | {classify(pat)} |")
        add("")

    # Unique values
    add("## Unique DQC Values (our vs reference)\n")
    add("| Variable | Our | Reference |")
    add("|----------|-----|-----------|")
    for our_col, _ in pairs:
        st = stats.get(our_col)
        if not st:
            continue
        label = VAR_LABEL.get(our_col, our_col)
        add(f"| `{label}` | {', '.join(st['our_vals'])} | {', '.join(st['ref_vals'])} |")
    add("")

    add("## Notes\n")
    add(
        "Divergence root causes follow the taxonomy established for CPA in "
        "`data/DQC/report.md` (boundary NULL-LAG `5`, within-interval std-Alg2 cap, "
        "cascade philosophy `992→552`, overcast high-diffuse, low-light guard). "
        f"Per-row divergences: `divergences_{s['stem']}.csv`.\n"
    )

    os.makedirs(REPORTS_DIR, exist_ok=True)
    out = os.path.join(REPORTS_DIR, f"{s['stem']}_report.md")
    with open(out, "w") as f:
        f.write("\n".join(lines))
    return out


def write_general_report(results: list[dict[str, Any]], skipped: list[tuple[str, str]]) -> str:
    """Write the aggregate Markdown report; return its path."""
    os.makedirs(REPORTS_DIR, exist_ok=True)
    lines = []
    add = lines.append
    add("# General DQC Qualification Report\n")
    add(
        f"Generated {datetime.now():%Y-%m-%d}. "
        f"{len(results)} station-months qualified"
        + (f"; {len(skipped)} skipped." if skipped else ".")
        + "\n"
    )

    ed = [r for r in results if r["type"] == "ED"]
    wd = [r for r in results if r["type"] == "WD"]

    if ed:
        add("## ED stations — match-% matrix (station × variable)\n")
        add("| Station | Period | rows | " + " | ".join(VAR_LABEL[v] for v in ED_VARS) + " |")
        add("|---------|--------|-----:|" + "|".join(["----:"] * len(ED_VARS)) + "|")
        for r in ed:
            cells = [_fmt_pct(r["stats"].get(v, {}).get("pct", float("nan"))) for v in ED_VARS]
            cov = (100.0 * r["coverage"] / r["rows"]) if r["rows"] else 0
            per = f"{MONTHS[r['month']][:3]} {r['year']}"
            flag = " ⚠️" if cov < 50 else ""
            add(f"| {r['acronym']}{flag} | {per} | {r['rows']:,} | " + " | ".join(cells) + " |")
        add("")

    if wd:
        add("## WD stations — match-% matrix (station × height/variable)\n")
        wd_vars = [f"{v}_{h}_dqc" for h in WD_HEIGHTS for v in ["ws", "wd", "tp"]]
        add("| Station | Period | rows | " + " | ".join(VAR_LABEL[v] for v in wd_vars) + " |")
        add("|---------|--------|-----:|" + "|".join(["----:"] * len(wd_vars)) + "|")
        for r in wd:
            cells = [_fmt_pct(r["stats"].get(v, {}).get("pct", float("nan"))) for v in wd_vars]
            per = f"{MONTHS[r['month']][:3]} {r['year']}"
            add(f"| {r['acronym']} | {per} | {r['rows']:,} | " + " | ".join(cells) + " |")
        add("")

    # Aggregate divergence counts
    add("## Aggregate divergences per variable (summed across stations)\n")
    agg = {}
    for r in results:
        for v, st in r["stats"].items():
            agg[VAR_LABEL.get(v, v)] = agg.get(VAR_LABEL.get(v, v), 0) + int(st["patterns"].sum())
    add("| Variable | Total divergences |")
    add("|----------|------------------:|")
    for v, c in sorted(agg.items(), key=lambda kv: -kv[1]):
        add(f"| `{v}` | {c:,} |")
    add("")

    if skipped:
        add("## Skipped\n")
        for name, why in skipped:
            add(f"- `{name}` — {why}")
        add("")

    # Data-quality caveats — flag stations where the raw numbers are not a fair
    # reflection of validator accuracy (missing channels, dead sensors, low coverage).
    add("## Data-quality caveats\n")
    add(
        "These stations have input/reference issues that make some match rates "
        "**not** a fair measure of validator accuracy — read them with the caveat, "
        "not as regressions:\n"
    )
    any_flag = False
    for r in results:
        st = r["stats"]
        flags = []
        no_ref = [str(VAR_LABEL.get(v, v)) for v in st if st[v]["n"] == 0]
        if no_ref:
            flags.append(f"no reference data (all N/S) for {', '.join(no_ref)}")
        cov = (100.0 * r["coverage"] / r["rows"]) if r["rows"] else 0
        if cov < 50:
            flags.append(f"low reference coverage ({cov:.0f}%)")
        glo = st.get("glo_avg_dqc", {}).get("pct")
        dir_missing = st.get("dir_avg_dqc", {}).get("n", 1) == 0
        if glo is not None and glo == glo and glo < 60 and dir_missing:
            flags.append(
                f"glo consistency degraded — no `dir` channel, so "
                f"`Sum = dif + dir·mu0` loses its direct-beam term (glo {glo:.0f}%)"
            )
        temp = st.get("temp_avg_dqc", {}).get("pct")
        rh = st.get("rh_avg_dqc", {}).get("pct")
        if temp is not None and temp == temp and temp < 5 and rh is not None and rh < 5:
            flags.append(
                "temp/rh not comparable — sentinel input (e.g. tp≈−50) "
                "and/or a legacy 4-digit DQC scheme for this era"
            )
        if flags:
            any_flag = True
            add(f"- **{r['acronym']} {MONTHS[r['month']][:3]} {r['year']}**: " + "; ".join(flags))
    if not any_flag:
        add("- (none)")
    add("")

    add("## Root causes\n")
    add(
        "Remaining divergences are classified by cause (R1–R13) in the closing "
        "section of `reports/Analise_001_antes_depois_run12.pdf` and in "
        "`reports/divergencias_motivos.csv`; the history is in `data/DQC/report.md` "
        "(Runs 9–12). The main ones: glo Alg3 without dir (CGR, CBA, PMA: no Sum, we "
        "write 5, INPE 9); dir/dif failed by INPE with no cause in the ED data; temp "
        "and press Alg2 without 70% of readings in their window (file start and gaps: "
        "we write 5, INPE 9); and INPE's temp Alg2, which the 1-minute input cannot "
        "reproduce. Per-station detail in `reports/{STEM}_report.md`; per-row "
        "divergences in `divergences_{STEM}.csv`.\n"
    )
    add(
        "> **ws/wd (WD stations):** persistence is window-constancy (MAX − MIN over "
        "the trailing window), evaluated only with ≥ 70% valid readings in the "
        "window, as for temp and press.\n"
    )

    out = os.path.join(REPORTS_DIR, "GENERAL_report.md")
    with open(out, "w") as f:
        f.write("\n".join(lines))
    return out


def main() -> None:
    """Qualify every folder in data/DQC/stations/."""
    folders = sorted(glob.glob(os.path.join(STATIONS_DIR, "*")))
    folders = [f for f in folders if os.path.isdir(f)]
    results, skipped = [], []
    for folder in folders:
        stem = os.path.basename(folder)
        if not re.match(r"[A-Z]+\d{4}(ED|WD)$", stem):
            skipped.append((stem, "unrecognized folder name"))
            continue
        print(f"→ {stem} ...", flush=True)
        try:
            res = qualify_station(folder)
        except Exception as e:
            skipped.append((stem, f"{type(e).__name__}: {e}"))
            print(f"   SKIPPED: {e}")
            continue
        ndiv, dcsv = write_divergences(res)
        rep = write_station_report(res)
        results.append(res)
        summary = "  ".join(
            f"{VAR_LABEL.get(v, v)}={_fmt_pct(res['stats'][v]['pct'])}"
            for v, _ in res["pairs"]
            if v in res["stats"]
        )
        print(f"   {summary}")
        print(
            f"   {ndiv:,} divergent rows → {os.path.basename(dcsv)}; report → "
            f"{os.path.basename(rep)}"
        )

    gen = write_general_report(results, skipped)
    print(f"\nGeneral report → {gen}")
    print(f"{len(results)} qualified, {len(skipped)} skipped.")


if __name__ == "__main__":
    main()
