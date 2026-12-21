"""
Divergence analysis (ref × our) per station-month — reproduces Analise_001.pdf.

For each ED station-month folder in data/DQC/stations/ it runs the validator
(via batch_qualify.qualify_station) and writes, under
data/DQC/reports/analise/{STEM}/:

  01_divergencias_por_variavel.png   divergent records per variable (count, %)
  02_matriz_confusao.png             per-algorithm digit confusion (glo/dir/dif, log colour)
  03_mcnemar_direcao.png             b = #(ref=9, our=2) vs c = #(ref=2, our=9) per algorithm
  04_transicoes_frequentes.png       most frequent code transitions (ref → our)
  05_divergencias_hora.png           divergences per UTC hour × variable
  06_valor_vs_azs.png                measured value × solar zenith angle, Alg1/Alg2 limits
  07_divergencias_tempo.png          divergences per day × variable

plus an aggregate report data/DQC/reports/analise/ANALISE_report.md with the
agreement C = n_iguais/n, Cohen's κ and McNemar's test per variable/algorithm.

DQC digit layout (both sides, 4-digit form): pos1=Alg4 ('0', not run) | pos2=Alg3 |
pos3=Alg2 | pos4=Alg1, i.e. Alg k is the k-th digit from the right. The reference
is normalized to 3 digits on load (0599 → 599) and re-padded here for display.

Population: by default every row where both codes exist. Analise_001.pdf computed
on divergences_{STEM}.csv instead (only rows where at least one variable diverges),
which biases C and κ downward; --somente-divergentes reproduces that exactly.

Run with the venv python:
    .venv/bin/python data/DQC/analyze_divergences.py [--somente-divergentes] [STEM ...]
"""

import glob
import math
import os
import re
import sys
from typing import Any

import matplotlib
import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from numpy.typing import ArrayLike

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import batch_qualify as bq  # noqa: E402
import compare_dqc as cdqc  # noqa: E402

OUT_ROOT = os.path.join(SCRIPT_DIR, "reports", "analise")

VARS = ["dif_avg", "dir_avg", "glo_avg", "lw_avg", "press_avg", "rh_avg", "temp_avg"]
SOLAR = ["glo_avg", "dir_avg", "dif_avg"]
ALGS = [1, 2, 3, 4]
DIGITS = ["0", "2", "5", "9"]
S0 = 1367.0  # same constant as SolarimetricValidator.add_sa_sum
STATION_NAMES = {
    "BRB": "Brasília - DF",
    "ORN": "Ourinhos - SP",
    "CGR": "Campo Grande - MS",
    "PMA": "Palmas - TO",
    "CPA": "Cachoeira Paulista - SP",
    "CAI": "Caicó - RN",
    "CBA": "Cuiabá - MT",
}


def sa(doy: ArrayLike) -> np.ndarray | float:
    """Sa = S0/UA² with UA from the day of year — same formula as add_sa_sum."""
    ua = 1 - 0.01672 * np.cos(np.radians(0.9856 * (np.asarray(doy) - 4)))
    return S0 / ua**2


# Upper limits (W/m²) as functions of (mu0, Sa) — mirrors SolarimetricValidator.
LIMITS = {
    "glo_avg": (lambda m, a: a * 1.5 * m**1.2 + 100, lambda m, a: a * 1.2 * m**1.2 + 50),
    "dir_avg": (lambda m, a: np.full_like(m, a), lambda m, a: a * 0.95 * m**0.2 + 10),
    "dif_avg": (lambda m, a: a * 0.95 * m**1.2 + 50, lambda m, a: a * 0.75 * m**1.2 + 30),
}


# ── geometry ─────────────────────────────────────────────────────────────────────
def solar_zenith(ts: pd.Series, lat: float, lon: float) -> np.ndarray:
    """Solar zenith angle (deg) — NOAA approximation, vectorized; ts in UTC."""
    ts = pd.DatetimeIndex(ts)
    doy = ts.dayofyear.values
    hour = ts.hour.values + ts.minute.values / 60.0
    g = 2 * np.pi / 365 * (doy - 1 + (hour - 12) / 24)
    decl = (
        0.006918
        - 0.399912 * np.cos(g)
        + 0.070257 * np.sin(g)
        - 0.006758 * np.cos(2 * g)
        + 0.000907 * np.sin(2 * g)
        - 0.002697 * np.cos(3 * g)
        + 0.00148 * np.sin(3 * g)
    )
    eqt = 229.18 * (
        0.000075
        + 0.001868 * np.cos(g)
        - 0.032077 * np.sin(g)
        - 0.014615 * np.cos(2 * g)
        - 0.040849 * np.sin(2 * g)
    )
    tst = hour * 60 + eqt + 4 * lon
    ha = np.radians(tst / 4 - 180)
    la = np.radians(lat)
    cosz = np.sin(la) * np.sin(decl) + np.cos(la) * np.cos(decl) * np.cos(ha)
    return np.degrees(np.arccos(np.clip(cosz, -1, 1)))


# ── code handling ────────────────────────────────────────────────────────────────
def pad4(code: object) -> str:
    """'599' → '0599'; already-4-digit codes pass through."""
    s = str(code)
    return s.rjust(4, "0") if s.isdigit() else s


def digit(code4: str, alg: int) -> str:
    """Alg k is the k-th digit from the right of the 4-digit code."""
    return code4[-alg] if len(code4) >= alg else "0"


def pair_frame(merged: pd.DataFrame, var: str) -> pd.DataFrame | None:
    """(ts, ref4, our4) for rows where both codes exist."""
    oc, rc = bq._resolve_cols(merged, f"{var}_dqc", f"{var}_dqc")
    if oc not in merged.columns or rc not in merged.columns:
        return None
    o, r = merged[oc], merged[rc]
    bad = ["nan", "<NA>", "None"]
    ok = o.notna() & r.notna() & ~o.astype(str).isin(bad) & ~r.astype(str).isin(bad)
    df = pd.DataFrame(
        {
            "ts": pd.to_datetime(merged.loc[ok, "ts"]),
            "ref": r[ok].map(pad4),
            "our": o[ok].map(pad4),
        }
    )
    df["div"] = df["ref"] != df["our"]
    return df


# ── statistics ───────────────────────────────────────────────────────────────────
def cohen_kappa(a: pd.Series, b: pd.Series) -> float:
    """Return Cohen's κ, the agreement beyond chance."""
    a, b = np.asarray(a), np.asarray(b)
    n = len(a)
    if n == 0:
        return float("nan")
    po = float((a == b).mean())
    cats = np.union1d(a, b)
    pe = sum(float((a == c).mean()) * float((b == c).mean()) for c in cats)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def pabak(a: pd.Series, b: pd.Series) -> float:
    """Prevalence- and bias-adjusted κ, (k·p_o − 1)/(k − 1).

    k is the number of observed categories. Unlike κ it stays high when one code
    dominates both sides.
    """
    a, b = np.asarray(a), np.asarray(b)
    k = len(np.union1d(a, b))
    if len(a) == 0 or k < 2:
        return float("nan") if len(a) == 0 else 1.0
    po = float((a == b).mean())
    return (k * po - 1) / (k - 1)


def mcnemar(b: int, c: int) -> float:
    """Two-sided p-value: exact binomial for b+c < 25, else χ² with continuity."""
    n = b + c
    if n == 0:
        return float("nan")
    if n < 25:
        k = min(b, c)
        p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n
        return min(1.0, p)
    chi2 = max(abs(b - c) - 1, 0) ** 2 / n
    return math.erfc(math.sqrt(chi2 / 2))


def station_metrics(pairs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return agreement, κ, PABAK and McNemar per variable and algorithm."""
    rows = []
    for var, df in pairs.items():
        row = {
            "var": var,
            "n": len(df),
            "C": float((~df["div"]).mean()) if len(df) else float("nan"),
            "kappa": cohen_kappa(df["ref"], df["our"]),
            "pabak": pabak(df["ref"], df["our"]),
        }
        for a in ALGS:
            rd = df["ref"].map(lambda s: digit(s, a))
            od = df["our"].map(lambda s: digit(s, a))
            b = int(((rd == "9") & (od == "2")).sum())
            c = int(((rd == "2") & (od == "9")).sum())
            row[f"b{a}"], row[f"c{a}"], row[f"p{a}"] = b, c, mcnemar(b, c)
            row[f"k{a}"] = cohen_kappa(rd, od)
        rows.append(row)
    return pd.DataFrame(rows)


# ── figures ──────────────────────────────────────────────────────────────────────
def _save(fig: Figure, out_dir: str, name: str) -> str:
    path = os.path.join(out_dir, name)
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.close(fig)
    return path


def fig_por_variavel(pairs: dict[str, pd.DataFrame], title: str, out_dir: str) -> str:
    """Plot the divergent records per variable."""
    vs = list(pairs)
    cnt = [int(pairs[v]["div"].sum()) for v in vs]
    pct = [100 * c / len(pairs[v]) if len(pairs[v]) else 0 for v, c in zip(vs, cnt)]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    bars = ax.bar(vs, cnt, color="#d62728")
    for bar, c, p in zip(bars, cnt, pct):
        ax.annotate(
            f"{c}\n({p:.1f}%)",
            (bar.get_x() + bar.get_width() / 2, bar.get_height()),
            ha="center",
            va="bottom",
            fontsize=8,
        )
    ax.set_ylabel("registros com código diferente")
    ax.set_title(f"Divergências ref x our por variável — {title}")
    ax.margins(y=0.15)
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    return _save(fig, out_dir, "01_divergencias_por_variavel.png")


def fig_matriz_confusao(pairs: dict[str, pd.DataFrame], title: str, out_dir: str) -> str:
    """Plot the per-algorithm digit confusion of glo, dir and dif."""
    fig, axes = plt.subplots(3, 4, figsize=(15, 11))
    for i, var in enumerate(SOLAR):
        df = pairs.get(var)
        for j, a in enumerate(ALGS):
            ax = axes[i, j]
            m = np.zeros((4, 4), dtype=int)
            if df is not None and len(df):
                rd = df["ref"].map(lambda s: digit(s, a))
                od = df["our"].map(lambda s: digit(s, a))
                ct = pd.crosstab(rd, od).reindex(index=DIGITS, columns=DIGITS, fill_value=0)
                m = ct.values
            ax.imshow(
                np.where(m > 0, m, np.nan),
                cmap="Blues",
                norm=LogNorm(vmin=1, vmax=max(m.max(), 2)),
            )
            for (r, c), v in np.ndenumerate(m):
                ax.text(
                    c,
                    r,
                    str(v),
                    ha="center",
                    va="center",
                    fontsize=7,
                    color="white" if v > 0.3 * max(m.max(), 1) else "black",
                )
            ax.set_xticks(range(4), DIGITS)
            ax.set_yticks(range(4), DIGITS)
            ax.set_xlabel("our")
            ax.set_ylabel("ref")
            ax.set_title(f"{var} — Alg. {a}", fontsize=9)
    fig.suptitle(f"Matriz de confusão dos códigos (cor em escala log) — {title}")
    fig.tight_layout()
    return _save(fig, out_dir, "02_matriz_confusao.png")


def fig_mcnemar(metrics: pd.DataFrame, title: str, out_dir: str) -> str:
    """Plot the direction of the divergences per algorithm."""
    fig, axes = plt.subplots(1, 4, figsize=(16, 4))
    x = np.arange(len(metrics))
    for ax, a in zip(axes, ALGS):
        ax.bar(
            x - 0.2,
            metrics[f"b{a}"],
            0.4,
            color="#ff7f0e",
            label="ref=9, our=2 (our mais restritivo)",
        )
        ax.bar(
            x + 0.2,
            metrics[f"c{a}"],
            0.4,
            color="#1f77b4",
            label="ref=2, our=9 (our mais permissivo)",
        )
        ax.set_xticks(x, metrics["var"], rotation=45, ha="right", fontsize=8)
        ax.set_title(f"Alg. {a}")
    axes[0].set_ylabel("nº de registros")
    axes[0].legend(fontsize=7)
    fig.suptitle(f"Direção da divergência (base do teste de McNemar) — {title}")
    fig.tight_layout()
    return _save(fig, out_dir, "03_mcnemar_direcao.png")


def fig_transicoes(
    pairs: dict[str, pd.DataFrame], title: str, out_dir: str, top: int = 15
) -> tuple[str, pd.Series]:
    """Plot the most frequent code transitions; return the path and their counts."""
    t = pd.concat(
        [
            (var + ":  " + df.loc[df["div"], "ref"] + " → " + df.loc[df["div"], "our"])
            for var, df in pairs.items()
        ]
    )
    vc = t.value_counts().head(top)[::-1]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.barh(vc.index, vc.values, color="#9467bd")
    ax.set_xlabel("registros")
    ax.set_title(f"Transições de código mais frequentes (ref → our) — {title}")
    return _save(fig, out_dir, "04_transicoes_frequentes.png"), vc[::-1]


def fig_hora(pairs: dict[str, pd.DataFrame], title: str, out_dir: str) -> str:
    """Plot the divergences per UTC hour and variable."""
    mat = pd.DataFrame(0, index=list(pairs), columns=range(24))
    for var, df in pairs.items():
        h = df.loc[df["div"], "ts"].dt.hour.value_counts()
        mat.loc[var, h.index] = h.values
    fig, ax = plt.subplots(figsize=(12, 3.8))
    im = ax.imshow(mat.values, aspect="auto", cmap="Reds")
    ax.set_xticks(range(24))
    ax.set_yticks(range(len(mat)), mat.index)
    ax.set_xlabel("hora do dia (UTC)")
    ax.set_title(f"Divergências por hora e variável — {title}")
    fig.colorbar(im, ax=ax, label="registros")
    return _save(fig, out_dir, "05_divergencias_hora.png")


def fig_azs(
    merged: pd.DataFrame, pairs: dict[str, pd.DataFrame], zen: np.ndarray, title: str, out_dir: str
) -> str:
    """Plot the measured values against the zenith angle, with the Alg1/Alg2 limits."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.5))
    ts = pd.to_datetime(merged["ts"])
    zgrid = np.linspace(0, 90, 181)
    # Sa varies by up to ~2% within a month; the curves use the mid-month value.
    sa_mid = float(sa(np.median(pd.DatetimeIndex(ts).dayofyear)))
    mgrid = np.cos(np.radians(zgrid))
    for ax, var in zip(axes, SOLAR):
        df = pairs.get(var)
        if df is None or var not in merged.columns:
            ax.set_title(f"{var} (sem dados)")
            continue
        val = pd.Series(pd.to_numeric(merged[var], errors="coerce").values, index=ts)
        z = pd.Series(zen, index=ts)
        d = df.set_index("ts")
        v, zz = val.reindex(d.index), z.reindex(d.index)
        eq = ~d["div"]
        ax.scatter(zz[eq], v[eq], s=3, c="lightgray", label="ref = our", rasterized=True)
        ax.scatter(zz[~eq], v[~eq], s=5, c="#d62728", label="ref ≠ our", rasterized=True)
        l1, l2 = LIMITS[var]
        ax.plot(zgrid, l1(mgrid, sa_mid), "k--", lw=1, label="limite Alg. 1 (máx.)")
        ax.plot(zgrid, l2(mgrid, sa_mid), "b-", lw=1, label="limite Alg. 2 (máx.)")
        ax.set_xlabel("AZS — ângulo zenital solar (graus)")
        ax.set_ylabel("W/m²")
        ax.set_title(var)
    axes[0].legend(fontsize=7)
    fig.suptitle(
        f"Valor medido x AZS: onde caem as divergências "
        f"(Sa = {S0:.0f}/UA² = {sa_mid:.0f} no meio do mês) — {title}"
    )
    fig.tight_layout()
    return _save(fig, out_dir, "06_valor_vs_azs.png")


def fig_tempo(pairs: dict[str, pd.DataFrame], title: str, out_dir: str) -> str:
    """Plot the divergences per day and variable."""
    fig, ax = plt.subplots(figsize=(12, 4))
    for var, df in pairs.items():
        s = df.loc[df["div"]].set_index("ts")["div"].resample("D").sum()
        ax.plot(s.index, s.values, marker="o", ms=3, label=var)
    ax.set_ylabel("divergências por dia")
    ax.set_title(f"Divergências ao longo do tempo — {title}")
    ax.legend(fontsize=7, ncol=4)
    fig.autofmt_xdate()
    return _save(fig, out_dir, "07_divergencias_tempo.png")


# ── orchestration ────────────────────────────────────────────────────────────────
def analyze(folder: str, only_div: bool = False) -> dict[str, Any]:
    """Compute the metrics and figures of one station-month."""
    stem = os.path.basename(folder)
    acronym, year, month, _ = bq.parse_stem(stem)
    res = bq.qualify_station(folder)
    merged = res["merged"]
    out_dir = os.path.join(OUT_ROOT, stem)
    os.makedirs(out_dir, exist_ok=True)

    pairs = {}
    for var in VARS:
        df = pair_frame(merged, var)
        if df is not None and len(df):
            pairs[var] = df
    if only_div:
        any_div = pd.concat([df.loc[df["div"], "ts"] for df in pairs.values()]).unique()
        pairs = {v: df[df["ts"].isin(any_div)] for v, df in pairs.items()}

    st = pd.read_csv(cdqc.STATIONS_CSV)
    srow = st[st["station"].str.upper() == acronym].iloc[0]
    zen = solar_zenith(
        pd.to_datetime(merged["ts"]), float(srow["latitude"]), float(srow["longitude"])
    )

    name = STATION_NAMES.get(acronym, acronym)
    title = f"{stem} ({name}, {bq.MONTHS[month][:3]} {year})"
    metrics = station_metrics(pairs)

    fig_por_variavel(pairs, title, out_dir)
    fig_matriz_confusao(pairs, title, out_dir)
    fig_mcnemar(metrics, title, out_dir)
    _, top = fig_transicoes(pairs, title, out_dir)
    fig_hora(pairs, title, out_dir)
    fig_azs(merged, pairs, zen, title, out_dir)
    fig_tempo(pairs, title, out_dir)

    return {
        "stem": stem,
        "acronym": acronym,
        "name": name,
        "year": year,
        "month": month,
        "rows": len(merged),
        "metrics": metrics,
        "top": top,
    }


def _f(x: float, nd: int = 3) -> str:
    return "—" if x != x else f"{x:.{nd}f}"


def _p(x: float) -> str:
    return "—" if x != x else ("<0.001" if x < 0.001 else f"{x:.3f}")


def write_report(results: list[dict[str, Any]], only_div: bool = False) -> str:
    """Write ANALISE_report.md; return its path."""
    lines = []
    add = lines.append
    add("# Análise de divergências ref × our — DQC SONDA\n")
    add(
        "Reproduz a análise de `Analise_001.pdf` para todas as estações ED em "
        "`data/DQC/stations/`, usando a versão atual do validador. Figuras por estação em "
        f"`reports/{os.path.basename(OUT_ROOT)}/{{STEM}}/`.\n"
    )
    add(
        "**Métricas.** Concordância $C = n_{iguais}/n$ (código completo); κ de Cohen "
        "(código completo e por dígito); McNemar por dígito de algoritmo, com "
        "$b = \\#(ref=9, our=2)$ (our mais restritivo) e $c = \\#(ref=2, our=9)$ "
        "(our mais permissivo), $H_0: b = c$. Alg. 4 não é executado em nenhum dos lados "
        "(dígito `0`).\n"
    )
    add(
        "**Leitura das métricas.**\n\n"
        "- κ baixo com C alto (marcado com †: C ≥ 90% e κ < 0,40) é o *paradoxo da "
        "prevalência*: quando quase todos os registros têm o mesmo código dos dois lados, "
        "a concordância esperada $p_e$ fica perto de 1 e κ desaba mesmo com poucas "
        "divergências. Nesses casos leia o PABAK $= (k\\,p_o - 1)/(k - 1)$, que remove o "
        "efeito de prevalência.\n"
        "- O teste de McNemar supõe registros independentes. Séries de 1 minuto são "
        "fortemente autocorrelacionadas (um evento de nuvem gera dezenas de registros "
        "divergentes seguidos), então os p-valores são otimistas: use-os para a *direção* "
        "da divergência (b vs c), não como evidência estatística forte.\n"
    )
    add(
        "**População:** "
        + (
            "apenas registros com ao menos uma variável divergente "
            "(como em `Analise_001.pdf`) — C e κ ficam enviesados para baixo."
            if only_div
            else "todos os registros com código válido nos dois lados. `Analise_001.pdf` usou só "
            "as linhas de `divergences_{STEM}.csv`; para reproduzir, rode com "
            "`--somente-divergentes`."
        )
        + "\n"
    )

    add("## Resumo — concordância C por estação × variável\n")
    add("| Estação | Período | " + " | ".join(VARS) + " |")
    add("|---|---|" + "---:|" * len(VARS))
    for r in results:
        m = r["metrics"].set_index("var")
        cells = [f"{100 * m.loc[v, 'C']:.1f}%" if v in m.index else "n/a" for v in VARS]
        add(
            f"| {r['acronym']} | {bq.MONTHS[r['month']][:3]} {r['year']} | "
            + " | ".join(cells)
            + " |"
        )
    add("")

    for r in results:
        add(f"## {r['stem']} — {r['name']}, {bq.MONTHS[r['month']]} {r['year']}\n")
        add(
            f"Registros: {r['rows']:,}. "
            f"Figuras: `reports/{os.path.basename(OUT_ROOT)}/{r['stem']}/`.\n"
        )
        add(
            "| Variável | n | C | κ | PABAK | κ Alg1 | κ Alg2 | κ Alg3 "
            "| b/c Alg1 (p) | b/c Alg2 (p) | b/c Alg3 (p) |"
        )
        add("|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|")
        for _, m in r["metrics"].iterrows():
            mc = [f"{m[f'b{a}']}/{m[f'c{a}']} ({_p(m[f'p{a}'])})" for a in (1, 2, 3)]
            dag = " †" if m["C"] >= 0.9 and m["kappa"] < 0.4 else ""
            add(
                f"| `{m['var']}` | {m['n']:,} | {100 * m['C']:.1f}% | {_f(m['kappa'])}{dag} | "
                f"{_f(m['pabak'])} | "
                f"{_f(m['k1'])} | {_f(m['k2'])} | {_f(m['k3'])} | " + " | ".join(mc) + " |"
            )
        add("")
        add("Transições mais frequentes (ref → our):\n")
        for t, c in r["top"].head(8).items():
            add(f"- `{t}` — {c:,}")
        add("")

    out = os.path.join(OUT_ROOT, "ANALISE_report.md")
    with open(out, "w") as f:
        f.write("\n".join(lines))
    return out


def main() -> None:
    """Analyse the stations given on the command line (default: all)."""
    args = sys.argv[1:]
    only_div = "--somente-divergentes" in args
    wanted = {a for a in args if not a.startswith("--")}
    if only_div:  # keep the PDF-style run apart from the default one
        global OUT_ROOT
        OUT_ROOT = OUT_ROOT + "_somente_divergentes"
    folders = sorted(f for f in glob.glob(os.path.join(bq.STATIONS_DIR, "*")) if os.path.isdir(f))
    folders = [
        f
        for f in folders
        if re.match(r"[A-Z]+\d{4}ED$", os.path.basename(f))
        and (not wanted or os.path.basename(f) in wanted)
    ]
    results = []
    for folder in folders:
        print(f"→ {os.path.basename(folder)} ...", flush=True)
        r = analyze(folder, only_div)
        results.append(r)
    print(f"\nRelatório → {write_report(results, only_div)}")


if __name__ == "__main__":
    main()
