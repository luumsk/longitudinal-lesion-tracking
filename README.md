# Brain tumor and MS lesion tracking

Follows each lesion of a patient across follow-up MRI scans and measures its volume at every scan.
The repository has two separate tools:

| Tool | For | Input | Main output |
|---|---|---|---|
| [Brain tumor tracking](#brain-tumor-tracking) (repository root) | Brain tumors and metastases, scans named by date | One binary tumor mask per scan date | Tumor volumes over time, one plot per tumor |
| [MS lesion tracking](#ms-lesion-tracking-lesion_matching) ([`lesion_matching/`](lesion_matching/)) | Multiple sclerosis lesions, timepoints `T1`, `T2`, ... (MSLesSeg layout) | One binary lesion mask per timepoint | Lesion tracks with volumes and a change label (new, growing, shrinking, ...) |

Both tools split each mask into connected components and pair the components of consecutive scans
with the Hungarian algorithm. They differ in input layout, matching thresholds and outputs.

![Tumor volume over 26 follow-up scans](assets/tumor_volume_example.png)

*Example output of the brain tumor tool: one brain metastasis followed over 26 scans (2016–2026). Red dots mark scans
at least 40 % above the lowest volume so far (nadir), here in 2020-11 and 2024-11.*

## Install

You need Python 3.9 or newer.

```bash
git clone https://github.com/luumsk/brain-tumor-tracking.git
cd brain-tumor-tracking

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

This is enough for both trackers. For the MS notebooks and the interactive viewer, also run:

```bash
pip install -r lesion_matching/requirements.txt
```

`run_tracking.sh` uses `.venv` on its own if it exists, so after installing you do not need to activate it again.

# Brain tumor tracking

Follows each tumor of a patient across follow-up MRI scans and measures its volume at every visit.
Input: one binary tumor mask per scan date. Output: a table of tumor volumes over time and one plot per tumor.

## 1. Prepare the input

Put the MRI scans in `data/images/` and the tumor masks in `data/labels/`, one file per scan.
Masks are `.nii.gz`, tumor = non-zero, background = 0.
The scan date must be in the mask file name as `YYYY-MM` or `YYYY_MM` right before `.nii.gz`:

```
data/
├── images/                  <- MRI scans (kept next to the masks, not read by the tracker)
│   ├── flair_2021_04.nii.gz
│   └── ...
└── labels/                  <- INPUT_DIR: tumor masks of one patient
    ├── tumor_2021-04.nii.gz
    ├── tumor_2021-09.nii.gz
    └── tumor_2022-03.nii.gz
```

The tracker only reads `labels/`. The name of that folder becomes the patient ID in the output.
For several patients, give each one a `labels` folder under its own name
(`data/labels/patient01/`, `data/labels/patient02/`, ...) and pass `data/labels` as INPUT_DIR.

`data/` and `output/` are in `.gitignore`, so patient data and results are never committed.

**Register the scans of a patient to one grid** (same image size and orientation) before tracking.
If they are not registered, tumors are matched by size rank instead of by position, and the log shows a
`not on a common grid` warning. Size-rank matching is fine for a single tumor but can mix up tumors when there are several.

To check the masks before tracking, run:

```bash
python check_tumor_data.py --seg-dir data/labels --output-prefix output/data_quality_report
```

It writes `output/data_quality_report.txt` (and `.csv`), which lists empty, corrupt or non-binary masks,
scans on different grids, dates that cannot be read, and long gaps between visits.

### Optional: preprocess the scans like BraTS

The scripts in [`preprocessing/`](preprocessing/) bring raw scans as close as possible to the BraTS format,
so that a BraTS-trained segmentation model sees familiar input and all scans of a patient share one grid.
For each scan date they:

1. correct the bias field (N4),
2. register all modalities of that date to one reference modality, then rigidly to the SRI24 atlas
   (1 mm isotropic, 240 × 240 × 155, LPS),
3. skull-strip with HD-BET and apply the same brain mask to every modality and to the label,
4. write the result in nnU-Net format (`imagesTr/`, `labelsTr/`, `dataset.json`), with a report and a verification check.

Install (antspyx needs Python 3.10–3.13, not 3.14):

```bash
pip install -r requirements-preprocess.txt
./preprocessing/setup_hdbet_venv.sh      # once: HD-BET in its own venv (.hdbet_venv/), checks the GPU
```

Name the scans `<modality>_YYYY_MM.nii.gz` with modality `t1`, `t1ce`, `t2` or `flair`
(BraTS 2023 names `t1n`, `t1c`, `t2w`, `t2f` also work), for example `flair_2021_04.nii.gz`.
Labels keep the `tumor_YYYY-MM.nii.gz` names and are matched to the FLAIR scan of the same date.
Then, from the repository root:

```bash
source .venv/bin/activate
./preprocessing/run_check_brats_format.sh data/images      # optional: how far the scans are from BraTS
./preprocessing/run_preprocess_brats.sh data/images output/brats_preprocessed data/labels
```

All three folders are optional and default to the ones shown. Other settings are at the top of
`run_preprocess_brats.sh`. On a CPU, HD-BET takes about 1–2 h per scan, so use a GPU machine for real data.
The atlas is downloaded to `templates/sri24/` on first use.

The preprocessed labels are in `output/brats_preprocessed/labelsTr/` (`case_YYYY_MM.nii.gz`)
and can go straight into the tracker. Copy them to a folder named after the patient first,
because the folder name becomes the patient ID.

## 2. Run

```bash
./run_tracking.sh INPUT_DIR OUTPUT_DIR
```

Example:

```bash
./run_tracking.sh data/labels output
```

Options for the tracker go after `--`:

```bash
./run_tracking.sh data/labels output -- --min-volume-mm3 50 --drop-single-timepoint-tracks
```

| Option | Default | Meaning |
|---|---|---|
| `--min-volume-mm3` | 20 | Ignore blobs smaller than this (noise) |
| `--drop-single-timepoint-tracks` | off | Remove tumors that appear in only one scan |
| `--match-centroid-threshold-mm` | 10 | Max distance between tumor centres to count as the same tumor |
| `--match-surface-threshold-mm` | 5 | Max distance between tumor edges to count as the same tumor |
| `--connectivity` | 26 | 6, 18 or 26: how voxels are joined into one tumor |
| `--filename-pattern` | `(?P<date>\d{4}[-_]\d{2})\.nii\.gz$` | Regex to read the date, if your files are named differently |

`python tumor_tracking.py --help` lists all options.
On Windows without bash, run the two Python scripts directly (see [Run the steps by hand](#run-the-steps-by-hand)).

## 3. Output

For each patient, in `OUTPUT_DIR/<patient_id>/`:

| File | Content |
|---|---|
| `tumor_volumes.csv` | One row per tumor per scan |
| `plots/tumor_volume_<tumor_id>.png` | Volume over time for one tumor (with only one tumor: `plots/tumor_volume.png`) |
| `plots/tumor_volume_<tumor_id>.txt` | The same as a text table |
| `connected_components/<date>_cc.nii.gz` | Label map per scan: each tumor has its own number (open next to the MRI in ITK-SNAP or 3D Slicer) |

Main columns of `tumor_volumes.csv`:

| Column | Meaning |
|---|---|
| `tumor_id` | Same tumor across scans, e.g. `patient01_T0001` |
| `date` | Scan date |
| `volume_cm3`, `volume_mm3` | Tumor volume (1 cm³ = 1 mL) |
| `volume_change_pct` | Change since the previous scan |
| `is_new_tumor` | The tumor first appears at this scan |
| `is_single_timepoint_track` | Seen in one scan only (often noise) |
| `centroid_*_mm`, `bbox_*` | Position and bounding box |

The plot marks the **nadir** (the lowest volume so far) and a progression line at nadir + 40 % (RANO-BM style).
Scans above that line are flagged. Change it with `python plot_tumor_volume.py ... --progression-threshold 0.25`.

## How it works

1. **Find tumors.** Each mask is split into connected blobs. Blobs below `--min-volume-mm3` are dropped.
   Volume uses each file's own voxel size.
2. **Match tumors between scans.** Tumors in consecutive scans are paired with the Hungarian algorithm
   using overlap, Dice, and the distance between centres and edges.
3. **Build tracks.** Paired tumors share a `tumor_id`. An unpaired tumor starts a new track.
   A track ends at the first scan where the tumor is not found (it is not resumed later).

## Run the steps by hand

```bash
python tumor_tracking.py --seg-dir data/labels --output-csv output/labels/tumor_volumes.csv --save-cc-maps
python plot_tumor_volume.py --input-csv output/labels/tumor_volumes.csv --output output/labels/plots/tumor_volume.png
```

# MS lesion tracking (`lesion_matching/`)

Follows each multiple sclerosis lesion of a patient across follow-up timepoints, as in the
MSLesSeg dataset (timepoints `T1`, `T2`, `T3`, ...).
Input: one binary lesion mask per timepoint. Output: one track per lesion with its volume and a change label at every timepoint.
MS lesions are small and many, so the matching thresholds are tighter than for tumors.

## 1. Prepare the input

One folder per patient, one subfolder per timepoint, one mask in each:

```
DATA_ROOT/
├── P1/
│   ├── T1/P1_T1_MASK.nii.gz
│   ├── T2/P1_T2_MASK.nii.gz
│   └── T3/P1_T3_MASK.nii.gz
└── P2/
    └── ...
```

- The mask is the file whose name contains `mask`, `label` or `seg` (all lower or all upper case). Lesion = non-zero.
  If a timepoint folder has more than one such file, choose one with `--mask-name`, e.g. `--mask-name "*MASK.nii.gz"`.
- Timepoints are sorted by folder name in natural order (`T2` before `T10`).
- Patients with fewer than two timepoints are skipped.
- All timepoints of a patient must be **registered to one grid** with the same voxel size
  (MSLesSeg already is). Lesions are matched by position, and the script stops if the voxel sizes differ.

## 2. Run

From inside `lesion_matching/`:

```bash
cd lesion_matching
python lesion_component_tracking.py --data-root DATA_ROOT --output-dir OUTPUT_DIR
```

`track_lesions.sh` holds the paths used for MSLesSeg; edit them before running it.

| Option | Default | Meaning |
|---|---|---|
| `--mask-name` | none | Glob for the mask file, if a timepoint folder has several candidates |
| `--connectivity` | 26 | 6, 18 or 26: how voxels are joined into one lesion |
| `--centroid-threshold-mm` | 3 | Max distance between lesion centres to count as the same lesion |
| `--surface-threshold-mm` | 2 | Max distance between lesion edges to count as the same lesion |
| `--relative-change-threshold` | 0.25 | Relative volume change needed to call a lesion growing or shrinking |
| `--absolute-change-threshold-mm3` | 3 | Absolute volume change (mm³) needed as well |

## 3. Output

For each patient, in `OUTPUT_DIR/<patient_id>/`:

| File | Content |
|---|---|
| `connected_components/<T>_cc.nii.gz` | Label map per timepoint: each lesion has its own number |
| `<T>_components.csv` | One row per lesion at that timepoint: volume, voxel count, centroid, bounding box |
| `matches_<A>_to_<B>.csv` | Matched lesion pairs between two consecutive timepoints, with Dice, distances, volume change and warning flags |
| `summary_<A>_to_<B>.csv` | Number of matched, new and disappeared lesions between the two timepoints |
| `lesion_tracks_wide.csv` | One row per lesion track, one column pair per timepoint |
| `lesion_tracks_long.csv` | One row per lesion track per timepoint |

`OUTPUT_DIR/all_lesion_tracks_wide.csv` and `all_lesion_tracks_long.csv` combine all patients.

Main columns:

| Column | Meaning |
|---|---|
| `global_lesion_id` | Same lesion across timepoints, e.g. `P1_L0001` |
| `<T>_component_id` (wide), `component_id` (long) | Number of the lesion in `connected_components/<T>_cc.nii.gz`, empty if not found |
| `<T>_volume_mm3` (wide), `volume_mm3` (long) | Lesion volume |
| `event` (long) | `new`, `growing`, `stable`, `shrinking`, `disappeared` or `absent` |
| `needs_visual_check` (matches) | The pair is far apart, does not overlap, or changed volume by more than a factor of 3 |

A lesion is `growing` when its volume rises by at least 3 mm³ **and** more than 25 % since the previous timepoint
(`shrinking` likewise), otherwise `stable`.

## Lesion profile

`run_lesion_profile.sh` tracks the lesions as above and also measures each lesion on the FLAIR scan:

```bash
./lesion_matching/run_lesion_profile.sh          # all patients (default)
./lesion_matching/run_lesion_profile.sh P13      # one patient, or several: P13 P26
```

The data folder and the output folder (`output/lesion_profile/`) are set at the top of the script,
or with `DATA_ROOT=... OUTPUT_DIR=... ./lesion_matching/run_lesion_profile.sh`.
Options for `lesion_profile.py` go after `--`, e.g. `-- --modality T2`.
It needs the images as `<patient>_<T>_FLAIR.nii.gz` next to the masks and `pip install -r lesion_matching/requirements.txt`.

It writes the tracking outputs above plus `lesion_profile.csv`, for all patients of the run in `OUTPUT_DIR/`
and for each patient in `OUTPUT_DIR/<patient>/`:

| Column | Meaning |
|---|---|
| `id` | Lesion of one scan, e.g. `P13_T1_lesion_1` |
| `patient_id` | Scan, e.g. `P13_T1` |
| `lesion_id` | Number of the lesion in `connected_components/<T>_cc.nii.gz` |
| `volume_mm3` | Lesion volume |
| `contrast` | \|median(lesion) − median(ring)\| / MAD(ring) on the z-scored FLAIR, with a 3 mm ring around the lesion. Empty when the lesion has fewer than 10 voxels or the ring fewer than 50 |
| `sharpness` | Median gradient magnitude in a 1-voxel band across the lesion edge, after 1 mm Gaussian smoothing |
| `cluster` | KMeans with 2 groups on standardized volume, contrast and sharpness, fitted on all lesions of the run. 0 = the group with the smaller mean volume. Empty when contrast is empty |
| `global_lesion_id` | Same lesion across timepoints, as in `lesion_tracks_long.csv` |

`lesion_profile.py` uses 6-connectivity by default, so `lesion_id`, volume, contrast and sharpness are the same
as in the SmallLesionMRI lesion profile. The clusters depend on which lesions are in the run, so run all patients together
when comparing clusters.

## How it works

1. **Find lesions.** Each mask is split into connected components (26-connectivity by default for `lesion_component_tracking.py`, 6 for `lesion_profile.py`). Volume uses the voxel size.
2. **Find candidate pairs.** Two lesions at consecutive timepoints are candidates if they overlap,
   their centres are within 3 mm, or their edges are within 2 mm.
3. **Match one to one.** Candidates are paired with the Hungarian algorithm. The cost prefers pairs with
   more overlapping voxels, then higher Dice, then smaller centre and edge distances.
4. **Build tracks.** Matched lesions are chained across timepoints into one `global_lesion_id`.
   An unmatched lesion starts a new track. Merges and splits are not handled.

## Other tools

| File | Role |
|---|---|
| `visualize.py` | Interactive viewer (Jupyter) of all timepoints of one patient, with the lesion numbers drawn on the MRI. Needs the images as `DATA_ROOT/<patient>/<T>/<patient>_<T>_<modality>.nii.gz` |
| `find_to_check.py` | Lists lesions to review by hand (seen at one timepoint only, large volume change or shift, split into pieces). Reads instance masks in which a lesion keeps the same number at every timepoint |
| `example.ipynb` | Step-by-step walkthrough of the matching on one patient, with plots of matched pairs |
| `main.ipynb`, `utils/` | Earlier version: IoU-based matching (`get_lesion_track` in `utils/utils.py`) and plotting helpers |

Example use of the viewer in a notebook started in `lesion_matching/`:

```python
from visualize import visualize_patient

visualize_patient(data_root="DATA_ROOT", output_dir="OUTPUT_DIR", patient_id="P1",
                  lesion_id=None,          # or one track, e.g. "P1_L0001"
                  modality="FLAIR", axis=2)
```

# Files

| File | Role |
|---|---|
| **Brain tumor tracking** | |
| `run_tracking.sh` | Runs tracking and plotting for one patient or a folder of patients |
| `tumor_tracking.py` | Tracking and volumes |
| `plot_tumor_volume.py` | Volume-over-time plots |
| `check_tumor_data.py` | Checks the masks before tracking |
| `preprocessing/` | Optional BraTS-style preprocessing (registration to SRI24, skull-stripping) |
| `requirements-preprocess.txt` | Extra packages for `preprocessing/` |
| **MS lesion tracking** | |
| `lesion_matching/lesion_component_tracking.py` | Lesion extraction, matching and tracks |
| `lesion_matching/track_lesions.sh` | Runs it on MSLesSeg (edit the paths) |
| `lesion_matching/lesion_profile.py`, `run_lesion_profile.sh` | Tracking plus lesion profile (volume, contrast, sharpness, cluster) for one patient or all |
| `lesion_matching/visualize.py`, `find_to_check.py`, `*.ipynb`, `utils/` | Viewer, review list, notebooks (see [Other tools](#other-tools)) |
| `lesion_matching/requirements.txt` | Extra packages for the notebooks and viewer |
| **Shared** | |
| `requirements.txt` | Python packages |

# License

MIT, see [LICENSE](LICENSE).
