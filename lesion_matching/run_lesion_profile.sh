#!/usr/bin/env bash
# Track MS lesions and write the lesion profile (volume, contrast, sharpness, cluster).
#
# Usage:
#   ./lesion_matching/run_lesion_profile.sh                 # all patients
#   ./lesion_matching/run_lesion_profile.sh P13             # one patient
#   ./lesion_matching/run_lesion_profile.sh P13 P26 -- --modality T2
#
# DATA_ROOT and OUTPUT_DIR can be set in the environment; the defaults are below.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$HERE")"

DATA_ROOT="${DATA_ROOT:-/Volumes/BACH2TB/Datasets/MSLesSeg/27919209/MSLesSeg Dataset/train}"
OUTPUT_DIR="${OUTPUT_DIR:-$REPO/output/lesion_profile}"

PATIENTS=()
while [[ $# -gt 0 && "$1" != "--" ]]; do
    PATIENTS+=("$1")
    shift
done
[[ "${1:-}" == "--" ]] && shift
[[ ${#PATIENTS[@]} -eq 0 ]] && PATIENTS=(all)

PYTHON=python3
[[ -x "$REPO/.venv/bin/python" ]] && PYTHON="$REPO/.venv/bin/python"

"$PYTHON" "$HERE/lesion_profile.py" \
    --data-root "$DATA_ROOT" \
    --output-dir "$OUTPUT_DIR" \
    --patient "${PATIENTS[@]}" \
    "$@"
