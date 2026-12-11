

"""
Find lesion IDs that need manual tracking confirmation.

The script scans a directory of lesion instance masks and creates a CSV list of
patient/lesion pairs that may need radiologist review.

Expected mask filename examples:
    P1_T1_MASK.nii.gz
    P1_T2_MASK.nii.gz
    patient001_timepoint0_mask.nii.gz

The script is intentionally filename-pattern tolerant. It extracts:
    - patient ID
    - timepoint
from the filename, then reads integer lesion IDs from each mask.

A lesion is marked for review when:
    1. it appears in only one timepoint,
    2. its volume changes strongly between timepoints,
    3. its centroid shifts strongly between timepoints,
    4. one lesion ID has multiple disconnected components in a timepoint.

Output CSV columns include patient_id, lesion_id, reason, timepoints, volumes,
representative axial slice indices, and centroid coordinates.
"""

from __future__ import annotations

import argparse
import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import nibabel as nib
import numpy as np
from scipy import ndimage


@dataclass(frozen=True)
class LesionInfo:
    """Summary information for one lesion ID at one timepoint."""

    patient_id: str
    timepoint: str
    lesion_id: int
    volume_voxels: int
    centroid_zyx: tuple[float, float, float]
    representative_slice_z: int
    slice_range_z: tuple[int, int]
    n_components: int
    mask_file: str


@dataclass(frozen=True)
class ReviewCase:
    """A patient/lesion pair that should be checked manually."""

    patient_id: str
    lesion_id: int
    reason: str
    timepoints: str
    volumes: str
    representative_slices_z: str
    slice_ranges_z: str
    centroids_zyx: str
    mask_files: str


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Find ambiguous lesion-tracking cases for manual review."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help="Root directory containing NIfTI lesion instance masks.",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=Path("lesions_to_check.csv"),
        help="Path to save the output CSV file.",
    )
    parser.add_argument(
        "--mask-keywords",
        nargs="+",
        default=["mask", "seg", "label", "lesion"],
        help="Filename keywords used to identify mask files.",
    )
    parser.add_argument(
        "--volume-change-ratio",
        type=float,
        default=3.0,
        help=(
            "Flag lesion if max volume / min volume across timepoints is "
            "greater than this value."
        ),
    )
    parser.add_argument(
        "--centroid-shift-voxels",
        type=float,
        default=10.0,
        help=(
            "Flag lesion if centroid shift between consecutive timepoints "
            "is greater than this value, measured in voxels."
        ),
    )
    parser.add_argument(
        "--min-lesion-volume",
        type=int,
        default=1,
        help="Ignore lesion IDs smaller than this voxel volume.",
    )
    return parser.parse_args()


def find_mask_files(
    input_dir: Path,
    mask_keywords: Iterable[str],
) -> list[Path]:
    """Find NIfTI files that look like lesion masks."""
    keywords = [keyword.lower() for keyword in mask_keywords]
    files = []

    for path in input_dir.rglob("*.nii*"):
        name = path.name.lower()
        if any(keyword in name for keyword in keywords):
            files.append(path)

    return sorted(files)


def parse_patient_and_timepoint(path: Path) -> tuple[str, str]:
    """
    Extract patient ID and timepoint from a filename.

    This function supports common patterns such as:
        P1_T1_MASK.nii.gz
        P001_T2_lesion.nii.gz
        patient001_timepoint0_mask.nii.gz

    If no explicit timepoint is found, the parent folder name is used as a
    fallback timepoint. If no patient-like token is found, the first filename
    token is used as a fallback patient ID.
    """
    stem = path.name
    stem = re.sub(r"\.nii(\.gz)?$", "", stem, flags=re.IGNORECASE)
    tokens = re.split(r"[_\-\s]+", stem)

    patient_id = None
    timepoint = None

    patient_patterns = [
        r"^(p\d+)$",
        r"^(patient\d+)$",
        r"^(sub\d+)$",
        r"^(subject\d+)$",
    ]
    timepoint_patterns = [
        r"^(t\d+)$",
        r"^(tp\d+)$",
        r"^(timepoint\d+)$",
        r"^(visit\d+)$",
    ]

    for token in tokens:
        token_lower = token.lower()
        if patient_id is None:
            if any(re.match(pattern, token_lower) for pattern in patient_patterns):
                patient_id = token
        if timepoint is None:
            if any(re.match(pattern, token_lower) for pattern in timepoint_patterns):
                timepoint = token

    if patient_id is None:
        patient_id = tokens[0]

    if timepoint is None:
        timepoint = path.parent.name

    return patient_id, timepoint


def get_representative_slice_z(mask: np.ndarray) -> int:
    """Return the axial slice index with the largest lesion area."""
    slice_areas = mask.sum(axis=(1, 2))
    return int(np.argmax(slice_areas))


def summarize_lesions(
    mask_file: Path,
    min_lesion_volume: int,
) -> list[LesionInfo]:
    """Summarize all non-zero lesion IDs in one instance mask."""
    patient_id, timepoint = parse_patient_and_timepoint(mask_file)
    image = nib.load(str(mask_file))
    data = image.get_fdata()

    if data.ndim != 3:
        raise ValueError(f"Expected 3D mask, got shape {data.shape}: {mask_file}")

    data = np.rint(data).astype(np.int32)
    lesion_ids = sorted(int(value) for value in np.unique(data) if value > 0)

    lesion_infos = []
    for lesion_id in lesion_ids:
        lesion_mask = data == lesion_id
        volume = int(lesion_mask.sum())

        if volume < min_lesion_volume:
            continue

        coords = np.argwhere(lesion_mask)
        centroid = tuple(float(value) for value in coords.mean(axis=0))
        z_min = int(coords[:, 0].min())
        z_max = int(coords[:, 0].max())
        representative_slice = get_representative_slice_z(lesion_mask)

        _, n_components = ndimage.label(lesion_mask)

        lesion_infos.append(
            LesionInfo(
                patient_id=patient_id,
                timepoint=timepoint,
                lesion_id=lesion_id,
                volume_voxels=volume,
                centroid_zyx=centroid,
                representative_slice_z=representative_slice,
                slice_range_z=(z_min, z_max),
                n_components=int(n_components),
                mask_file=str(mask_file),
            )
        )

    return lesion_infos


def sort_timepoint_key(timepoint: str) -> tuple[int, str]:
    """Sort timepoints naturally by their numeric part when possible."""
    match = re.search(r"\d+", timepoint)
    if match:
        return int(match.group()), timepoint
    return 10**9, timepoint


def format_tuple(values: tuple[float, ...], ndigits: int = 2) -> str:
    """Format a tuple of float values for CSV output."""
    return "(" + ", ".join(f"{value:.{ndigits}f}" for value in values) + ")"


def make_review_case(
    patient_id: str,
    lesion_id: int,
    reason: str,
    infos: list[LesionInfo],
) -> ReviewCase:
    """Create one CSV-ready review case."""
    infos = sorted(infos, key=lambda item: sort_timepoint_key(item.timepoint))

    return ReviewCase(
        patient_id=patient_id,
        lesion_id=lesion_id,
        reason=reason,
        timepoints="; ".join(info.timepoint for info in infos),
        volumes="; ".join(str(info.volume_voxels) for info in infos),
        representative_slices_z="; ".join(
            str(info.representative_slice_z) for info in infos
        ),
        slice_ranges_z="; ".join(
            f"{info.slice_range_z[0]}-{info.slice_range_z[1]}"
            for info in infos
        ),
        centroids_zyx="; ".join(
            format_tuple(info.centroid_zyx) for info in infos
        ),
        mask_files="; ".join(info.mask_file for info in infos),
    )


def collect_review_cases(
    lesion_infos: list[LesionInfo],
    volume_change_ratio: float,
    centroid_shift_voxels: float,
) -> list[ReviewCase]:
    """Find patient/lesion cases that should be manually checked."""
    grouped: dict[tuple[str, int], list[LesionInfo]] = {}
    patient_timepoints: dict[str, set[str]] = {}

    for info in lesion_infos:
        grouped.setdefault((info.patient_id, info.lesion_id), []).append(info)
        patient_timepoints.setdefault(info.patient_id, set()).add(info.timepoint)

    review_cases = []

    for (patient_id, lesion_id), infos in sorted(grouped.items()):
        infos = sorted(infos, key=lambda item: sort_timepoint_key(item.timepoint))
        reasons = []
        observed_timepoints = {info.timepoint for info in infos}
        all_timepoints = patient_timepoints[patient_id]

        if len(observed_timepoints) < len(all_timepoints):
            missing = sorted(all_timepoints - observed_timepoints, key=sort_timepoint_key)
            reasons.append("missing_in_timepoints=" + "|".join(missing))

        volumes = [info.volume_voxels for info in infos]
        min_volume = min(volumes)
        max_volume = max(volumes)
        if min_volume > 0 and max_volume / min_volume > volume_change_ratio:
            reasons.append(
                f"large_volume_change={max_volume / min_volume:.2f}x"
            )

        for previous, current in zip(infos[:-1], infos[1:]):
            previous_centroid = np.array(previous.centroid_zyx)
            current_centroid = np.array(current.centroid_zyx)
            shift = float(np.linalg.norm(current_centroid - previous_centroid))

            if shift > centroid_shift_voxels:
                reasons.append(
                    "large_centroid_shift="
                    f"{previous.timepoint}->{current.timepoint}:{shift:.2f}vox"
                )

        component_issues = [
            f"{info.timepoint}:{info.n_components}cc"
            for info in infos
            if info.n_components > 1
        ]
        if component_issues:
            reasons.append("multiple_components=" + "|".join(component_issues))

        if reasons:
            review_cases.append(
                make_review_case(
                    patient_id=patient_id,
                    lesion_id=lesion_id,
                    reason="; ".join(reasons),
                    infos=infos,
                )
            )

    return review_cases


def write_review_cases(output_csv: Path, review_cases: list[ReviewCase]) -> None:
    """Write review cases to CSV."""
    output_csv.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "patient_id",
        "lesion_id",
        "reason",
        "timepoints",
        "volumes",
        "representative_slices_z",
        "slice_ranges_z",
        "centroids_zyx",
        "mask_files",
    ]

    with output_csv.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for case in review_cases:
            writer.writerow(case.__dict__)


def main() -> None:
    """Run the lesion-tracking review search."""
    args = parse_args()

    mask_files = find_mask_files(args.input_dir, args.mask_keywords)
    if not mask_files:
        raise FileNotFoundError(
            "No mask files found. Try changing --mask-keywords."
        )

    all_lesion_infos = []
    failed_files = []

    for mask_file in mask_files:
        try:
            all_lesion_infos.extend(
                summarize_lesions(
                    mask_file=mask_file,
                    min_lesion_volume=args.min_lesion_volume,
                )
            )
        except Exception as error:  # noqa: BLE001
            failed_files.append((str(mask_file), str(error)))

    review_cases = collect_review_cases(
        lesion_infos=all_lesion_infos,
        volume_change_ratio=args.volume_change_ratio,
        centroid_shift_voxels=args.centroid_shift_voxels,
    )

    write_review_cases(args.output_csv, review_cases)

    print(f"Mask files found: {len(mask_files)}")
    print(f"Lesion observations found: {len(all_lesion_infos)}")
    print(f"Cases to check: {len(review_cases)}")
    print(f"Saved CSV: {args.output_csv}")

    if failed_files:
        print("\nFiles that could not be processed:")
        for file_path, error in failed_files:
            print(f"- {file_path}: {error}")


if __name__ == "__main__":
    main()