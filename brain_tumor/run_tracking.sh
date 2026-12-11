#!/usr/bin/env bash
# Track tumors across follow-up scans and plot their volume over time.
#
# Usage:
#   ./brain_tumor/run_tracking.sh INPUT_DIR OUTPUT_DIR [-- extra options for tumor_tracking.py]
#
# INPUT_DIR is either
#   - one patient folder holding the dated masks (tumor_2021-04.nii.gz, ...), or
#   - a folder of patient folders (one subfolder per patient).
# Results go to OUTPUT_DIR/<patient_id>/.
#
# Example:
#   ./brain_tumor/run_tracking.sh data/labels output
#   ./brain_tumor/run_tracking.sh data/labels output -- --min-volume-mm3 50 --drop-single-timepoint-tracks

set -euo pipefail

if [ $# -lt 2 ]; then
  sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'
  exit 1
fi

INPUT_DIR="$1"
OUTPUT_DIR="$2"
shift 2
if [ "${1:-}" = "--" ]; then
  shift
fi
EXTRA_ARGS=("$@")

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON="${PYTHON:-}"
if [ -z "$PYTHON" ]; then
  if [ -x "$REPO_ROOT/.venv/bin/python" ]; then
    PYTHON="$REPO_ROOT/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

if [ ! -d "$INPUT_DIR" ]; then
  echo "Input folder not found: $INPUT_DIR" >&2
  exit 1
fi

has_masks() {
  compgen -G "$1/*.nii.gz" > /dev/null
}

run_patient() {
  local seg_dir="$1"
  local patient_id
  patient_id="$(basename "$seg_dir")"
  local out="$OUTPUT_DIR/$patient_id"
  local csv="$out/tumor_volumes.csv"

  echo "=== $patient_id ==="
  mkdir -p "$out"
  "$PYTHON" "$SCRIPT_DIR/tumor_tracking.py" \
    --seg-dir "$seg_dir" \
    --output-csv "$csv" \
    --patient-id "$patient_id" \
    --save-cc-maps \
    --cc-maps-dir "$out/connected_components" \
    ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}

  if [ -f "$csv" ]; then
    mkdir -p "$out/plots"
    "$PYTHON" "$SCRIPT_DIR/plot_tumor_volume.py" \
      --input-csv "$csv" \
      --output "$out/plots/tumor_volume.png" > /dev/null
  else
    echo "No tumors found for $patient_id, nothing to plot."
  fi
}

if has_masks "$INPUT_DIR"; then
  run_patient "${INPUT_DIR%/}"
else
  found=0
  for dir in "$INPUT_DIR"/*/; do
    [ -d "$dir" ] || continue
    if has_masks "$dir"; then
      run_patient "${dir%/}"
      found=1
    fi
  done
  if [ "$found" -eq 0 ]; then
    echo "No .nii.gz masks found in $INPUT_DIR or its subfolders." >&2
    exit 1
  fi
fi

echo "Done. Results in $OUTPUT_DIR"
