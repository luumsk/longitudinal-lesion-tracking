# Brain tumor tracking

Follows each tumor of a patient across follow-up MRI scans and measures its volume at every visit.
Input: one binary tumor mask per scan date. Output: a table of tumor volumes over time and one plot per tumor.

![Tumor volume over 26 follow-up scans](assets/tumor_volume_example.png)

*Example output: one brain metastasis followed over 26 scans (2016–2026). Red dots mark scans
at least 40 % above the lowest volume so far (nadir), here in 2020-11 and 2024-11.*

## 1. Install

You need Python 3.9 or newer.

```bash
git clone https://github.com/luumsk/brain-tumor-tracking.git
cd brain-tumor-tracking

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

`run_tracking.sh` uses `.venv` on its own if it exists, so after installing you do not need to activate it again.

## 2. Prepare the input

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

## 3. Run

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

## 4. Output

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

## Files

| File | Role |
|---|---|
| `run_tracking.sh` | Runs tracking and plotting for one patient or a folder of patients |
| `tumor_tracking.py` | Tracking and volumes |
| `plot_tumor_volume.py` | Volume-over-time plots |
| `check_tumor_data.py` | Checks the masks before tracking |
| `requirements.txt` | Python packages |

## License

MIT, see [LICENSE](LICENSE).
