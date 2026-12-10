#!/usr/bin/env python3
"""Checks the sequential, OpenMP and MPI blur programs.

1. The sequential output must match an independent blur computed here
   (within 1 grey level, for either zero padding or border replication).
2. Every OpenMP and MPI output must equal the sequential output pixel for pixel,
   for every thread / process count.

Expected command lines (see README):
    lpf_sequential <input> <output> <kernel size>
    lpf_openmp     <input> <output> <kernel size> <threads>
    mpiexec -n P lpf_mpi <input> <output> <kernel size>

A program that has not been written yet is skipped, not failed.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

# (width, height, mode): odd sizes so rows never split evenly
IMAGES = [(64, 48, "RGB"), (101, 77, "RGB"), (257, 129, "L")]


def find_exe(bin_dir, name):
    for sub in ("", "Release", "Debug"):
        for ext in ("", ".exe"):
            path = os.path.join(bin_dir, sub, name + ext)
            if os.path.isfile(path):
                return os.path.abspath(path)
    return None


def make_images(folder, ext):
    rng = np.random.default_rng(2026)
    paths = []
    for w, h, mode in IMAGES:
        shape = (h, w, 3) if mode == "RGB" else (h, w)
        arr = rng.integers(0, 256, shape, dtype=np.uint8)
        path = os.path.join(folder, f"in_{w}x{h}_{mode}.{ext}")
        Image.fromarray(arr, mode).save(path)
        paths.append(path)
    return paths


def load(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.int32)


def reference(arr, k, border):
    r = k // 2
    mode = "constant" if border == "zero padding" else "edge"
    pad = np.pad(arr, ((r, r), (r, r), (0, 0)), mode=mode).astype(np.float64)
    h, w = arr.shape[:2]
    acc = np.zeros(arr.shape, dtype=np.float64)
    for dy in range(k):
        for dx in range(k):
            acc += pad[dy:dy + h, dx:dx + w]
    return acc / (k * k)


def error_summary(text, max_lines=4):
    """The last few meaningful lines of a program's output, for a FAIL message.

    Drops NUL and other control characters (MPI launchers sometimes print them)
    and lines that are only decoration, such as rows of dashes.
    """
    text = "".join(ch for ch in text if ch in "\n\t" or ch >= " ")
    lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln and any(ch.isalnum() for ch in ln)]
    if not lines:
        return ""
    return ":\n        " + "\n        ".join(lines[-max_lines:])


def mpi_launcher_args(mpiexec):
    """Extra mpiexec arguments so tests can start more processes than CPU cores.

    Open MPI refuses to start more processes than *physical* cores unless told
    to oversubscribe. GitHub's runner has only 2 physical cores, so -n 3 and
    -n 4 would fail. MS-MPI (Windows) allows it already and doesn't know the flag.

    Open MPI 4 prints "mpiexec (Open MPI) 4.x" for --version. Open MPI 5 is
    launched through PRRTE, and Ubuntu's package can't even print its version
    (it complains it can't open a "prte" help file), so look for those names too.
    """
    try:
        v = subprocess.run([mpiexec, "--version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    text = (v.stdout + v.stderr).lower()
    if any(name in text for name in ("open mpi", "openrte", "prrte", "prte", "pmix")):
        return ["--oversubscribe"]
    return []


def run(cmd, out_path, timeout):
    if os.path.exists(out_path):
        os.remove(out_path)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"timed out after {timeout}s"
    if p.returncode != 0:
        return None, f"exit code {p.returncode}" + error_summary(p.stderr + "\n" + p.stdout)
    if not os.path.isfile(out_path):
        return None, "no output image written"
    try:
        return load(out_path), None
    except Exception as e:  # unreadable image
        return None, f"output image unreadable ({e})"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bin-dir", default="build/bin")
    ap.add_argument("--ext", default="png", help="image format the programs read and write")
    ap.add_argument("--kernels", default="3,5,7")
    ap.add_argument("--threads", default="1,2,3,4,8")
    ap.add_argument("--procs", default="1,2,3,4")
    ap.add_argument("--mpiexec", default="mpiexec")
    ap.add_argument("--timeout", type=int, default=120)
    a = ap.parse_args()

    kernels = [int(x) for x in a.kernels.split(",")]
    threads = [int(x) for x in a.threads.split(",")]
    procs = [int(x) for x in a.procs.split(",")]

    seq = find_exe(a.bin_dir, "lpf_sequential")
    omp = find_exe(a.bin_dir, "lpf_openmp")
    mpi = find_exe(a.bin_dir, "lpf_mpi")
    if not seq:
        print("SKIP  lpf_sequential is not built yet, so there is nothing to test.")
        return 0

    mpiexec = shutil.which(a.mpiexec)
    mpi_extra = mpi_launcher_args(mpiexec) if (mpi and mpiexec) else []
    if mpi_extra:
        print("INFO  Open MPI detected: running MPI tests with " + " ".join(mpi_extra))

    fails, passes, borders = [], 0, set()

    def report(ok, label, detail=""):
        nonlocal passes
        print(("PASS  " if ok else "FAIL  ") + label + (f": {detail}" if detail else ""))
        if ok:
            passes += 1
        else:
            fails.append(label)

    with tempfile.TemporaryDirectory() as tmp:
        for img in make_images(tmp, a.ext):
            src = load(img)
            name = os.path.basename(img)
            for k in kernels:
                out = os.path.join(tmp, f"out.{a.ext}")
                label = f"sequential  {name}  k={k}"
                base, err = run([seq, img, out, str(k)], out, a.timeout)
                if err:
                    report(False, label, err)
                    continue
                if base.shape != src.shape:
                    report(False, label, f"output size {base.shape[1]}x{base.shape[0]}, expected {src.shape[1]}x{src.shape[0]}")
                    continue
                errs = {b: np.abs(base - reference(src, k, b)).max() for b in ("zero padding", "border replication")}
                best = min(errs, key=errs.get)
                if errs[best] > 1.0 + 1e-9:
                    report(False, label, f"wrong blur values (max difference {errs[best]:.1f} grey levels)")
                    continue
                borders.add(best)
                report(True, label, best)

                runs = []
                if omp:
                    runs += [(f"openmp      {name}  k={k}  threads={t}", [omp, img, out, str(k), str(t)]) for t in threads]
                if mpi and mpiexec:
                    runs += [(f"mpi         {name}  k={k}  procs={p}", [mpiexec, *mpi_extra, "-n", str(p), mpi, img, out, str(k)]) for p in procs]
                for label, cmd in runs:
                    res, err = run(cmd, out, a.timeout)
                    if err:
                        report(False, label, err)
                    elif res.shape != base.shape:
                        report(False, label, "output size differs from sequential")
                    else:
                        diff = int(np.count_nonzero(np.any(res != base, axis=2)))
                        report(diff == 0, label, "" if diff == 0 else f"{diff} pixels differ from sequential")

    if not omp:
        print("SKIP  lpf_openmp is not built yet.")
    if mpi and not mpiexec:
        print(f"SKIP  lpf_mpi is built but '{a.mpiexec}' was not found.")
    elif not mpi:
        print("SKIP  lpf_mpi is not built yet.")
    if len(borders) > 1:
        fails.append("border handling")
        print("FAIL  border handling: different images used different border methods")

    print(f"\n{passes} passed, {len(fails)} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
