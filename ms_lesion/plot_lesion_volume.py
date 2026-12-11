"""Plot each tracked MS lesion over time: one figure and one text table per lesion.

Top row: a zoomed crop of the MRI (FLAIR by default) around the lesion at every timepoint,
on the same axial slice, with the lesion outlined (other lesions in grey).
Bottom: the lesion volume over time. Each point is coloured by its change label from
lesion_tracking.py (new, growing, stable, shrinking, disappeared).

Reads the output of lesion_tracking.py or lesion_profile.py
(OUTPUT_DIR/<patient>/connected_components/ and lesion_tracks_long.csv) and writes
OUTPUT_DIR/<patient>/plots/lesion_volume_<global_lesion_id>.png and .txt.
Without --data-root only the volume curve is drawn.

Usage:
    python ms_lesion/plot_lesion_volume.py --tracking-dir output/lesion_tracking \
        --data-root DATA_ROOT                               # every patient, every lesion seen twice or more
    python ms_lesion/plot_lesion_volume.py --tracking-dir output/lesion_tracking \
        --data-root DATA_ROOT --patient P2 --lesion-id P2_L0012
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
from matplotlib.lines import Line2D

# Same palette as brain_tumor/plot_tumor_volume.py.
SURFACE = "#fcfcfb"
INK_PRIMARY = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRIDLINE = "#e1e0d9"
AXIS_LINE = "#c3c2b7"
VOLUME_COLOR = "#2a78d6"
LESION_OUTLINE = "#f08c00"

EVENT_COLOR = {
    "new": "#2a78d6",
    "growing": "#d03b3b",
    "stable": "#898781",
    "shrinking": "#2f9e44",
    "disappeared": "#0b0b0b",
}


def natural_key(name: str) -> tuple:
    digits = "".join(c for c in name if c.isdigit())
    return (int(digits) if digits else 0, name)


def load_patient(tracking_dir: Path, patient: str, data_root: Path | None, modality: str):
    res = tracking_dir / patient
    tracks = pd.read_csv(res / "lesion_tracks_long.csv")
    timepoints = sorted(tracks.timepoint.unique(), key=natural_key)
    cc = {t: np.asarray(nib.load(res / "connected_components" / f"{t}_cc.nii.gz").dataobj)
          for t in timepoints}
    spacing = nib.load(res / "connected_components" / f"{timepoints[0]}_cc.nii.gz").header.get_zooms()[:3]
    img = None
    if data_root is not None:
        img = {t: np.asarray(nib.load(data_root / patient / t / f"{patient}_{t}_{modality}.nii.gz").dataobj,
                             dtype=np.float32)
               for t in timepoints}
    return tracks, timepoints, cc, img, np.asarray(spacing, dtype=float)


def lesion_centre(track: pd.DataFrame, cc: dict[str, np.ndarray]) -> np.ndarray:
    """Voxel centre of the lesion at the timepoint where it is largest."""
    present = track.dropna(subset=["component_id"])
    biggest = present.loc[present.volume_mm3.idxmax()]
    coords = np.argwhere(cc[biggest.timepoint] == int(biggest.component_id))
    centre = coords.mean(axis=0)
    # Use the axial slice where the lesion is widest, not the mean, so the crop shows its full extent.
    z_values, counts = np.unique(coords[:, 2], return_counts=True)
    centre[2] = z_values[np.argmax(counts)]
    return np.round(centre).astype(int)


def summary_text(lesion_id: str, track: pd.DataFrame) -> str:
    lines = [f"LESION VOLUME SUMMARY -- {lesion_id}", "=" * 50, "",
             f"{'Timepoint':10s} {'Volume (mm3)':>13s} {'Change':>9s}  Event", "-" * 50]
    previous = np.nan
    for r in track.itertuples():
        volume = r.volume_mm3 if pd.notna(r.component_id) else np.nan
        if np.isfinite(volume) and np.isfinite(previous) and previous > 0:
            change = f"{(volume / previous - 1) * 100:+8.0f}%"
        else:
            change = f"{'':>9s}"
        shown = f"{volume:13.1f}" if np.isfinite(volume) else f"{'-':>13s}"
        lines.append(f"{r.timepoint:10s} {shown} {change}  {r.event}")
        previous = volume
    present = track.dropna(subset=["component_id"])
    first, last = present.iloc[0], present.iloc[-1]
    lines += ["", f"Seen at {len(present)} of {len(track)} timepoints.",
              f"First seen {first.timepoint} ({first.volume_mm3:.1f} mm3), "
              f"last seen {last.timepoint} ({last.volume_mm3:.1f} mm3)."]
    return "\n".join(lines)


def plot_lesion(lesion_id: str, track: pd.DataFrame, timepoints: list[str], cc: dict[str, np.ndarray],
                img: dict[str, np.ndarray] | None, spacing: np.ndarray, output: Path, crop_mm: float) -> None:
    track = track.set_index("timepoint").reindex(timepoints).reset_index()
    present = track.component_id.notna().to_numpy()
    volumes = np.where(present, track.volume_mm3.to_numpy(dtype=float), np.nan)
    n = len(timepoints)

    fig = plt.figure(figsize=(max(2.0 * n, 7.0), 5.6 if img is not None else 3.4), dpi=150, facecolor=SURFACE)
    if img is not None:
        grid = fig.add_gridspec(2, n, height_ratios=[1, 1.15], hspace=0.22, wspace=0.06)
        cx, cy, z = lesion_centre(track, cc)
        half = np.ceil(crop_mm / 2 / spacing[:2]).astype(int)
        shape = cc[timepoints[0]].shape
        xs = slice(max(cx - half[0], 0), min(cx + half[0] + 1, shape[0]))
        ys = slice(max(cy - half[1], 0), min(cy + half[1] + 1, shape[1]))
        for i, t in enumerate(timepoints):
            ax = fig.add_subplot(grid[0, i])
            image = img[t][:, :, z]
            brain = image[image > 0]
            lo, hi = np.percentile(brain, [1, 99.5]) if brain.size else (0, 1)
            ax.imshow(np.rot90(image[xs, ys]), cmap="gray", vmin=lo, vmax=hi)
            labels = cc[t][:, :, z][xs, ys]
            others = (labels > 0)
            this = np.zeros_like(others)
            if present[i]:
                this = labels == int(track.component_id.iloc[i])
                others &= ~this
            if others.any():
                ax.contour(np.rot90(others), levels=[0.5], colors=["#bbbbbb"], linewidths=0.7)
            if this.any():
                ax.contour(np.rot90(this), levels=[0.5], colors=[LESION_OUTLINE], linewidths=1.8)
            label = f"{volumes[i]:.0f} mm³" if present[i] else "not found"
            ax.set_title(f"{t}\n{label}", fontsize=9.5, color=INK_PRIMARY if present[i] else INK_MUTED)
            ax.set_xticks([])
            ax.set_yticks([])
            for side in ax.spines.values():
                side.set_color(EVENT_COLOR.get(track.event.iloc[i], AXIS_LINE))
                side.set_linewidth(2.0 if track.event.iloc[i] in EVENT_COLOR else 0.8)
        ax_v = fig.add_subplot(grid[1, :])
        fig.text(0.125, 0.965, f"Axial slice {z}, {crop_mm:.0f} mm field of view; frame colour = change label",
                 fontsize=8.5, color=INK_SECONDARY)
    else:
        ax_v = fig.add_subplot(1, 1, 1)

    fig.suptitle(f"Lesion volume over time — {lesion_id}", x=0.125, ha="left", y=1.02,
                 fontsize=13, color=INK_PRIMARY)

    x = np.arange(n)
    ax_v.set_facecolor(SURFACE)
    ax_v.plot(x, volumes, "-", color=VOLUME_COLOR, lw=2.2, zorder=2)
    for i in range(n):
        event = track.event.iloc[i]
        if present[i]:
            ax_v.plot(x[i], volumes[i], "o", ms=8, color=EVENT_COLOR.get(event, VOLUME_COLOR),
                      mec="white", mew=1.2, zorder=3)
            if i > 0 and present[i - 1] and volumes[i - 1] > 0:
                pct = (volumes[i] / volumes[i - 1] - 1) * 100
                ax_v.annotate(f"{pct:+.0f}%", (x[i], volumes[i]), xytext=(0, 9), textcoords="offset points",
                              ha="center", fontsize=8, color=INK_SECONDARY)
        elif event == "disappeared":
            ax_v.plot(x[i], 0, "x", ms=8, mew=2, color=EVENT_COLOR["disappeared"], zorder=3)
    top = np.nanmax(volumes)
    ax_v.set_ylim(0, top * 1.25 if top > 0 else 1)
    ax_v.set_xticks(x, timepoints)
    ax_v.set_xlim(-0.4, n - 0.6)
    ax_v.set_ylabel("Lesion volume (mm³)", color=INK_SECONDARY)
    ax_v.tick_params(colors=INK_MUTED)
    ax_v.spines[["top", "right"]].set_visible(False)
    ax_v.spines[["left", "bottom"]].set_color(AXIS_LINE)
    ax_v.grid(axis="y", color=GRIDLINE)
    ax_v.set_axisbelow(True)

    seen = [e for e in EVENT_COLOR if e in set(track.event)]
    handles = [Line2D([], [], marker="x" if e == "disappeared" else "o", ls="", color=EVENT_COLOR[e],
                      mew=2 if e == "disappeared" else 1, ms=7, label=e) for e in seen]
    ax_v.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.0, 1.0), frameon=False, fontsize=8.5)

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


TREND_ORDER = ["growing", "shrinking", "stable", "disappeared", "single timepoint"]


def lesion_changes(tracks: pd.DataFrame, timepoints: list[str], rel: float, abs_mm3: float) -> pd.DataFrame:
    """One row per lesion: first and last volume and the overall trend from first to last timepoint seen.

    growing / shrinking: volume changed by at least abs_mm3 and more than rel (as in lesion_tracking.py);
    disappeared: not found at the last timepoint; single timepoint: seen once only.
    """
    rows = []
    for g, track in tracks.groupby("global_lesion_id"):
        present = track.dropna(subset=["component_id"])
        present = present.iloc[np.argsort([timepoints.index(t) for t in present.timepoint])]
        first, last = present.iloc[0], present.iloc[-1]
        delta = last.volume_mm3 - first.volume_mm3
        if len(present) == 1:
            trend = "single timepoint"
        elif last.timepoint != timepoints[-1]:
            trend = "disappeared"
        elif delta >= abs_mm3 and delta > rel * first.volume_mm3:
            trend = "growing"
        elif -delta >= abs_mm3 and -delta > rel * first.volume_mm3:
            trend = "shrinking"
        else:
            trend = "stable"
        rows.append({"patient_id": track.patient_id.iloc[0], "global_lesion_id": g,
                     "first_timepoint": first.timepoint, "last_timepoint": last.timepoint,
                     "n_timepoints_seen": len(present), "first_volume_mm3": first.volume_mm3,
                     "last_volume_mm3": last.volume_mm3, "change_mm3": delta,
                     "change_pct": 100 * delta / first.volume_mm3 if first.volume_mm3 > 0 else np.nan,
                     "max_volume_mm3": present.volume_mm3.max(), "overall_trend": trend})
    out = pd.DataFrame(rows)
    out["_order"] = out.overall_trend.map(TREND_ORDER.index)
    return out.sort_values(["_order", "change_mm3", "max_volume_mm3"],
                           ascending=[True, False, False]).drop(columns="_order").reset_index(drop=True)


def plot_overview(patient: str, tracks: pd.DataFrame, timepoints: list[str], changes: pd.DataFrame,
                  output: Path) -> None:
    """Grid of all lesions (rows) by timepoint (columns), each cell coloured by its change label."""
    n_rows, n = len(changes), len(timepoints)
    fig, ax = plt.subplots(figsize=(1.05 * n + 4.6, 0.26 * n_rows + 1.6), dpi=150, facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    by_id = tracks.set_index(["global_lesion_id", "timepoint"])
    for row, c in enumerate(changes.itertuples()):
        for col, t in enumerate(timepoints):
            r = by_id.loc[(c.global_lesion_id, t)] if (c.global_lesion_id, t) in by_id.index else None
            event = r.event if r is not None else "absent"
            if event in EVENT_COLOR:
                ax.add_patch(plt.Rectangle((col - 0.46, row - 0.42), 0.92, 0.84, color=EVENT_COLOR[event],
                                           alpha=0.85 if event != "stable" else 0.55, lw=0))
            if r is not None and pd.notna(r.component_id):
                ax.text(col, row, f"{r.volume_mm3:.0f}", ha="center", va="center", fontsize=7, color="white")
        colour = {"growing": EVENT_COLOR["growing"], "shrinking": EVENT_COLOR["shrinking"]}.get(
            c.overall_trend, INK_SECONDARY)
        summary = c.overall_trend if c.overall_trend in ("disappeared", "single timepoint") else \
            f"{c.overall_trend} {c.change_pct:+.0f}%"
        ax.text(n - 0.3, row, summary, va="center", fontsize=7.5, color=colour,
                fontweight="bold" if c.overall_trend in ("growing", "shrinking") else "normal")
    ax.set_xlim(-0.5, n + 1.4)
    ax.set_ylim(n_rows - 0.5, -0.5)
    ax.set_xticks(range(n), timepoints)
    ax.xaxis.tick_top()
    ax.set_yticks(range(n_rows), [g.split("_")[-1] for g in changes.global_lesion_id], fontsize=7.5)
    ax.tick_params(length=0, colors=INK_SECONDARY)
    for side in ax.spines.values():
        side.set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=EVENT_COLOR[e], label=e) for e in EVENT_COLOR]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.4, 0.0), ncol=len(handles),
              frameon=False, fontsize=8, handlelength=1.2)
    counts = changes.overall_trend.value_counts()
    sub = ", ".join(f"{counts[t]} {t}" for t in TREND_ORDER if t in counts)
    ax.set_title(f"Lesion changes — {patient}\n{sub}  (cells: volume in mm³; right: first vs last seen)",
                 loc="left", fontsize=10, color=INK_PRIMARY, pad=22)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def plot_patient(tracking_dir: Path, patient: str, data_root: Path | None, output_dir: Path | None,
                 lesion_ids: list[str] | None, min_timepoints: int, modality: str, crop_mm: float,
                 rel: float = 0.25, abs_mm3: float = 3.0, per_lesion: bool = True) -> pd.DataFrame:
    tracks, timepoints, cc, img, spacing = load_patient(tracking_dir, patient,
                                                        data_root if per_lesion else None, modality)
    out = (output_dir / patient) if output_dir else tracking_dir / patient / "plots"
    changes = lesion_changes(tracks, timepoints, rel, abs_mm3)
    out.mkdir(parents=True, exist_ok=True)
    changes.to_csv(out / "lesion_changes.csv", index=False, float_format="%.2f")
    plot_overview(patient, tracks, timepoints, changes, out / "lesion_changes.png")
    n_seen = tracks.dropna(subset=["component_id"]).groupby("global_lesion_id").size()
    if not per_lesion:
        wanted = []
    elif lesion_ids:
        wanted = [g for g in lesion_ids if g in n_seen.index]
    else:
        wanted = sorted(n_seen[n_seen >= min_timepoints].index)
    for g in wanted:
        track = tracks[tracks.global_lesion_id == g]
        plot_lesion(g, track, timepoints, cc, img, spacing, out / f"lesion_volume_{g}.png", crop_mm)
        ordered = track.set_index("timepoint").reindex(timepoints).reset_index()
        ordered["event"] = ordered.event.fillna("absent")
        (out / f"lesion_volume_{g}.txt").write_text(summary_text(g, ordered) + "\n")
    counts = changes.overall_trend.value_counts()
    print(f"{patient}: " + ", ".join(f"{counts[t]} {t}" for t in TREND_ORDER if t in counts)
          + f"; {len(wanted)} lesion plot(s) in {out}")
    return changes


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot the volume over time of each tracked MS lesion.")
    parser.add_argument("--tracking-dir", required=True, type=Path,
                        help="OUTPUT_DIR of lesion_tracking.py or lesion_profile.py")
    parser.add_argument("--data-root", type=Path, default=None,
                        help="Images as DATA_ROOT/<patient>/<T>/<patient>_<T>_<modality>.nii.gz. "
                             "Without it only the volume curve is drawn")
    parser.add_argument("--patient", nargs="+", default=None, help="Patients to plot (default: all)")
    parser.add_argument("--lesion-id", nargs="+", default=None,
                        help="Only these tracks, e.g. P2_L0012 (default: all tracks seen at --min-timepoints)")
    parser.add_argument("--min-timepoints", type=int, default=2,
                        help="Plot tracks seen at this many timepoints or more (default: 2)")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="Write to OUTPUT_DIR/<patient>/ (default: TRACKING_DIR/<patient>/plots/)")
    parser.add_argument("--modality", default="FLAIR")
    parser.add_argument("--crop-mm", type=float, default=40.0, help="Width of the image crop (default: 40 mm)")
    parser.add_argument("--overview-only", action="store_true",
                        help="Write only lesion_changes.png/.csv, not one figure per lesion")
    parser.add_argument("--relative-change-threshold", type=float, default=0.25,
                        help="Overall trend: relative change needed to call growing/shrinking (default: 0.25)")
    parser.add_argument("--absolute-change-threshold-mm3", type=float, default=3.0,
                        help="Overall trend: absolute change (mm³) needed as well (default: 3)")
    args = parser.parse_args()

    patients = args.patient or sorted((p.name for p in args.tracking_dir.iterdir()
                                       if (p / "lesion_tracks_long.csv").is_file()), key=natural_key)
    if args.lesion_id and not args.patient:
        patients = sorted({g.rsplit("_L", 1)[0] for g in args.lesion_id}, key=natural_key)
    if not patients:
        raise SystemExit(f"No lesion_tracks_long.csv found under {args.tracking_dir}")
    changes = pd.concat([
        plot_patient(args.tracking_dir, p, args.data_root, args.output_dir, args.lesion_id,
                     0 if args.overview_only else args.min_timepoints, args.modality, args.crop_mm,
                     args.relative_change_threshold, args.absolute_change_threshold_mm3,
                     per_lesion=not args.overview_only)
        for p in patients], ignore_index=True)
    combined = (args.output_dir or args.tracking_dir) / "all_lesion_changes.csv"
    changes.to_csv(combined, index=False, float_format="%.2f")
    print(f"Done. All patients: {combined}")


if __name__ == "__main__":
    main()
