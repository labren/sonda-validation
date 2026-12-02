#!/usr/bin/env bash
#
# run_month.sh — fetch + compare + export divergences for one SONDA station-month.
#
# Chains the three steps of the DQC convergence pipeline:
#   1. fetch_sonda.py        download + extract the .7z (ED input + _DQC reference)
#   2. compare_dqc.py        overall match % per variable
#   3. export_divergences.py per-row divergences -> divergences_{STA}{YY}{MM}.csv
#
# Usage:
#   data/DQC/run_month.sh STATION YEAR MONTH [BASE_URL]
#
# Examples:
#   data/DQC/run_month.sh CPA 2018 8
#   data/DQC/run_month.sh CPA 2018 8 https://my-mirror/sonda/ambientais
#   SONDA_BASE_URL=https://my-mirror/... data/DQC/run_month.sh CPA 2018 8
#
# The default source (historical CPTEC FTP) is offline, so pass BASE_URL (or set
# SONDA_BASE_URL) to a reachable mirror. If the month's csvs already exist locally,
# the fetch step is skipped and steps 2-3 run against them.
set -euo pipefail

if [[ $# -lt 3 || $# -gt 4 ]]; then
    echo "usage: $0 STATION YEAR MONTH [BASE_URL]" >&2
    exit 2
fi

STATION="$1"; YEAR="$2"; MONTH="$3"; BASE_URL="${4:-${SONDA_BASE_URL:-}}"

# Resolve paths relative to this script so it runs from anywhere.
DQC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$DQC_DIR/../.." && pwd)"

# Use the venv interpreter directly: `activate` on this host resolves to a
# different python that lacks the deps.
PY="$PROJECT_DIR/.venv/bin/python"
[[ -x "$PY" ]] || PY="python3"

base_args=()
[[ -n "$BASE_URL" ]] && base_args=(--base-url "$BASE_URL")

echo "==> [1/3] fetch  $STATION $YEAR-$(printf '%02d' "$MONTH")"
"$PY" "$DQC_DIR/fetch_sonda.py" --station "$STATION" --year "$YEAR" \
      --months "$MONTH" "${base_args[@]}"

echo; echo "==> [2/3] compare (match %)"
"$PY" "$DQC_DIR/compare_dqc.py" --station "$STATION" --year "$YEAR" --month "$MONTH"

echo; echo "==> [3/3] export divergences"
"$PY" "$DQC_DIR/export_divergences.py" --station "$STATION" --year "$YEAR" --month "$MONTH"

echo; echo "Done. Divergences: $DQC_DIR/divergences_${STATION^^}$(printf '%02d%02d' $((YEAR % 100)) "$MONTH").csv"
