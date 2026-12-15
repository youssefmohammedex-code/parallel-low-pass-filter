#!/usr/bin/env python3
"""Draws the report's charts as PNG files (Member 5).

Same data and colours as results.xlsx, but as images that go straight into the report.
Writes to report/figures/:

    scaling_k<k>.png        time, speedup and efficiency against threads/processes (one per k)
    kernel_size.png         time and speedup against k at a fixed worker count (bonus)
    image_size.png          speedup on every image size (shows where MPI loses)
    mpi_breakdown.png       scatter / halo / blur / gather per process count
    openmp_schedules.png    static vs dynamic vs guided (if more than one was measured)

Usage:  python benchmarks/make_charts.py [--image 4k_color.png] [--workers 8]
"""
import argparse
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench_data import LABEL, Results  # noqa: E402

COLOR = {"sequential": "#257de0", "openmp": "#f47230", "mpi": "#00b894", "ideal": "#999999"}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.edgecolor": "#bbbbbb", "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "figure.dpi": 150, "savefig.bbox": "tight",
})


def plot_line(ax, xs, ys, key, label=None, dashed=False):
    pts = [(x, y) for x, y in zip(xs, ys) if y is not None]
    if not pts:
        return
    x, y = zip(*pts)
    ax.plot(x, y, color=COLOR[key], lw=2, ls="--" if dashed else "-",
            marker=None if dashed else "o", ms=5, label=label or LABEL.get(key, key),
            markeredgecolor="white", markeredgewidth=1)


def workers_axis(ax, ws):
    ax.set_xscale("log", base=2)
    ax.set_xticks(ws)
    ax.set_xticklabels([str(w) for w in ws])
    ax.minorticks_off()
    ax.set_xlabel("Threads (OpenMP) / processes (MPI)")


def scaling(R, k, out):
    img, ws = R.main_image, R.workers
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.8))
    seq = R.time(img, k, "sequential")

    ax = axes[0]
    if seq:
        ax.axhline(seq, color=COLOR["sequential"], lw=2, ls="--", label="Sequential")
    plot_line(ax, R.threads, [R.time(img, k, "openmp", w) for w in R.threads], "openmp")
    plot_line(ax, R.procs, [R.time(img, k, "mpi", w) for w in R.procs], "mpi")
    ax.set_ylabel("Time (ms)")
    ax.set_ylim(bottom=0)
    ax.set_title("Time (lower is better)")

    ax = axes[1]
    plot_line(ax, ws, ws, "ideal", "Ideal", dashed=True)
    plot_line(ax, R.threads, [R.speedup(img, k, "openmp", w) for w in R.threads], "openmp")
    plot_line(ax, R.procs, [R.speedup(img, k, "mpi", w) for w in R.procs], "mpi")
    ax.set_ylabel("Speedup (×)")
    ax.set_ylim(bottom=0)
    ax.set_title("Speedup = sequential ÷ parallel")

    ax = axes[2]
    plot_line(ax, ws, [1] * len(ws), "ideal", "Ideal", dashed=True)
    plot_line(ax, R.threads, [R.efficiency(img, k, "openmp", w) for w in R.threads], "openmp")
    plot_line(ax, R.procs, [R.efficiency(img, k, "mpi", w) for w in R.procs], "mpi")
    ax.set_ylabel("Efficiency")
    ax.set_ylim(0, 1.2)
    ax.set_title("Efficiency = speedup ÷ workers")

    for ax in axes:
        workers_axis(ax, ws)
        ax.legend(loc="best", fontsize=9)
    fig.suptitle(f"{img} ({R.image_label(img)}), kernel {k}×{k}", fontsize=12, color=TEXT, y=1.02)
    fig.savefig(out)
    plt.close(fig)


def kernel_size(R, out):
    img, w, ks = R.main_image, R.fixed, R.kernels
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    ax = axes[0]
    plot_line(ax, ks, [R.time(img, k, "sequential") for k in ks], "sequential")
    plot_line(ax, ks, [R.time(img, k, "openmp", w) for k in ks], "openmp", f"OpenMP, {w} threads")
    plot_line(ax, ks, [R.time(img, k, "mpi", w) for k in ks], "mpi", f"MPI, {w} processes")
    ax.set_xlabel("Kernel size k")
    ax.set_ylabel("Time (ms)")
    ax.set_xticks(ks)
    ax.set_ylim(bottom=0)
    ax.set_title("Time against kernel size")
    ax.legend(fontsize=9)

    ax = axes[1]
    x = range(len(ks))
    bw = 0.36
    for i, key in enumerate(("openmp", "mpi")):
        vals = [R.speedup(img, k, key, w) or 0 for k in ks]
        bars = ax.bar([p + (i - 0.5) * bw for p in x], vals, bw - 0.03, color=COLOR[key],
                      label=f"{LABEL[key]}, {w} {'threads' if key == 'openmp' else 'processes'}")
        for b, v in zip(bars, vals):
            if v:
                ax.text(b.get_x() + b.get_width() / 2, v, f"{v:.2f}×", ha="center", va="bottom",
                        fontsize=8, color=TEXT)
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"k={k}" for k in ks])
    ax.set_ylabel("Speedup (×)")
    ax.set_title("Speedup for each k")
    ax.set_ylim(0, max([R.speedup(img, k, key, w) or 0 for k in ks for key in ("openmp", "mpi")] + [1]) * 1.15)
    ax.grid(axis="x", visible=False)
    ax.legend(fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2)
    fig.suptitle(f"Effect of kernel size (bonus): {img}", fontsize=12, color=TEXT, y=1.02)
    fig.savefig(out)
    plt.close(fig)


def image_size(R, out):
    w = R.fixed
    ks = [R.kernels[0], R.kernels[-1]] if len(R.kernels) > 1 else R.kernels
    imgs = [n for n in R.images if R.image_info[n][0] * R.image_info[n][1] >= 64 * 64]
    fig, axes = plt.subplots(1, len(ks), figsize=(6.5 * len(ks), 4), sharey=True)
    axes = axes if len(ks) > 1 else [axes]
    for ax, k in zip(axes, ks):
        x = range(len(imgs))
        bw = 0.38
        for i, key in enumerate(("openmp", "mpi")):
            vals = [R.speedup(n, k, key, w) or 0 for n in imgs]
            ax.bar([p + (i - 0.5) * bw for p in x], vals, bw - 0.03, color=COLOR[key],
                   label=f"{LABEL[key]}, {w} {'threads' if key == 'openmp' else 'processes'}")
        ax.axhline(1, color=TEXT2, lw=1, ls=":")
        ax.text(len(imgs) - 0.5, 1, " no gain", va="bottom", ha="right", fontsize=8, color=TEXT2)
        ax.set_xticks(list(x))
        ax.set_xticklabels([R.image_label(n).replace(" ", "\n", 1) for n in imgs], fontsize=8)
        ax.set_title(f"Kernel {k}×{k}")
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Speedup (×)")
    axes[0].legend(fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    fig.suptitle(f"Speedup by image size, {w} workers (smallest image on the left)",
                 fontsize=12, color=TEXT, y=1.02)
    fig.savefig(out)
    plt.close(fig)


def mpi_breakdown(R, out):
    if not R.procs:
        return
    img = R.main_image
    ks = [R.kernels[0], R.kernels[-1]] if len(R.kernels) > 1 else R.kernels
    parts = [("scatter_ms", "Scatter", "#257de0"), ("halo_ms", "Halo exchange", "#f47230"),
             ("blur_ms", "Blur (slowest rank)", "#00b894"), ("other", "Gather + waiting", "#f2a600")]
    fig, axes = plt.subplots(1, len(ks), figsize=(6 * len(ks), 3.8))
    axes = axes if len(ks) > 1 else [axes]
    for ax, k in zip(axes, ks):
        rows = [R.get(img, k, "mpi", p) for p in R.procs]
        procs = [p for p, r in zip(R.procs, rows) if r]
        rows = [r for r in rows if r]
        bottom = [0.0] * len(rows)
        for key, name, color in parts:
            if key == "other":
                vals = [max(0.0, r["mean_ms"] - (r["scatter_ms"] or 0) - (r["halo_ms"] or 0) - (r["blur_ms"] or 0))
                        for r in rows]
            else:
                vals = [r[key] or 0 for r in rows]
            ax.bar([str(p) for p in procs], vals, 0.6, bottom=bottom, color=color, label=name,
                   edgecolor="white", linewidth=1)
            bottom = [b + v for b, v in zip(bottom, vals)]
        for i, r in enumerate(rows):
            share = 1 - (r["blur_ms"] or 0) / r["mean_ms"]
            ax.text(i, bottom[i], f"{share:.0%}\nnot blur", ha="center", va="bottom", fontsize=7.5, color=TEXT2)
        ax.set_xlabel("Processes")
        ax.set_ylabel("Time (ms)")
        ax.set_title(f"Kernel {k}×{k}")
        ax.set_ylim(0, max(bottom) * 1.2)
        ax.grid(axis="x", visible=False)
    axes[0].legend(fontsize=8.5, loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=4)
    fig.suptitle(f"Where the MPI time goes: {img}", fontsize=12, color=TEXT, y=1.02)
    fig.savefig(out)
    plt.close(fig)


def schedules(R, out):
    if len(R.schedules) < 2:
        return
    img = R.main_image
    cols = {"static": "#257de0", "dynamic": "#f47230", "guided": "#00b894"}
    fig, axes = plt.subplots(1, len(R.kernels), figsize=(4.6 * len(R.kernels), 3.6))
    axes = axes if len(R.kernels) > 1 else [axes]
    for ax, k in zip(axes, R.kernels):
        for s in R.schedules:
            ys = [R.time(img, k, "openmp", t, s) for t in R.threads]
            ax.plot(R.threads, ys, marker="o", ms=5, lw=2, color=cols.get(s, "#6a4ce2"), label=s,
                    markeredgecolor="white")
        workers_axis(ax, R.threads)
        ax.set_xlabel("Threads")
        ax.set_ylabel("Time (ms)")
        ax.set_ylim(bottom=0)
        ax.set_title(f"Kernel {k}×{k}")
    axes[0].legend(fontsize=9)
    fig.suptitle(f"OpenMP schedules: {img}", fontsize=12, color=TEXT, y=1.03)
    fig.savefig(out)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default="benchmarks/results")
    ap.add_argument("--image")
    ap.add_argument("--schedule")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out-dir", default="report/figures")
    a = ap.parse_args()

    R = Results(a.results, a.image, a.schedule, a.workers)
    os.makedirs(a.out_dir, exist_ok=True)
    for k in R.kernels:
        scaling(R, k, os.path.join(a.out_dir, f"scaling_k{k}.png"))
    kernel_size(R, os.path.join(a.out_dir, "kernel_size.png"))
    image_size(R, os.path.join(a.out_dir, "image_size.png"))
    mpi_breakdown(R, os.path.join(a.out_dir, "mpi_breakdown.png"))
    schedules(R, os.path.join(a.out_dir, "openmp_schedules.png"))
    print(f"Charts written to {a.out_dir}/")


if __name__ == "__main__":
    main()
