#!/usr/bin/env bash
# Single-entry-point BraTS-like preprocessing: one input folder, one output
# folder. Run brain_tumor/preprocessing/setup_hdbet_venv.sh once first (needed for SKULL_STRIP).
# See brain_tumor/preprocessing/preprocess_brats.py's docstring for the full step order/rationale.
#
# Activate the main venv (ants/nibabel/etc.) before running this, e.g.:
#   source .venv/bin/activate && ./brain_tumor/preprocessing/run_preprocess_brats.sh [INPUT_DIR] [OUTPUT_DIR] [LABELS_DIR]
# The HD-BET venv is separate and doesn't need activating -- its location is
# read from brain_tumor/preprocessing/hdbet_venv_path.sh (shared with setup_hdbet_venv.sh, so
# both always agree on where it lives).

INPUT_DIR="${1:-data/images}"                  # flair/t1/t1ce/t2 per timepoint, e.g. flair_2016_11.nii.gz
OUTPUT_DIR="${2:-output/brats_preprocessed}"
PATTERN="*.nii.gz"
RECURSIVE=true

LABELS_DIR="${3-data/labels}"                  # empty -> scans only, no label preprocessing
LABELS_NAMING_SCHEME="braintracking"           # identical, or braintracking (scan "flair_2016_11.nii.gz" <-> label "tumor_2016-11.nii.gz")

# ---- Steps (each independently toggleable) -----------------------------
# Every timepoint's 4 modalities are intra-subject co-registered to one
# reference modality (BraTS priority T1 > T2 > T1c > FLAIR) before any of
# the steps below, and share ONE skull-strip mask -- see brain_tumor/preprocessing/preprocess_brats.py's
# docstring for the full step order/rationale.
N4_CORRECT=true                                # step 1
REGISTER=true                                  # step 2 -- also yields isotropic spacing as a side effect
TEMPLATE_CHANNEL="spgr_unstrip"                # skull-on SRI24 channel -- use spgr if your inputs are already skull-stripped.
                                                # Orientation is independent of this choice: preprocess_brats.py always
                                                # reorients final output to LPS (true BraTS/BraTS-MET convention),
                                                # regardless of which channel's own header orientation was registered to.
TRANSFORM_TYPE="Rigid"                         # BraTS uses rigid, not affine -- preserves true volume
INTERPOLATOR="linear"
RESAMPLE=true                                  # step 3 -- only takes effect if REGISTER=false
SKULL_STRIP=true                               # step 4 (HD-BET, reference modality only, mask shared across the timepoint)
NORMALIZE=false                                # step 5 -- z-score within the shared brain mask; OFF because nnU-Net
                                                # normalizes raw intensities itself at train/inference time -- see
                                                # brain_tumor/preprocessing/preprocess_brats.py's PreprocessSettings.do_normalize comment

HDBET_DEVICE=""                                # empty -> auto-detect (cuda if available, else cpu); or "cpu"/"cuda"/"mps"
HDBET_DISABLE_TTA=false                        # true trades a little quality for speed -- consider it if still on cpu

SAVE_TRANSFORMS=true
VERIFY=true                                    # independent post-hoc check of the saved outputs
KEEP_INTERMEDIATE=false
OVERWRITE=false

LOG_LEVEL="INFO"                               # DEBUG, INFO, WARNING, ERROR

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$REPO_ROOT"
source "$SCRIPT_DIR/hdbet_venv_path.sh"

ARGS=(
  --input-dir "$INPUT_DIR"
  --output-dir "$OUTPUT_DIR"
  --pattern "$PATTERN"
  --template-channel "$TEMPLATE_CHANNEL"
  --transform-type "$TRANSFORM_TYPE"
  --interpolator "$INTERPOLATOR"
  --hdbet-device "$HDBET_DEVICE"
  --hdbet-venv-dir "$HDBET_VENV_DIR"
  --log-level "$LOG_LEVEL"
)

if [ "$RECURSIVE" = true ]; then ARGS+=(--recursive); else ARGS+=(--no-recursive); fi
if [ -n "$LABELS_DIR" ]; then
  ARGS+=(--labels-dir "$LABELS_DIR" --labels-naming-scheme "$LABELS_NAMING_SCHEME")
fi
if [ "$N4_CORRECT" = true ]; then ARGS+=(--n4-correct); else ARGS+=(--no-n4-correct); fi
if [ "$REGISTER" = true ]; then ARGS+=(--register); else ARGS+=(--no-register); fi
if [ "$RESAMPLE" = true ]; then ARGS+=(--resample); else ARGS+=(--no-resample); fi
if [ "$SKULL_STRIP" = true ]; then ARGS+=(--skull-strip); else ARGS+=(--no-skull-strip); fi
if [ "$HDBET_DISABLE_TTA" = true ]; then ARGS+=(--hdbet-disable-tta); fi
if [ "$NORMALIZE" = true ]; then ARGS+=(--normalize); else ARGS+=(--no-normalize); fi
if [ "$SAVE_TRANSFORMS" = true ]; then ARGS+=(--save-transforms); else ARGS+=(--no-save-transforms); fi
if [ "$VERIFY" = true ]; then ARGS+=(--verify); else ARGS+=(--no-verify); fi
if [ "$KEEP_INTERMEDIATE" = true ]; then ARGS+=(--keep-intermediate); fi
if [ "$OVERWRITE" = true ]; then ARGS+=(--overwrite); fi

python3 "$SCRIPT_DIR/preprocess_brats.py" "${ARGS[@]}"
