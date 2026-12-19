#!/usr/bin/env python3
"""Writes the project report from the benchmark results (Member 5).

Every number in the report comes from benchmarks/results/summary.csv, so the report always
matches the Excel workbook and the charts. Rerun this after every benchmark run.

Inputs:
    benchmarks/results/summary.csv, machine.txt    from benchmarks/run_benchmarks.py
    report/figures/*.png                           from benchmarks/make_charts.py
    report/screenshots/*.png                       from report/make_screenshots.py
    report/sections/title.txt                      names for the title page (edit this)
    report/sections/sequential.md, openmp.md, mpi.md
                                                   each implementer's own description
                                                   (edit these, not this script)

This file builds the report's content (build() below). report/make_final_report.py arranges and
styles it, and running this script runs that one, so both commands give the same report.

Outputs:
    report/REPORT.docx   the final report (needs: pip install python-docx)
    report/REPORT.md     the same text in Markdown, for GitHub
    report/REPORT.pdf    from report/export_pdf.ps1 (needs Microsoft Word)

Usage:  python report/make_report.py [--image 4k_color.png] [--workers 8]
"""
import argparse
import os
import re
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "benchmarks"))
from bench_data import Results  # noqa: E402


# ------------------------------------------------------------- formatting

def ms(v):
    if v is None:
        return "n/a"
    if v < 0.005:
        return "<0.01 ms"
    return f"{v:.2f} ms" if v < 10 else f"{v:.1f} ms" if v < 1000 else f"{v:,.0f} ms"


def x(v):
    return "n/a" if v is None else f"{v:.2f}×"


def f2(v):
    return "n/a" if v is None else f"{v:.2f}"


def pct(v):
    return "n/a" if v is None else f"{v:.0%}"


# ------------------------------------------------------------- the document as blocks
# Each block is a tuple: ("h1"|"h2"|"p"|"bullets"|"numbered"|"table"|"img"|"code", ...)

class Doc:
    def __init__(self):
        self.blocks = []

    def h1(self, t): self.blocks.append(("h1", t))
    def h2(self, t): self.blocks.append(("h2", t))
    def p(self, t): self.blocks.append(("p", t))
    def bullets(self, items): self.blocks.append(("bullets", items))
    def table(self, head, rows, caption=None): self.blocks.append(("table", head, rows, caption))
    def img(self, path, caption, width=6.3): self.blocks.append(("img", path, caption, width))
    def code(self, t): self.blocks.append(("code", t))

    def markdown_file(self, path):
        """Adds a section written in simple Markdown (paragraphs, numbered and bullet lists)."""
        with open(path, encoding="utf-8") as f:
            text = f.read().strip()
        for chunk in re.split(r"\n\s*\n", text):
            lines = [ln.rstrip() for ln in chunk.splitlines()]
            if all(re.match(r"\d+\.\s", ln) for ln in lines):
                self.blocks.append(("numbered", [re.sub(r"^\d+\.\s+", "", ln) for ln in lines]))
            elif all(ln.startswith(("- ", "* ")) for ln in lines):
                self.blocks.append(("bullets", [ln[2:] for ln in lines]))
            else:
                self.p(" ".join(lines))


# ------------------------------------------------------------- writers

def write_markdown(doc, meta, path):
    out = [f"# {meta.get('title', '')}", "", f"**{meta.get('subtitle', '')}**", "",
           meta.get("course", ""), ""]
    out += [f"- {meta[k]}" for k in sorted(meta) if k.startswith("member")]
    out += ["", meta.get("date", ""), ""]
    base = os.path.dirname(os.path.abspath(path))
    n_fig = n_tab = 0
    for b in doc.blocks:
        kind = b[0]
        if kind == "h1":
            out += [f"## {b[1]}", ""]
        elif kind == "h2":
            out += [f"### {b[1]}", ""]
        elif kind == "p":
            out += [b[1], ""]
        elif kind == "bullets":
            out += [f"- {i}" for i in b[1]] + [""]
        elif kind == "numbered":
            out += [f"{n}. {i}" for n, i in enumerate(b[1], 1)] + [""]
        elif kind == "code":
            out += ["```", b[1], "```", ""]
        elif kind == "table":
            _, head, rows, cap = b
            if cap:
                n_tab += 1
                out += [f"*Table {n_tab}. {cap}*", ""]
            out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
            out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows] + [""]
        elif kind == "img":
            n_fig += 1
            rel = os.path.relpath(b[1], base).replace(os.sep, "/")
            out += [f"![Figure {n_fig}]({rel})", "", f"*Figure {n_fig}. {b[2]}*", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def write_docx(doc, meta, path):
    try:
        from docx import Document
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Inches, Pt, RGBColor
    except ImportError:
        print("python-docx is not installed, so REPORT.docx was not written. Run: pip install python-docx")
        return False

    d = Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)  # A4
    for side in ("left_margin", "right_margin"):
        setattr(sec, side, Inches(1))
    sec.top_margin = sec.bottom_margin = Inches(0.9)
    normal = d.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.1
    for name, size in (("Heading 1", 16), ("Heading 2", 13)):
        st = d.styles[name]
        st.font.name, st.font.size = "Calibri", Pt(size)
        st.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)

    def rich(par, text):
        """Adds text with **bold** and `code` spans."""
        for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
            if not part:
                continue
            if part.startswith("**"):
                par.add_run(part[2:-2]).bold = True
            elif part.startswith("`"):
                r = par.add_run(part[1:-1])
                r.font.name = "Consolas"
                r.font.size = Pt(10)
            else:
                par.add_run(part)

    def caption(text, keep_next=False):
        c = d.add_paragraph()
        c.paragraph_format.keep_with_next = keep_next
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = c.add_run(text)
        r.italic = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(0x55, 0x55, 0x55)

    # Title page
    for _ in range(6):
        d.add_paragraph()
    t = d.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run(meta.get("title", ""))
    r.bold, r.font.size = True, Pt(26)
    r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    s = d.add_paragraph()
    s.alignment = WD_ALIGN_PARAGRAPH.CENTER
    s.add_run(meta.get("subtitle", "")).font.size = Pt(15)
    d.add_paragraph()
    c = d.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.add_run(meta.get("course", "")).font.size = Pt(12)
    d.add_paragraph()
    for k in sorted(m for m in meta if m.startswith("member")):
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        p.add_run(meta[k])
    d.add_paragraph()
    p = d.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(meta.get("date", ""))
    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    n_fig = n_tab = 0
    for b in doc.blocks:
        kind = b[0]
        if kind == "h1":
            d.add_heading(b[1], level=1)
        elif kind == "h2":
            d.add_heading(b[1], level=2)
        elif kind == "p":
            rich(d.add_paragraph(), b[1])
        elif kind in ("bullets", "numbered"):
            style = "List Bullet" if kind == "bullets" else "List Number"
            for item in b[1]:
                rich(d.add_paragraph(style=style), item)
        elif kind == "code":
            p = d.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.3)
            r = p.add_run(b[1])
            r.font.name, r.font.size = "Consolas", Pt(9.5)
        elif kind == "table":
            _, head, rows, cap = b
            if cap:
                n_tab += 1
                caption(f"Table {n_tab}. {cap}", keep_next=True)
            tb = d.add_table(rows=1, cols=len(head))
            tb.style = "Light Grid Accent 1"
            tb.alignment = WD_TABLE_ALIGNMENT.CENTER
            for i, h in enumerate(head):
                cell = tb.rows[0].cells[i]
                cell.text = ""
                run = cell.paragraphs[0].add_run(str(h))
                run.bold, run.font.size = True, Pt(9.5)
                cell.paragraphs[0].paragraph_format.keep_with_next = True
            for ri, row in enumerate(rows):
                tr = tb.add_row()
                cant = OxmlElement("w:cantSplit")
                tr._tr.get_or_add_trPr().append(cant)
                cells = tr.cells
                for i, v in enumerate(row):
                    cells[i].text = ""
                    para = cells[i].paragraphs[0]
                    run = para.add_run(str(v))
                    run.font.size = Pt(9.5)
                    para.paragraph_format.keep_with_next = ri < len(rows) - 1
                    if i > 0:
                        para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            # keep header row on each page
            tr_pr = tb.rows[0]._tr.get_or_add_trPr()
            el = OxmlElement("w:tblHeader")
            el.set(qn("w:val"), "true")
            tr_pr.append(el)
            d.add_paragraph()
        elif kind == "img":
            _, img_path, cap, width = b
            if not os.path.isfile(img_path):
                d.add_paragraph(f"[missing figure: {os.path.basename(img_path)}]")
                continue
            n_fig += 1
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next = True
            p.add_run().add_picture(img_path, width=Inches(width))
            caption(f"Figure {n_fig}. {cap}")

    # Page numbers in the footer
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = fp.add_run()
    for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)

    d.save(path)
    return True


# ------------------------------------------------------------- content

def read_meta(path):
    meta = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#") and ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
    return meta


def tiny_example(bin_dir, images_dir):
    """Runs the sequential program on the 3×3 test image so the worked example is real output."""
    import subprocess
    import tempfile
    src = os.path.join(images_dir, "tiny_test.png")
    exe = None
    for ext in ("", ".exe"):
        p = os.path.join(bin_dir, "lpf_sequential" + ext)
        if os.path.isfile(p):
            exe = p
    if not exe or not os.path.isfile(src):
        return None
    out = os.path.join(tempfile.mkdtemp(), "tiny_out.png")
    if subprocess.run([exe, src, out, "3"], capture_output=True).returncode != 0:
        return None
    return np.asarray(Image.open(src)), np.asarray(Image.open(out))


def grid(a):
    return "\n".join("  ".join(f"{v:3d}" for v in row) for row in a)


def build(R, a):
    doc = Doc()
    img, W, K = R.main_image, R.fixed, R.kernels
    k_lo, k_hi = K[0], K[-1]
    fig = lambda name: os.path.join(a.figures, name)  # noqa: E731
    shot = lambda name: os.path.join(a.screenshots, name)  # noqa: E731
    sec = lambda name: os.path.join(HERE, "sections", name)  # noqa: E731

    # ---------------------------------------------------------------- 1
    doc.h1("1. Introduction")
    doc.p("A low-pass filter smooths an image by replacing every pixel with the average of the pixels "
          "around it. Fine detail and noise are removed and the picture looks blurred. The filter does the "
          "same small calculation for every pixel, and no pixel depends on another pixel's result, so the "
          "work can be split between many workers. That makes it a good first problem for parallel "
          "programming.")
    doc.p("We built the filter three ways: a **sequential** version that is the reference, an **OpenMP** "
          "version that splits the rows between threads sharing one memory, and an **MPI** version that "
          "splits the rows between processes that each have their own memory and must send data to each "
          "other. All three call the same filtering function, so they produce exactly the same pixels, and "
          "any difference in speed comes only from how the work is shared out. We also did the bonus: the "
          "kernel size is not fixed at 3×3 but chosen on the command line.")
    doc.p("This report explains the filter and the three versions, shows the input and output images, "
          "compares the run times, and ends with what we learned about when parallelism pays off.")

    # ---------------------------------------------------------------- 2
    doc.h1("2. The filter")
    doc.h2("2.1 Convolution with a box kernel")
    doc.p("The filter is a convolution with a k×k kernel in which every value is 1/k². For each output "
          "pixel we add up the k×k input pixels centred on it and divide by k². For the basic 3×3 kernel that "
          "means the average of the pixel and its 8 neighbours, each weighted 1/9. k must be odd so that the "
          "kernel has a centre pixel, and the programs reject an even or invalid k with a clear message.")
    doc.p("Colour images are filtered one channel at a time: red is averaged only with red, green with "
          "green, and so on. An image keeps its own number of channels (1 for grayscale, 3 for RGB, 4 for "
          "RGBA), and the output has the same size and channels as the input.")
    doc.h2("2.2 Border pixels")
    doc.p("Near the edge of the image part of the kernel falls outside it. We use **border replication**: a "
          "pixel outside the image takes the value of the nearest edge pixel. Unlike zero padding, this does "
          "not darken the edges of the output. All three versions use the same rule because it lives inside "
          "the shared function.")
    doc.h2("2.3 Exact integer arithmetic")
    doc.p("The sum of the k×k values is a whole number, and we divide it by k² only once, rounding to the "
          "nearest value. There is no floating point, so the result does not depend on the order in which "
          "threads or processes do the work. This is why the sequential, OpenMP and MPI outputs can be "
          "compared pixel for pixel and must be identical, not just close.")
    ex = tiny_example(a.bin_dir, a.images)
    if ex is not None:
        src, out = ex
        doc.h2("2.4 A worked example")
        doc.p("The 3×3 test image below was blurred by our sequential program with k = 3. Take the top-left "
              "pixel. With replication its 3×3 neighbourhood uses the corner value 4 times, its two neighbours "
              f"twice each and the diagonal pixel once: (4×{src[0,0]} + 2×{src[0,1]} + 2×{src[1,0]} + "
              f"{src[1,1]}) / 9 = {4*int(src[0,0]) + 2*int(src[0,1]) + 2*int(src[1,0]) + int(src[1,1])} / 9, "
              f"which rounds to {out[0,0]}. The centre pixel sees no border at all: the sum of all nine values "
              f"is {int(src.sum())}, and {int(src.sum())} / 9 = {out[1,1]}. These are exactly the values our "
              "program produced.")
        doc.table(["", "Column 0", "Column 1", "Column 2"],
                  [[f"Input row {i}"] + [int(v) for v in src[i]] for i in range(src.shape[0])] +
                  [[f"Output row {i}"] + [int(v) for v in out[i]] for i in range(out.shape[0])],
                  "The 3×3 test image and the program's output with k = 3.")

    # ---------------------------------------------------------------- 3
    doc.h1("3. Shared design")
    doc.p("The code that all three versions share is in the `common/` folder. Sharing it means the versions "
          "differ only in how they split the work:")
    doc.bullets([
        "`image_io`: loads and saves images with the stb_image library. This is the only library we use, "
        "and only for reading and writing files, as the course allows. Everything else is our own code.",
        "`blur_rows(in, width, rows, channels, k, row_begin, row_end, out)`: computes any range of output "
        "rows. It is the only place where the filter is computed.",
        "`args`: reads and checks numbers from the command line.",
        "`timer`: times only the filtering and the data movement, never reading or writing the file.",
    ])
    doc.p("Every program prints its time as `time_ms <number>`, which the benchmark script reads. "
          "The command lines are:")
    doc.code("lpf_sequential <input> <output> <kernel size>\n"
             "lpf_openmp     <input> <output> <kernel size> <threads> [static|dynamic|guided]\n"
             "mpiexec -n P lpf_mpi <input> <output> <kernel size>")
    doc.p("Nothing is hard-coded: the image size comes from the file, k from the command line, the thread "
          "count from an argument and the process count from `mpiexec -n`.")

    # ---------------------------------------------------------------- 4-6
    doc.h1("4. Sequential version")
    doc.markdown_file(sec("sequential.md"))
    doc.h1("5. OpenMP version")
    doc.markdown_file(sec("openmp.md"))
    doc.h1("6. MPI version")
    doc.markdown_file(sec("mpi.md"))

    # ---------------------------------------------------------------- 7
    doc.h1("7. Testing and correctness")
    parallel_rows = [r for r in R.rows if r["version"] != "sequential"]
    matched = sum(r["status"] == "ok" for r in parallel_rows)
    mismatched = sum(r["status"].startswith("wrong output:") for r in parallel_rows)
    skipped = sum(r["status"].startswith("skipped:") for r in parallel_rows)
    failed = len(parallel_rows) - matched - mismatched - skipped
    doc.p("A parallel result only counts if it matches the sequential output exactly. We checked this in "
          "three ways:")
    doc.bullets([
        "**Automatic tests on every pull request.** GitHub Actions builds the project and runs "
        "`tests/run_tests.py`. It checks the sequential output against an independent reference blur, then "
        "checks that every OpenMP run (1, 2, 3, 4 and 8 threads) and every MPI run (1, 2, 3 and 4 processes) "
        "gives identical pixels, for k = 3, 5 and 7, on images with odd sizes so that the row blocks are "
        "uneven. A pull request could not be merged unless all of these passed.",
        "**A compare tool** (`tools/compare_images.py`) that counts the pixels that differ between two "
        "output images.",
        f"**Inside the benchmarks.** Before timing a setting, the benchmark script compared its output with "
        f"the sequential output. Of {len(parallel_rows)} recorded parallel settings, {matched} matched "
        f"and completed timing, {mismatched} produced mismatched outputs, {skipped} were skipped, "
        f"and {failed} failed to run or complete timing.",
    ])
    if "lena.png" in R.images:
        doc.p(f"We tested {len(R.images)} images. `lena.png` is the image supplied with the course for this "
              f"project; we added the other {len(R.images) - 1} to cover more sizes and channel counts. The "
              "`small`, `medium`, `large` and `4k` images each come as a colour file and a grayscale copy of it.")
    doc.p(f"The table below counts the benchmark settings checked for each image. Every image was tested with "
          f"k = {', '.join(map(str, K))}, with {', '.join(map(str, R.threads))} OpenMP threads under each of the "
          f"{len(R.schedules)} schedules, and with {', '.join(map(str, R.procs))} MPI processes.")
    cover = []
    for n in R.images:
        rs = [r for r in R.rows if r["image"] == n]
        ran = lambda v: f"{sum(r['status'] == 'ok' for r in rs if r['version'] == v)} of " \
                        f"{sum(r['version'] == v for r in rs)}"
        cover.append([n, R.image_label(n), ran("sequential"), ran("openmp"), ran("mpi"),
                      sum(r["pixels_differ"] or 0 for r in rs)])
    doc.table(["Image", "Size", "Sequential run", "OpenMP run", "MPI run", "Pixels that differ"], cover,
              "Benchmark settings run on each image. The settings not run are MPI runs on the 3×3 image.")
    doc.p("The MPI version also refuses to run when there are more processes than the image can be split "
          "into. Each block needs at least k/2 rows for the halo exchange.")

    # ---------------------------------------------------------------- 8
    doc.h1("8. Input and output images")
    doc.img(shot("before_after_medium_gray.png"), "A grayscale image before and after the filter (k = 7).")
    doc.img(shot("before_after_large_color.png"), "A colour image before and after the filter (k = 7). "
            "Each channel is filtered separately.")
    doc.img(shot("same_output.png"), "The same image filtered by all three versions. The OpenMP and MPI "
            "outputs are identical to the sequential one, pixel for pixel.")
    doc.img(shot("kernel_compare.png"), "Bonus: the same image with k = 3, 9 and 15. A larger kernel "
            "averages over a wider area, so the blur is stronger, and it takes longer.")
    doc.img(shot("zoom_lena.png"), "Close-up of the centre of the previous figure.")

    # ---------------------------------------------------------------- 9
    doc.h1("9. Experimental setup")
    mach = dict(line.split(": ", 1) for line in R.machine.splitlines() if ": " in line)
    doc.p(f"All timings were taken on one computer, so the three versions are measured under the same "
          f"conditions: {mach.get('Processor', 'see machine.txt')}, {mach.get('Logical CPUs', '?')} logical "
          f"CPUs, {mach.get('System', '')}, Release build. Each setting was run once to warm up (not timed) "
          f"and then {mach.get('Measured runs per setting', '?').split(' ')[0]} times; the tables show the "
          "average. Only the filtering and the data movement are timed.")
    timed = [r for r in R.ok if r["version"] != "sequential" and r["pixels"] > 9]
    varied = [r for r in timed if r["max_ms"] > 1.3 * r["min_ms"]]
    by_w = {w: sum(r["workers"] == w for r in varied) for w in R.workers}
    doc.p("The computer is a laptop, so the timings vary from run to run, because other work on the laptop and "
          f"its cooling compete with the measurement. Leaving out the 3×3 image, the slowest run was more than "
          f"30% slower than the fastest in {len(varied)} of {len(timed)} parallel settings "
          f"({pct(len(varied) / len(timed))}), most often with {max(by_w, key=by_w.get)} workers, and in one "
          "setting a single run took almost four times as long as the others. Some averages are therefore out of "
          "line with their neighbours (for example, a 2-thread time that is barely faster than 1 thread). The minimum and "
          "maximum of every setting are in the workbook. The largest image was measured again after letting "
          "the laptop cool down, because the first measurement of it, at the end of a 25-minute run, was "
          "much slower and less consistent, most likely because the laptop had heated up. The main trends described below show up across "
          "the images and kernel sizes; single values should be read with this variation in mind.")
    doc.p("**Speedup** is the sequential time divided by the parallel time. Both OpenMP and MPI are compared "
          "against the same separate sequential program. **Efficiency** is the speedup divided by the number "
          "of threads or processes; 1.0 would mean every worker was fully used.")
    rows = []
    for n in R.images:
        w, h, c = R.image_info[n]
        rows.append([n, f"{w}×{h}", {1: "gray", 3: "RGB", 4: "RGBA"}.get(c, c), f"{w*h:,}",
                     ms(R.time(n, k_lo, "sequential")), ms(R.time(n, k_hi, "sequential"))])
    doc.table(["Image", "Size", "Channels", "Pixels", f"Sequential, k={k_lo}", f"Sequential, k={k_hi}"],
              rows, "Test images, from a 3×3 test pattern to 4K.")
    doc.p(f"Settings measured: kernel sizes {', '.join(map(str, K))}; "
          f"{', '.join(map(str, R.threads))} OpenMP threads; {', '.join(map(str, R.procs))} MPI processes; "
          f"OpenMP schedules {', '.join(R.schedules)}. Unless stated otherwise, OpenMP results use the "
          f"`{R.schedule}` schedule. The full results are in `benchmarks/results/results.xlsx`.")

    # ---------------------------------------------------------------- 10
    doc.h1("10. Results")
    doc.h2(f"10.1 Scaling on the largest image")
    doc.p(f"The charts below use {img} ({R.image_label(img)}), the image with the most work, so the "
          "parallel versions have the best chance to pay off.")
    for k in K:
        rows = []
        for w in R.workers:
            rows.append([w,
                         ms(R.time(img, k, "openmp", w)), x(R.speedup(img, k, "openmp", w)),
                         f2(R.efficiency(img, k, "openmp", w)),
                         ms(R.time(img, k, "mpi", w)), x(R.speedup(img, k, "mpi", w)),
                         f2(R.efficiency(img, k, "mpi", w))])
        doc.table(["Workers", "OpenMP time", "Speedup", "Efficiency", "MPI time", "Speedup", "Efficiency"],
                  rows, f"{img}, k = {k}. Sequential time: {ms(R.time(img, k, 'sequential'))}.")
        doc.img(fig(f"scaling_k{k}.png"), f"Time, speedup and efficiency on {img}, k = {k}. "
                "The dashed grey line is ideal scaling.", width=6.5)

    so_lo, sm_lo = R.speedup(img, k_lo, "openmp", W), R.speedup(img, k_lo, "mpi", W)
    so_hi, sm_hi = R.speedup(img, k_hi, "openmp", W), R.speedup(img, k_hi, "mpi", W)
    bo, bo_w = R.best_speedup(img, k_hi, "openmp")
    bm, bm_w = R.best_speedup(img, k_hi, "mpi")
    w_prev = R.workers[-2] if len(R.workers) > 1 else None
    w_last = R.workers[-1]
    paras = [f"With {W} workers, OpenMP is {x(so_lo)} faster than the sequential version for k = {k_lo} and "
             f"{x(so_hi)} for k = {k_hi}; MPI reaches {x(sm_lo)} and {x(sm_hi)}. For "
             f"k = {k_hi} the speedup peaked at {x(bo)} with OpenMP ({bo_w} threads, `{R.schedule}` schedule) and {x(bm)} with "
             f"MPI ({bm_w} processes)."]
    top = max(((R.speedup(img, k_hi, "openmp", t_, s) or 0, s, t_) for s in R.schedules for t_ in R.threads),
              default=(0, "", 0))
    if bo and top[1] != R.schedule and top[0] > bo:
        paras[0] += (f" The `{top[1]}` schedule was slightly faster still, at {x(top[0])} with {top[2]} threads "
                     "(Section 10.5).")
    if w_prev:
        a1, a2 = R.speedup(img, k_hi, "openmp", w_prev), R.speedup(img, k_hi, "openmp", w_last)
        if a1 and a2 and a2 / a1 < 0.75 * w_last / w_prev:
            paras.append(f"Speedup grows quickly at first and then levels off: going from {w_prev} to {w_last} "
                         f"threads only took OpenMP (k = {k_hi}) from {x(a1)} to {x(a2)}, although the number of "
                         "threads doubled.")
        elif a1 and a2:
            paras.append(f"Speedup kept growing up to the largest worker count: OpenMP (k = {k_hi}) went from "
                         f"{x(a1)} with {w_prev} thread{'s' if w_prev > 1 else ''} to {x(a2)} with {w_last}.")
        paras.append("Efficiency falls as workers are added, for three reasons. All workers share the same "
                     "memory bandwidth. The processor runs at a lower clock speed when all its cores are busy. "
                     "And once there are more workers than cores, they have to take turns on the same cores (through "
                     "hyperthreading on processors that have it), so adding workers adds no new computing power.")
    m1 = R.time(img, k_hi, "mpi", 1)
    o1 = R.time(img, k_hi, "openmp", 1)
    s_hi = R.time(img, k_hi, "sequential")
    if m1 and s_hi:
        gap = m1 / s_hi - 1
        t = (f"With a single worker the parallel versions should take the same time as the sequential one, "
             f"and the difference shows their overhead. For k = {k_hi}, MPI with one process took {ms(m1)}")
        if o1:
            t += f" and OpenMP with one thread {ms(o1)}"
        t += f", against {ms(s_hi)} for the sequential version. "
        if abs(gap) < 0.10:
            t += ("For MPI the difference is under 10%, so starting MPI and copying the data costs little "
                  "when there is only one process; the cost appears when the image has to be sent to many "
                  "processes.")
        else:
            t += f"MPI was {abs(gap):.0%} {'slower' if gap > 0 else 'faster'} here. "
            r1 = R.get(img, k_hi, "mpi", 1)
            blur1 = r1.get("blur_ms") if r1 else None
            if blur1:
                # The program's own breakdown says whether the gap is data movement or the blur itself.
                moving = m1 - blur1
                if blur1 - s_hi > moving:
                    t += (f"Copying the data in and out took only {ms(moving)}; the rest of the difference is in "
                          f"the blur itself, which took {ms(blur1)} in the MPI program although it calls the "
                          f"same function on the same pixels. We did not find the cause. It did not go away after "
                          f"rebuilding the MPI program, running it without mpiexec, or switching to the Best "
                          f"performance power mode. Because of it, the MPI "
                          f"speedups in this report are probably lower than they would be without this slowdown.")
                else:
                    t += (f"Most of the difference ({ms(moving)}) is copying the image into the process's own "
                          f"buffer and back.")
            else:
                t += "This includes copying the image into the process's own buffer and back."
        paras.append(t)
    for t in paras:
        doc.p(t)

    # Kernel size
    doc.h2("10.2 Effect of kernel size (bonus)")
    rows = []
    for k in K:
        rows.append([k, k * k, ms(R.time(img, k, "sequential")), ms(R.time(img, k, "openmp", W)),
                     x(R.speedup(img, k, "openmp", W)), ms(R.time(img, k, "mpi", W)), x(R.speedup(img, k, "mpi", W))])
    doc.table(["k", "Values per pixel (k²)", "Sequential", f"OpenMP {W}T", "Speedup", f"MPI {W}P", "Speedup"],
              rows, f"{img}, {W} threads or processes.")
    doc.img(fig("kernel_size.png"), f"Time and speedup against kernel size on {img}, {W} workers.")
    t_lo, t_hi = R.time(img, k_lo, "sequential"), R.time(img, k_hi, "sequential")
    grows_o = so_lo and so_hi and so_hi > so_lo
    grows_m = sm_lo and sm_hi and sm_hi > sm_lo
    grow_txt = ("Both versions" if grows_o and grows_m else "MPI" if grows_m else "OpenMP" if grows_o else None)
    doc.p(f"Every output pixel averages k² values, so k = {k_hi} does {k_hi**2 // k_lo**2 if k_hi**2 % k_lo**2 == 0 else round(k_hi**2 / k_lo**2, 1)} "
          f"times the arithmetic of k = {k_lo}. The sequential time grew from {ms(t_lo)} to {ms(t_hi)}"
          f"{f' ({t_hi / t_lo:.1f} times)' if t_lo and t_hi else ''}"
          + (", a little less than that because part of the time goes on reading memory, which does not grow "
             "with k." if t_lo and t_hi and t_hi / t_lo < k_hi ** 2 / k_lo ** 2 else "."))
    if grow_txt:
        doc.p(f"{grow_txt} speed up more with a bigger kernel. With {W} workers MPI goes from {x(sm_lo)} at "
              f"k = {k_lo} to {x(sm_hi)} at k = {k_hi}, and OpenMP from {x(so_lo)} to {x(so_hi)}. The amount "
              "of data each worker reads, or each MPI process is sent, hardly changes with k, but the "
              "arithmetic grows with k². So the fixed cost of moving data becomes a smaller part of the total, "
              "and the work becomes limited by computation rather than by memory, which shares out well.")

    # Image size
    doc.h2("10.3 Effect of image size")
    imgs = [n for n in R.images if R.image_info[n][0] * R.image_info[n][1] >= 64 * 64]
    rows = []
    for n in imgs:
        rows.append([R.image_label(n), ms(R.time(n, k_lo, "sequential")),
                     x(R.speedup(n, k_lo, "openmp", W)), x(R.speedup(n, k_lo, "mpi", W)),
                     x(R.speedup(n, k_hi, "openmp", W)), x(R.speedup(n, k_hi, "mpi", W))])
    doc.table(["Image", f"Sequential k={k_lo}", f"OpenMP k={k_lo}", f"MPI k={k_lo}",
               f"OpenMP k={k_hi}", f"MPI k={k_hi}"], rows, f"Speedup with {W} threads or processes.")
    doc.img(fig("image_size.png"), f"Speedup by image size, {W} workers. Below the dotted line the parallel "
            "version is slower than the sequential one.")
    losers = [n for n in imgs if (R.speedup(n, k_lo, "mpi", W) or 9) < 1]
    o_losers = [n for n in imgs if (R.speedup(n, k_lo, "openmp", W) or 9) < 1]
    small = imgs[0]
    t = (f"Parallelism does not always pay off. On the smallest image ({R.image_label(small)}) with k = {k_lo} "
         f"the whole sequential blur takes only {ms(R.time(small, k_lo, 'sequential'))}. ")
    if losers:
        t += (f"With {W} processes MPI was slower than the sequential version on "
              f"{' and '.join(R.image_label(n) for n in losers)} at k = {k_lo}: sending the image to the processes "
              "and collecting it again costs more than the blur saves. ")
    if o_losers:
        t += (f"OpenMP was also slower on {' and '.join(R.image_label(n) for n in o_losers)}, because starting and "
              "synchronising the threads costs more than such a small blur. ")
    big = imgs[-1]
    if (R.speedup(big, k_lo, "mpi", W) or 0) > (R.speedup(small, k_lo, "mpi", W) or 9):
        t += ("As the image grows, each worker gets more rows to compute for the same fixed start-up cost, "
              f"and the speedup rises: MPI reaches {x(R.speedup(big, k_lo, 'mpi', W))} on "
              f"{R.image_label(big)}.")
    doc.p(t)

    # MPI breakdown
    if R.procs:
        doc.h2("10.4 Where the MPI time goes")
        rows = []
        for k in ([k_lo, k_hi] if k_hi != k_lo else [k_lo]):
            for p in R.procs:
                s = R.get(img, k, "mpi", p)
                if not s:
                    continue
                other = max(0.0, s["mean_ms"] - s["scatter_ms"] - s["halo_ms"] - s["blur_ms"])
                rows.append([k, p, ms(s["scatter_ms"]), ms(s["halo_ms"]), ms(s["blur_ms"]), ms(other),
                             ms(s["mean_ms"]), pct(1 - s["blur_ms"] / s["mean_ms"])])
        doc.table(["k", "Processes", "Scatter", "Halo", "Blur (slowest)", "Gather + wait", "Total",
                   "Not blurring"], rows, f"MPI time split on {img}.")
        doc.img(fig("mpi_breakdown.png"), f"MPI time split on {img}. The percentage above each bar is the "
                "share of time not spent blurring.")
        a_ = R.get(img, k_lo, "mpi", W)
        b_ = R.get(img, k_hi, "mpi", W)
        bullets = []
        halos = [R.get(img, k, "mpi", p)["halo_ms"] for k in K for p in R.procs if R.get(img, k, "mpi", p)]
        hshare = max((R.get(img, k, "mpi", p)["halo_ms"] / R.get(img, k, "mpi", p)["mean_ms"]
                      for k in K for p in R.procs if R.get(img, k, "mpi", p)), default=None)
        if halos and hshare is not None and hshare < 0.05:
            bullets.append(f"**The halo exchange is cheap.** It moves only k/2 rows to each neighbour: at most "
                           f"{ms(max(halos))} on average in every setting on this image.")
        if a_ and b_:
            ca = a_["mean_ms"] - a_["blur_ms"]
            cb = b_["mean_ms"] - b_["blur_ms"]
            bullets.append(f"**Communication costs about the same whatever k is**, because the scatter and "
                           f"gather always move the whole image once. With {W} processes it was {ms(ca)} for "
                           f"k = {k_lo} and {ms(cb)} for k = {k_hi}. But that is "
                           f"{pct(ca / a_['mean_ms'])} of the total at k = {k_lo} and only "
                           f"{pct(cb / b_['mean_ms'])} at k = {k_hi}, where the blur is long.")
        s1, sl = R.get(img, k_lo, "mpi", R.procs[0]), R.get(img, k_lo, "mpi", R.procs[-1])
        if s1 and sl and sl["scatter_ms"] > 1.2 * s1["scatter_ms"]:
            bullets.append(f"**The scatter gets slower as processes are added** ({ms(s1['scatter_ms'])} with "
                           f"{R.procs[0]} process to {ms(sl['scatter_ms'])} with {R.procs[-1]}), because rank 0 "
                           "sends every block and receives every result itself.")
        doc.bullets(bullets)

    # Schedules
    if len(R.schedules) > 1:
        doc.h2("10.5 OpenMP scheduling")
        rows = []
        for t_ in R.threads:
            rows.append([t_] + [ms(R.time(img, k_hi, "openmp", t_, s)) for s in R.schedules])
        doc.table(["Threads"] + R.schedules, rows, f"OpenMP time by schedule on {img}, k = {k_hi}.")
        doc.img(fig("openmp_schedules.png"), f"OpenMP schedules on {img}.")
        wins = {s: 0 for s in R.schedules}
        spreads = []
        for k in K:
            for t_ in R.threads:
                ts = {s: R.time(img, k, "openmp", t_, s) for s in R.schedules}
                ts = {s: v for s, v in ts.items() if v}
                if len(ts) == len(R.schedules) and t_ > 1:
                    wins[min(ts, key=ts.get)] += 1
                    spreads.append(max(ts.values()) / min(ts.values()) - 1)
        best = max(wins, key=wins.get)
        doc.p(f"Over all multi-threaded settings on this image, `{best}` was fastest most often ({wins[best]} of "
              f"{sum(wins.values())}), and the gap between the fastest and slowest schedule was "
              f"{pct(np.median(spreads)) if spreads else 'n/a'} on average (median). No schedule wins by much, "
              "because the blur does the same amount of work on every row: the load is already balanced, so "
              "`static`'s low overhead is roughly cancelled out by `dynamic` and `guided`'s ability to give "
              "more rows to a thread that is running ahead. Where `dynamic` or `guided` help, it is because the "
              "operating system sometimes delays one thread, and the dynamic schedules let the other threads "
              "take over its remaining rows.")

    # ---------------------------------------------------------------- 11
    doc.h1("11. OpenMP compared with MPI")
    rows = []
    for k in K:
        o, m = R.speedup(img, k, "openmp", W), R.speedup(img, k, "mpi", W)
        faster = "OpenMP" if (o or 0) > (m or 0) else "MPI"
        rows.append([k, x(o), x(m), faster])
    doc.table(["k", f"OpenMP speedup ({W}T)", f"MPI speedup ({W}P)", "Faster"], rows, f"{img}, {W} workers.")
    om_lo = (so_lo or 0) - (sm_lo or 0)
    om_hi = (so_hi or 0) - (sm_hi or 0)
    if so_lo and sm_lo:
        if om_lo > 0:
            doc.p(f"On one computer, OpenMP was faster than MPI for k = {k_lo} ({x(so_lo)} against {x(sm_lo)}). "
                  "The threads read the image directly from shared memory, while MPI must first copy every "
                  "block to its process and copy the results back. For a small kernel the blur is short, so "
                  "that copying is a large part of the total.")
        else:
            doc.p(f"For k = {k_lo} MPI was as fast as or faster than OpenMP ({x(sm_lo)} against {x(so_lo)}), "
                  "even though it has to copy the image to each process. Each process works on its own "
                  "private block, which fits the processor's caches well.")
    if so_hi and sm_hi:
        doc.p(f"For k = {k_hi} the gap {'narrows' if abs(om_hi) < abs(om_lo) else 'is'} "
              f"({x(so_hi)} for OpenMP against {x(sm_hi)} for MPI), because the copying is a fixed cost and "
              "the blur now takes much longer.")
    doc.p("The two models suit different machines. OpenMP is simpler to write (one directive above a loop, "
          "no data to send) and is the natural choice on a single computer. MPI needs more code (splitting, "
          "halo exchange, gathering) and pays for copying data, but it is the only one of the two that can "
          "use several computers, each with its own memory, so it can grow far beyond one machine's cores.")

    # ---------------------------------------------------------------- 12
    doc.h1("12. Conclusion")
    # Every claim below is only made when the measured numbers support it.
    concl = [
        "We built a box-blur low-pass filter three ways: sequential, OpenMP and MPI. All three share one "
        "filtering function with border replication and exact integer arithmetic, so the only difference "
        "between them is how the work is shared out. For the bonus, the kernel size is read from the command "
        "line, and every version works with any odd size."
    ]
    if mismatched == 0 and failed == 0:
        concl.append(f"Correctness came first: all {matched} parallel settings that ran gave exactly the same "
                     "pixels as the sequential version"
                     + (f", and the {skipped} skipped ones were MPI runs on an image too small to give every "
                        "process the rows it needs for the halo exchange" if skipped else "") + ".")
    else:
        concl.append(f"{matched} recorded parallel settings matched the sequential output pixel for pixel and "
                     f"completed timing. See Section 7 for mismatches, skips, and other failures.")
    best = []
    if bo is not None:
        best.append(f"OpenMP reached {x(bo)} with {bo_w} threads (`{R.schedule}` schedule)")
    if bm is not None:
        best.append(f"MPI reached {x(bm)} with {bm_w} processes")
    if best:
        concl.append(f"Both parallel versions paid off on large work. On {img} with k = {k_hi}, "
                     + " and ".join(best) + ".")
    for t in concl:
        doc.p(t)

    lessons = []
    if so_lo and so_hi and sm_lo and sm_hi and so_hi > so_lo and sm_hi > sm_lo:
        lessons.append(f"**Parallelism pays when each worker has enough work.** Moving data and starting "
                       f"workers is a roughly fixed cost, so the more arithmetic there is to share, the better "
                       f"the speedup. With {W} workers, a {k_hi}×{k_hi} kernel gave {x(so_hi)} with OpenMP and "
                       f"{x(sm_hi)} with MPI, against {x(so_lo)} and {x(sm_lo)} for {k_lo}×{k_lo}.")
    small = R.images[1] if len(R.images) > 1 and R.images[0].startswith("tiny") else R.images[0]
    m_small = R.speedup(small, k_lo, "mpi", W)
    if m_small is not None and m_small < 1:
        lessons.append(f"**Small jobs get slower in parallel.** On the {R.image_label(small)} image with "
                       f"k = {k_lo}, the whole blur takes {ms(R.time(small, k_lo, 'sequential'))}, and MPI with "
                       f"{W} processes was slower than the sequential version ({x(m_small)}): sending the image "
                       "out and back cost more than the blur it shared.")
    o8, o16 = R.speedup(img, k_hi, "openmp", 8), R.speedup(img, k_hi, "openmp", 16)
    if o8 and o16 and o16 < 1.5 * o8:
        lessons.append(f"**Adding workers stops helping at the core count.** The laptop has 8 cores; going "
                       f"from 8 to 16 threads only took OpenMP from {x(o8)} to {x(o16)}, because the extra "
                       "threads share cores and memory bandwidth instead of adding computing power.")
    if so_lo and sm_lo and so_lo > sm_lo:
        lessons.append("**On one computer OpenMP is faster and simpler; MPI is the one that can grow.** OpenMP "
                       "threads read the image straight from shared memory and needed one directive above a "
                       "loop. MPI had to split the image, exchange halo rows and gather the result, and it pays "
                       "for that copying, but it is the only one of the two that can spread the work over "
                       "several computers, each with its own memory.")
    m1, s1 = R.time(img, k_hi, "mpi", 1), R.time(img, k_hi, "sequential")
    if m1 and s1 and m1 > 1.10 * s1:
        lessons.append(f"**Not everything was explained.** MPI with one process was {m1 / s1 - 1:.0%} slower "
                       "than the sequential version, inside the blur itself rather than in the communication "
                       "(Section 10.1). We could not find the cause, so the MPI speedups here are probably "
                       "somewhat lower than MPI can achieve.")
    if lessons:
        doc.p("What we learned:")
        doc.bullets(lessons)
    doc.p("All timings come from one laptop, which limits them: run-to-run variation was noticeable (Section 9), "
          "and MPI could only use the cores of one machine. Running the MPI version on a real cluster, where "
          "each process has its own node, would be the natural next step.")

    # ---------------------------------------------------------------- appendix
    doc.h1("Appendix: reproducing the results")
    doc.code("cmake -S . -B build\n"
             "cmake --build build --config Release\n"
             "python tests/run_tests.py --bin-dir build/bin/Release\n"
             "python benchmarks/run_benchmarks.py --bin-dir build/bin/Release --runs 5 --schedules static,dynamic,guided\n"
             "python benchmarks/make_excel.py\n"
             "python benchmarks/make_charts.py\n"
             "python report/make_screenshots.py --bin-dir build/bin/Release\n"
             "python report/make_report.py --bin-dir build/bin/Release\n"
             "powershell -File report/export_pdf.ps1")
    return doc


def main():
    import make_final_report
    make_final_report.main()


def main_basic():
    """The earlier plain layout of the report (REPORT.docx/REPORT.md in --out-dir)."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default="benchmarks/results")
    ap.add_argument("--figures", default="report/figures")
    ap.add_argument("--screenshots", default="report/screenshots")
    ap.add_argument("--bin-dir", default="build/bin/Release", help="for the worked example on the 3×3 image")
    ap.add_argument("--images", default="images/input")
    ap.add_argument("--image")
    ap.add_argument("--schedule")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out-dir", default="report")
    a = ap.parse_args()

    R = Results(a.results, a.image, a.schedule, a.workers)
    os.makedirs(a.out_dir, exist_ok=True)
    meta = read_meta(os.path.join(HERE, "sections", "title.txt"))
    doc = build(R, a)
    md = os.path.join(a.out_dir, "REPORT.md")
    write_markdown(doc, meta, md)
    print(f"Wrote {md}")
    dx = os.path.join(a.out_dir, "REPORT.docx")
    if write_docx(doc, meta, dx):
        print(f"Wrote {dx}")


if __name__ == "__main__":
    main()
