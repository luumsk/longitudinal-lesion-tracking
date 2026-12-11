#!/usr/bin/env bash
# Track MS lesions across timepoints (connected components matched between timepoints).
#
# Usage:
#   ./ms_lesion/run_tracking.sh                          # default folders below
#   ./ms_lesion/run_tracking.sh -- --connectivity 6      # options for lesion_tracking.py
#
# DATA_ROOT and OUTPUT_DIR can be set in the environment; the defaults are below.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$HERE")"

DATA_ROOT="${DATA_ROOT:-/Volumes/BACH2TB/Datasets/MSLesSeg/27919209/MSLesSeg Dataset/train}"
OUTPUT_DIR="${OUTPUT_DIR:-$REPO/output/lesion_tracking}"

[[ "${1:-}" == "--" ]] && shift

PYTHON=python3
[[ -x "$REPO/.venv/bin/python" ]] && PYTHON="$REPO/.venv/bin/python"

"$PYTHON" "$HERE/lesion_tracking.py" \
    --data-root "$DATA_ROOT" \
    --output-dir "$OUTPUT_DIR" \
    "$@"
