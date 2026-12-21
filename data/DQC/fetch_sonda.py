r"""Download and extract monthly SONDA archives from the INPE/CPTEC data tree.

Each monthly archive is a `.7z` that bundles BOTH the raw ED csv and
its quality-controlled `_DQC` csv:

    {STATION}{YY}{MM}ED.csv        raw solarimetric/meteo data (validator input)
    {STATION}{YY}{MM}ED_DQC.csv    reference DQC output (comparison target)

URL pattern (predictable — no form/session needed):

    {BASE_URL}/{STATION}/{YYYY}/{STATION}{YY}{MM}ED.7z

BASE_URL defaults to the historical CPTEC path. The public tree has moved/gone
behind registration since 2018, so point `--base-url` (or the SONDA_BASE_URL env
var) at a reachable mirror when running. Use `--dry-run` to print the URLs
without fetching.

Examples (from project root):
    python data/DQC/fetch_sonda.py --station CPA --year 2018 --months 8
    python data/DQC/fetch_sonda.py --station CPA --year 2018 --months 8-12
    python data/DQC/fetch_sonda.py --station CPA --year 2018 --months all \
        --base-url https://my-mirror/sonda/ambientais
"""

import argparse
import os
import sys
import tempfile
from collections.abc import Iterable
from typing import Any

import py7zr
import requests

# Historical CPTEC path. Kept as the default so the URL pattern is documented in
# one place; override with --base-url / SONDA_BASE_URL for a live source.
DEFAULT_BASE_URL = os.environ.get(
    "SONDA_BASE_URL",
    "https://ftp.cptec.inpe.br/labren/sonda/dados/ambientais",
)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = SCRIPT_DIR  # data/DQC/

TIMEOUT = 60  # seconds per request
CHUNK = 1 << 16  # 64 KiB streaming chunks


# ── month parsing ──────────────────────────────────────────────────────────────
def parse_months(spec: str) -> list[int]:
    """'8' -> [8]; '8,10,12' -> [8,10,12]; '8-12' -> [8..12]; 'all' -> [1..12]."""
    spec = spec.strip().lower()
    if spec == "all":
        return list(range(1, 13))
    months = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            lo, hi = (int(x) for x in part.split("-", 1))
            months.extend(range(lo, hi + 1))
        elif part:
            months.append(int(part))
    bad = [m for m in months if not 1 <= m <= 12]
    if bad:
        raise ValueError(f"month out of range 1..12: {bad}")
    return sorted(dict.fromkeys(months))  # dedup, keep order


# ── URL / filename helpers ─────────────────────────────────────────────────────
def archive_name(station: str, year: int, month: int) -> str:
    """Return the .7z name of one station-month."""
    return f"{station}{year % 100:02d}{month:02d}ED.7z"


def build_url(base_url: str, station: str, year: int, month: int) -> str:
    """Return the download URL of one station-month."""
    return f"{base_url.rstrip('/')}/{station}/{year}/{archive_name(station, year, month)}"


def expected_csvs(station: str, year: int, month: int) -> tuple[str, str]:
    """Return the names of the ED csv and of its _DQC reference."""
    stem = f"{station}{year % 100:02d}{month:02d}ED"
    return f"{stem}.csv", f"{stem}_DQC.csv"


# ── download + extract ─────────────────────────────────────────────────────────
def extract_7z(archive_path: str, out_dir: str) -> list[str]:
    """Extract all members of `archive_path` into `out_dir` (flattened).

    Returns the list of top-level basenames written.
    """
    with py7zr.SevenZipFile(archive_path, mode="r") as z:
        names = z.getnames()
        z.extractall(path=out_dir)
    # Flatten: if the archive nested files under a folder, move CSVs up to out_dir.
    written, nested_dirs = [], set()
    for name in names:
        src = os.path.join(out_dir, name)
        if os.path.isdir(src):
            nested_dirs.add(src)
            continue
        if os.sep in name:
            nested_dirs.add(os.path.join(out_dir, name.split(os.sep, 1)[0]))
        base = os.path.basename(name)
        dst = os.path.join(out_dir, base)
        if os.path.abspath(src) != os.path.abspath(dst) and os.path.exists(src):
            os.replace(src, dst)
        written.append(base)
    # Remove the now-empty folders the archive created (deepest first).
    for d in sorted(nested_dirs, key=len, reverse=True):
        if os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)
    return written


def fetch_month(
    station: str,
    year: int,
    month: int,
    base_url: str,
    out_dir: str,
    force: bool = False,
    keep_archive: bool = False,
    dry_run: bool = False,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Fetch + extract one month. Returns a status dict."""
    url = build_url(base_url, station, year, month)
    ed_csv, dqc_csv = expected_csvs(station, year, month)
    ed_path = os.path.join(out_dir, ed_csv)
    dqc_path = os.path.join(out_dir, dqc_csv)
    tag = f"{station} {year}-{month:02d}"

    if dry_run:
        return {"tag": tag, "url": url, "status": "dry-run"}

    if not force and os.path.exists(ed_path) and os.path.exists(dqc_path):
        return {
            "tag": tag,
            "url": url,
            "status": "skip (already present)",
            "files": [ed_csv, dqc_csv],
        }

    os.makedirs(out_dir, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(suffix=".7z", delete=False, dir=out_dir).name
    get = (session or requests).get
    try:
        with get(url, stream=True, timeout=TIMEOUT) as r:
            r.raise_for_status()
            ctype = r.headers.get("Content-Type", "")
            if "text/html" in ctype:
                raise RuntimeError(
                    f"expected an archive but got HTML (Content-Type: {ctype}); "
                    f"the file is probably missing or the base URL is wrong"
                )
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(CHUNK):
                    f.write(chunk)
        written = extract_7z(tmp, out_dir)
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else "?"
        return {"tag": tag, "url": url, "status": f"HTTP {code}", "error": str(e)}
    except Exception as e:  # network, archive, etc.
        return {"tag": tag, "url": url, "status": "error", "error": f"{type(e).__name__}: {e}"}
    finally:
        if keep_archive:
            os.replace(tmp, os.path.join(out_dir, archive_name(station, year, month)))
        elif os.path.exists(tmp):
            os.remove(tmp)

    have_ed = os.path.exists(ed_path)
    have_dqc = os.path.exists(dqc_path)
    if have_ed and have_dqc:
        status = "ok"
    elif have_ed:
        # Not "ok": without the _DQC reference there is nothing to compare, so the
        # CLI must exit non-zero (run_month.sh stops here instead of failing later).
        status = "partial (ED only — no _DQC in archive)"
    else:
        status = f"extracted but expected csv missing (got: {written})"
    return {
        "tag": tag,
        "url": url,
        "status": status,
        "files": [n for n, ok in [(ed_csv, have_ed), (dqc_csv, have_dqc)] if ok],
    }


def download_station(
    station: str,
    years: int | Iterable[int],
    base_url: str = DEFAULT_BASE_URL,
    out_root: str | None = None,
    months: str = "all",
    force: bool = False,
    keep_archive: bool = False,
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    """Download all months for a station into ``out_root/{STEM}/``.

    One folder per station-month (STEM = {STATION}{YY}{MM}ED, e.g. BRB1801ED) — the layout
    batch_qualify.py, analyze_divergences.py and build_antes_depois.py read.

    Reuses a single HTTP session across every request so the underlying TCP
    connection is kept alive for the duration of the download.

    Args:
        station:  station acronym (e.g. "CPA").
        years:    int or iterable of ints (e.g. 2018 or [2015, 2016, 2018]).
        base_url: data-tree root (default SONDA_BASE_URL / DEFAULT_BASE_URL).
        out_root: parent directory; one {STEM} folder per month inside it.
                  Defaults to data/DQC/stations/.
        months:   month spec passed to parse_months — '8', '8-12', 'all', etc.
        force:    re-download even if CSVs already exist.
        keep_archive: keep .7z archives after extraction.
        dry_run:  print URLs without downloading.

    Returns:
        list of status dicts (one per station-year-month).
    """
    if out_root is None:
        out_root = os.path.join(SCRIPT_DIR, "stations")

    station = station.upper()

    if isinstance(years, int):
        years = [years]

    month_list = parse_months(months)

    results = []
    with requests.Session() as session:
        for year in years:
            for month in month_list:
                out_dir = os.path.join(out_root, f"{station}{year % 100:02d}{month:02d}ED")
                r = fetch_month(
                    station,
                    year,
                    month,
                    base_url,
                    out_dir,
                    force=force,
                    keep_archive=keep_archive,
                    dry_run=dry_run,
                    session=session,
                )
                print(f"  {r['tag']:<14} {r['status']}")
                if "error" in r:
                    print(f"               {r['url']}\n               {r['error']}")
                results.append(r)

    return results


# ── CLI ─────────────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    """Run the command line; return the exit status."""
    p = argparse.ArgumentParser(description="Download + extract SONDA monthly ED/DQC archives.")
    p.add_argument("--station", required=True, help="station acronym, e.g. CPA")
    p.add_argument("--year", type=int, required=True, help="4-digit year, e.g. 2018")
    p.add_argument(
        "--months", default="all", help="month spec: '8', '8,10', '8-12', or 'all' (default)"
    )
    p.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"data tree base (default env SONDA_BASE_URL or {DEFAULT_BASE_URL})",
    )
    p.add_argument("--out", default=DEFAULT_OUT, help=f"output dir (default {DEFAULT_OUT})")
    p.add_argument("--force", action="store_true", help="re-download even if csvs exist")
    p.add_argument("--keep-archive", action="store_true", help="keep the .7z after extract")
    p.add_argument("--dry-run", action="store_true", help="print URLs, do not download")
    args = p.parse_args(argv)

    try:
        months = parse_months(args.months)
    except ValueError as e:
        p.error(str(e))

    station = args.station.upper()
    print(f"Station {station}  year {args.year}  months {months}")
    print(f"Base URL: {args.base_url}")
    print(f"Output:   {args.out}\n")

    results = [
        fetch_month(
            station,
            args.year,
            m,
            args.base_url,
            args.out,
            force=args.force,
            keep_archive=args.keep_archive,
            dry_run=args.dry_run,
        )
        for m in months
    ]

    print(f"{'month':<14} {'status':<40} files")
    print("-" * 78)
    for r in results:
        files = ", ".join(r.get("files", [])) or ""
        print(f"{r['tag']:<14} {r['status']:<40} {files}")
        if args.dry_run:
            print(f"               {r['url']}")
        elif "error" in r:
            print(f"               {r['url']}\n               {r['error']}")

    ok = sum(1 for r in results if r["status"].startswith(("ok", "skip")))
    print(f"\n{ok}/{len(results)} month(s) available.")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
