# Brain tumor and MS lesion tracking

Follows each lesion of a patient across follow-up MRI scans and measures its volume at every scan.
The repository has two tools, each in its own folder with its own README:

| Tool | For | Input | Main output |
|---|---|---|---|
| [Brain tumor tracking](brain_tumor/README.md) | Brain tumors and metastases, scans named by date | One binary tumor mask per scan date | Tumor volumes over time, one plot per tumor |
| [MS lesion tracking](ms_lesion/README.md) | Multiple sclerosis lesions, timepoints `T1`, `T2`, ... (MSLesSeg layout) | One binary lesion mask per timepoint | Lesion tracks, change labels and a lesion profile (volume, contrast, sharpness, cluster) |

Both split each mask into connected components and pair the components of consecutive scans
with the Hungarian algorithm.

| Brain tumor: volume of one metastasis over 26 scans | MS lesions: the same lesions found again at every timepoint |
|---|---|
| ![Tumor volume over 26 follow-up scans](assets/tumor_volume_example.png) | ![MS lesions of one patient over four timepoints](assets/ms_lesion_tracking_example.png) |

## Install

You need Python 3.9 or newer.

```bash
git clone https://github.com/luumsk/longitudinal-lesion-tracking.git
cd longitudinal-lesion-tracking

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-ms.txt  # only for the MS lesion profile, viewer and notebooks
```

The `run_*.sh` scripts use `.venv` on their own if it exists.

## Quick start

From the repository root:

```bash
./brain_tumor/run_tracking.sh data/labels output     # brain tumors: one folder of dated masks
./ms_lesion/run_lesion_profile.sh P13                # MS lesions: one patient, or no argument for all
```

See [brain_tumor/README.md](brain_tumor/README.md) and [ms_lesion/README.md](ms_lesion/README.md)
for the input layout, options and outputs.

## Repository layout

```
brain_tumor/                  brain tumor tracking (and optional BraTS-style preprocessing)
ms_lesion/                    MS lesion tracking and lesion profile
assets/                       README figures
output/lesion_tracking/       MS lesion tracks, changes and figures of the MSLesSeg training set
output/lesion_profile/        MS lesion profile of the MSLesSeg training set
requirements.txt              packages for both tools
requirements-preprocess.txt   extra packages for brain_tumor/preprocessing/
requirements-ms.txt           extra packages for the MS lesion profile, viewer and notebooks
```

`data/`, all NIfTI files and the brain tumor outputs are in `.gitignore`, so patient data is never committed.
Only the MS lesion results of the public MSLesSeg dataset are committed, as tables and figures.

## License

MIT, see [LICENSE](LICENSE).
