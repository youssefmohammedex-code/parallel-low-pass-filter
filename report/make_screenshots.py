#!/usr/bin/env python3
"""Makes the input/output figures for the report (Member 5).

Runs the real programs (not a Python blur), so the pictures show what our code produces:

    screenshots/kernel_compare.png   input next to k = 3, 9 and 15 (the bonus figure)
    screenshots/before_after_*.png   input and output side by side, one gray and one colour image
    screenshots/zoom_<photo>.png     a close-up of the k = 3, 9, 15 figure, where the blur is easy to see
    screenshots/same_output.png      sequential, OpenMP and MPI outputs side by side, with the
                                     pixel-difference count printed under each
    screenshots/terminal_runs.txt    the console output of the three programs, to screenshot or paste

Usage (from the project folder, after a Release build):
    python report/make_screenshots.py --bin-dir build/bin/Release
"""
import argparse
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

TEXT = (25, 25, 25)


def find_exe(bin_dir, name):
    for ext in ("", ".exe"):
        p = os.path.join(bin_dir, name + ext)
        if os.path.isfile(p):
            return os.path.abspath(p)
    return None


def font(size):
    for name in ("arial.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def run(cmd, log):
    p = subprocess.run(cmd, capture_output=True, text=True)
    shown = " ".join(os.path.basename(c) if os.path.isabs(c) else c for c in cmd)
    log.append(f"> {shown}\n{p.stdout}{p.stderr}")
    if p.returncode != 0:
        sys.exit(f"failed: {shown}\n{p.stderr}")
    return p.stdout


def as_rgb(path, size=None, crop=None):
    im = Image.open(path)
    im = im.convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))  # flatten alpha onto white
    im = Image.alpha_composite(bg, im).convert("RGB")
    if crop:
        im = im.crop(crop)
    if size:
        im = im.resize(size, Image.NEAREST if crop else Image.LANCZOS)
    return im


def panel_row(paths, captions, out, tile_w=420, crop=None, title=None):
    """Puts images side by side with a caption under each."""
    first = Image.open(paths[0])
    if crop:
        w0, h0 = crop[2] - crop[0], crop[3] - crop[1]
    else:
        w0, h0 = first.size
    tile_h = round(tile_w * h0 / w0)
    pad, cap_h, title_h = 14, 46, (40 if title else 0)
    W = pad + len(paths) * (tile_w + pad)
    H = title_h + pad + tile_h + cap_h
    canvas = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(canvas)
    if title:
        d.text((pad, 10), title, fill=TEXT, font=font(20))
    f = font(15)
    for i, (p, c) in enumerate(zip(paths, captions)):
        x = pad + i * (tile_w + pad)
        canvas.paste(as_rgb(p, (tile_w, tile_h), crop), (x, title_h + pad))
        d.rectangle([x - 1, title_h + pad - 1, x + tile_w, title_h + pad + tile_h], outline=(200, 200, 200))
        for j, line in enumerate(c.split("\n")):
            tw = d.textlength(line, font=f)
            d.text((x + (tile_w - tw) / 2, title_h + pad + tile_h + 6 + j * 19), line, fill=TEXT, font=f)
    canvas.save(out)


def diff_count(a, b):
    x, y = np.asarray(Image.open(a)), np.asarray(Image.open(b))
    if x.shape != y.shape:
        return -1
    return int(np.count_nonzero(x != y if x.ndim == 2 else np.any(x != y, axis=2)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bin-dir", default="build/bin/Release")
    ap.add_argument("--images", default="images/input")
    ap.add_argument("--photo", default="lena.png", help="image for the k = 3, 9, 15 figure")
    ap.add_argument("--gray", default="medium_gray.png")
    ap.add_argument("--color", default="large_color.png")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--mpiexec", default="mpiexec")
    ap.add_argument("--mpi-args", default="")
    ap.add_argument("--out-dir", default="report/screenshots")
    a = ap.parse_args()

    seq = find_exe(a.bin_dir, "lpf_sequential") or sys.exit(f"lpf_sequential not found in {a.bin_dir}")
    omp = find_exe(a.bin_dir, "lpf_openmp")
    mpi = find_exe(a.bin_dir, "lpf_mpi")
    mpiexec = shutil.which(a.mpiexec)
    os.makedirs(a.out_dir, exist_ok=True)
    work = os.path.join("images", "output")
    os.makedirs(work, exist_ok=True)
    log = []

    def src(name):
        return os.path.join(a.images, name)

    def outp(name):
        return os.path.join(work, name)

    # 1. Bonus figure: the same photo with k = 3, 9 and 15.
    stem = os.path.splitext(a.photo)[0]
    paths, caps = [src(a.photo)], ["Input"]
    for k in (3, 9, 15):
        o = outp(f"{stem}_k{k}.png")
        t = run([seq, src(a.photo), o, str(k)], log).split()[1]
        paths.append(o)
        caps.append(f"k = {k}  ({k}×{k} kernel)\n{float(t):.1f} ms")
    panel_row(paths, caps, os.path.join(a.out_dir, "kernel_compare.png"), tile_w=300,
              title=f"Same image, three kernel sizes ({a.photo})")
    with Image.open(src(a.photo)) as im:
        w, h = im.size
    box = (w // 2 - w // 8, h // 2 - h // 8, w // 2 + w // 8, h // 2 + h // 8)
    panel_row(paths, caps, os.path.join(a.out_dir, f"zoom_{stem}.png"), tile_w=300, crop=box,
              title=f"Close-up of the centre of {a.photo} (each pixel enlarged)")

    # 2. Before / after, gray and colour.
    for name in (a.gray, a.color):
        st = os.path.splitext(name)[0]
        o = outp(f"{st}_k7.png")
        run([seq, src(name), o, "7"], log)
        with Image.open(src(name)) as im:
            w, h = im.size
        panel_row([src(name), o], [f"Input ({w}×{h})", "Output, k = 7"],
                  os.path.join(a.out_dir, f"before_after_{st}.png"), tile_w=520)

    # 3. The three versions give the same pixels.
    name, k = a.color, 7
    st = os.path.splitext(name)[0]
    ref = outp(f"{st}_seq.png")
    run([seq, src(name), ref, str(k)], log)
    paths, caps = [ref], ["Sequential\n(reference)"]
    if omp:
        o = outp(f"{st}_omp.png")
        run([omp, src(name), o, str(k), str(a.threads)], log)
        paths.append(o)
        caps.append(f"OpenMP, {a.threads} threads\n{diff_count(ref, o)} pixels differ")
    if mpi and mpiexec:
        o = outp(f"{st}_mpi.png")
        run([mpiexec, *a.mpi_args.split(), "-n", str(a.procs), mpi, src(name), o, str(k)], log)
        paths.append(o)
        caps.append(f"MPI, {a.procs} processes\n{diff_count(ref, o)} pixels differ")
    panel_row(paths, caps, os.path.join(a.out_dir, "same_output.png"), tile_w=380,
              title=f"All versions give the same output ({name}, k = {k})")

    with open(os.path.join(a.out_dir, "terminal_runs.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(log))
    print(f"Figures written to {a.out_dir}/")


if __name__ == "__main__":
    main()
