"""Track MS lesions over time and write a lesion profile per patient.

For every selected patient this script
1. splits each timepoint mask into connected components and matches the same lesion
   across timepoints (lesion_tracking.py),
2. measures every lesion on the MRI (FLAIR by default):
   - volume_mm3: lesion volume,
   - contrast:   |median(lesion) - median(ring)| / MAD(ring) on the z-scored image,
                 with a ring of 3 mm around the lesion (inside the head),
   - sharpness:  median gradient magnitude in a 1-voxel band across the lesion edge,
                 after 1 mm Gaussian smoothing of the z-scored image,
3. groups the lesions into two clusters with KMeans on standardized
   (sharpness, volume_mm3, contrast).

Output, in OUTPUT_DIR:
    lesion_profile.csv              all lesions of this run
    <patient>/lesion_profile.csv    the lesions of one patient
    <patient>/...                   tracking outputs (component maps, matches, tracks)

Profile columns: id, patient_id, lesion_id, volume_mm3, contrast, sharpness, cluster,
global_lesion_id. Here patient_id is the scan (e.g. P13_T1), lesion_id is the number of the
lesion in <patient>/connected_components/<T>_cc.nii.gz, and global_lesion_id is the same
lesion across timepoints (e.g. P13_L0001).

Usage:
    python ms_lesion/lesion_profile.py --data-root DATA_ROOT --output-dir OUTPUT_DIR            # all patients
    python ms_lesion/lesion_profile.py --data-root DATA_ROOT --output-dir OUTPUT_DIR --patient P13
"""

from __future__ import annotations

import argparse
from pathlib import Path

import nibabel as nib
import numpy as np
import pandas as pd
from scipy import ndimage
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from lesion_tracking import (
    MatchConfig,
    TimepointMask,
    discover_dataset,
    natural_sort_key,
    process_patient,
)

PROFILE_COLUMNS = [
    "id", "patient_id", "lesion_id", "volume_mm3", "contrast", "sharpness", "cluster",
    "global_lesion_id",
]
CLUSTER_FEATURES = ["sharpness", "volume_mm3", "contrast"]


# ---------------------------------------------------------------------------
# Lesion measures
# ---------------------------------------------------------------------------
def zscore_normalize(image: np.ndarray, brain_mask: np.ndarray, eps: float = 1e-8) -> np.ndarray:
    """Z-score the image with the mean and std inside brain_mask."""
    values = image[brain_mask]
    return (image - float(np.mean(values))) / (float(np.std(values)) + eps)


def gradient_magnitude(
    image: np.ndarray,
    spacing: tuple[float, float, float],
    sigma_mm: float,
) -> np.ndarray:
    """Gradient magnitude (per mm) after Gaussian smoothing of sigma_mm."""
    image = image.astype(np.float32, copy=False)
    if sigma_mm > 0:
        image = ndimage.gaussian_filter(image, sigma=[sigma_mm / s for s in spacing])
    grads = [ndimage.sobel(image, axis=axis) / spacing[axis] for axis in range(3)]
    return np.sqrt(sum(g * g for g in grads))


def mad(values: np.ndarray) -> float:
    """Median absolute deviation."""
    return float(np.median(np.abs(values - np.median(values))))


def lesion_contrast(
    image_norm: np.ndarray,
    lesion: np.ndarray,
    ring: np.ndarray,
    eps: float = 1e-8,
) -> float:
    """Robust contrast of a lesion against its ring; NaN when either is too small."""
    lesion_values = image_norm[lesion]
    ring_values = image_norm[ring]
    if lesion_values.size < 10 or ring_values.size < 50:
        return float("nan")
    return float(
        abs(np.median(lesion_values) - np.median(ring_values)) / (mad(ring_values) + eps)
    )


def lesion_sharpness(grad_mag: np.ndarray, lesion: np.ndarray, band_iters: int) -> float:
    """Median gradient magnitude in the band just inside and just outside the lesion edge."""
    structure = np.ones((3, 3, 3), dtype=bool)
    inner = lesion & ~ndimage.binary_erosion(lesion, structure=structure, iterations=band_iters)
    outer = ndimage.binary_dilation(lesion, structure=structure, iterations=band_iters) & ~lesion
    band = inner | outer
    if not band.any():
        return float("nan")
    return float(np.median(grad_mag[band]))


def profile_scan(
    image_path: Path,
    component_map: np.ndarray,
    ring_mm: float = 3.0,
    sigma_mm: float = 1.0,
    band_iters: int = 1,
) -> pd.DataFrame:
    """Volume, contrast and sharpness of every lesion of one scan."""
    img = nib.load(str(image_path))
    image = np.asarray(img.get_fdata())
    spacing = tuple(float(z) for z in img.header.get_zooms()[:3])
    if image.shape != component_map.shape:
        raise ValueError(f"{image_path.name}: image {image.shape} and mask "
                         f"{component_map.shape} differ in shape")

    # Head mask: voxels above zero (MSLesSeg images are skull-stripped).
    brain = image > 0
    if not brain.any():
        brain = image != 0
    if not brain.any():
        brain = np.ones_like(brain)
    image_norm = zscore_normalize(image, brain)
    grad_mag = gradient_magnitude(image_norm, spacing, sigma_mm)

    # Work on a box around each lesion. The margin covers the ring and the edge band, so
    # the result is the same as on the full volume.
    margin = [int(np.ceil(ring_mm / s)) + band_iters + 2 for s in spacing]
    voxel_volume = float(np.prod(spacing))
    rows = []
    for lesion_id, box in enumerate(ndimage.find_objects(component_map), start=1):
        if box is None:
            continue
        box = tuple(
            slice(max(sl.start - m, 0), min(sl.stop + m, n))
            for sl, m, n in zip(box, margin, component_map.shape)
        )
        lesion = component_map[box] == lesion_id
        distance_mm = ndimage.distance_transform_edt(~lesion, sampling=spacing)
        ring = (distance_mm > 0) & (distance_mm <= ring_mm) & brain[box]
        rows.append({
            "lesion_id": float(lesion_id),
            "volume_mm3": float(lesion.sum()) * voxel_volume,
            "contrast": lesion_contrast(image_norm[box], lesion, ring),
            "sharpness": lesion_sharpness(grad_mag[box], lesion, band_iters),
        })
    return pd.DataFrame(rows, columns=["lesion_id", "volume_mm3", "contrast", "sharpness"])


def add_clusters(profile: pd.DataFrame, n_clusters: int = 2, seed: int = 42) -> pd.DataFrame:
    """KMeans on standardized (sharpness, volume, contrast).

    Lesions with a NaN measure get no cluster. Clusters are renumbered by mean volume
    (0 = smallest lesions), so the numbers do not swap between runs.
    """
    profile = profile.copy()
    profile["cluster"] = pd.array([pd.NA] * len(profile), dtype="Int64")
    ok = profile[CLUSTER_FEATURES].notna().all(axis=1)
    if ok.sum() < n_clusters:
        print(f"Only {int(ok.sum())} lesions with all measures: no clusters.")
        return profile
    features = StandardScaler().fit_transform(profile.loc[ok, CLUSTER_FEATURES].values)
    labels = KMeans(n_clusters=n_clusters, random_state=seed, n_init=10).fit(features).labels_
    mean_volume = profile.loc[ok, "volume_mm3"].groupby(labels).mean()
    order = {old: new for new, old in enumerate(mean_volume.sort_values().index)}
    profile.loc[ok, "cluster"] = [order[label] for label in labels]
    return profile


# ---------------------------------------------------------------------------
# Patients
# ---------------------------------------------------------------------------
def find_image(timepoint_dir: Path, modality: str) -> Path:
    """The image file of the given modality, e.g. P13_T1_FLAIR.nii.gz."""
    matches = sorted(
        p for pattern in (f"*_{modality}.nii.gz", f"*_{modality}.nii")
        for p in timepoint_dir.rglob(pattern)
    )
    if len(matches) != 1:
        raise FileNotFoundError(
            f"Expected one *_{modality}.nii(.gz) in {timepoint_dir}, found {len(matches)}"
        )
    return matches[0]


def profile_patient(
    patient_id: str,
    items: list[TimepointMask],
    output_dir: Path,
    config: MatchConfig,
    modality: str,
) -> pd.DataFrame:
    """Track the lesions of one patient and measure them at every timepoint."""
    _, long_tracks = process_patient(patient_id, items, output_dir, config)
    global_ids = {
        (row.timepoint, int(row.component_id)): row.global_lesion_id
        for row in long_tracks.dropna(subset=["component_id"]).itertuples()
    }

    frames = []
    for item in items:
        cc_path = output_dir / patient_id / "connected_components" / f"{item.timepoint}_cc.nii.gz"
        component_map = np.asarray(nib.load(str(cc_path)).dataobj).astype(np.int32)
        image_path = find_image(item.mask_path.parent, modality)
        scan = profile_scan(image_path, component_map)
        scan_id = f"{patient_id}_{item.timepoint}"
        scan.insert(0, "patient_id", scan_id)
        scan.insert(0, "id", scan_id + "_lesion_" + scan["lesion_id"].astype(int).astype(str))
        scan["global_lesion_id"] = [
            global_ids.get((item.timepoint, int(i))) for i in scan["lesion_id"]
        ]
        frames.append(scan)
        print(f"[{patient_id}] {item.timepoint}: profiled {len(scan)} lesions on {image_path.name}")
    return pd.concat(frames, ignore_index=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Track MS lesions over time and write a lesion profile "
                    "(volume, contrast, sharpness, cluster)."
    )
    parser.add_argument("--data-root", required=True, type=Path,
                        help="Folder with one subfolder per patient, then one per timepoint")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--patient", nargs="+", default=["all"],
                        help='Patient ID(s), e.g. P13 or P13 P26, or "all" (default)')
    parser.add_argument("--modality", default="FLAIR",
                        help="Image used for contrast and sharpness: *_<modality>.nii.gz")
    parser.add_argument("--mask-name", default=None,
                        help="Glob for the mask file if a timepoint folder has several")
    parser.add_argument("--connectivity", default=6, type=int, choices=[6, 18, 26],
                        help="How voxels are joined into one lesion (6 as in the lesion profile)")
    parser.add_argument("--centroid-threshold-mm", default=3.0, type=float)
    parser.add_argument("--surface-threshold-mm", default=2.0, type=float)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = MatchConfig(
        connectivity=args.connectivity,
        centroid_threshold_mm=args.centroid_threshold_mm,
        surface_threshold_mm=args.surface_threshold_mm,
    )

    patients = discover_dataset(args.data_root, mask_name=args.mask_name)
    if not patients:
        raise SystemExit(f"No patient/timepoint masks found in {args.data_root}")
    if args.patient != ["all"]:
        missing = [p for p in args.patient if p not in patients]
        if missing:
            raise SystemExit(f"Not found in {args.data_root}: {', '.join(missing)}")
        patients = {p: patients[p] for p in args.patient}

    frames = []
    for patient_id in sorted(patients, key=natural_sort_key):
        frames.append(profile_patient(
            patient_id, patients[patient_id], args.output_dir, config, args.modality
        ))
    profile = add_clusters(pd.concat(frames, ignore_index=True))[PROFILE_COLUMNS]

    args.output_dir.mkdir(parents=True, exist_ok=True)
    profile.to_csv(args.output_dir / "lesion_profile.csv", index=False)
    for patient_id in patients:
        rows = profile["patient_id"].str.rsplit("_", n=1).str[0] == patient_id
        profile[rows].to_csv(args.output_dir / patient_id / "lesion_profile.csv", index=False)
    print(f"Wrote {args.output_dir / 'lesion_profile.csv'}: {len(profile)} lesions, "
          f"{len(patients)} patient(s)")


if __name__ == "__main__":
    main()
