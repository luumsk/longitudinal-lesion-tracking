"""Show one patient's tracked MS lesions on an axial slice at every timepoint.

Left: the MRI (FLAIR by default) at each timepoint with lesion outlines. Lesions that are
matched across timepoints on this slice share a colour; other lesions are grey.
Right: the volume of the coloured lesions over time.

Reads the output of lesion_tracking.py or lesion_profile.py
(OUTPUT_DIR/<patient>/connected_components/ and lesion_tracks_long.csv).

Usage:
    python ms_lesion/plot_lesion_tracks.py --data-root DATA_ROOT --tracking-dir output/lesion_profile \
        --patient P2 --output assets/ms_lesion_tracking_example.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import nibabel as nib
import numpy as np
import pandas as pd

PALETTE = ["#e8590c", "#1c7ed6", "#2f9e44", "#ae3ec9", "#f08c00", "#0c8599", "#c2255c", "#5c940d"]


def best_slice(cc: dict[str, np.ndarray], present: pd.DataFrame, timepoints: list[str]) -> int:
    """Axial slice showing the most lesions that are present at every timepoint."""
    n_tp = present.groupby("global_lesion_id").timepoint.nunique()
    full = present[present.global_lesion_id.isin(n_tp[n_tp == len(timepoints)].index)]
    counts = np.zeros(next(iter(cc.values())).shape[2], dtype=int)
    for _, rows in full.groupby("global_lesion_id"):
        on = np.ones_like(counts, dtype=bool)
        for r in rows.itertuples():
            on &= (cc[r.timepoint] == int(r.component_id)).any(axis=(0, 1))
        counts += on
    return int(np.argmax(counts))


def plot_patient(data_root: Path, tracking_dir: Path, patient: str, output: Path,
                 slice_index: int | None, modality: str) -> int:
    res = tracking_dir / patient
    tracks = pd.read_csv(res / "lesion_tracks_long.csv")
    present = tracks.dropna(subset=["component_id"])
    timepoints = sorted(present.timepoint.unique(), key=lambda t: (len(t), t))
    cc = {t: np.asarray(nib.load(res / "connected_components" / f"{t}_cc.nii.gz").dataobj)
          for t in timepoints}
    img = {t: np.asarray(nib.load(data_root / patient / t / f"{patient}_{t}_{modality}.nii.gz").dataobj,
                         dtype=np.float32)
           for t in timepoints}
    z = best_slice(cc, present, timepoints) if slice_index is None else slice_index

    # Tracks seen on this slice at two or more timepoints get a colour, largest first.
    on_slice: dict[str, int] = {}
    for r in present.itertuples():
        if (cc[r.timepoint][:, :, z] == int(r.component_id)).any():
            on_slice[r.global_lesion_id] = on_slice.get(r.global_lesion_id, 0) + 1
    tracked = sorted((g for g, n in on_slice.items() if n >= 2),
                     key=lambda g: -present[present.global_lesion_id == g].volume_mm3.max())
    colour = {g: PALETTE[i % len(PALETTE)] for i, g in enumerate(tracked)}

    head = np.any([img[t][:, :, z] > 0 for t in timepoints], axis=0)
    xs, ys = np.where(head)
    crop = (slice(max(xs.min() - 3, 0), xs.max() + 4), slice(max(ys.min() - 3, 0), ys.max() + 4))

    fig = plt.figure(figsize=(12, 3.6), dpi=150)
    grid = fig.add_gridspec(1, len(timepoints) + 2,
                            width_ratios=[1] * len(timepoints) + [0.42, 1.3], wspace=0.05)
    for i, t in enumerate(timepoints):
        ax = fig.add_subplot(grid[0, i])
        image = img[t][:, :, z][crop]
        lo, hi = np.percentile(image[image > 0], [1, 99.5])
        ax.imshow(np.rot90(image), cmap="gray", vmin=lo, vmax=hi)
        labels = cc[t][:, :, z][crop]
        for r in present[present.timepoint == t].itertuples():
            mask = np.rot90(labels == int(r.component_id))
            if mask.any():
                tracked_here = r.global_lesion_id in colour
                ax.contour(mask, levels=[0.5], colors=[colour.get(r.global_lesion_id, "#bbbbbb")],
                           linewidths=1.6 if tracked_here else 0.8)
        ax.set_title(t, fontsize=11)
        ax.axis("off")

    ax = fig.add_subplot(grid[0, -1])
    x = np.arange(len(timepoints))
    for g in tracked:
        volume = tracks[tracks.global_lesion_id == g].set_index("timepoint").reindex(timepoints).volume_mm3
        ax.plot(x, volume.values, "-o", color=colour[g], lw=2, ms=5)
        last = volume.dropna()
        ax.annotate(g.split("_")[-1], (timepoints.index(last.index[-1]), last.iloc[-1]),
                    xytext=(6, 0), textcoords="offset points", va="center",
                    fontsize=8.5, color=colour[g], fontweight="bold")
    ax.set_xticks(x, timepoints)
    ax.set_xlim(-0.2, len(timepoints) - 1 + 0.55)
    ax.set_ylabel("Lesion volume (mm³)")
    ax.set_title("Same lesion over time", fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.3)

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return z


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot one patient's tracked lesions over time.")
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--tracking-dir", required=True, type=Path,
                        help="OUTPUT_DIR of lesion_tracking.py or lesion_profile.py")
    parser.add_argument("--patient", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--slice", type=int, default=None,
                        help="Axial slice index (default: the slice with most lesions seen at every timepoint)")
    parser.add_argument("--modality", default="FLAIR")
    args = parser.parse_args()
    z = plot_patient(args.data_root, args.tracking_dir, args.patient, args.output, args.slice, args.modality)
    print(f"Wrote {args.output} (axial slice {z})")


if __name__ == "__main__":
    main()
