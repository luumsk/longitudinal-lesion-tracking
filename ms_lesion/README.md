# MS lesion tracking

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25095312.svg)](https://doi.org/10.5281/zenodo.25095312)

Follows each multiple sclerosis lesion of a patient across follow-up timepoints, as in the
MSLesSeg dataset (timepoints `T1`, `T2`, `T3`, ...).
Input: one binary lesion mask per timepoint. Output: one track per lesion with its volume and a change label at every timepoint,
and plots of which lesions grow, shrink or disappear.
MS lesions are small and many, so the matching thresholds are tighter than for tumors.

![MS lesions of one patient followed over four timepoints](../assets/ms_lesion_tracking_example.png)

*Example output: patient P2 of MSLesSeg over four timepoints, one axial FLAIR slice. Lesions with the same colour
are the same lesion, matched across timepoints; the plot shows their volume over time (grey: lesions not matched on this slice).
Each lesion is labelled with its change from the first to the last timepoint it is seen: red grew, green shrank, grey changed
by 25 % or less. `run_tracking.sh` makes this figure for every patient (`plots/lesion_tracks.png`).*

Install as in the [main README](../README.md#install), plus `pip install -r requirements-ms.txt` for the lesion profile,
viewer and notebooks. Run all commands from the repository root.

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
- `lesion_tracking.py` skips patients with fewer than two timepoints; `lesion_profile.py` keeps them.
- All timepoints of a patient must be **registered to one grid** with the same voxel size
  (MSLesSeg already is). Lesions are matched by position, and the script stops if the voxel sizes differ.

## 2. Run

```bash
./ms_lesion/run_tracking.sh
```

The data folder (MSLesSeg `train/`) and the output folder (`output/lesion_tracking/`) are set at the top of the script,
or with `DATA_ROOT=... OUTPUT_DIR=... ./ms_lesion/run_tracking.sh`. Options go after `--`, e.g. `-- --connectivity 6`.
The same as a plain command:

```bash
python ms_lesion/lesion_tracking.py --data-root DATA_ROOT --output-dir OUTPUT_DIR
```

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

## 4. Which lesions grow or shrink

`run_tracking.sh` also draws the plots below (`plot_lesion_tracks.py` and `plot_lesion_volume.py`).
They go to `OUTPUT_DIR/<patient>/plots/`, one set per patient with two or more timepoints:

| File | Content |
|---|---|
| `lesion_tracks.png` | Patient figure: lesion outlines on one slice and their volume over time (the figure at the top of this page) |
| `lesion_changes.png` | Overview of all lesions of the patient: which grow, shrink, stay or disappear |
| `lesion_changes.csv` | The same as a table: one row per lesion |
| `lesion_volume_<global_lesion_id>.png` | One lesion: zoomed MRI at every timepoint and its volume over time |
| `lesion_volume_<global_lesion_id>.txt` | The same as a text table |

`OUTPUT_DIR/all_lesion_changes.csv` combines all patients.

### How to read the outputs

Start with `lesion_changes.png` to see which lesions changed. Then open `lesion_volume_<id>.png` of a lesion to look at it
on the MRI. `lesion_tracks.png` gives the picture of the whole patient.

**Colours.** The same colours are used everywhere:

| Colour | Label | Meaning |
|---|---|---|
| blue | `new` | First timepoint at which the lesion is seen (at `T1` every lesion is `new`) |
| red | `growing` | Volume rose by at least 3 mm³ **and** more than 25 % since the previous timepoint |
| grey | `stable` | Smaller change than that |
| green | `shrinking` | Volume fell by at least 3 mm³ **and** more than 25 % since the previous timepoint |
| black | `disappeared` | Seen at the previous timepoint, not found at this one |

**`lesion_tracks.png`: the patient at a glance.** Left: one axial FLAIR slice per timepoint, chosen to show the most lesions
that are present at every timepoint. A coloured outline is one lesion, with the same colour at every timepoint. Grey outlines are
other lesions, not followed on this slice. Right: the volume of each coloured lesion over time, on a log scale, so a lesion
that doubles rises by the same height whether it is small or large. The label at the right is the lesion number and its
change from the first to the last timepoint it is seen (red: more than +25 %, green: more than −25 %, grey: in between).
`gone` means it was not found at the last timepoint. Up to 8 lesions are shown (the largest on the slice).
Lesions that are not on this slice are not shown: see the overview for all of them.

**`lesion_changes.png`: all lesions of the patient.** One row per lesion, one column per timepoint. The cell colour is the
change label at that timepoint and the number is the volume in mm³. An empty cell means the lesion is not there
(not yet appeared, or gone). Rows are sorted: growing, shrinking, stable, disappeared, then lesions seen at one timepoint
only. The text on the right is the overall trend, from the first to the last timepoint seen.

![Overview of which lesions of patient P2 grow, shrink or disappear](../assets/ms_lesion_changes_example.png)

*Patient P2. The top six lesions (L0012 to L0004) grew over the four timepoints, L0007 shrank by half, L0009 disappeared after T2.
L0005 is `stable` overall (+5 %) although it grew, then shrank in between.*

**`lesion_volume_<id>.png`: one lesion.** Top: a 40 mm crop of the FLAIR around the lesion at every timepoint, on the same
slice. The orange outline is the lesion, grey outlines are other lesions nearby, and the frame colour is the change label.
`not found` means the lesion is not there at that timepoint. Bottom: its volume, with the change since the previous
timepoint above each point.

![One lesion of patient P2 over four timepoints](../assets/ms_lesion_volume_example.png)

*P2_L0012 grew from T1 to T2 (+75 %), shrank at T3 (−28 %) and is stable at T4 (+20 %, below the 25 % threshold).*

**`lesion_changes.csv` and `all_lesion_changes.csv`.** One row per lesion:

| Column | Meaning |
|---|---|
| `global_lesion_id` | Lesion, e.g. `P2_L0012`: the same as in `lesion_tracks_long.csv` and in the file names of the plots |
| `first_timepoint`, `last_timepoint` | First and last timepoint at which the lesion is seen |
| `n_timepoints_seen` | Number of timepoints at which it is seen |
| `first_volume_mm3`, `last_volume_mm3`, `max_volume_mm3` | Volume at the first and last timepoint seen, and the largest |
| `change_mm3`, `change_pct` | Last minus first volume, in mm³ and in % of the first |
| `overall_trend` | `growing` / `shrinking`: changed by at least 3 mm³ **and** more than 25 % from first to last; `stable`: smaller change; `disappeared`: seen at two or more timepoints but not at the last; `single timepoint`: seen once only |

For example, to list the lesions that grew in all patients, largest change first:

```python
import pandas as pd

changes = pd.read_csv("output/lesion_tracking/all_lesion_changes.csv")
print(changes[changes.overall_trend == "growing"].sort_values("change_mm3", ascending=False))
```

**Read with care.**

- A lesion is defined by its mask. Two lesions that touch at one timepoint become one lesion there, and the tracker does
  not handle merges and splits. A very large jump (several hundred %) or a lesion that is large, then small, then large again
  is often a merge or a split, not real growth: look at it on the MRI (`lesion_volume_<id>.png` or `visualize.py`).
- Changes of a few mm³ (a few voxels) are within segmentation noise; this is why both thresholds (3 mm³ and 25 %) are needed.
- A lesion seen at one timepoint only (`single timepoint`) can be a real new or vanished lesion, or a segmentation
  difference. `find_to_check.py` lists such lesions for review.

### Options

Per-lesion figures are made for lesions seen at two or more timepoints (`--min-timepoints`) and need the FLAIR images
(`--data-root`). `PLOTS=overview ./ms_lesion/run_tracking.sh` writes only the overview (faster), `PLOTS=none` no plots.
To plot again, or after `run_lesion_profile.sh`:

```bash
python ms_lesion/plot_lesion_tracks.py --tracking-dir OUTPUT_DIR --data-root DATA_ROOT            # patient figures
python ms_lesion/plot_lesion_volume.py --tracking-dir OUTPUT_DIR --data-root DATA_ROOT            # overview and lesions
python ms_lesion/plot_lesion_volume.py --tracking-dir OUTPUT_DIR --data-root DATA_ROOT \
    --lesion-id P2_L0012                                                                          # one lesion
```

## Lesion profile

`run_lesion_profile.sh` tracks the lesions as above and also measures each lesion on the FLAIR scan:

```bash
./ms_lesion/run_lesion_profile.sh          # all patients (default)
./ms_lesion/run_lesion_profile.sh P13      # one patient, or several: P13 P26
```

The data folder and the output folder (`output/lesion_profile/`) are set at the top of the script,
or with `DATA_ROOT=... OUTPUT_DIR=... ./ms_lesion/run_lesion_profile.sh`.
Options for `lesion_profile.py` go after `--`, e.g. `-- --modality T2`.
It needs the images as `<patient>_<T>_FLAIR.nii.gz` next to the masks.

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

The profile of all 53 MSLesSeg training patients (2,688 lesions) is on [Zenodo](https://doi.org/10.5281/zenodo.25095312)
(`lesion_profile/lesion_profile.csv`, see [Results on MSLesSeg](#results-on-mslesseg)).

## Results on MSLesSeg

Both scripts have been run on the MSLesSeg training set. The tables and figures are on Zenodo:
[doi:10.5281/zenodo.25095312](https://doi.org/10.5281/zenodo.25095312). Download the archive (38 MB) and unzip it into `output/`, to get the same layout
as a run of the scripts. Run from the repository root:

```bash
curl -L -o MSLesSeg_lesion_tracking_results.zip \
    "https://zenodo.org/records/25095312/files/MSLesSeg_lesion_tracking_results.zip?download=1"
unzip MSLesSeg_lesion_tracking_results.zip -d output     # -> output/lesion_tracking/, output/lesion_profile/
```

It contains:

- `lesion_tracking/`: tracks, matches and plots of the 25 patients with two or more timepoints
  (the 28 with one timepoint are skipped). `all_lesion_changes.csv` lists the overall trend of all 1,030 lesions:
  151 growing, 126 shrinking, 128 stable, 54 disappeared, 571 seen once.
- `lesion_profile/`: the lesion profile of all 53 patients.

These results are derived from the MSLesSeg dataset (Guarnera et al., 2025,
[doi:10.6084/m9.figshare.27919209](https://doi.org/10.6084/m9.figshare.27919209)), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They are shared under the same licence: the lesion masks were
split into connected lesions, tracked over time and measured; the images and masks themselves are not included.
If you use them, please cite the Zenodo record ([doi:10.5281/zenodo.25095312](https://doi.org/10.5281/zenodo.25095312))
and the MSLesSeg dataset: see [Citation](../README.md#citation) for the references and BibTeX.

`lesion_profile.py` uses 6-connectivity by default, so `lesion_id`, volume, contrast and sharpness are the same
as in the SmallLesionMRI lesion profile. The clusters depend on which lesions are in the run, so run all patients together
when comparing clusters.

## How it works

1. **Find lesions.** Each mask is split into connected components (26-connectivity by default for `lesion_tracking.py`, 6 for `lesion_profile.py`). Volume uses the voxel size.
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
| `plot_lesion_tracks.py` | Figure per patient: lesion outlines on one slice at every timepoint, coloured by track, and their volume over time (top figure) |
| `find_to_check.py` | Lists lesions to review by hand (seen at one timepoint only, large volume change or shift, split into pieces). Reads instance masks in which a lesion keeps the same number at every timepoint |
| `notebooks/example.ipynb` | Step-by-step walkthrough of the matching on one patient, with plots of matched pairs |
| `notebooks/main.ipynb`, `notebooks/utils/` | Earlier version: IoU-based matching (`get_lesion_track` in `utils/utils.py`) and plotting helpers |

To make the figure above again (the slice is chosen automatically, or set `--slice`):

```bash
python ms_lesion/plot_lesion_tracks.py --data-root DATA_ROOT --tracking-dir OUTPUT_DIR            # every patient
python ms_lesion/plot_lesion_tracks.py --data-root DATA_ROOT --tracking-dir OUTPUT_DIR \
    --patient P2 --output output/P2_lesion_tracks.png                                             # one patient
```

Example use of the viewer in a notebook started in `ms_lesion/`:

```python
from visualize import visualize_patient

visualize_patient(data_root="DATA_ROOT", output_dir="OUTPUT_DIR", patient_id="P1",
                  lesion_id=None,          # or one track, e.g. "P1_L0001"
                  modality="FLAIR", axis=2)
```

## Files

| File | Role |
|---|---|
| `run_tracking.sh` | Runs `lesion_tracking.py`, `plot_lesion_tracks.py` and `plot_lesion_volume.py` on the dataset |
| `plot_lesion_volume.py` | Which lesions grow or shrink: overview per patient and one figure per lesion |
| `lesion_tracking.py` | Lesion extraction, matching and tracks |
| `run_lesion_profile.sh` | Runs `lesion_profile.py` for one patient or all |
| `lesion_profile.py` | Tracking plus lesion profile (volume, contrast, sharpness, cluster) |
| `plot_lesion_tracks.py`, `visualize.py`, `find_to_check.py`, `notebooks/` | Figure, viewer, review list and notebooks (see [Other tools](#other-tools)) |
