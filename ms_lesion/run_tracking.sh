#!/usr/bin/env bash
# Track MS lesions across timepoints (connected components matched between timepoints),
# then plot which lesions grow, shrink, stay stable or disappear.
#
# Usage:
#   ./ms_lesion/run_tracking.sh                          # default folders below
#   ./ms_lesion/run_tracking.sh -- --connectivity 6      # options for lesion_tracking.py
#   PLOTS=overview ./ms_lesion/run_tracking.sh           # only the overview per patient (faster)
#   PLOTS=none ./ms_lesion/run_tracking.sh               # no plots
#
# DATA_ROOT, OUTPUT_DIR and PLOTS (all, overview, none) can be set in the environment; the defaults are below.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$HERE")"

DATA_ROOT="${DATA_ROOT:-/Volumes/BACH2TB/Datasets/MSLesSeg/27919209/MSLesSeg Dataset/train}"
OUTPUT_DIR="${OUTPUT_DIR:-$REPO/output/lesion_tracking}"
PLOTS="${PLOTS:-all}"

[[ "${1:-}" == "--" ]] && shift

PYTHON=python3
[[ -x "$REPO/.venv/bin/python" ]] && PYTHON="$REPO/.venv/bin/python"

"$PYTHON" "$HERE/lesion_tracking.py" \
    --data-root "$DATA_ROOT" \
    --output-dir "$OUTPUT_DIR" \
    "$@"

case "$PLOTS" in
    all)      "$PYTHON" "$HERE/plot_lesion_tracks.py" --tracking-dir "$OUTPUT_DIR" --data-root "$DATA_ROOT"
              "$PYTHON" "$HERE/plot_lesion_volume.py" --tracking-dir "$OUTPUT_DIR" --data-root "$DATA_ROOT" ;;
    overview) "$PYTHON" "$HERE/plot_lesion_volume.py" --tracking-dir "$OUTPUT_DIR" --overview-only ;;
    none)     ;;
    *)        echo "PLOTS must be all, overview or none, not '$PLOTS'" >&2; exit 1 ;;
esac
