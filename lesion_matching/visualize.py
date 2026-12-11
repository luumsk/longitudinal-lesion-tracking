"""Interactive visualization of lesion tracks across MRI timepoints.

This script visualizes all timepoints of one patient at once. It supports
showing either all lesion connected components or one tracked lesion selected
by its global lesion ID.

Expected input structure from lesion_component_tracking.py:

    output_dir/
        P1/
            connected_components/
                T1_cc.nii.gz
                T2_cc.nii.gz
                T3_cc.nii.gz
            lesion_tracks_long.csv

Expected MRI structure:

    data_root/
        P1/
            T1/
                P1_T1_FLAIR.nii.gz
            T2/
                P1_T2_FLAIR.nii.gz
            T3/
                P1_T3_FLAIR.nii.gz

The MRI modality can be configured with --modality. The expected image filename
is:

    {patient_id}_{timepoint}_{modality}.nii.gz

For example:

    P1_T1_FLAIR.nii.gz

This script is intended for use inside Jupyter Notebook or JupyterLab because
it uses ipywidgets.IntSlider.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import nibabel as nib
import numpy as np
import pandas as pd
from ipywidgets import IntSlider, interact


class DataNotFoundError(FileNotFoundError):
    """Raised when required MRI or mask data cannot be found."""


def load_nifti(path: Path) -> tuple[np.ndarray, tuple[float, float, float]]:
    """Load a NIfTI file and return data with voxel spacing.

    Parameters
    ----------
    path:
        Path to the NIfTI file.

    Returns
    -------
    data:
        NIfTI data as a NumPy array.
    spacing:
        Voxel spacing from the NIfTI header.
    """
    image = nib.load(str(path))
    data = np.asarray(image.get_fdata())
    spacing = tuple(float(v) for v in image.header.get_zooms()[:3])
    return data, spacing


def normalize_slice(image_slice: np.ndarray) -> np.ndarray:
    """Normalize one MRI slice to [0, 1] using robust percentiles."""
    finite_values = image_slice[np.isfinite(image_slice)]
    if finite_values.size == 0:
        return np.zeros_like(image_slice, dtype=np.float32)

    lower, upper = np.percentile(finite_values, [1, 99])
    if upper <= lower:
        return np.zeros_like(image_slice, dtype=np.float32)

    normalized = (image_slice - lower) / (upper - lower)
    return np.clip(normalized, 0.0, 1.0).astype(np.float32)


def get_patient_dir(root: Path, patient_id: str) -> Path:
    """Return the patient directory and validate that it exists."""
    patient_dir = root / patient_id
    if not patient_dir.exists():
        raise DataNotFoundError(f"Patient directory does not exist: {patient_dir}")
    return patient_dir


def infer_timepoints(patient_output_dir: Path) -> list[str]:
    """Infer available timepoints from connected-component mask names."""
    cc_dir = patient_output_dir / "connected_components"
    if not cc_dir.exists():
        raise DataNotFoundError(f"Connected-component folder missing: {cc_dir}")

    timepoints = []
    for path in sorted(cc_dir.glob("*_cc.nii.gz")):
        timepoints.append(path.name.replace("_cc.nii.gz", ""))

    if not timepoints:
        raise DataNotFoundError(f"No connected-component masks found in {cc_dir}")

    if not 2 <= len(timepoints) <= 5:
        raise ValueError(
            "This visualization is designed for 2-5 timepoints. "
            f"Found {len(timepoints)}: {timepoints}"
        )

    return timepoints


def get_image_path(
    patient_data_dir: Path,
    patient_id: str,
    timepoint: str,
    modality: str,
) -> Path:
    """Get MRI path for a patient, timepoint, and modality."""
    image_name = f"{patient_id}_{timepoint}_{modality}.nii.gz"
    image_path = patient_data_dir / timepoint / image_name
    if not image_path.exists():
        raise DataNotFoundError(f"MRI file does not exist: {image_path}")
    return image_path


def get_cc_path(patient_output_dir: Path, timepoint: str) -> Path:
    """Get connected-component mask path for a patient and timepoint."""
    cc_path = patient_output_dir / "connected_components" / f"{timepoint}_cc.nii.gz"
    if not cc_path.exists():
        raise DataNotFoundError(f"Connected-component mask missing: {cc_path}")
    return cc_path


def load_track_component_map(
    patient_output_dir: Path,
    lesion_id: str,
) -> dict[str, int]:
    """Load component IDs for one global lesion ID from lesion_tracks_long.csv."""
    track_path = patient_output_dir / "lesion_tracks_long.csv"
    if not track_path.exists():
        raise DataNotFoundError(f"Track CSV missing: {track_path}")

    tracks = pd.read_csv(track_path)
    required_columns = {"global_lesion_id", "timepoint", "component_id"}
    missing_columns = required_columns.difference(tracks.columns)
    if missing_columns:
        raise ValueError(
            "Track CSV is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    lesion_rows = tracks[tracks["global_lesion_id"] == lesion_id].copy()
    if lesion_rows.empty:
        raise ValueError(f"Lesion ID was not found in {track_path}: {lesion_id}")

    component_map = {}
    for _, row in lesion_rows.iterrows():
        if pd.isna(row["component_id"]):
            continue
        component_map[str(row["timepoint"])] = int(row["component_id"])

    return component_map


def load_timepoint_label_maps(
    patient_output_dir: Path,
) -> dict[str, dict[int, str]]:
    """Load mapping from local component IDs to global lesion IDs."""
    track_path = patient_output_dir / "lesion_tracks_long.csv"
    if not track_path.exists():
        return {}

    tracks = pd.read_csv(track_path)
    required_columns = {"global_lesion_id", "timepoint", "component_id"}
    missing_columns = required_columns.difference(tracks.columns)
    if missing_columns:
        raise ValueError(
            "Track CSV is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    label_maps: dict[str, dict[int, str]] = {}
    valid_rows = tracks.dropna(subset=["component_id"])

    for _, row in valid_rows.iterrows():
        timepoint = str(row["timepoint"])
        component_id = int(row["component_id"])
        global_lesion_id = str(row["global_lesion_id"])

        if timepoint not in label_maps:
            label_maps[timepoint] = {}
        label_maps[timepoint][component_id] = global_lesion_id

    return label_maps


def load_patient_timepoint_data(
    data_root: Path,
    output_dir: Path,
    patient_id: str,
    modality: str = "FLAIR",
    lesion_id: str | None = None,
) -> tuple[
    list[str],
    list[np.ndarray],
    list[np.ndarray],
    list[dict[int, str]],
]:
    """Load MRI volumes and connected-component masks for one patient.

    If lesion_id is provided, the masks are converted to binary masks for only
    that tracked lesion. Otherwise, all connected components are shown.
    """
    patient_data_dir = get_patient_dir(data_root, patient_id)
    patient_output_dir = get_patient_dir(output_dir, patient_id)
    timepoints = infer_timepoints(patient_output_dir)

    lesion_component_map = None
    if lesion_id is not None:
        lesion_component_map = load_track_component_map(
            patient_output_dir=patient_output_dir,
            lesion_id=lesion_id,
        )
    timepoint_label_maps = load_timepoint_label_maps(patient_output_dir)

    images = []
    masks = []
    label_maps = []

    reference_shape = None
    for timepoint in timepoints:
        image_path = get_image_path(
            patient_data_dir=patient_data_dir,
            patient_id=patient_id,
            timepoint=timepoint,
            modality=modality,
        )
        cc_path = get_cc_path(patient_output_dir, timepoint)

        image, _ = load_nifti(image_path)
        cc_mask, _ = load_nifti(cc_path)
        cc_mask = cc_mask.astype(np.int32)

        if image.shape != cc_mask.shape:
            raise ValueError(
                "Image and connected-component mask shape mismatch for "
                f"patient={patient_id}, timepoint={timepoint}. "
                f"Image shape={image.shape}, mask shape={cc_mask.shape}"
            )

        if reference_shape is None:
            reference_shape = image.shape
        elif image.shape != reference_shape:
            raise ValueError(
                "All timepoints must have the same shape for synchronized "
                f"slice viewing. Expected {reference_shape}, got "
                f"{image.shape} for timepoint {timepoint}."
            )

        if lesion_component_map is not None:
            component_id = lesion_component_map.get(timepoint)
            if component_id is None:
                mask = np.zeros_like(cc_mask, dtype=np.uint8)
            else:
                mask = (cc_mask == component_id).astype(np.uint8)
        else:
            mask = cc_mask.astype(np.int32)

        images.append(image)
        masks.append(mask)

        if lesion_id is not None:
            label_maps.append({1: lesion_id})
        else:
            label_maps.append(timepoint_label_maps.get(timepoint, {}))

    return timepoints, images, masks, label_maps


def get_slice(volume: np.ndarray, slice_index: int, axis: int) -> np.ndarray:
    """Extract one 2D slice from a 3D volume."""
    if axis == 0:
        return volume[slice_index, :, :]
    if axis == 1:
        return volume[:, slice_index, :]
    if axis == 2:
        return volume[:, :, slice_index]
    raise ValueError(f"axis must be 0, 1, or 2. Got: {axis}")


def get_component_center(
    mask_slice: np.ndarray,
    component_id: int,
) -> tuple[float, float] | None:
    """Return the center position of one component in a 2D mask slice."""
    y_coords, x_coords = np.where(mask_slice == component_id)
    if y_coords.size == 0:
        return None

    x_center = float(np.mean(x_coords))
    y_center = float(np.mean(y_coords))
    return x_center, y_center


def get_annotation_positions(
    centers: list[tuple[int, float, float, str]],
    image_shape: tuple[int, int],
) -> dict[int, tuple[float, float, str]]:
    """Place annotation labels outside the brain/image area.

    Labels are split between the left and right sides based on their component
    center. This keeps text outside the image and reduces label overlap.
    """
    height, width = image_shape
    if not centers:
        return {}

    x_margin = max(12.0, 0.08 * width)
    y_margin = max(8.0, 0.04 * height)
    min_gap = max(12.0, 0.045 * height)

    positions: dict[int, tuple[float, float, str]] = {}
    grouped_centers = {
        "left": [],
        "right": [],
    }

    for component_id, x_center, y_center, label in centers:
        side = "left" if x_center < width / 2 else "right"
        grouped_centers[side].append((component_id, x_center, y_center, label))

    for side, side_centers in grouped_centers.items():
        if not side_centers:
            continue

        side_centers = sorted(side_centers, key=lambda item: item[2])
        n_items = len(side_centers)
        y_min = y_margin
        y_max = max(y_min, height - y_margin)

        if n_items == 1:
            y_positions = [side_centers[0][2]]
        else:
            y_positions = np.linspace(y_min, y_max, n_items).tolist()

        for item, y_text in zip(side_centers, y_positions):
            component_id, _, _, _ = item
            if side == "left":
                x_text = -x_margin
                horizontal_alignment = "right"
            else:
                x_text = width + x_margin
                horizontal_alignment = "left"

            y_text = float(np.clip(y_text, y_min, y_max))
            positions[component_id] = (
                float(x_text),
                y_text,
                horizontal_alignment,
            )

        if n_items > 1:
            occupied_span = y_max - y_min
            required_span = min_gap * (n_items - 1)
            if required_span > occupied_span:
                for rank, item in enumerate(side_centers):
                    component_id = item[0]
                    x_text, _, horizontal_alignment = positions[component_id]
                    y_text = y_min + rank * min_gap
                    positions[component_id] = (
                        x_text,
                        float(y_text),
                        horizontal_alignment,
                    )

    return positions


def annotate_component_ids(
    axis_obj: plt.Axes,
    mask_slice: np.ndarray,
    label_map: dict[int, str],
) -> None:
    """Annotate visible lesions outside the image with connector arrows."""
    component_ids = sorted(int(value) for value in np.unique(mask_slice) if value > 0)
    if not component_ids:
        return

    centers = []
    for component_id in component_ids:
        center = get_component_center(mask_slice, component_id)
        if center is None:
            continue

        x_center, y_center = center
        label = label_map.get(component_id, f"CC {component_id}")
        centers.append((component_id, x_center, y_center, label))

    if not centers:
        return

    annotation_positions = get_annotation_positions(
        centers=centers,
        image_shape=mask_slice.shape,
    )

    for component_id, x_center, y_center, label in centers:
        text_position = annotation_positions.get(component_id)
        if text_position is None:
            continue
        
        # DEBUG
        # print("Visible component-label mapping:")
        # for cid in np.unique(mask_slice[mask_slice > 0]):
        #     cid = int(cid)
        #     print(cid, "->", label_map.get(cid, f"CC {cid}"))   



        x_text, y_text, horizontal_alignment = text_position
        axis_obj.annotate(
            label,
            xy=(x_center, y_center),
            xytext=(x_text, y_text),
            color="yellow",
            fontsize=8,
            fontweight="bold",
            ha=horizontal_alignment,
            va="center",
            annotation_clip=False,
            clip_on=False,
            arrowprops={
                "arrowstyle": "-",
                "color": "yellow",
                "linewidth": 1.0,
                "shrinkA": 2,
                "shrinkB": 2,
            },
            bbox={
                "boxstyle": "round,pad=0.2",
                "facecolor": "black",
                "edgecolor": "yellow",
                "alpha": 0.65,
            },
        )


def show_timepoint_slices(
    timepoints: list[str],
    images: list[np.ndarray],
    masks: list[np.ndarray],
    label_maps: list[dict[int, str]],
    slice_index: int,
    axis: int,
    patient_id: str,
    lesion_id: str | None,
    alpha: float = 0.6,
) -> None:
    """Plot one synchronized slice across all timepoints."""
    single_lesion_cmap = ListedColormap(["red"])
    multi_lesion_cmap = "tab20"
    n_timepoints = len(timepoints)
    fig, axes = plt.subplots(
        1,
        n_timepoints,
        figsize=(4.5 * n_timepoints, 4.5),
        squeeze=False,
    )

    for index, timepoint in enumerate(timepoints):
        axis_obj = axes[0, index]
        image_slice = get_slice(images[index], slice_index, axis)
        mask_slice = get_slice(masks[index], slice_index, axis)

        image_slice = np.rot90(normalize_slice(image_slice))
        mask_slice = np.rot90(mask_slice)


        overlay = np.ma.masked_where(mask_slice == 0, mask_slice)

        axis_obj.imshow(image_slice, cmap="gray")
        if lesion_id is not None:
            axis_obj.imshow(
                overlay,
                cmap=single_lesion_cmap,
                alpha=alpha,
                vmin=0,
                vmax=1,
                interpolation="nearest",
            )
        else:
            axis_obj.imshow(
                overlay,
                cmap=multi_lesion_cmap,
                alpha=alpha,
                interpolation="nearest",
            )
        annotate_component_ids(
            axis_obj=axis_obj,
            mask_slice=mask_slice,
            label_map=label_maps[index],
        )
        axis_obj.set_title(timepoint)
        height, width = image_slice.shape
        x_margin = max(20.0, 0.18 * width)
        axis_obj.set_xlim(-x_margin, width + x_margin)
        axis_obj.set_ylim(height - 1, 0)
        axis_obj.axis("off")

    title = f"Patient {patient_id}"
    if lesion_id is not None:
        title = f"{title} | Lesion {lesion_id}"
    fig.suptitle(f"{title} | axis={axis}, slice={slice_index}")
    plt.tight_layout(rect=[0.02, 0.02, 0.98, 0.92])
    plt.show()


def visualize_patient(
    data_root: str | Path,
    output_dir: str | Path,
    patient_id: str,
    lesion_id: str | None = None,
    modality: str = "FLAIR",
    axis: int = 2,
    alpha: float = 0.6,
) -> None:
    """Create an interactive slice viewer for one patient.

    Parameters
    ----------
    data_root:
        Root directory containing original MRI images.
    output_dir:
        Root directory containing connected-component outputs and track CSVs.
    patient_id:
        Patient folder name, for example "P1".
    lesion_id:
        Optional global lesion ID, for example "P1_L0003". If provided, only
        this lesion track is shown. If omitted, all lesions are shown.
    modality:
        MRI modality name used in filenames, for example "FLAIR". The expected
        filename pattern is {patient_id}_{timepoint}_{modality}.nii.gz.
    axis:
        Slice axis. Use 0 for sagittal, 1 for coronal, 2 for axial.
    alpha:
        Lesion overlay opacity.
    """
    if axis not in (0, 1, 2):
        raise ValueError(f"axis must be 0, 1, or 2. Got: {axis}")

    timepoints, images, masks, label_maps = load_patient_timepoint_data(
        data_root=Path(data_root),
        output_dir=Path(output_dir),
        patient_id=patient_id,
        modality=modality,
        lesion_id=lesion_id,
    )

    max_slice = images[0].shape[axis] - 1
    slider = IntSlider(
        value=max_slice // 2,
        min=0,
        max=max_slice,
        step=1,
        description="Slice",
        continuous_update=False,
    )

    interact(
        lambda slice_index: show_timepoint_slices(
            timepoints=timepoints,
            images=images,
            masks=masks,
            label_maps=label_maps,
            slice_index=slice_index,
            axis=axis,
            patient_id=patient_id,
            lesion_id=lesion_id,
            alpha=alpha,
        ),
        slice_index=slider,
    )


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Visualize lesion connected components across timepoints."
    )
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--patient-id", required=True)
    parser.add_argument("--lesion-id", default=None)
    parser.add_argument("--modality", default="FLAIR")
    parser.add_argument("--axis", default=2, type=int, choices=[0, 1, 2])
    parser.add_argument("--alpha", default=0.6, type=float)
    return parser.parse_args()


def main() -> None:
    """Run the interactive viewer.

    Note
    ----
    This function should be executed in a Jupyter environment. In a normal
    terminal, ipywidgets sliders may not display correctly.
    """
    args = parse_args()
    visualize_patient(
        data_root=args.data_root,
        output_dir=args.output_dir,
        patient_id=args.patient_id,
        lesion_id=args.lesion_id,
        modality=args.modality,
        axis=args.axis,
        alpha=args.alpha,
    )


if __name__ == "__main__":
    main()