"""
Before/after deck for the DQC corrections — same slides as Analise_001.pdf.

"Antes" is the validator as used for the original deck: legacy_validator_analise001.py
(frozen snapshot) with its original bug reinserted (calc_mu0_azs returned the solar
compass azimuth as `azs`). "Depois" is the current core/sonda_validator.py: azs = solar
zenith, INPE flag convention (5 after the first failure), dir Alg3 as documented
(±50 W/m², Run 10) and without low-light exceptions (Run 13), gap-aware temp Alg2/Alg3
(Run 11), the 70% coverage rule for temp and press Alg2 (Run 12), missing values as 5
(Run 14) and the new minimum temperatures (Run 15) — see data/DQC/report.md.
Every analysis slide of reports/Analise_001.pdf is emitted twice, ANTES then DEPOIS,
both with their figures regenerated in the original's style, size and position.
Methodology and separator slides are kept once; the two console screenshots of the
original (slides 5 and 10) are left out. A closing section, "Divergências e motivos",
classifies every divergence that remains after the corrections (DEPOIS) by cause.

Unlike the original deck (computed only on divergent records), both sides use every
record with a reference code, so counts and percentages share one denominator:
  population    rows where at least one variable has a reference code
  per variable  divergent = reference present and our ≠ ref; % over records with ref
  per digit     Alg k = k-th digit from the right, compared only when both exist
  "coerente"    |(dir + dif) − glo| ≤ 1 W/m²

After the deck, it runs batch_qualify.main() with the current validator, which rewrites
data/DQC/divergences_{STEM}.csv and reports/{STEM}_report.md + GENERAL_report.md for
every folder in data/DQC/stations/ (always recomputed, --cache does not apply).

Run (needs the analysis extra: matplotlib + pymupdf):
    uv run --extra analysis python data/DQC/build_antes_depois.py [--cache DIR]
"""

import os
import pickle
import sys
from typing import Any

import matplotlib
import numpy as np
import pandas as pd
import pymupdf
from astral import Observer, sun
from matplotlib.axes import Axes
from matplotlib.figure import Figure

matplotlib.use("Agg")
import matplotlib.pyplot as plt

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
sys.path.insert(0, SCRIPT_DIR)
sys.path.insert(0, PROJECT_DIR)

import batch_qualify as bq  # noqa: E402
import compare_dqc as cdqc  # noqa: E402
import legacy_validator_analise001 as legacy  # noqa: E402
from analyze_divergences import solar_zenith  # noqa: E402

ORIG_PDF = os.path.join(SCRIPT_DIR, "reports", "Analise_001.pdf")
OUT_PDF = os.path.join(SCRIPT_DIR, "reports", "Analise_001_antes_depois_run15.pdf")
FIG_DIR = os.path.join(SCRIPT_DIR, "reports", "antes_depois_run15")

STATIONS = ["BRB1801ED", "ORN1512ED", "CGR1512ED", "PMA1512ED"]
STATION_PAGES = {
    "BRB1801ED": range(11, 18),
    "ORN1512ED": range(19, 26),
    "CGR1512ED": range(27, 34),
    "PMA1512ED": range(35, 42),
}  # 0-based
VARS = ["dif_avg", "dir_avg", "glo_avg", "lw_avg", "press_avg", "rh_avg", "temp_avg"]
SOLAR = ["glo_avg", "dir_avg", "dif_avg"]
DIGITS = ["0", "2", "5", "9"]
S0, UA = 1367.0, 0.983  # as drawn in the original (Sa = S0/UA² ≈ 1414.7)
SA = S0 / UA**2
MISSING = ["nan", "<NA>", "None"]
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
PAIR_ORDER = ["glo_avg", "dir_avg", "dif_avg", "lw_avg", "temp_avg", "rh_avg", "press_avg"]


# ── data ─────────────────────────────────────────────────────────────────────────
def _azimuth_bug(timestamp: pd.Timestamp | str, lat: float, lon: float) -> tuple[float, float]:
    """calc_mu0_azs as it was before the fix: mu0 from elevation, azs = azimuth."""
    if isinstance(timestamp, str):
        timestamp = pd.to_datetime(timestamp)
    obs = Observer(latitude=lat, longitude=lon)
    el = sun.elevation(obs, timestamp)
    mu0 = np.cos(np.radians(90 - el)) if 0 <= el <= 90 else 0.0
    return mu0, sun.azimuth(obs, timestamp)


def qualify(stem: str, mode: str, cache: str | None = None) -> dict[str, Any]:
    """Validate one station-month with the old ("before") or current validator."""
    path = cache and os.path.join(cache, f"{stem}_{mode}.pkl")
    if path and os.path.exists(path):
        with open(path, "rb") as f:
            return pickle.load(f)
    current = cdqc.SolarimetricValidator, cdqc.MeteoValidator
    if mode == "before":
        legacy_sv = type(
            "LegacySolar",
            (legacy.SolarimetricValidator,),
            {"calc_mu0_azs": staticmethod(_azimuth_bug)},
        )
        cdqc.SolarimetricValidator, cdqc.MeteoValidator = legacy_sv, legacy.MeteoValidator
    try:
        res = bq.qualify_station(os.path.join(bq.STATIONS_DIR, stem))
    finally:
        cdqc.SolarimetricValidator, cdqc.MeteoValidator = current
    res = {k: res[k] for k in ("stem", "acronym", "year", "month", "merged", "pairs")}
    if path:
        with open(path, "wb") as f:
            pickle.dump(res, f)
    return res


def codes(m: pd.DataFrame, var: str) -> tuple[pd.Series, pd.Series] | tuple[None, None]:
    """Return our codes and the reference codes of a variable."""
    oc, rc = bq._resolve_cols(m, f"{var}_dqc", f"{var}_dqc")
    if oc not in m.columns or rc not in m.columns:
        return None, None
    return m[oc].astype(str), m[rc].astype(str)


def population(res: dict[str, Any]) -> pd.DataFrame:
    """Every row where at least one variable has a reference code."""
    m = res["merged"]
    mask = pd.Series(False, index=m.index)
    for our_col, ref_col in res["pairs"]:
        oc, rc = bq._resolve_cols(m, our_col, ref_col)
        if rc in m.columns:
            mask |= ~m[rc].astype(str).isin(MISSING)
    return m[mask].copy()


def diverges(o: pd.Series, r: pd.Series) -> pd.Series:
    """Tell where the reference is present and our code differs."""
    return ~r.isin(MISSING) & (o != r)


def pad4(s: str) -> str:
    """Pad a code to 4 digits: '599' → '0599'."""
    return s.rjust(4, "0") if s.isdigit() else s


def digit_frame(sub: pd.DataFrame, var: str, alg: int) -> pd.DataFrame:
    """(ref digit, our digit) of Alg k for rows where both codes exist."""
    o, r = codes(sub, var)
    if o is None:
        return pd.DataFrame(columns=["ref", "our"])
    ok = ~o.isin(MISSING) & ~r.isin(MISSING)
    return pd.DataFrame(
        {"ref": r[ok].map(lambda s: pad4(s)[-alg]), "our": o[ok].map(lambda s: pad4(s)[-alg])}
    )


def zenith(sub: pd.DataFrame, acronym: str) -> np.ndarray:
    """Return the solar zenith angle of each row (degrees)."""
    st = pd.read_csv(cdqc.STATIONS_CSV)
    row = st[st["station"].str.upper() == acronym].iloc[0]
    return solar_zenith(pd.to_datetime(sub["ts"]), float(row["latitude"]), float(row["longitude"]))


# ── station figures (one per original image) ─────────────────────────────────────
def _fig(w_px: int, h_px: int, dpi: int) -> Figure:
    return plt.figure(figsize=(w_px / dpi, h_px / dpi), dpi=dpi)


def _save(fig: Figure, path: str, dpi: int) -> None:
    fig.savefig(path, dpi=dpi)
    plt.close(fig)


def fig_bar(sub: pd.DataFrame, path: str) -> None:
    """Plot the divergent records per variable."""
    vs, cnt, den = [], [], []
    for v in VARS:
        o, r = codes(sub, v)
        if o is not None:
            vs.append(v)
            cnt.append(int(diverges(o, r).sum()))
            den.append(int((~r.isin(MISSING)).sum()))
    fig = _fig(1040, 520, 130)
    ax = fig.add_subplot()
    bars = ax.bar(vs, cnt, color="#d62728")
    for b, c, n in zip(bars, cnt, den):
        ax.text(
            b.get_x() + b.get_width() / 2,
            b.get_height(),
            f"{c}\n({100 * c / n if n else 0:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=8,
        )
    ax.set_ylim(0, max(max(cnt) * 1.15, 1))  # room for the labels over the bars
    ax.set_ylabel("registros com código diferente")
    ax.set_title("Divergências ref x our por variável")
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    fig.tight_layout()
    _save(fig, path, 130)


def fig_matrix(sub: pd.DataFrame, var: str, path: str) -> None:
    """Plot the digit confusion of one variable, per algorithm."""
    fig, axes = plt.subplots(1, 4, figsize=(1950 / 130, 494 / 130), dpi=130)
    for a, ax in zip((1, 2, 3, 4), axes):
        d = digit_frame(sub, var, a)
        m = (
            pd.crosstab(d["ref"], d["our"])
            .reindex(index=DIGITS, columns=DIGITS, fill_value=0)
            .values
            if len(d)
            else np.zeros((4, 4), dtype=int)
        )
        lg = np.log10(m + 1)
        vmax = max(lg.max(), 1e-9)
        ax.imshow(lg, cmap="Blues", vmin=0, vmax=vmax, aspect="auto")
        for (i, j), v in np.ndenumerate(m):
            ax.text(
                j,
                i,
                str(v),
                ha="center",
                va="center",
                fontsize=8,
                color="white" if lg[i, j] > vmax / 2 else "black",
            )
        ax.set_xticks(range(4), DIGITS, rotation=45, ha="right")
        ax.set_yticks(range(4), DIGITS)
        ax.set_xlabel("our")
        ax.set_ylabel("ref")
        ax.set_title(f"Alg. {a}")
    fig.suptitle(f"Matriz de confusão dos códigos — {var}  (cor em escala log)")
    fig.subplots_adjust(left=0.035, right=0.99, bottom=0.16, top=0.822, wspace=0.164)
    _save(fig, path, 130)


def fig_mcnemar(sub: pd.DataFrame, path: str) -> None:
    """Plot the direction of the divergences per algorithm."""
    b = {a: [] for a in (1, 2, 3, 4)}
    c = {a: [] for a in (1, 2, 3, 4)}
    for v in VARS:
        for a in (1, 2, 3, 4):
            d = digit_frame(sub, v, a)
            b[a].append(int(((d["ref"] == "9") & (d["our"] == "2")).sum()))
            c[a].append(int(((d["ref"] == "2") & (d["our"] == "9")).sum()))
    fig, axes = plt.subplots(1, 4, figsize=(16, 4), dpi=128)
    x = np.arange(len(VARS))
    for a, ax in zip((1, 2, 3, 4), axes):
        ax.bar(x - 0.2, b[a], 0.4, color="#ff7f0e", label="ref=9, our=2 (our mais restritivo)")
        ax.bar(x + 0.2, c[a], 0.4, color="#1f77b4", label="ref=2, our=9 (our mais permissivo)")
        ax.set_xticks(x, VARS, rotation=45, ha="right")
        ax.set_title(f"Alg. {a}")
    axes[0].set_ylabel("nº de registros")
    axes[0].legend(fontsize=7)
    fig.suptitle("Direção da divergência (base do teste de McNemar)")
    fig.tight_layout()
    _save(fig, path, 128)


def fig_transitions(sub: pd.DataFrame, path: str, top: int = 15) -> None:
    """Plot the most frequent code transitions."""
    parts = []
    for v in PAIR_ORDER:
        o, r = codes(sub, v)
        if o is None:
            continue
        ok = ~o.isin(MISSING) & ~r.isin(MISSING) & (o != r)
        parts.append(v + ":  " + r[ok].map(pad4) + " → " + o[ok].map(pad4))
    vc = pd.concat(parts).value_counts().head(top)[::-1] if parts else pd.Series(dtype=int)
    fig = _fig(1040, 650, 130)
    ax = fig.add_subplot()
    ax.barh(vc.index, vc.values, color="#9467bd")
    ax.set_xlabel("registros")
    ax.set_title("Transições de código mais frequentes (ref → our)")
    fig.tight_layout()
    _save(fig, path, 130)


def fig_hour(sub: pd.DataFrame, path: str) -> None:
    """Plot the divergences per UTC hour and variable."""
    mat = pd.DataFrame(0, index=VARS, columns=range(24))
    hours = pd.to_datetime(sub["ts"]).dt.hour
    for v in VARS:
        o, r = codes(sub, v)
        if o is not None:
            h = hours[diverges(o, r)].value_counts()
            mat.loc[v, h.index] = h.values
    fig = _fig(1560, 520, 130)
    ax = fig.add_subplot()
    im = ax.imshow(mat.values, aspect="auto", cmap="Reds")
    ax.set_xticks(range(24))
    ax.set_yticks(range(len(VARS)), VARS)
    ax.set_xlabel("hora do dia (UTC)")
    ax.set_title("Divergências por hora e variável")
    fig.colorbar(im, ax=ax, label="registros")
    fig.tight_layout()
    _save(fig, path, 130)


def fig_azs(sub: pd.DataFrame, acronym: str, path: str) -> None:
    """Plot the measured values against the zenith angle, with the Alg1/Alg2 limits."""
    z = pd.Series(zenith(sub, acronym), index=sub.index)
    zg = np.linspace(0, 90, 361)
    mg = np.cos(np.radians(zg))
    lim = {
        "glo_avg": (SA * 1.5 * mg**1.2 + 100, SA * 1.2 * mg**1.2 + 50),
        "dir_avg": (np.full_like(mg, SA), SA * 0.95 * mg**0.2 + 10),
        "dif_avg": (SA * 0.95 * mg**1.2 + 50, SA * 0.75 * mg**1.2 + 30),
    }
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.5), dpi=128)
    for v, ax in zip(SOLAR, axes):
        o, r = codes(sub, v)
        if o is not None and v in sub.columns:
            ok = ~o.isin(MISSING) & ~r.isin(MISSING)
            eq, ne = ok & (o == r), ok & (o != r)
            ax.scatter(z[eq], sub.loc[eq, v], s=4, c="lightgray", label="ref = our")
            ax.scatter(z[ne], sub.loc[ne, v], s=8, c="#d62728", label="ref ≠ our")
        ax.plot(zg, lim[v][0], "k--", lw=1, label="limite Alg. 1 (máx.)")
        ax.plot(zg, lim[v][1], "b-", lw=1, label="limite Alg. 2 (máx.)")
        ax.set_xlabel("AZS (graus)")
        ax.set_ylabel("W/m²")
        ax.set_title(v)
    axes[0].legend(fontsize=7, markerscale=2)
    fig.suptitle(f"Valor medido x AZS: onde caem as divergências (S0={S0:.0f})")
    fig.tight_layout()
    _save(fig, path, 128)


def fig_time(sub: pd.DataFrame, path: str) -> None:
    """Plot the divergences per day and variable."""
    ts = pd.to_datetime(sub["ts"])
    fig = _fig(1560, 520, 130)
    ax = fig.add_subplot()
    for v in VARS:
        o, r = codes(sub, v)
        if o is None or not diverges(o, r).any():
            continue
        s = pd.Series(1, index=ts[diverges(o, r)]).resample("D").sum()
        ax.plot(s.index, s.values, marker="o", ms=3, lw=1, label=v)
    ax.set_ylabel("divergências por dia")
    ax.set_title("Divergências ao longo do tempo")
    ax.legend(fontsize=7, ncol=4)
    fig.tight_layout()
    _save(fig, path, 130)


# ── BRB intro figures (slides 4–10) ──────────────────────────────────────────────
def categories(sub: pd.DataFrame, alg: int) -> pd.Series:
    """Igual / X (glo) / Y (dir) / Z (dif) / M (two) / P (three) on the Alg k digit."""
    flags = {}
    for v in SOLAR:
        o, r = codes(sub, v)
        ok = ~o.isin(MISSING) & ~r.isin(MISSING)
        flags[v] = ok & (
            o.map(lambda s: pad4(s)[-alg] if len(pad4(s)) >= alg else "0")
            != r.map(lambda s: pad4(s)[-alg] if len(pad4(s)) >= alg else "0")
        )
    n = flags["glo_avg"].astype(int) + flags["dir_avg"] + flags["dif_avg"]
    cat = np.select(
        [n == 0, n == 3, n == 2, flags["glo_avg"], flags["dir_avg"]],
        ["Igual", "P", "M", "X", "Y"],
        "Z",
    )
    return pd.Series(cat, index=sub.index)


def fig_consistency(sub: pd.DataFrame, stem: str, path: str) -> None:
    """Plot dir + dif against glo, by which variables diverge."""
    cat = categories(sub, 1)
    ok = sub[SOLAR].notna().all(axis=1)
    x, y, cat = sub.loc[ok, "glo_avg"], (sub["dir_avg"] + sub["dif_avg"])[ok], cat[ok]
    groups = [
        ("X", "X – Global divergente", "C1"),
        ("Y", "Y – Direta divergente", "C2"),
        ("Z", "Z – Difusa divergente", "C3"),
        ("M", "M – Duas variáveis divergentes", "C4"),
        ("P", "P – Todas as variáveis divergentes", "C5"),
    ]
    fig, axes = plt.subplots(2, 4, figsize=(2048 / 96, 1010 / 96), dpi=96)
    axes = axes.ravel()

    def one_to_one(ax: Axes) -> None:
        ax.plot([0, 1500], [0, 1500], "--", color="C0", lw=1.2, label="1:1")
        ax.plot([0, 1500], [0, 1500], "--", color="C2", lw=1.2, alpha=0.5)

    def style(ax: Axes, title: str) -> None:
        ax.set_title(title, fontsize=10)
        ax.set_xlabel(r"$GHI_{avg}$ (W m$^{-2}$)")
        ax.set_ylabel(r"$DIR_{avg} + DIF_{avg}$ (W m$^{-2}$)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, loc="upper left")

    eq = cat == "Igual"
    ax = axes[0]
    ax.scatter(x[eq], y[eq], s=12, alpha=0.35, color="C0", label="DQC igual")
    for k, lab, col in groups:
        ax.scatter(x[cat == k], y[cat == k], marker="x", s=30, alpha=0.8, color=col, label=lab)
    one_to_one(ax)
    style(ax, "Todas as situações")
    ax = axes[1]
    ax.scatter(x[eq], y[eq], s=12, alpha=0.35, color="C0", label="DQC igual")
    one_to_one(ax)
    style(ax, f"DQC igual (n={int(eq.sum())})")
    for ax, (k, lab, col) in zip(axes[2:7], groups):
        sel = cat == k
        ax.scatter(x[sel], y[sel], marker="x", s=30, alpha=0.8, color=col, label=lab)
        one_to_one(ax)
        style(ax, f"{lab} (n={int(sel.sum())})")
    axes[7].axis("off")
    fig.suptitle(f"Consistency of global radiation and DQC differences - {stem}")
    fig.tight_layout()
    _save(fig, path, 96)


def fig_levels(sub: pd.DataFrame, path: str) -> None:
    """Plot the divergences per quality level and variable."""
    data = {v: [] for v in SOLAR}
    for q in range(1, 6):
        for v in SOLAR:
            d = digit_frame(sub, v, q) if q <= 4 else pd.DataFrame(columns=["ref", "our"])
            data[v].append(int((d["ref"] != d["our"]).sum()))
    fig = _fig(2048, 1219, 200)
    ax = fig.add_subplot()
    x = np.arange(5)
    for i, (v, lab) in enumerate(zip(SOLAR, ["GLO", "DIR", "DIF"])):
        ax.bar(x + (i - 1) * 0.25, data[v], 0.25, label=lab)
    ax.set_xticks(x, [f"Q{q}" for q in range(1, 6)])
    ax.set_xlabel("Nível de qualidade")
    ax.set_ylabel("Número de divergências")
    ax.set_title("Frequência das divergências por nível e variável")
    ax.legend(title="Variável", loc="upper right")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    _save(fig, path, 200)


def fig_digit_transitions(sub: pd.DataFrame, path: str) -> None:
    """Plot the digit transitions (our → ref) per variable."""
    trans = [f"{a}→{b}" for a in DIGITS for b in DIGITS if a != b]
    data = {}
    for v in SOLAR:
        d = pd.concat([digit_frame(sub, v, q) for q in (1, 2, 3, 4)])
        d = d[d["ref"] != d["our"]]
        data[v] = (d["our"] + "→" + d["ref"]).value_counts().reindex(trans, fill_value=0)
    fig = _fig(2048, 1295, 175)
    ax = fig.add_subplot()
    x = np.arange(len(trans))
    for i, (v, lab) in enumerate(zip(SOLAR, ["GLO", "DIR", "DIF"])):
        ax.bar(x + (i - 1) * 0.27, data[v].values, 0.27, label=lab)
    # Slide 9 of the original lays a code legend over transitions 2→5 … 5→9 (about
    # the upper half of the axes): keep those bars below ~36% of the height.
    under_box = max(data[v].iloc[4:9].max() for v in SOLAR)
    top = max(max(data[v].max() for v in SOLAR) * 1.05, under_box / 0.36, 1)
    ax.set_ylim(0, top)
    ax.set_xticks(x, [t.replace("→", " → ") for t in trans], rotation=45, ha="right")
    ax.set_xlabel("Transição DQC (OUR → REF)")
    ax.set_ylabel("Número de divergências")
    ax.set_title("Transições dos códigos DQC entre OUR e REF")
    ax.legend(title="Variável", loc="upper left")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    _save(fig, path, 175)


# ── closing section: remaining divergences and their causes (DEPOIS) ──────────────
SEC_TITLE = "Divergências e motivos"
SEC_CSV = os.path.join(SCRIPT_DIR, "reports", "divergencias_motivos.csv")
# id: (label, kind of action)
REASONS = {
    "R1": ("glo Alg3 sem dir: Sum indisponível (nós 5, INPE 9)", "adiado (item 1)"),
    "R2": ("glo Alg3 com Sum ≤ 50: INPE ora 5, ora 9", "depende do INPE"),
    "R3": ("glo Alg3 após falha da dir: INPE ora 5, ora 9", "depende do INPE"),
    "R4": ("dir/dif reprovados pelo INPE sem causa nos dados", "depende do INPE"),
    "R5": ("dir Alg3: resíduo do fechamento ±50 W/m²", "aceito"),
    "R6": ("dir Alg1: mínimo −2 → −4, como na tabela", "corrigido"),
    "R7": ("Sa = S0/UA² (era 1361 fixo): resta a fronteira", "corrigido"),
    "R8": ("leitura constante (std = 0): ED sem desvio padrão", "limite do estudo"),
    "R9": ("temp sem histórico suficiente (início do arquivo, lacunas)", "artefato do estudo"),
    "R10": ("temp Alg2 do INPE não reproduzível", "depende do INPE"),
    "R11": ("press Alg2 em bloco, sem salto de 3 h", "depende do INPE"),
    "R12": ("rh = 0 passa a reprovar, como no INPE", "corrigido"),
    "R13": ("press Alg2 sem 70% das leituras em 3 h (nós 5, INPE 9)", "decisão (Run 12)"),
    "R0": ("outros (< 50 casos por padrão)", "—"),
}
_TAB20 = plt.get_cmap("tab20").colors
REASON_COLORS = dict(zip(REASONS, _TAB20[::2] + _TAB20[1::2]))
REASON_TEXT = {
    "R1": "CGR e PMA não têm dir no mês: sem Sum = dir·μ0 + dif o nosso Alg3 da glo fica 5; "
    "o INPE grava 9, embora a tabela diga que o teste não é possível com Sum < 50.",
    "R2": "Com Sum ≤ 50 W/m² o nosso Alg3 da glo dá 5, como a tabela. O INPE também dá 5 "
    "na maioria (BRB 1.190, ORN 5.522), mas 9 em 585 e 86 registros: sem regra.",
    "R3": "Quando a dir reprova, o INPE grava 5 na glo em BRB e 9 em CAI e CPA, no mesmo "
    "mês (dez/2018). Testado e descartado: acertava 153 e errava 190.",
    "R4": "De dia, dir e dif dentro de todos os limites e fechando glo ≈ dir·μ0 + dif, mas "
    "o INPE grava 552. O Alg1 da dir inclui o estado do rastreador solar, que não "
    "está nos dados: casos em casos_nosso999_ref552.csv.",
    "R5": "Diferença residual da regra documentada |glo − dif − dir·μ0| > 50 W/m² "
    "(divergências do fechamento: 721 → 46 nas 6 estações com dir).",
    "R6": "Corrigido: o Alg1 da dir reprova abaixo de −4 W/m² (tabela); entre −4 e −2 só "
    "o Alg2 reprova (529).",
    "R7": "Corrigido: Sa = S0/UA² com S0 = 1367 e a distância Terra–Sol do dia (era 1361 "
    "fixo, 4% mais apertado em dezembro). Restam casos na fronteira, nos dois "
    "sentidos, e nos pisos −2/−4 (< vs ≤).",
    "R8": "Valor repetido em minutos seguidos (std = 0): o INPE reprova no Alg1. A entrada "
    "ED não traz desvio padrão (o estudo usa std = 1).",
    "R9": "Alg3 exige 3 h de leituras válidas na janela de 12 h e Alg2 70% de leituras "
    "válidas na hora anterior (Run 12); sem isso, 5. Restam as primeiras 3 h de cada arquivo "
    "mensal (o INPE grava 9). Em produção, com a série contínua, só lacunas longas.",
    "R10": "O INPE reprova a temp no Alg2 em trechos diurnos sem salto de 5 °C nem pico; "
    "critério não reproduzível com a entrada de 1 min.",
    "R11": "Bloco único (CGR 15/12, PMA 04/12) com |Δ3h| ≤ 3 hPa reprovado pelo INPE no Alg2.",
    "R12": "Corrigido: rh = 0% reprova no Alg1, como no INPE.",
    "R13": "Decisão de 26/11: o Alg2 da press só roda com ≥ 70% de leituras válidas nas "
    "3 h anteriores; sem isso, 5. O INPE grava 9: início de cada arquivo (126 min) "
    "e lacunas.",
    "R0": "Padrões isolados (lw, glo 529→999, dif 999→599, press 529→099 etc.).",
}


def reason(var: str, our: str, ref: str, dir_null: bool, ref_dir: str) -> str:
    """Cause of one divergent cell (codes as 3-char strings)."""
    p = (our, ref)
    if var == "glo_avg":
        if p == ("599", "999"):
            return "R1" if dir_null else "R2"
        if p == ("999", "599") and ref_dir in ("552", "529"):
            return "R3"
        if p == ("599", "552"):
            return "R8"
    elif var == "dir_avg":
        if ref == "552" and our in ("999", "299"):
            return "R4"
        if p in (("999", "299"), ("299", "999")):
            return "R5"
        if p == ("552", "529"):
            return "R6"
    elif var == "dif_avg":
        if p == ("999", "552"):
            return "R4"
        if p in (("529", "999"), ("999", "529"), ("552", "529"), ("529", "552"), ("599", "529")):
            return "R7"
        if p == ("599", "552"):
            return "R8"
    elif var == "temp_avg":
        if p in (("599", "999"), ("559", "999"), ("959", "999")):
            return "R9"
        if p in (("999", "529"), ("959", "529")):
            return "R10"
    elif var == "press_avg" and p == ("099", "529"):
        return "R11"
    elif var == "press_avg" and p == ("059", "099"):
        return "R13"
    elif var == "rh_avg" and p == ("009", "552"):
        return "R12"
    return "R0"


def divergence_table(stem: str, sub: pd.DataFrame) -> pd.DataFrame:
    """One row per divergent cell: stem, var, our, ref, reason + context."""
    rows = []
    for v in VARS:
        o, r = codes(sub, v)
        if o is None:
            continue
        d = diverges(o, r)
        if not d.any():
            continue
        t = pd.DataFrame(
            {"stem": stem, "var": v, "our": o[d], "ref": r[d], "ts": pd.to_datetime(sub["ts"][d])}
        )
        dn = sub["dir_avg"].isna()[d] if "dir_avg" in sub else pd.Series(True, index=t.index)
        rd = sub["dir_avg_dqc_ref"].astype(str)[d]
        t["reason"] = [reason(v, a, b, n, x) for a, b, n, x in zip(t.our, t.ref, dn, rd)]
        rows.append(t)
    return pd.concat(rows) if rows else pd.DataFrame()


def section_tables(cache: str | None) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """(divergent cells of every station, per-station subsets with zenith) — DEPOIS."""
    cells, subs = [], {}
    for stem in STATIONS:
        res = qualify(stem, "after", cache)
        sub = population(res)
        sub["ts"] = pd.to_datetime(sub["ts"])
        sub["zen"] = np.asarray(zenith(sub, res["acronym"]))
        subs[stem] = sub
        cells.append(divergence_table(stem, sub))
    return pd.concat(cells, ignore_index=True), subs


def fig_sec_reasons(cells: pd.DataFrame, path: str) -> None:
    """Divergences per cause (log scale), coloured by what can be done about it."""
    n = cells.groupby("reason").size().reindex(list(REASONS)[::-1], fill_value=0)
    acts = list(dict.fromkeys(a for _, a in REASONS.values()))
    acol = dict(zip(acts, plt.get_cmap("tab10").colors))
    fig = _fig(1560, 780, 160)
    ax = fig.add_subplot()
    ax.barh(n.index, n.values, color=[acol[REASONS[k][1]] for k in n.index])
    for y, tot in enumerate(n.values):
        ax.text(
            max(tot, 1) * 1.08,
            y,
            f"{int(tot):,}".replace(",", ".") if tot else "0",
            va="center",
            fontsize=8,
        )
    ax.set_yticks(range(len(n)), [f"{k}  {REASONS[k][0]}" for k in n.index], fontsize=8)
    ax.set_xscale("log")
    ax.set_xlim(1, n.max() * 4)
    ax.set_xlabel("registros divergentes, 4 estações (escala log)")
    ax.set_title("Divergências restantes por motivo (DEPOIS)")
    ax.legend(
        handles=[plt.Rectangle((0, 0), 1, 1, color=acol[a]) for a in acts],
        labels=acts,
        title="Ação",
        loc="lower right",
        fontsize=8,
    )
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    _save(fig, path, 160)


def fig_sec_by_var(cells: pd.DataFrame, path: str) -> None:
    """Composition of each variable's divergences by cause (100% stacked)."""
    n = cells.groupby(["var", "reason"]).size().unstack(fill_value=0)
    n = n.reindex(columns=[k for k in REASONS if k in n.columns])
    pct = n.div(n.sum(axis=1), axis=0) * 100
    fig = _fig(1560, 780, 160)
    ax = fig.add_subplot()
    bottom = np.zeros(len(pct))
    for k in pct.columns:
        ax.bar(pct.index, pct[k].values, bottom=bottom, color=REASON_COLORS[k], label=k)
        for x, (b, h) in enumerate(zip(bottom, pct[k].values)):
            if h >= 6:
                ax.text(x, b + h / 2, k, ha="center", va="center", fontsize=7)
        bottom += pct[k].values
    for x, tot in enumerate(n.sum(axis=1)):
        ax.text(x, 101, f"n = {tot:,}".replace(",", "."), ha="center", va="bottom", fontsize=8)
    ax.set_ylim(0, 110)
    ax.set_ylabel("% das divergências da variável")
    ax.set_title("Motivos das divergências por variável (DEPOIS, 4 estações)")
    ax.legend(ncol=1, fontsize=7, bbox_to_anchor=(1.01, 1), loc="upper left")
    fig.tight_layout()
    _save(fig, path, 160)


def fig_sec_glo(cells: pd.DataFrame, subs: dict[str, pd.DataFrame], path: str) -> None:
    """R1/R2/R3: when glo Alg3 diverges (hour of day) and how bright it is."""
    g = cells[cells.reason.isin(["R1", "R2", "R3"])].copy()
    glo = pd.concat([subs[s].set_index("ts")["glo_avg"].rename(s) for s in STATIONS], axis=1)
    g["glo"] = [glo.at[t, s] for t, s in zip(g.ts, g.stem)]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(1560 / 160, 780 / 160), dpi=160)
    for k in ["R1", "R2", "R3"]:
        x = g[g.reason == k]
        a1.hist(
            x.ts.dt.hour,
            bins=np.arange(25) - 0.5,
            histtype="step",
            lw=1.6,
            color=REASON_COLORS[k],
            label=f"{k} (n={len(x):,})".replace(",", "."),
        )
        a2.hist(
            x.glo.clip(-10, 1400),
            bins=np.arange(-10, 1410, 25),
            histtype="step",
            lw=1.6,
            color=REASON_COLORS[k],
            label=k,
        )
    a1.set_yscale("log")
    a1.set_xlabel("hora (UTC)")
    a1.set_ylabel("registros")
    a1.set_title("glo Alg3: hora do dia")
    a1.legend(fontsize=7)
    a2.axvline(50, color="k", ls="--", lw=0.8)
    a2.text(60, a2.get_ylim()[1] * 0.9, "Sum = 50", fontsize=7)
    a2.set_yscale("log")
    a2.set_xlabel("glo_avg (W/m²)")
    a2.set_title("glo Alg3: irradiância")
    fig.tight_layout()
    _save(fig, path, 160)


def fig_sec_closure(cells: pd.DataFrame, subs: dict[str, pd.DataFrame], path: str) -> None:
    """R4: dir/dif flagged by INPE are physically consistent (glo ≈ dir·μ0 + dif)."""
    fig, axes = plt.subplots(1, 2, figsize=(1560 / 160, 780 / 160), dpi=160)
    for ax, stem in zip(axes, ["BRB1801ED", "ORN1512ED"]):
        s = subs[stem].set_index("ts")
        mu0 = np.cos(np.radians(s["zen"])).clip(lower=0)
        est = s["dir_avg"] * mu0 + s["dif_avg"]
        day = s["glo_avg"] > 50
        flag = cells[(cells.stem == stem) & (cells.reason == "R4")].ts.unique()
        ax.scatter(s["glo_avg"][day], est[day], s=2, c="#bbbbbb", label="demais registros")
        f = s.index.isin(flag) & day
        ax.scatter(
            s["glo_avg"][f], est[f], s=5, c="#d62728", label=f"INPE 552, nós 999 (n={f.sum()})"
        )
        lim = [0, 1500]
        ax.plot(lim, lim, "k-", lw=0.8)
        ax.plot(lim, [v + 50 for v in lim], "k--", lw=0.6)
        ax.plot(lim, [v - 50 for v in lim], "k--", lw=0.6)
        ax.set_xlim(lim)
        ax.set_ylim(lim)
        ax.set_xlabel("glo_avg (W/m²)")
        ax.set_ylabel("dir·μ0 + dif (W/m²)")
        ax.set_title(f"{stem}: fechamento (±50 W/m²)")
        ax.legend(fontsize=7, loc="upper left")
    fig.tight_layout()
    _save(fig, path, 160)


def fig_sec_dif(subs: dict[str, pd.DataFrame], path: str) -> None:
    """R7: CGR dif against its Alg2 upper limit with Sa = S0/UA² (as now validated)."""
    s = subs["CGR1512ED"]
    mu0 = np.cos(np.radians(s["zen"])).clip(lower=0)
    doy = s["ts"].dt.dayofyear
    sa = 1367 / (1 - 0.01672 * np.cos(np.radians(0.9856 * (doy - 4)))) ** 2
    x = (s["dif_avg"] / (sa * 0.75 * mu0**1.2 + 30))[s["glo_avg"] > 50]
    o = s["dif_avg_dqc_our"].astype(str)[x.index]
    r = s["dif_avg_dqc_ref"].astype(str)[x.index]
    fig = _fig(1560, 780, 160)
    ax = fig.add_subplot()
    bins = np.arange(0.5, 1.4, 0.01)
    for lab, m, c in [
        ("nós e INPE aprovam", (o == "999") & (r == "999"), "#bbbbbb"),
        ("nós e INPE 529", (o == "529") & (r == "529"), "#1f77b4"),
        ("só nós reprovamos", o.isin(["529", "552"]) & (r == "999"), "#d62728"),
        ("só o INPE reprova", (o == "999") & r.isin(["529", "552"]), "#ff7f0e"),
    ]:
        ax.hist(
            x[m].clip(0.5, 1.39),
            bins=bins,
            histtype="stepfilled",
            alpha=0.7,
            color=c,
            label=f"{lab} (n={int(m.sum()):,})".replace(",", "."),
        )
    ax.axvline(1, color="k", ls="--", lw=0.8)
    ax.text(1.005, ax.get_ylim()[1] * 0.5, f"limite Alg2\n(Sa ≈ {sa.mean():.0f})", fontsize=7)
    ax.set_yscale("log")
    ax.set_xlabel("dif_avg / limite Alg2 (Sa·0,75·μ0^1,2 + 30, Sa = 1367/UA²); ≤ 0,5 agrupados")
    ax.set_ylabel("registros (glo > 50)")
    ax.set_title("CGR1512ED: dif no limite do Alg2 depois da correção do Sa")
    ax.legend(fontsize=8)
    fig.tight_layout()
    _save(fig, path, 160)


def fig_sec_temp(cells: pd.DataFrame, subs: dict[str, pd.DataFrame], path: str) -> None:
    """R9: hours since the start of the monthly file; R10: hour of day."""
    t = cells[cells.reason.isin(["R9", "R10"])].copy()
    t0 = {s: subs[s]["ts"].min() for s in STATIONS}
    t["h0"] = [(ts - t0[s]).total_seconds() / 3600 for ts, s in zip(t.ts, t.stem)]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(1560 / 160, 780 / 160), dpi=160)
    r9 = t[t.reason == "R9"]
    a1.hist(r9.h0.clip(upper=48), bins=np.arange(0, 49, 1), color=REASON_COLORS["R9"])
    a1.axvline(12, color="k", ls="--", lw=0.8)
    a1.set_xlabel("horas desde o início do arquivo (cortado em 48)")
    a1.set_ylabel("registros")
    a1.set_title(f"R9 temp sem histórico (n={len(r9):,})".replace(",", "."))
    r10 = t[t.reason == "R10"]
    for stem, col in zip(STATIONS, plt.get_cmap("tab10").colors):
        h = r10[r10.stem == stem].ts.dt.hour
        if len(h):
            a2.hist(
                h,
                bins=np.arange(25) - 0.5,
                histtype="step",
                lw=1.6,
                color=col,
                label=f"{stem} (n={len(h)})",
            )
    a2.set_xlabel("hora (UTC)")
    a2.set_title("R10 temp: INPE 529, nós 999")
    a2.legend(fontsize=7)
    fig.tight_layout()
    _save(fig, path, 160)


def section_figures(cache: str | None) -> tuple[pd.DataFrame, list[str]]:
    """Draw the closing section; return the divergent cells and the figure paths."""
    out = os.path.join(FIG_DIR, "motivos")
    os.makedirs(out, exist_ok=True)
    cells, subs = section_tables(cache)

    def p(name: str) -> str:
        return os.path.join(out, f"{name}.png")

    fig_sec_reasons(cells, p("01_por_motivo"))
    fig_sec_by_var(cells, p("02_por_variavel"))
    fig_sec_glo(cells, subs, p("03_glo_alg3"))
    fig_sec_closure(cells, subs, p("04_fechamento_dir_dif"))
    fig_sec_dif(subs, p("05_dif_limite"))
    fig_sec_temp(cells, subs, p("06_temp"))
    (
        cells.groupby(["reason", "var", "our", "ref", "stem"])
        .size()
        .rename("n")
        .reset_index()
        .assign(
            motivo=lambda d: d.reason.map(lambda k: REASONS[k][0]),
            acao=lambda d: d.reason.map(lambda k: REASONS[k][1]),
        )
        .to_csv(SEC_CSV, index=False)
    )
    figs = [
        p("01_por_motivo"),
        p("02_por_variavel"),
        p("03_glo_alg3"),
        p("04_fechamento_dir_dif"),
        p("05_dif_limite"),
        p("06_temp"),
    ]
    return cells, figs


# ── orchestration ────────────────────────────────────────────────────────────────
def build_figures(
    mode: str, cache: str | None
) -> tuple[dict[str, Any], dict[str, dict[str, int]]]:
    """Write FIG_DIR/{mode}/...; return the png paths and the counts per station."""
    out = os.path.join(FIG_DIR, mode)
    os.makedirs(out, exist_ok=True)
    figs, summary = {}, {}
    for stem in STATIONS:
        res = qualify(stem, mode, cache)
        sub = population(res)
        acr = res["acronym"]

        def p(name: str, stem: str = stem) -> str:
            return os.path.join(out, f"{stem}_{name}.png")

        fig_bar(sub, p("01_por_variavel"))
        for v in SOLAR:
            fig_matrix(sub, v, p(f"02_matriz_{v}"))
        fig_mcnemar(sub, p("03_mcnemar"))
        fig_transitions(sub, p("04_transicoes"))
        fig_hour(sub, p("05_hora"))
        fig_azs(sub, acr, p("06_azs"))
        fig_time(sub, p("07_tempo"))
        figs[stem] = {
            "bar": p("01_por_variavel"),
            "mcnemar": p("03_mcnemar"),
            "trans": p("04_transicoes"),
            "hour": p("05_hora"),
            "azs": p("06_azs"),
            "time": p("07_tempo"),
            "matrix": [p(f"02_matriz_{v}") for v in SOLAR],
        }
        summary[stem] = {
            "n": len(sub),
            **{
                v: int((lambda o, r: diverges(o, r).sum() if o is not None else 0)(*codes(sub, v)))
                for v in VARS
            },
        }
        if stem == "BRB1801ED":
            fig_consistency(sub, stem, p("intro_consistencia"))
            fig_levels(sub, p("intro_niveis"))
            fig_digit_transitions(sub, p("intro_transicoes_digito"))
            figs["intro"] = {
                "consist": p("intro_consistencia"),
                "levels": p("intro_niveis"),
                "digit": p("intro_transicoes_digito"),
            }
        print(f"  {mode} {stem}: n={len(sub)}", flush=True)
    return figs, summary


def image_slots(doc: pymupdf.Document) -> dict[int, list[tuple[int, Any]]]:
    """{page_index: [(xref, png key)]} for every replaceable image of the original."""
    kind = {
        (1040, 520): "bar",
        (1950, 494): "matrix",
        (2048, 512): "mcnemar",
        (1040, 650): "trans",
        (2048, 576): "azs",
    }
    slots = {3: [(37, "consist")], 6: [(62, "levels")], 7: [(69, "digit")], 8: [(69, "digit")]}
    for stem, pages in STATION_PAGES.items():
        seen_1560 = 0
        for pi in pages:
            infos = doc[pi].get_image_info(xrefs=True)
            mats = sorted(
                (i for i in infos if (i["width"], i["height"]) == (1950, 494)),
                key=lambda i: i["bbox"][1],
            )
            for i in infos:
                wh = (i["width"], i["height"])
                if wh == (1560, 520):
                    key = "hour" if seen_1560 == 0 else "time"
                    seen_1560 += 1
                elif wh == (1950, 494):
                    key = ("matrix", [m["xref"] for m in mats].index(i["xref"]))
                elif wh in kind:
                    key = kind[wh]
                else:
                    continue
                slots.setdefault(pi, []).append((i["xref"], (stem, key)))
    return slots


def tag(page: pymupdf.Page, text: str, in_banner: bool) -> None:
    """Stamp ANTES or DEPOIS on a slide."""
    r = pymupdf.Rect(140, 376, 203, 395) if in_banner else pymupdf.Rect(640, 378, 714, 397)
    fill = (0.45, 0.45, 0.45) if text == "ANTES" else (0.18, 0.49, 0.2)
    page.draw_rect(r, color=fill, fill=fill, radius=0.25)
    w = pymupdf.get_text_length(text, fontname="hebo", fontsize=9)
    page.insert_text(
        (r.x0 + (r.width - w) / 2, r.y1 - 6), text, fontname="hebo", fontsize=9, color=(1, 1, 1)
    )


def summary_page(
    out: pymupdf.Document, before: dict[str, dict[str, int]], after: dict[str, dict[str, int]]
) -> None:
    """One extra slide, in the deck's style, describing the correction."""
    page = out.new_page(width=720, height=405)
    page.draw_rect(
        pymupdf.Rect(30, 20, 690, 52), color=(0.4, 0.4, 0.4), fill=(0.643, 0.761, 0.957), width=0.6
    )
    page.insert_font(fontname="dv", fontfile=SANS)
    page.insert_font(fontname="dvb", fontfile=SANS_B)
    page.insert_textbox(
        pymupdf.Rect(30, 28, 690, 56),
        "Antes × Depois das correções",
        fontname="dvb",
        fontsize=16,
        align=pymupdf.TEXT_ALIGN_CENTER,
    )
    txt = (
        "1. AZS passa a ser o ângulo zenital solar (era o azimute), nos testes do Alg3 de "
        "glo e dif.  2. Convenção do INPE: após o primeiro algoritmo reprovado, os "
        "seguintes são 5 (não avaliado): falha no Alg1 → 552, no Alg2 → 529, rh 009 → 552 "
        "(antes 222, 229 e 002).  3. Alg3 da dir como na documentação: reprova se "
        "|glo − dif − dir·μ0| > 50 W/m² (antes > 10% de glo); à noite é 5 "
        "quando glo ou dif < −2, senão 9.  4. Alg2 da press sem 3 h de histórico → 9 "
        "(estava 5).  5. Sa = S0/UA² com S0 = 1367 e a distância Terra–Sol do dia "
        "(era 1361 fixo); Alg1 da dir reprova abaixo de −4 (era −2); rh = 0 reprova.  "
        "6. temp: Alg2 compara com a última leitura válida na hora anterior (|Δ| ≥ 5 °C; "
        "antes pico contra as duas vizinhas); Alg3 avaliado com ≥ 3 h de leituras na "
        "janela de 12 h.  "
        "Cada slide de análise aparece duas vezes, "
        "ANTES e DEPOIS, ambos recalculados sobre todos os registros com código de "
        "referência (o original usava só os registros divergentes). Uma variável só "
        "diverge onde tem referência; percentuais sobre os registros com referência."
    )
    rc = page.insert_textbox(pymupdf.Rect(36, 58, 684, 148), txt, fontname="dv", fontsize=7.6)
    assert rc >= 0, f"summary text overflows by {-rc:.0f} pt"
    hdr = ["Estação", "registros"] + [v.replace("_avg", "") for v in VARS]
    rows = [hdr]
    for stem in STATIONS:
        b, a = before[stem], after[stem]
        rows.append([stem, f"{a['n']}"] + [f"{b[v]} → {a[v]}" for v in VARS])
    x0, y0, rh = 36, 150, 22
    widths = [68, 84] + [70] * len(VARS)
    for ri, row in enumerate(rows):
        x = x0
        for w, cell in zip(widths, row):
            rect = pymupdf.Rect(x, y0 + ri * rh, x + w, y0 + (ri + 1) * rh)
            page.draw_rect(
                rect,
                color=(0.75, 0.75, 0.75),
                width=0.5,
                fill=(0.643, 0.761, 0.957) if ri == 0 else None,
            )
            page.insert_textbox(
                rect + (2, 6, -2, 0),
                cell,
                fontname="dvb" if ri == 0 else "dv",
                fontsize=7.5,
                align=pymupdf.TEXT_ALIGN_CENTER,
            )
            x += w
    page.insert_textbox(
        pymupdf.Rect(36, y0 + len(rows) * rh + 8, 684, 380),
        "Registros com código diferente entre ref e our (antes → depois), "
        "com referência presente para a variável.",
        fontname="dv",
        fontsize=8,
        color=(0.3, 0.3, 0.3),
    )


# Console screenshots of the original (slides 5 and 10): left out of the deck.
CONSOLE_PAGES = {4, 9}


def _title_page(out: pymupdf.Document, title: str) -> pymupdf.Page:
    page = out.new_page(width=720, height=405)
    page.draw_rect(
        pymupdf.Rect(30, 20, 690, 52), color=(0.4, 0.4, 0.4), fill=(0.643, 0.761, 0.957), width=0.6
    )
    page.insert_font(fontname="dv", fontfile=SANS)
    page.insert_font(fontname="dvb", fontfile=SANS_B)
    page.insert_textbox(
        pymupdf.Rect(30, 28, 690, 56),
        title,
        fontname="dvb",
        fontsize=16,
        align=pymupdf.TEXT_ALIGN_CENTER,
    )
    return page


def _banner_page(out: pymupdf.Document, png: str, label: str) -> None:
    """Add a slide like the station ones: full-width figure + blue label bottom-left."""
    page = out.new_page(width=720, height=405)
    page.insert_image(pymupdf.Rect(12, 12, 707.8, 359.9), filename=png)
    page.draw_rect(pymupdf.Rect(0, 371.9, 207.1, 399.0), color=None, fill=(0.643, 0.761, 0.957))
    page.insert_font(fontname="dvb", fontfile=SANS_B)
    page.insert_text((6.75, 391), label, fontname="dvb", fontsize=12)


def section_pages(out: pymupdf.Document, cells: pd.DataFrame, figs: list[str]) -> None:
    """Add the closing section: blank separator, table, reasons, then one figure per slide."""
    out.new_page(width=720, height=405)
    page = _title_page(out, f"{SEC_TITLE} (DEPOIS)")
    n = (
        cells.groupby(["reason", "stem"])
        .size()
        .unstack(fill_value=0)
        .reindex(index=list(REASONS), columns=STATIONS, fill_value=0)
    )
    pats = cells.groupby("reason")["var"].agg(
        lambda vs: ", ".join(sorted({v.replace("_avg", "") for v in vs}))
    )
    hdr = ["", "Motivo", "var"] + [st[:3] for st in STATIONS] + ["total", "ação"]
    rows = [hdr] + [
        [
            k,
            REASONS[k][0],
            pats.get(k, ""),
            *[f"{n.at[k, st]:,}".replace(",", ".") for st in STATIONS],
            f"{n.loc[k].sum():,}".replace(",", "."),
            REASONS[k][1],
        ]
        for k in n.index
    ]
    rows.append(
        [
            "",
            "Total",
            "",
            *[f"{n[st].sum():,}".replace(",", ".") for st in STATIONS],
            f"{n.values.sum():,}".replace(",", "."),
            "",
        ]
    )
    widths = [22, 238, 50, 46, 46, 46, 46, 50, 104]
    x0, y0, rh = 36, 62, 19
    for ri, row in enumerate(rows):
        x = x0
        bold = ri == 0 or ri == len(rows) - 1
        for ci, (w, cell) in enumerate(zip(widths, row)):
            rect = pymupdf.Rect(x, y0 + ri * rh, x + w, y0 + (ri + 1) * rh)
            page.draw_rect(
                rect,
                color=(0.75, 0.75, 0.75),
                width=0.5,
                fill=(0.643, 0.761, 0.957) if ri == 0 else None,
            )
            page.insert_textbox(
                rect + (3, 6, -2, 0),
                cell,
                fontname="dvb" if bold else "dv",
                fontsize=6.8,
                align=pymupdf.TEXT_ALIGN_LEFT if ci == 1 else pymupdf.TEXT_ALIGN_CENTER,
            )
            x += w
    page.insert_textbox(
        pymupdf.Rect(36, y0 + len(rows) * rh + 4, 684, 400),
        "Registros com código diferente entre ref e our depois das correções, "
        "com referência presente para a variável. Lista por padrão em "
        "reports/divergencias_motivos.csv.",
        fontname="dv",
        fontsize=7.5,
        color=(0.3, 0.3, 0.3),
    )
    page = _title_page(out, "Motivos")
    y = 62
    for k, txt in REASON_TEXT.items():
        page.insert_textbox(pymupdf.Rect(36, y, 80, y + 26), k, fontname="dvb", fontsize=7.5)
        page.insert_textbox(pymupdf.Rect(66, y, 684, y + 26), txt, fontname="dv", fontsize=7.5)
        y += 23 if len(txt) > 150 else 22 if len(txt) > 0 else 0
    for png in figs:
        _banner_page(out, png, SEC_TITLE)


# Palmas slides 38 and 39 of the original carry stale copies of the confusion
# matrices stacked under the McNemar and transition charts. They are rebuilt from
# the matching (clean) Brasília slides with Palmas' figures and label.
PMA_FROM_BRB = {37: (13, "mcnemar"), 38: (14, "trans")}


def clean_pma_page(src: pymupdf.Document, src_pi: int, png: str) -> pymupdf.Document:
    """One-page doc: Brasília slide src_pi with its chart swapped for png."""
    tmp = pymupdf.open()
    tmp.insert_pdf(src, from_page=src_pi, to_page=src_pi)  # own copies of the objects
    page = tmp[0]
    chart = max(
        page.get_image_info(xrefs=True),
        key=lambda i: (
            i["bbox"][1] >= 0 and i["bbox"][0] >= 0 and pymupdf.Rect(i["bbox"]).get_area()
        ),
    )
    page.replace_image(chart["xref"], filename=png)
    for r in page.search_for("Brasília - DF"):
        page.add_redact_annot(r + (-1, -1, 1, 1), fill=(0.643, 0.761, 0.957))
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE
    )
    page.insert_font(fontname="dvb", fontfile=SANS_B)
    page.insert_text((6.75, 392.5), "Palmas - TO", fontname="dvb", fontsize=12.5)
    return tmp


def assemble(
    figs_b: dict[str, Any],
    figs_a: dict[str, Any],
    sum_b: dict[str, dict[str, int]],
    sum_a: dict[str, dict[str, int]],
    sec: tuple[pd.DataFrame, list[str]] | None = None,
) -> tuple[str, int]:
    """Build the deck from the original PDF; return its path and page count."""
    orig = pymupdf.open(ORIG_PDF)
    slots = image_slots(orig)

    def with_figs(figs: dict[str, Any]) -> pymupdf.Document:
        doc = pymupdf.open(ORIG_PDF)
        done = set()
        for pi, items in slots.items():
            for xref, key in items:
                if xref in done:
                    continue
                if isinstance(key, str):
                    png = figs["intro"][key]
                else:
                    stem, k = key
                    png = figs[stem]["matrix"][k[1]] if isinstance(k, tuple) else figs[stem][k]
                doc[pi].replace_image(xref, filename=png)
                done.add(xref)
        return doc

    before, after = with_figs(figs_b), with_figs(figs_a)
    out = pymupdf.open()
    banner_pages = {p for pages in STATION_PAGES.values() for p in pages}
    for pi in range(orig.page_count):
        if pi in CONSOLE_PAGES:
            continue
        if pi == 3:
            summary_page(out, sum_b, sum_a)
        if pi in PMA_FROM_BRB:
            src_pi, key = PMA_FROM_BRB[pi]
            for figs, label in ((figs_b, "ANTES"), (figs_a, "DEPOIS")):
                out.insert_pdf(clean_pma_page(orig, src_pi, figs["PMA1512ED"][key]))
                tag(out[-1], label, True)
        elif pi in slots:
            out.insert_pdf(before, from_page=pi, to_page=pi)
            tag(out[-1], "ANTES", pi in banner_pages)
            out.insert_pdf(after, from_page=pi, to_page=pi)
            tag(out[-1], "DEPOIS", pi in banner_pages)
        else:
            out.insert_pdf(orig, from_page=pi, to_page=pi)
    if sec:
        section_pages(out, *sec)
    out.set_metadata({"title": "Analise_001 — antes x depois das correções"})
    out.save(OUT_PDF, garbage=4, deflate=True)
    return OUT_PDF, out.page_count


def main() -> None:
    """Build the deck, then refresh the per-station reports and divergences."""
    args = sys.argv[1:]
    cache = args[args.index("--cache") + 1] if "--cache" in args else None
    figs_b, sum_b = build_figures("before", cache)
    figs_a, sum_a = build_figures("after", cache)
    sec = section_figures(cache)
    path, n = assemble(figs_b, figs_a, sum_b, sum_a, sec)
    print(f"Deck → {path} ({n} páginas)")

    # Refresh per-row divergences (divergences_{STEM}.csv) and per-station reports
    # for every station folder with the current validator, so they never lag the deck.
    print("\nAtualizando divergences_{STEM}.csv (batch_qualify)...")
    bq.main()


if __name__ == "__main__":
    main()
