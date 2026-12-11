"""Show one patient's tracked MS lesions on an axial slice at every timepoint.

Left: the MRI (FLAIR by default) at each timepoint with lesion outlines. Lesions that are
matched across timepoints on this slice share a colour; other lesions are grey.
Right: the volume of the coloured lesions over time.

Reads the output of lesion_tracking.py or lesion_profile.py
(OUTPUT_DIR/<patient>/connected_components/ and lesion_tracks_long.csv).

Each line is labelled with the lesion's change from its first to its last timepoint
(red: grew, green: shrank, grey: changed by 25 % or less), on a log volume axis.

Usage:
    python ms_lesion/plot_lesion_tracks.py --data-root DATA_ROOT --tracking-dir output/lesion_tracking
        # every patient -> TRACKING_DIR/<patient>/plots/lesion_tracks.png
    python ms_lesion/plot_lesion_tracks.py --data-root DATA_ROOT --tracking-dir output/lesion_profile \
        --patient P2 --output assets/ms_lesion_tracking_example.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
import matplotlib.ticker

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

    # Tracks seen on this slice at two or more timepoints get a colour: the largest, one colour each.
    on_slice: dict[str, int] = {}
    for r in present.itertuples():
        if (cc[r.timepoint][:, :, z] == int(r.component_id)).any():
            on_slice[r.global_lesion_id] = on_slice.get(r.global_lesion_id, 0) + 1
    tracked = sorted((g for g, n in on_slice.items() if n >= 2),
                     key=lambda g: -present[present.global_lesion_id == g].volume_mm3.max())[:len(PALETTE)]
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
    labels = []
    for g in tracked:
        volume = tracks[tracks.global_lesion_id == g].set_index("timepoint").reindex(timepoints).volume_mm3
        ax.plot(x, volume.values, "-o", color=colour[g], lw=2, ms=5)
        last = volume.dropna()
        pct = (last.iloc[-1] / last.iloc[0] - 1) * 100 if last.iloc[0] > 0 else 0.0
        gone = last.index[-1] != timepoints[-1]
        labels.append((np.log10(max(last.iloc[-1], 0.5)), g, pct, gone))
    ax.set_yscale("log")
    ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(base=10, subs=(1, 2, 5)))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    low, high = ax.get_ylim()
    gap = 0.06 * (np.log10(high) - np.log10(low))
    # Push labels apart (in log space) so that small lesions with similar volumes stay readable.
    # All labels go in the right margin, at the height of the lesion's last volume.
    group = sorted(labels)
    ys = [l[0] for l in group]
    for i in range(1, len(ys)):
        ys[i] = max(ys[i], ys[i - 1] + gap)
    shift = max(0.0, ys[-1] - np.log10(high)) if ys else 0.0
    x_text = len(timepoints) - 1
    for (_, g, pct, gone), y in zip(group, ys):
        y -= shift
        tone = "#d03b3b" if pct > 25 else "#2f9e44" if pct < -25 else "#898781"
        ax.annotate(g.split("_")[-1], (x_text, 10 ** y), xytext=(10, 0), textcoords="offset points",
                    va="center", fontsize=8.5, color=colour[g], fontweight="bold", annotation_clip=False)
        ax.annotate(f"{pct:+.0f}%".replace("-", "−") + (" gone" if gone else ""), (x_text, 10 ** y),
                    xytext=(47, 0), textcoords="offset points", va="center", fontsize=8.5,
                    color=tone, fontweight="bold", annotation_clip=False)
    ax.set_xticks(x, timepoints)
    ax.set_xlim(-0.2, len(timepoints) - 1 + 0.2)
    ax.set_ylabel("Lesion volume (mm³, log scale)")
    ax.set_title("Same lesion over time\n(change first → last seen: red grew, green shrank)", fontsize=9.5)
    fig.suptitle(f"{patient}: lesion volume over time (axial slice {z})", x=0.08, ha="left", y=1.04, fontsize=12)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.3)

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return z


def natural_key(name: str) -> tuple:
    digits = "".join(c for c in name if c.isdigit())
    return (int(digits) if digits else 0, name)


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot each patient's tracked lesions over time.")
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--tracking-dir", required=True, type=Path,
                        help="OUTPUT_DIR of lesion_tracking.py or lesion_profile.py")
    parser.add_argument("--patient", nargs="+", default=None,
                        help="Patients to plot (default: all with two or more timepoints)")
    parser.add_argument("--output", type=Path, default=None,
                        help="Output file, for one patient (default: TRACKING_DIR/<patient>/plots/lesion_tracks.png)")
    parser.add_argument("--slice", type=int, default=None,
                        help="Axial slice index (default: the slice with most lesions seen at every timepoint)")
    parser.add_argument("--modality", default="FLAIR")
    args = parser.parse_args()

    patients = args.patient or sorted((p.name for p in args.tracking_dir.iterdir()
                                       if (p / "lesion_tracks_long.csv").is_file()), key=natural_key)
    if args.output and len(patients) != 1:
        raise SystemExit("--output needs exactly one --patient")
    for patient in patients:
        tracks = pd.read_csv(args.tracking_dir / patient / "lesion_tracks_long.csv")
        if tracks.timepoint.nunique() < 2:
            print(f"{patient}: skipped, fewer than 2 timepoints")
            continue
        output = args.output or args.tracking_dir / patient / "plots" / "lesion_tracks.png"
        z = plot_patient(args.data_root, args.tracking_dir, patient, output, args.slice, args.modality)
        print(f"Wrote {output} (axial slice {z})")


if __name__ == "__main__":
    main()
