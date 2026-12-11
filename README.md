# Brain tumor and MS lesion tracking

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25095312.svg)](https://doi.org/10.5281/zenodo.25095312)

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
requirements.txt              packages for both tools
requirements-preprocess.txt   extra packages for brain_tumor/preprocessing/
requirements-ms.txt           extra packages for the MS lesion profile, viewer and notebooks
```

`data/` and `output/` are in `.gitignore`, so patient data and results are never committed.

## Results on MSLesSeg

The MS lesion results on the MSLesSeg training set (lesion tracks, which lesions grow or shrink, figures and the lesion
profile; tables and figures only) are on Zenodo: [doi:10.5281/zenodo.25095312](https://doi.org/10.5281/zenodo.25095312).
Download and unzip them into `output/` (38 MB):

```bash
curl -L -o MSLesSeg_lesion_tracking_results.zip \
    "https://zenodo.org/records/25095312/files/MSLesSeg_lesion_tracking_results.zip?download=1"
unzip MSLesSeg_lesion_tracking_results.zip -d output     # -> output/lesion_tracking/, output/lesion_profile/
```

[ms_lesion/README.md](ms_lesion/README.md#how-to-read-the-outputs) explains how to read them.

## Citation

If you use the MS lesion results, please cite the Zenodo record:

> Luu, M. S. K. (2026). *Longitudinal tracking and profiling of multiple sclerosis lesions in the MSLesSeg training set*
> [Data set]. Zenodo. https://doi.org/10.5281/zenodo.25095312

```bibtex
@dataset{luu_2026_mslesseg_tracking,
  author    = {Luu, Minh Sao Khue},
  title     = {Longitudinal tracking and profiling of multiple sclerosis lesions in the MSLesSeg training set},
  year      = {2026},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.25095312},
  url       = {https://doi.org/10.5281/zenodo.25095312}
}
```

and the MSLesSeg dataset they are derived from:

> Guarnera, F., Rondinella, A., Crispino, E., Russo, G., Di Lorenzo, C., Maimone, D., Pappalardo, F., Battiato, S. (2025).
> *MSLesSeg: baseline and benchmarking of a new Multiple Sclerosis Lesion Segmentation dataset* [Data set]. figshare.
> https://doi.org/10.6084/m9.figshare.27919209.v1

```bibtex
@dataset{guarnera_2025_mslesseg,
  author    = {Guarnera, Francesco and Rondinella, Alessia and Crispino, Elena and Russo, Giulia and
               Di Lorenzo, Clara and Maimone, Davide and Pappalardo, Francesco and Battiato, Sebastiano},
  title     = {{MSLesSeg}: baseline and benchmarking of a new Multiple Sclerosis Lesion Segmentation dataset},
  year      = {2025},
  publisher = {figshare},
  doi       = {10.6084/m9.figshare.27919209.v1},
  url       = {https://doi.org/10.6084/m9.figshare.27919209.v1}
}
```

## License

Code: MIT, see [LICENSE](LICENSE).
The MS results on Zenodo and the MS figures in `assets/` are derived from the MSLesSeg dataset
([doi:10.6084/m9.figshare.27919209](https://doi.org/10.6084/m9.figshare.27919209), CC BY 4.0) and are shared under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); please cite MSLesSeg when you use them (see [Citation](#citation)).
