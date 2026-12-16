#!/usr/bin/env python3
"""Times the sequential, OpenMP and MPI versions on every test image (Member 5).

For every image x kernel size it runs:
    - the sequential program (the baseline every speedup is measured against)
    - the OpenMP program with each thread count (and each schedule, if asked)
    - the MPI program with each process count

Every setting gets one warm-up run, which is not timed. Its output image is
compared pixel by pixel with the sequential output, so a wrong result is caught
before it can end up in the report. Then the setting is run --runs times and the
average is kept.

The times are the programs' own `time_ms` lines (filtering and data movement
only, never loading or saving the PNG), as the team plan asks.

Outputs (in --out-dir):
    runs.csv      every measured run (MPI runs also get the scatter/halo/blur/gather split)
    summary.csv   one row per setting: mean, min, max, std, speedup, efficiency, pixel check
    machine.txt   which computer and settings the numbers come from

Next step:  python benchmarks/make_excel.py   (Excel workbook + charts)

Usage (from the project folder, after a Release build):
    python benchmarks/run_benchmarks.py --bin-dir build/bin/Release
    python benchmarks/run_benchmarks.py --bin-dir out/build/x64-Release/bin --runs 5
    python benchmarks/run_benchmarks.py --quick            # a 1-minute dry run
"""
import argparse
import csv
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
from datetime import datetime

import numpy as np
from PIL import Image


# ---------------------------------------------------------------- helpers

def find_exe(bin_dir, name):
    """Returns the full path of a program, or None if it hasn't been built."""
    for ext in ("", ".exe"):
        p = os.path.join(bin_dir, name + ext)
        if os.path.isfile(p):
            return os.path.abspath(p)
    return None


def run_once(cmd, timeout):
    """Runs a program once.

    Returns (values, None) on success, where values holds time_ms and, for MPI,
    scatter/halo/blur/gather. Returns (None, message) on failure.
    """
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    if p.returncode != 0:
        lines = [ln.strip() for ln in (p.stderr + p.stdout).splitlines() if ln.strip()]
        ours = [ln for ln in lines if ln.startswith("error:")]  # our programs' own messages
        msg = (ours or lines or [f"exit {p.returncode}"])[0]
        return None, msg[:160]
    vals = {}
    for line in p.stdout.splitlines():
        parts = line.split()
        if parts and parts[0] == "time_ms":
            vals["time_ms"] = float(parts[1])
        elif parts and parts[0] == "breakdown_ms":
            for kv in parts[1:]:
                key, val = kv.split("=")
                vals[key] = float(val)
    if "time_ms" not in vals:
        return None, "no time_ms line"
    return vals, None


def pixels(path):
    with Image.open(path) as im:
        return np.asarray(im)


def differing_pixels(ref_path, path):
    """Number of pixels that differ from the sequential output (0 = correct)."""
    a, b = pixels(ref_path), pixels(path)
    if a.shape != b.shape:
        return -1
    if a.ndim == 2:
        return int(np.count_nonzero(a != b))
    return int(np.count_nonzero(np.any(a != b, axis=2)))


def machine_text(a, mpiexec):
    lines = [
        f"Date: {datetime.now():%Y-%m-%d %H:%M}",
        f"Computer: {platform.node()}",
        f"Processor: {platform.processor() or platform.machine()}",
        f"Logical CPUs: {os.cpu_count()}",
        f"System: {platform.system()} {platform.release()}",
        f"Python: {platform.python_version()}",
        f"MPI launcher: {mpiexec or 'not used'} {a.mpi_args}".rstrip(),
        f"Measured runs per setting: {a.runs} (after 1 warm-up run)",
        f"Kernel sizes: {a.kernels}",
        f"Threads: {a.threads}   Schedules: {a.schedules}",
        f"Processes: {a.procs}",
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bin-dir", default="build/bin/Release",
                    help="folder with lpf_sequential, lpf_openmp, lpf_mpi")
    ap.add_argument("--images", default="images/input")
    ap.add_argument("--only", default="", help="comma-separated image names to use (default: all)")
    ap.add_argument("--kernels", default="3,7,15")
    ap.add_argument("--threads", default="1,2,4,8,16")
    ap.add_argument("--schedules", default="static",
                    help="OpenMP schedules to time, e.g. static,dynamic,guided")
    ap.add_argument("--procs", default="1,2,4,8,16")
    ap.add_argument("--versions", default="sequential,openmp,mpi")
    ap.add_argument("--runs", type=int, default=5, help="measured runs per setting (3-5)")
    ap.add_argument("--mpiexec", default="mpiexec")
    ap.add_argument("--mpi-args", default="",
                    help='extra mpiexec options, e.g. "--oversubscribe" for Open MPI on Linux')
    ap.add_argument("--out-dir", default="benchmarks/results")
    ap.add_argument("--timeout", type=int, default=600, help="seconds per run")
    ap.add_argument("--quick", action="store_true",
                    help="dry run: 3 small images, k=3,7, 1-2 workers, 1 run")
    a = ap.parse_args()

    if a.quick:
        a.only = a.only or "small_gray.png,medium_color.png,lena.png"
        a.kernels, a.threads, a.procs, a.runs = "3,7", "1,2", "1,2", 1

    versions = [v.strip() for v in a.versions.split(",")]
    seq = find_exe(a.bin_dir, "lpf_sequential")
    omp = find_exe(a.bin_dir, "lpf_openmp") if "openmp" in versions else None
    mpi = find_exe(a.bin_dir, "lpf_mpi") if "mpi" in versions else None
    if not seq:
        sys.exit(f"lpf_sequential not found in {a.bin_dir}. Build Release first. "
                 "Every speedup is measured against it, so it is always needed.")
    mpiexec = shutil.which(a.mpiexec) if mpi else None
    if mpi and not mpiexec:
        print(f"warning: '{a.mpiexec}' not found, skipping MPI", file=sys.stderr)
        mpi = None
    if "openmp" in versions and not omp:
        print("warning: lpf_openmp not built, skipping OpenMP", file=sys.stderr)

    kernels = [int(x) for x in a.kernels.split(",")]
    threads = [int(x) for x in a.threads.split(",")]
    procs = [int(x) for x in a.procs.split(",")]
    schedules = [s.strip() for s in a.schedules.split(",")]
    only = {s.strip() for s in a.only.split(",") if s.strip()}

    images = []
    for f in sorted(os.listdir(a.images)):
        if f.lower().endswith((".png", ".jpg", ".jpeg", ".bmp")) and (not only or f in only):
            with Image.open(os.path.join(a.images, f)) as im:
                images.append((f, im.width, im.height, len(im.getbands())))
    if not images:
        sys.exit(f"no images found in {a.images}")
    images.sort(key=lambda t: t[1] * t[2] * t[3])  # smallest work first

    mpi_extra = a.mpi_args.split() if a.mpi_args else []

    # Every setting to run, per image and k: (version, workers, schedule, command builder)
    def configs(src, out, k):
        cfg = [("sequential", 1, "", [seq, src, out, str(k)])]
        if omp:
            for s in schedules:
                cfg += [("openmp", t, s, [omp, src, out, str(k), str(t), s]) for t in threads]
        if mpi:
            cfg += [("mpi", p, "", [mpiexec, *mpi_extra, "-n", str(p), mpi, src, out, str(k)]) for p in procs]
        return cfg

    os.makedirs(a.out_dir, exist_ok=True)
    tmp = tempfile.mkdtemp()
    ref_png = os.path.join(tmp, "sequential.png")
    out_png = os.path.join(tmp, "out.png")
    n_per = len(configs("", "", 0))
    total = len(images) * len(kernels) * n_per
    step = 0
    started = datetime.now()
    runs_rows, summary = [], []

    with open(os.path.join(a.out_dir, "machine.txt"), "w", encoding="utf-8") as f:
        f.write(machine_text(a, mpiexec))

    for name, w, h, c in images:
        src = os.path.join(a.images, name)
        for k in kernels:
            seq_mean = None
            for version, n, sched, cmd in configs(src, out_png, k):
                step += 1
                if version == "sequential":
                    cmd = [seq, src, ref_png, str(k)]  # keep the reference output
                label = f"[{step}/{total}] {name} {w}x{h}x{c} k={k} {version}"
                if version == "openmp":
                    label += f" threads={n} {sched}"
                elif version == "mpi":
                    label += f" n={n}"
                base = dict(image=name, width=w, height=h, channels=c, pixels=w * h, k=k,
                            version=version, workers=n, schedule=sched)

                if version == "mpi" and n > 1 and h // n < k // 2:
                    reason = "skipped: MPI row blocks are smaller than the halo"
                    print(f"{label}: {reason}", flush=True)
                    summary.append(dict(base, status=reason))
                    continue

                # Warm-up run, then check its output against the sequential one.
                _, err = run_once(cmd, a.timeout)
                if err:
                    print(f"{label}: warm-up failed ({err})", flush=True)
                    summary.append(dict(base, status=err))
                    continue
                diff = 0
                if version != "sequential":
                    diff = differing_pixels(ref_png, out_png)
                    if diff != 0:
                        print(f"{label}: WRONG OUTPUT ({diff} pixels differ), not timed", flush=True)
                        summary.append(dict(base, status=f"wrong output: {diff} pixels differ",
                                            pixels_differ=diff))
                        continue

                times, parts = [], []
                for r in range(a.runs):
                    vals, err = run_once(cmd, a.timeout)
                    if err:
                        break
                    times.append(vals["time_ms"])
                    parts.append(vals)
                    runs_rows.append(dict(base, run=r + 1, time_ms=vals["time_ms"],
                                          scatter_ms=vals.get("scatter", ""), halo_ms=vals.get("halo", ""),
                                          blur_ms=vals.get("blur", ""), gather_ms=vals.get("gather", "")))
                if err:
                    print(f"{label}: failed ({err})", flush=True)
                    summary.append(dict(base, status=err))
                    continue

                mean = statistics.mean(times)
                if version == "sequential":
                    seq_mean = mean
                row = dict(base, status="ok", pixels_differ=diff, runs=len(times),
                           mean_ms=round(mean, 3), min_ms=round(min(times), 3), max_ms=round(max(times), 3),
                           std_ms=round(statistics.stdev(times), 3) if len(times) > 1 else 0.0)
                if seq_mean and mean > 0:
                    row["speedup"] = round(seq_mean / mean, 3)
                    row["efficiency"] = round(seq_mean / mean / n, 3)
                if version == "mpi":
                    for key in ("scatter", "halo", "blur", "gather"):
                        row[f"{key}_ms"] = round(statistics.mean(v.get(key, 0.0) for v in parts), 3)
                summary.append(row)
                extra = f"  speedup {row['speedup']:.2f}x" if version != "sequential" and "speedup" in row else ""
                print(f"{label}: {mean:.2f} ms{extra}", flush=True)

    shutil.rmtree(tmp, ignore_errors=True)

    run_fields = ["image", "width", "height", "channels", "pixels", "k", "version", "workers", "schedule",
                  "run", "time_ms", "scatter_ms", "halo_ms", "blur_ms", "gather_ms"]
    with open(os.path.join(a.out_dir, "runs.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=run_fields, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(runs_rows)
    sum_fields = ["image", "width", "height", "channels", "pixels", "k", "version", "workers", "schedule",
                  "status", "pixels_differ", "runs", "mean_ms", "min_ms", "max_ms", "std_ms", "speedup",
                  "efficiency", "scatter_ms", "halo_ms", "blur_ms", "gather_ms"]
    with open(os.path.join(a.out_dir, "summary.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=sum_fields, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(summary)

    bad = [r for r in summary if r.get("status", "").startswith("wrong")]
    secs = (datetime.now() - started).total_seconds()
    print(f"\nDone in {secs:.0f} s. Results in {a.out_dir}/")
    if bad:
        print(f"WARNING: {len(bad)} setting(s) gave different pixels from the sequential version.")
    print("Next: python benchmarks/make_excel.py")


if __name__ == "__main__":
    main()
