#!/usr/bin/env python3
"""Times the sequential and MPI versions on every test image.

For each image x kernel size it runs the sequential program, then the MPI
program with each process count. Every setting gets one warm-up run (not
recorded, so the file is in the disk cache) and then --runs measured runs.
Times are the programs' own `time_ms` lines: filtering and data movement only,
never reading or writing the PNG.

Outputs (in --out-dir):
    mpi_runs.csv     every measured run, with MPI's scatter/halo/blur/gather breakdown
    mpi_summary.csv  one row per setting: mean, min, max, speedup, efficiency
    mpi_summary.md   the same as readable tables, for the report

Usage (from the project folder, after a Release build):
    python benchmarks/run_mpi_benchmarks.py --bin-dir build/bin/Release
    python benchmarks/run_mpi_benchmarks.py --bin-dir out/build/x64-Release/bin --runs 5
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

from PIL import Image


def find_exe(bin_dir, name):
    for ext in ("", ".exe"):
        p = os.path.join(bin_dir, name + ext)
        if os.path.isfile(p):
            return os.path.abspath(p)
    sys.exit(f"{name} not found in {bin_dir}. Build Release first.")


def run_once(cmd, timeout):
    """Runs a program; returns ({'time_ms': .., 'scatter': .., ...}, None) or (None, error)."""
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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bin-dir", default="build/bin/Release")
    ap.add_argument("--images", default="images/input")
    ap.add_argument("--kernels", default="3,7,15")
    ap.add_argument("--procs", default="1,2,4,8,16")
    ap.add_argument("--runs", type=int, default=3, help="measured runs per setting (after 1 warm-up)")
    ap.add_argument("--mpiexec", default="mpiexec")
    ap.add_argument("--out-dir", default="benchmarks/results")
    ap.add_argument("--timeout", type=int, default=600)
    a = ap.parse_args()

    seq = find_exe(a.bin_dir, "lpf_sequential")
    mpi = find_exe(a.bin_dir, "lpf_mpi")
    mpiexec = shutil.which(a.mpiexec) or sys.exit(f"'{a.mpiexec}' not found")
    kernels = [int(x) for x in a.kernels.split(",")]
    procs = [int(x) for x in a.procs.split(",")]

    images = []
    for f in sorted(os.listdir(a.images)):
        if f.lower().endswith((".png", ".jpg", ".jpeg", ".bmp")):
            with Image.open(os.path.join(a.images, f)) as im:
                images.append((f, im.width, im.height, len(im.getbands())))
    images.sort(key=lambda t: t[1] * t[2] * t[3])  # smallest work first

    os.makedirs(a.out_dir, exist_ok=True)
    tmp = tempfile.mkdtemp()
    out_png = os.path.join(tmp, "out.png")
    runs_rows, summary = [], []
    total = len(images) * len(kernels) * (1 + len(procs))
    step = 0
    started = datetime.now()

    for name, w, h, c in images:
        src = os.path.join(a.images, name)
        for k in kernels:
            configs = [("sequential", 1, [seq, src, out_png, str(k)])]
            configs += [("mpi", p, [mpiexec, "-n", str(p), mpi, src, out_png, str(k)]) for p in procs]
            seq_mean = None
            for version, p, cmd in configs:
                step += 1
                label = f"[{step}/{total}] {name} {w}x{h}x{c} k={k} {version}" + (f" n={p}" if version == "mpi" else "")
                _, err = run_once(cmd, a.timeout)  # warm-up
                if err:
                    print(f"{label}: skipped ({err})", flush=True)
                    summary.append(dict(image=name, width=w, height=h, channels=c, k=k, version=version,
                                        procs=p, status=err))
                    continue
                times, parts = [], []
                for r in range(a.runs):
                    vals, err = run_once(cmd, a.timeout)
                    if err:
                        break
                    times.append(vals["time_ms"])
                    parts.append(vals)
                    runs_rows.append(dict(image=name, width=w, height=h, channels=c, k=k, version=version,
                                          procs=p, run=r + 1, time_ms=vals["time_ms"],
                                          scatter_ms=vals.get("scatter", ""), halo_ms=vals.get("halo", ""),
                                          blur_ms=vals.get("blur", ""), gather_ms=vals.get("gather", "")))
                if err:
                    print(f"{label}: failed ({err})", flush=True)
                    summary.append(dict(image=name, width=w, height=h, channels=c, k=k, version=version,
                                        procs=p, status=err))
                    continue
                mean = statistics.mean(times)
                if version == "sequential":
                    seq_mean = mean
                row = dict(image=name, width=w, height=h, channels=c, k=k, version=version, procs=p,
                           status="ok", mean_ms=round(mean, 3), min_ms=round(min(times), 3),
                           max_ms=round(max(times), 3))
                if seq_mean:
                    row["speedup"] = round(seq_mean / mean, 2)
                    row["efficiency"] = round(seq_mean / mean / p, 2)
                if version == "mpi":
                    for key in ("scatter", "halo", "blur", "gather"):
                        row[f"{key}_ms"] = round(statistics.mean(v[key] for v in parts), 3)
                summary.append(row)
                print(f"{label}: {mean:.2f} ms" + (f"  speedup {row['speedup']}x" if version == "mpi" and seq_mean else ""),
                      flush=True)

    shutil.rmtree(tmp, ignore_errors=True)

    run_fields = ["image", "width", "height", "channels", "k", "version", "procs", "run", "time_ms",
                  "scatter_ms", "halo_ms", "blur_ms", "gather_ms"]
    with open(os.path.join(a.out_dir, "mpi_runs.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=run_fields)
        wr.writeheader()
        wr.writerows(runs_rows)
    sum_fields = ["image", "width", "height", "channels", "k", "version", "procs", "status", "mean_ms", "min_ms",
                  "max_ms", "speedup", "efficiency", "scatter_ms", "halo_ms", "blur_ms", "gather_ms"]
    with open(os.path.join(a.out_dir, "mpi_summary.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=sum_fields)
        wr.writeheader()
        wr.writerows(summary)

    # Readable tables: one per image, rows = k, columns = sequential and each process count.
    md = [f"# MPI benchmark results", "",
          f"- Date: {started:%Y-%m-%d %H:%M}",
          f"- Machine: {platform.processor() or platform.machine()}, {os.cpu_count()} logical CPUs, {platform.system()} {platform.release()}",
          f"- {a.runs} measured runs per setting after 1 warm-up; table shows the mean `time_ms`.",
          "- Speedup = sequential mean / MPI mean. Efficiency = speedup / processes.",
          "- \"refused\" = too many processes for the image height and k (each block needs k/2 rows).", ""]
    for name, w, h, c in images:
        md += [f"## {name} ({w}×{h}, {c} channel{'s' if c > 1 else ''})", "",
               "| k | Sequential | " + " | ".join(f"MPI n={p}" for p in procs) + " |",
               "|---|---:|" + "---:|" * len(procs)]
        for k in kernels:
            rows = {(r["version"], r["procs"]): r for r in summary if r["image"] == name and r["k"] == k}
            s = rows.get(("sequential", 1), {})
            cells = [f"{s['mean_ms']:.1f} ms" if s.get("status") == "ok" else "n/a"]
            for p in procs:
                r = rows.get(("mpi", p), {})
                if r.get("status") == "ok":
                    cells.append(f"{r['mean_ms']:.1f} ms ({r.get('speedup', '?')}×)")
                else:
                    cells.append("refused" if "processes" in r.get("status", "") else "failed")
            md.append(f"| {k} | " + " | ".join(cells) + " |")
        md.append("")
    with open(os.path.join(a.out_dir, "mpi_summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))

    print(f"\nDone in {(datetime.now() - started).total_seconds():.0f} s. Results in {a.out_dir}/")


if __name__ == "__main__":
    main()
