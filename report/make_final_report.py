#!/usr/bin/env python3
"""Writes the final project report (Member 5): report/REPORT.docx and report/REPORT.md.

The content and every number come from report/make_report.py, which reads
benchmarks/results/summary.csv, so the report always matches the workbook and the charts.
This script arranges that content as a full project report (cover, abstract, contents,
numbered sections, requirements and team tables, limitations, references) and styles it.
report/export_pdf.ps1 then fills in the contents and lists in Word and saves REPORT.pdf.

The committed report has no student names or IDs. For the copy handed in on the LMS, pass a
names file that stays on your computer (same format as report/sections/title.txt, with real
"member1: Name (ID): role" lines) and write it somewhere git ignores:

    python report/make_final_report.py --names report/submission/title_with_names.txt \\
        --out report/submission/HPC_Project1_Parallel_Low_Pass_Filter.docx

Usage (from the repository root):
    python report/make_final_report.py            # report/REPORT.docx and report/REPORT.md
    powershell -File report/export_pdf.ps1        # report/REPORT.pdf (needs Microsoft Word)
"""
import argparse
import os
import re
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "benchmarks"))
import make_report as MR  # noqa: E402
from bench_data import Results  # noqa: E402

from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx import Document  # noqa: E402
from docx.enum.section import WD_SECTION  # noqa: E402
from docx.enum.style import WD_STYLE_TYPE  # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Emu, Inches, Pt, RGBColor, Twips  # noqa: E402

# Colour theme: wine headings and fills, pale pink table stripes and boxes.
NAVY, BLUE, MID, DARK, LIGHT, PALE, RULE, GREY = (
    "7A1F3D", "9C3358", "8A3A57", "5E1830", "F7E9EE", "FBF3F6", "B4567A", "595959")
SOFT_RULE = "E3C5D0"   # thin header/footer rules and callout borders
BAND_TEXT = "F2D4DF"   # subtitle and tile captions on the dark wine fill
TEXT_W = 9504  # twips between the margins
REPO_URL = "https://github.com/youssefmohammedex-code/parallel-low-pass-filter"
HEADER_TEXT = "CSE421  |  PARALLEL LOW PASS FILTER"
FOOTER_TEXT = "CSE421  •  Fall 2026     |     "
LOGO = os.path.join(HERE, "assets", "asu_logo.png")
HEADER_PIC_ID = [5000]
N_REFS = [0]


# ------------------------------------------------------------------ low-level helpers

def rgb(h):
    return RGBColor.from_string(h)


def el(tag, **attrs):
    e = OxmlElement(tag)
    for k, v in attrs.items():
        e.set(qn(f"w:{k}"), str(v))
    return e


def set_fonts(rpr_owner, name):
    """Sets an explicit font and drops theme-font attributes that would override it."""
    rpr = rpr_owner.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = el("w:rFonts")
        rpr.insert(0, rf)
    for a in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        rf.attrib.pop(qn(f"w:{a}"), None)
    for a in ("ascii", "hAnsi", "eastAsia", "cs"):
        rf.set(qn(f"w:{a}"), name)


def border(parent, side, sz, color, space=0):
    parent.append(el(f"w:{side}", val="single", sz=sz, space=space, color=color))


def p_border(par_or_style_ppr, side, sz, color, space):
    ppr = par_or_style_ppr
    bdr = ppr.find(qn("w:pBdr"))
    if bdr is None:
        bdr = el("w:pBdr")
        ppr.append(bdr)
    border(bdr, side, sz, color, space)


def shade(ppr_or_tcpr, fill):
    ppr_or_tcpr.append(el("w:shd", val="clear", color="auto", fill=fill))


def spacing(p, before=None, after=None, single=False):
    f = p.paragraph_format
    if before is not None:
        f.space_before = Twips(before)
    if after is not None:
        f.space_after = Twips(after)
    if single:
        f.line_spacing = 1.0


def add_run(p, text, font=None, size=None, bold=None, italic=None, color=None, char_spacing=None):
    r = p.add_run(text)
    if font:
        set_fonts(r._r, font)
    if size:
        r.font.size = Pt(size)
    if bold is not None:
        r.bold = bold
    if italic is not None:
        r.italic = italic
    if color:
        r.font.color.rgb = rgb(color)
    if char_spacing:
        r._r.get_or_add_rPr().append(el("w:spacing", val=char_spacing))
    return r


def add_link(p, url, size=None):
    """A clickable link that shows its own address."""
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), p.part.relate_to(url, RT.HYPERLINK, is_external=True))
    r = add_run(p, url, size=size, color=BLUE)
    r.underline = True
    h.append(r._r)
    p._p.append(h)


def cover_links(meta):
    """Links shown at the start of the report. The Drive link comes from the title file ("drive: <url>")."""
    return [("Source code (GitHub)", REPO_URL)] + ([("Project files (Google Drive)", meta["drive"])]
                                                   if meta.get("drive") else [])


def add_field(p, instr, placeholder="", size=None, color=None):
    def mk():
        r = p.add_run()
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = rgb(color)
        return r
    mk()._r.append(el("w:fldChar", fldCharType="begin"))
    r = mk()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = f" {instr} "
    r._r.append(it)
    mk()._r.append(el("w:fldChar", fldCharType="separate"))
    mk().text = placeholder
    mk()._r.append(el("w:fldChar", fldCharType="end"))


def rich(p, text, size=None):
    """**bold** and `code` spans, as in make_report.py."""
    for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
        if not part:
            continue
        if part.startswith("**"):
            add_run(p, part[2:-2], bold=True, size=size)
        elif part.startswith("`"):
            add_run(p, part[1:-1], font="Consolas", size=(size or 10.5) - 1, color=NAVY)
        else:
            add_run(p, part, size=size)


# ------------------------------------------------------------------ styles

def setup_styles(d):
    # docDefaults: explicit Calibri instead of theme fonts
    rpr_default = d.styles.element.find(qn("w:docDefaults")).find(qn("w:rPrDefault")).find(qn("w:rPr"))
    rf = rpr_default.find(qn("w:rFonts"))
    for a in list(rf.attrib):
        del rf.attrib[a]
    for a in ("ascii", "hAnsi", "eastAsia", "cs"):
        rf.set(qn(f"w:{a}"), "Calibri")

    st = d.styles
    normal = st["Normal"]
    set_fonts(normal.element, "Calibri")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Twips(120)
    normal.paragraph_format.line_spacing = 1.12

    def heading(name, size, color, before, after, rule):
        s = st[name]
        set_fonts(s.element, "Cambria")
        s.font.size, s.font.bold, s.font.italic = Pt(size), True, False
        s.font.color.rgb = rgb(color)
        pf = s.paragraph_format
        pf.space_before, pf.space_after, pf.line_spacing = Twips(before), Twips(after), 1.0
        pf.keep_with_next = True
        if rule:
            p_border(s.element.get_or_add_pPr(), "bottom", 12, BLUE, 6)
        return s

    heading("Heading 1", 22, NAVY, 360, 200, True)
    heading("Heading 2", 14, BLUE, 280, 100, False)

    def new(name, base):
        try:
            s = st[name]
        except KeyError:
            s = st.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        s.base_style = st[base]
        return s

    cap = new("Caption", "Normal")
    cap.font.size, cap.font.italic, cap.font.bold = Pt(9), True, False
    cap.font.color.rgb = rgb("404040")
    cap.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_before, cap.paragraph_format.space_after = Twips(80), Twips(240)
    cap.paragraph_format.line_spacing = 1.0
    new("Table Caption", "Caption")

    code = new("Code Block", "Normal")
    set_fonts(code.element, "Consolas")
    code.font.size = Pt(9)
    code.paragraph_format.space_after = Twips(0)
    code.paragraph_format.line_spacing = 1.0
    code.paragraph_format.left_indent = Twips(216)
    shade(code.element.get_or_add_pPr(), "F2F2F2")

    dd = new("Design Decision", "Normal")
    ppr = dd.element.get_or_add_pPr()
    for side in ("top", "left", "bottom", "right"):
        p_border(ppr, side, 4, SOFT_RULE, 4)
    shade(ppr, PALE)
    dd.paragraph_format.space_before, dd.paragraph_format.space_after = Twips(80), Twips(200)
    dd.paragraph_format.left_indent = dd.paragraph_format.right_indent = Twips(115)

    fh = new("Front Heading", "Heading 1")
    fh.paragraph_format.page_break_before = True
    fh.paragraph_format.space_before = Twips(0)
    fh.element.get_or_add_pPr().append(el("w:outlineLvl", val=9))
    fs = new("Front Subheading", "Heading 2")
    fs.paragraph_format.space_before, fs.paragraph_format.space_after = Twips(240), Twips(80)
    fs.element.get_or_add_pPr().append(el("w:outlineLvl", val=9))

    for name, base_size, bold, color, indent in (("TOC 1", 10, True, NAVY, 0), ("TOC 2", 10, False, None, 360)):
        s = new(name, "Normal")
        s.font.size, s.font.bold = Pt(base_size), bold
        if color:
            s.font.color.rgb = rgb(color)
        s.paragraph_format.space_before = Twips(50 if bold else 0)
        s.paragraph_format.space_after = Twips(20)
        s.paragraph_format.line_spacing = 1.0
        s.paragraph_format.left_indent = Twips(indent)
    tof = new("Table of Figures", "Normal")
    tof.font.size = Pt(10)
    tof.paragraph_format.space_after = Twips(30)
    tof.paragraph_format.line_spacing = 1.0

    lb = st["List Bullet"]
    lb.paragraph_format.space_after = Twips(40)
    st["List Number"].paragraph_format.space_after = Twips(40)


# ------------------------------------------------------------------ tables

def col_widths(rows, n, total=TEXT_W):
    w = []
    for i in range(n):
        longest = max((len(str(r[i])) for r in rows if i < len(r)), default=4)
        w.append(min(max(longest, 5), 46))
    s = sum(w)
    out = [int(total * v / s) for v in w]
    out[-1] += total - sum(out)
    return out


def set_widths(tb, widths):
    tblpr = tb._tbl.tblPr
    tblpr.append(el("w:tblLayout", type="fixed"))
    grid = tb._tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths):
        gc.set(qn("w:w"), str(w))
    for row in tb.rows:
        for c, w in zip(row.cells, widths):
            c.width = Twips(w)


def data_table(d, head, rows, caption=None, widths=None, size=8.5, first_bold=True):
    rows = [[str(c) for c in r] for r in rows]
    tb = d.add_table(rows=len(rows) + 1, cols=len(head))
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER
    tb.autofit = False
    set_widths(tb, widths or col_widths([head] + rows, len(head)))
    last = len(rows)
    for ri, values in enumerate([head] + rows):
        tr = tb.rows[ri]._tr
        trpr = tr.get_or_add_trPr()
        trpr.append(el("w:cantSplit"))
        if ri == 0:
            trpr.append(el("w:tblHeader"))
        for ci, v in enumerate(values):
            cell = tb.rows[ri].cells[ci]
            tcpr = cell._tc.get_or_add_tcPr()
            if ri == 0 or ri == last:
                b = el("w:tcBorders")
                if ri == 0:
                    border(b, "top", 8, RULE)
                border(b, "bottom", 8, RULE)
                if ri == 0 and last == 0:
                    pass
                tcpr.append(b)
            if ri > 0 and ri % 2 == 1:
                shade(tcpr, LIGHT)
            p = cell.paragraphs[0]
            spacing(p, 40, 40, single=True)
            # Short tables stay on one page with their caption. A long one may continue on the next
            # page (the header row repeats) instead of leaving a big gap; its last rows stay with the caption.
            p.paragraph_format.keep_with_next = last <= 8 or ri == 0 or ri >= last - 1
            if ri == 0:
                add_run(p, v, size=size, bold=True, color=MID)
            elif ci == 0 and first_bold:
                add_run(p, v, size=size, bold=True, color=DARK)
            else:
                add_run(p, v, size=size, color=MID)
    if caption:
        d.add_paragraph(caption, style="Table Caption")
    else:
        spacing(d.add_paragraph(), 0, 60)
    return tb


def tiles(d, items, dark):
    tb = d.add_table(rows=1, cols=len(items))
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER
    tb.autofit = False
    set_widths(tb, [TEXT_W // len(items)] * len(items))
    b = el("w:tblBorders")
    tb._tbl.tblPr.append(b)
    b.append(el("w:insideV", val="single", sz=18, space=0, color="FFFFFF"))
    for cell, (big, small) in zip(tb.rows[0].cells, items):
        shade(cell._tc.get_or_add_tcPr(), NAVY if dark else PALE)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        spacing(p, 140, 20)
        add_run(p, big, font="Cambria", size=20 if dark else 13, bold=True, color="FFFFFF" if dark else NAVY)
        p2 = cell.add_paragraph()
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        spacing(p2, 0, 140)
        add_run(p2, small, size=8.5, color=BAND_TEXT if dark else GREY)


# ------------------------------------------------------------------ header / footer

def header_footer(sec, with_section_name):
    hp = sec.header.paragraphs[0]
    p_border(hp._p.get_or_add_pPr(), "bottom", 4, SOFT_RULE, 4)
    if os.path.isfile(LOGO):
        run = hp.add_run()
        run.add_picture(LOGO, width=Emu(292608))
        # Drawing ids must be unique across the whole document, or Word drops body pictures.
        HEADER_PIC_ID[0] += 1
        for dp in run._r.iter(qn("wp:docPr")):
            dp.set("id", str(HEADER_PIC_ID[0]))
    add_run(hp, "   ")
    add_run(hp, HEADER_TEXT, size=8, color=NAVY)
    if with_section_name:
        r = add_run(hp, "", size=8, color=BLUE)
        r._r.append(el("w:ptab", relativeTo="margin", alignment="right", leader="none"))
        add_field(hp, 'STYLEREF "Heading 1"', "", size=8, color=BLUE)
    fp = sec.footer.paragraphs[0]
    p_border(fp._p.get_or_add_pPr(), "top", 4, SOFT_RULE, 4)
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_run(fp, FOOTER_TEXT, size=8)
    add_field(fp, "PAGE", "1", size=8)


def page_setup(sec):
    sec.page_width, sec.page_height = Twips(11909), Twips(16834)
    sec.left_margin = sec.right_margin = Twips(1195)
    sec.top_margin = sec.bottom_margin = Twips(1224)
    sec.header_distance = sec.footer_distance = Twips(648)


def page_numbers(sec, fmt=None):
    sp = sec._sectPr
    for old in sp.findall(qn("w:pgNumType")):
        sp.remove(old)
    e = el("w:pgNumType", start=1)
    if fmt:
        e.set(qn("w:fmt"), fmt)
    # schema order: pgNumType comes after pgMar
    pgmar = sp.find(qn("w:pgMar"))
    pgmar.addnext(e)


# ------------------------------------------------------------------ content arrangement

def split_sections(blocks):
    out, cur = {}, None
    for b in blocks:
        if b[0] == "h1":
            cur = re.sub(r"^\d+\.\s*", "", b[1])
            out[cur] = []
        elif cur is not None:
            out[cur].append(b)
    return out


def strip_num(t):
    return re.sub(r"^\d+(\.\d+)*\s+", "", t)


SECTION_MAP = {"10.1": "10.2", "10.5": "10.6", "9": "10.1", "7": "8"}


def fix_refs(text):
    return re.sub(r"Section (10\.1|10\.5|9|7)\b", lambda m: "Section " + SECTION_MAP[m.group(1)], text)


def callout(text):
    return ("decision", text)


def full_results(R):
    """Every measured setting: average times for all images, kernels and worker counts, and the speedups."""
    def t(v):
        if v is None:
            return "skip"
        return f"{v:.3f}" if v < 0.1 else f"{v:.2f}" if v < 10 else f"{v:.1f}" if v < 1000 else f"{v:,.0f}"

    def heads(letter, ws):
        return [f"{w}{letter}" for w in ws]

    timed = [n for n in R.images if (R.time(n, R.kernels[0], "sequential") or 0) >= 0.1]
    left_out = [R.image_label(n) for n in R.images if n not in timed]
    size = 7.5
    first = 1690
    n_cols = len(R.threads) + len(R.procs)

    def widths(extra):
        w = (TEXT_W - first - 400) // (n_cols + extra)
        return [TEXT_W - 400 - w * (n_cols + extra), 400] + [w] * (n_cols + extra)

    times, speeds, scheds = [], [], []
    others = [s for s in R.schedules if s != R.schedule]
    for n in R.images:
        for k in R.kernels:
            lab = [R.image_label(n), k]
            times.append(lab + [t(R.time(n, k, "sequential"))]
                         + [t(R.time(n, k, "openmp", w)) for w in R.threads]
                         + [t(R.time(n, k, "mpi", w)) for w in R.procs])
            scheds.append(lab + [t(R.time(n, k, "openmp", w, s)) for s in others for w in R.threads])
            if n in timed:
                speeds.append(lab + [f"{R.speedup(n, k, 'openmp', w):.2f}" for w in R.threads]
                              + [f"{R.speedup(n, k, 'mpi', w):.2f}" for w in R.procs])
    same = [(R.time(n, k, "openmp", w), R.time(n, k, "mpi", w))
            for n in timed for k in R.kernels for w in R.workers if w in R.threads and w in R.procs]
    wins = sum(o < m for o, m in same)
    sched_w = (TEXT_W - first - 400) // (len(others) * len(R.threads))
    out = [
        ("p", f"These tables record every setting that was measured: {len(R.images)} images, "
              f"{len(R.kernels)} kernel sizes, and every number of threads and processes. Times are averages of "
              "five runs in milliseconds. T means OpenMP threads and P means MPI processes; \"skip\" marks the "
              f"{len(R.rows) - len(R.ok)} MPI settings where the 3×3 image is too small to split."),
        ("h2", "Times on every image"),
        ("table", ["Image", "k", "Seq."] + heads("T", R.threads) + heads("P", R.procs), times,
         f"Average time in ms: sequential, OpenMP ({R.schedule} schedule) and MPI.", widths(1), size),
        ("h2", "Speedups on every image", "new page"),
        ("p", f"Each value is the sequential time divided by the parallel time, so below 1 means slower than the "
              f"sequential version. With the same image, kernel size and number of workers, OpenMP "
              f"({R.schedule} schedule) was faster than MPI in {wins} of {len(same)} cases."
              + (f" The {' and '.join(left_out)} image is left out because its times are too short for the timer "
                 "to give a meaningful ratio." if left_out else "")),
        ("table", ["Image", "k"] + heads("T", R.threads) + heads("P", R.procs), speeds,
         f"Speedup over the sequential version: OpenMP ({R.schedule} schedule) and MPI.", widths(0), size),
    ]
    if others:
        out += [
            ("h2", "Times with the other OpenMP schedules", "new page"),
            ("table", ["Image", "k"] + [f"{s[0].upper()}-{w}T" for s in others for w in R.threads], scheds,
             f"Average OpenMP time in ms with the other schedules: {', '.join(f'{s[0].upper()} = {s}' for s in others)}.",
             [TEXT_W - 400 - sched_w * len(others) * len(R.threads), 400]
             + [sched_w] * (len(others) * len(R.threads)), size),
        ]
    return out


def arrange(R, a, meta):
    doc = MR.build(R, a)
    S = split_sections(doc.blocks)
    # The original text refers to the old section numbers; map them to the new ones here,
    # before any new text (already written with the new numbers) is added.
    for title in S:
        nb = []
        for b in S[title]:
            if b[0] == "p":
                b = ("p", fix_refs(b[1]))
            elif b[0] in ("bullets", "numbered"):
                b = (b[0], [fix_refs(t) for t in b[1]])
            nb.append(b)
        S[title] = nb
    img, W, K = R.main_image, R.fixed, R.kernels
    k_lo, k_hi = K[0], K[-1]
    par = [r for r in R.rows if r["version"] != "sequential"]
    matched = sum(r["status"] == "ok" for r in par)
    mism = sum(r["status"].startswith("wrong output:") for r in par)
    bo, bo_w = R.best_speedup(img, k_hi, "openmp")
    bm, bm_w = R.best_speedup(img, k_hi, "mpi")

    def insert_after(blocks, pred, new):
        for i, b in enumerate(blocks):
            if pred(b):
                return blocks[:i + 1] + new + blocks[i + 1:]
        return blocks + new

    secs = []

    # 1 Introduction and objectives
    intro = [b for b in S["Introduction"] if b[0] == "p"]
    intro[0] = ("p", intro[0][1] + " This project is Project #1 of the High Performance Computing course (CSE421) [1].")
    secs.append(("Introduction and objectives", intro[:2] + [
        ("h2", "Objectives"),
        ("bullets", [
            "Implement the low-pass (box blur) filter in C++ as a sequential program that serves as the reference.",
            "Parallelise it with OpenMP for shared memory and with MPI for distributed memory, with the number of "
            "threads or processes and the image size chosen at run time.",
            "Make sure every parallel version gives exactly the same pixels as the sequential one.",
            "Support any odd kernel size, not only 3×3 (the bonus).",
            "Measure and compare the time taken by each approach and explain the results.",
        ]),
        ("h2", "Structure of this report"),
        ("p", "Section 2 describes the filter and the two parallel programming models. Section 3 lists the "
              "requirements and how the team divided the work. Sections 4 to 7 describe the shared design and the "
              "three implementations, Section 8 how correctness was tested and Section 9 the input and output "
              "images. Section 10 compares the time taken by each approach, and Section 11 gives the limitations "
              "and our conclusion. Section 13 records the result of every benchmark setting."),
    ]))

    # 2 Background
    filt = [(b[0], strip_num(b[1])) if b[0] == "h2" else b for b in S["The filter"]]
    filt = insert_after(filt, lambda b: b[0] == "p" and b[1].startswith("The sum of the k×k"), [callout(
        "Border replication and a single rounded integer division per pixel, inside one function that all three "
        "versions call. With no floating point, the parallel outputs must match the sequential output exactly, "
        "which makes correctness easy to check.")])
    filt.insert(0, ("p", "Smoothing with an averaging (box) filter is one of the basic spatial filters of image "
                         "processing [4]."))
    filt += [
        ("h2", "Parallel programming models"),
        ("p", "**OpenMP** [2] parallelises a program on one computer. Threads share the program's memory, and a "
              "directive such as `#pragma omp parallel for` divides the iterations of a loop between them. The "
              "schedule clause decides how: `static` gives each thread fixed blocks, while `dynamic` and `guided` "
              "hand out chunks while the loop runs."),
        ("p", "**MPI** [3] runs several processes, each with its own memory, that cooperate only by sending "
              "messages. The data must be split and sent explicitly, but the processes can run on different "
              "computers. We used Microsoft MPI [6] on Windows."),
        ("p", "**Speedup** is the sequential time divided by the parallel time, and **efficiency** is the speedup "
              "divided by the number of workers. Any part of the work that is not parallel, such as copying data "
              "or starting workers, limits the speedup that more workers can give [7]."),
    ]
    secs.append(("Background", filt))

    # 3 Requirements and planning
    # names: (name, id, part) per member, or None in the public report, whose team table lists parts only
    names = []
    for k in sorted(m for m in meta if m.startswith("member")):
        m = re.match(r"(.+?)\s*\((\w+)\):\s*(.*)", meta[k])
        if m:
            names.append((m.group(1), m.group(2), m.group(3)))
    with_names = len(names) == 5 and not any(n.lower().startswith("member") for n, _, _ in names)
    parts = ["Shared code and integration", "Sequential version and test images", "OpenMP version",
             "MPI version", "Benchmarks and report"]
    roles = [
        "Shared code in `common/`: image loading and saving, the `blur_rows` filter function, argument checks "
        "and the timer; the build setup and integration of the three versions.",
        "Sequential version, the reference for correctness and speedup; the set of test images.",
        "OpenMP version: row chunks shared between threads, with the static, dynamic and guided schedules.",
        "MPI version: row blocks, scatter and gather, halo exchange and the time breakdown.",
        "Benchmark scripts, Excel workbook, charts, screenshots and this report.",
    ]
    secs.append(("Requirements and planning", [
        ("h2", "Requirements"),
        ("p", "The project description [1] sets the requirements below. The last column gives the section of this "
              "report where each one is covered."),
        ("table", ["Requirement", "How it is met", "Section"], [
            ["Sequential version (compulsory)", "`lpf_sequential`, also the reference for testing and speedup", "5"],
            ["OpenMP version (compulsory)", "`lpf_openmp`, rows shared between threads", "6"],
            ["MPI version (compulsory)", "`lpf_mpi`, row blocks with halo exchange", "7"],
            ["Dynamic number of threads and processes", "Thread count is an argument; process count comes from "
             "`mpiexec -n`", "6, 7"],
            ["Dynamic input size", "Width, height and channels are read from the image file", "4"],
            ["Border pixels handled", "Border replication", "2"],
            ["Screenshots of input and output", "Before and after images for all three versions", "9"],
            ["Time comparison and conclusion", f"{len(R.ok)} measured settings, tables and charts", "10, 11, 13"],
            ["Tested on several images and worker counts",
             f"{len(R.images)} images, 1 to {max(R.workers)} threads and processes, all recorded", "8, 10, 13"],
            ["Bonus: dynamic kernel size", "Any odd k from the command line", "2, 10"],
            ["Core in C++; library only for image files", "C++17; stb_image [5] only to read and write images", "4"],
        ], "Project requirements and where they are met.", [3100, 5304, 1100]),
        ("h2", "Team organisation"),
        ("p", "The work was split so that each member owned one part, with the shared code written first so that "
              "the three versions could be built on it in parallel."),
        ("table", ["Team member", "Role and main contributions"],
         [[n, r] for (n, _id, _role), r in zip(names, roles)],
         "Team members and their contributions.", [2600, 6904]) if with_names else
        ("table", ["Part", "Main contributions"], [[pt, r] for pt, r in zip(parts, roles)],
         "Parts of the project, each owned by one team member.", [2600, 6904]),
        ("h2", "Development workflow"),
        ("p", "The code is kept in a GitHub repository (Section 12.1). Each part was developed on its own branch and "
              "merged through a pull request. The main branch only accepted a pull request after GitHub Actions "
              "had built the project and the correctness tests had passed (Section 8), so a change that broke "
              "any version could not be merged. The project is built with CMake; on Windows we used Visual "
              "Studio's C++ compiler with OpenMP and Microsoft MPI."),
    ]))

    # 4-9
    design = [("bullets", [t.replace("stb_image library.", "stb_image library [5].") for t in b[1]])
              if b[0] == "bullets" else b for b in S["Shared design"]]
    design.append(callout(
        "All versions split the image by rows. A block of whole rows is contiguous in memory, so each OpenMP "
        "thread works on its own part of the output and each MPI process can be sent one block, plus only k/2 "
        "rows from each neighbour."))
    secs.append(("Shared design", design))
    secs.append(("Sequential implementation", S["Sequential version"]))
    secs.append(("OpenMP implementation", S["OpenMP version"]))
    mpi = S["MPI version"] + [callout(
        "`MPI_Scatterv` and `MPI_Gatherv` so that any number of processes works even when the rows do not divide "
        "evenly, and `MPI_Sendrecv` for the halo so that the exchange cannot deadlock. The program refuses to run "
        "with more processes than the image can be split into, rather than produce wrong pixels.")]
    secs.append(("MPI implementation", mpi))
    secs.append(("Testing and correctness", S["Testing and correctness"]))
    secs.append(("Input and output images", [("p", "The figures below show input images and the filter's output "
                                                   "with different kernel sizes.")] + S["Input and output images"]))

    # 10 Performance evaluation
    perf = [("h2", "Experimental setup")] + S["Experimental setup"]
    perf += [(b[0], strip_num(b[1])) if b[0] == "h2" else b for b in S["Results"]]
    perf += [("h2", "OpenMP compared with MPI")] + S["OpenMP compared with MPI"]
    perf = [("p", b[1].replace("The full results are in `benchmarks/results/results.xlsx`.",
                               "Section 13 lists the average time of every setting on every image; "
                               "`benchmarks/results/results.xlsx` also has every single run."))
            if b[0] == "p" else b for b in perf]
    secs.append(("Performance evaluation", perf))

    # 11 Limitations and conclusion
    concl = S["Conclusion"]
    if concl and concl[-1][0] == "p" and concl[-1][1].startswith("All timings come from one laptop"):
        concl = concl[:-1]
    m1, s1 = R.time(img, k_hi, "mpi", 1), R.time(img, k_hi, "sequential")
    lim = [
        "**One computer.** All timings come from one 8-core laptop, so the MPI processes shared one memory and "
        "never sent data over a network. On a cluster the scatter and gather would cost more, but each process "
        "would also have its own memory bandwidth.",
        "**Run-to-run variation.** Laptop timings varied between runs (Section 10.1). We report the average of "
        "five runs, and the minimum and maximum of every setting are in the workbook.",
    ]
    if m1 and s1 and m1 > 1.10 * s1:
        lim.append(f"**Unexplained MPI overhead.** MPI with one process was {m1 / s1 - 1:.0%} slower than the "
                   "sequential version, inside the blur itself (Section 10.2), and we did not find the cause.")
    lim += [
        "**Rank 0 handles all input and output.** It loads the image, sends every block and collects every "
        "result, so its share of the work grows as processes are added.",
    ]
    future = [
        "**Run the MPI version on a cluster**, and combine MPI between computers with OpenMP threads inside each one.",
        "**A faster filter for large kernels.** A box blur can be computed in two passes (rows, then columns) "
        "with running sums, so each pixel costs about the same for any k instead of k² additions. We kept the "
        "direct k×k sum because it follows the project description and keeps the three versions easy to compare.",
    ]
    secs.append(("Limitations and conclusion", [
        ("h2", "Limitations"), ("bullets", lim),
        ("h2", "Future work"), ("bullets", future),
        ("h2", "Conclusion")] + concl))

    # 12 References and repository
    refs = [
        "CSE421 High Performance Computing, Fall 2026. HPC Project Ideas, Project #1: Parallel Low Pass Filter "
        "(Blurring). Course project description, 2026.",
        "OpenMP Architecture Review Board. OpenMP Application Programming Interface, Version 5.2. November 2021.",
        "Message Passing Interface Forum. MPI: A Message-Passing Interface Standard, Version 4.0. June 2021.",
        "R. C. Gonzalez and R. E. Woods. Digital Image Processing, 4th ed. Pearson, 2018. Chapter 3, "
        "smoothing spatial filters.",
        "S. Barrett. stb: single-file public domain libraries for C/C++ (stb_image, stb_image_write). "
        "https://github.com/nothings/stb",
        "Microsoft. Microsoft MPI (MS-MPI) documentation. "
        "https://learn.microsoft.com/message-passing-interface/microsoft-mpi",
        "G. M. Amdahl. Validity of the single processor approach to achieving large scale computing "
        "capabilities. AFIPS Spring Joint Computer Conference, 1967, pp. 483–485.",
    ]
    N_REFS[0] = len(refs)
    app = S.get("Appendix: reproducing the results", [])
    secs.append(("References and repository", [("ref", i, t) for i, t in enumerate(refs, 1)] + [
        ("h2", "Source repository"),
        ("p", f"The source code, test images, benchmark scripts and full results are at {REPO_URL}. The "
              "commands below build the project, run the tests and benchmarks, and regenerate the charts, "
              "screenshots and report."),
    ] + app))
    secs.append(("Full benchmark results", full_results(R)))

    fixed = secs

    abstract = (
        "This project implements a low-pass (box blur) image filter in C++ in three versions: a sequential "
        "reference, an OpenMP version for shared memory and an MPI version for distributed memory. All three call "
        "one shared filtering function that uses border replication and exact integer arithmetic, so their "
        "outputs can be compared pixel for pixel. For the bonus, the kernel size is chosen at run time and can be "
        f"any odd number. The programs were tested automatically on every change and benchmarked on "
        f"{len(R.images)} images, from a 3×3 test pattern to 4K, with kernel sizes {', '.join(map(str, K))}, "
        f"1 to {max(R.workers)} threads or processes and three OpenMP schedules: {len(R.rows)} settings planned, {len(R.ok)} measured and "
        f"{len(R.rows) - len(R.ok)} skipped because the image was too small to split between the MPI processes. "
        f"Every one of the {matched} parallel settings that ran produced exactly the same pixels as the "
        f"sequential version. On the {R.image_label(img)} image with k = {k_hi}, OpenMP reached a speedup of "
        f"{MR.x(bo)} with {bo_w} threads and the {R.schedule} schedule, and MPI {MR.x(bm)} with {bm_w} processes on an 8-core laptop. Speedup "
        "grew with the amount of work per worker: larger kernels and larger images scaled better, while on "
        "small images MPI was slower than the sequential version because moving the data cost more than the "
        "blur. On one computer OpenMP was faster and simpler; MPI pays for copying data, but it is the version "
        "that can grow beyond one machine.")
    key = [(f"{matched} / {matched + mism}", "parallel outputs identical to sequential"),
           (MR.x(bo), f"OpenMP speedup ({bo_w} threads, {R.schedule} scheduling)"),
           (MR.x(bm), f"MPI speedup ({bm_w} processes)"),
           (str(len(R.ok)), f"settings measured ({len(R.rows)} planned, {len(R.rows) - len(R.ok)} skipped)")]
    core = [("C++17", "all three versions"), ("OpenMP", "parallel for over row chunks"),
            ("MPI", "Scatterv, halo exchange, Gatherv"), ("Any odd k", "dynamic kernel size (bonus)")]
    return fixed, abstract, key, core, names if with_names else []


# ------------------------------------------------------------------ writer

def write(path, meta, secs, abstract, key, core, names):
    d = Document()
    setup_styles(d)
    sec = d.sections[0]
    page_setup(sec)
    sec.different_first_page_header_footer = True
    header_footer(sec, with_section_name=False)
    page_numbers(sec, "lowerRoman")

    # cover
    spacing(d.add_paragraph(), after=300)
    p = d.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    spacing(p, before=720)
    p.add_run().add_picture(LOGO, width=Emu(1737360))
    for text, kw, before in (("Ain Shams University", dict(font="Cambria", size=15, bold=True, color=NAVY), 200),
                             ("Faculty of Engineering", dict(font="Cambria", size=12, color=NAVY), None),
                             ("Computer and Systems Engineering Department", dict(size=11), None),
                             ("CHEP • Fall 2026", dict(size=11), None)):
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        spacing(p, before=before)
        add_run(p, text, **kw)
    band = d.add_table(rows=1, cols=1)
    band.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_widths(band, [TEXT_W])
    c = band.rows[0].cells[0]
    shade(c._tc.get_or_add_tcPr(), NAVY)
    p = c.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    spacing(p, 360, 80, single=True)
    add_run(p, "Parallel Low Pass Filter", font="Cambria", size=30, bold=True, color="FFFFFF")
    p = c.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    spacing(p, 0, 360)
    add_run(p, "Image Blurring with Sequential, OpenMP and MPI Implementations in C++", font="Cambria", size=14,
            italic=True, color=BAND_TEXT)
    for text, kw, before in (("High Performance Computing (CSE421) — Project #1", dict(size=12.5), 320),
                             ("FINAL PROJECT REPORT", dict(size=13, bold=True, color=BLUE, char_spacing=30), None),
                             (meta.get("date", "December 2026"), dict(size=12.5, color=GREY), 80)):
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        spacing(p, before=before, after=60)
        add_run(p, text, **kw)
    for i, (label, url) in enumerate(cover_links(meta)):
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        spacing(p, before=0 if i else 280, after=60)
        add_run(p, f"{label}: ", size=9, bold=True, color=NAVY)
        add_link(p, url, size=9)
    if names:
        spacing(d.add_paragraph(), before=400)
        data_table(d, ["Student name", "University ID"], [[n, i] for n, i, _ in names], None, [4608, 4608], size=9)

    # abstract
    d.add_paragraph("Abstract", style="Front Heading")
    p = d.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    add_run(p, abstract)
    d.add_paragraph("Key results", style="Front Subheading")
    tiles(d, key, dark=True)
    d.add_paragraph("Core techniques", style="Front Subheading")
    tiles(d, core, dark=False)

    # contents and lists
    d.add_paragraph("Table of Contents", style="Front Heading")
    add_field(d.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u', "Update fields to build the table of contents.")
    d.add_paragraph("List of Figures and Tables", style="Front Heading")
    d.add_paragraph("Figures", style="Front Subheading")
    add_field(d.add_paragraph(), 'TOC \\h \\z \\t "Caption,1"', "Update fields to build the list of figures.")
    d.add_paragraph("Tables", style="Front Subheading")
    add_field(d.add_paragraph(), 'TOC \\h \\z \\t "Table Caption,1"', "Update fields to build the list of tables.")

    # body section
    body = d.add_section(WD_SECTION.NEW_PAGE)
    body.different_first_page_header_footer = False
    for hf in (body.header, body.footer, body.first_page_header, body.first_page_footer):
        hf.is_linked_to_previous = False
    header_footer(body, with_section_name=True)
    page_numbers(body, None)
    first_h1 = True

    n_fig = n_tab = 0
    for si, (title, blocks) in enumerate(secs, 1):
        h = d.add_paragraph(f"{si}   {title}", style="Heading 1")
        if first_h1:
            h.paragraph_format.space_before = Twips(0)
            first_h1 = False
        if title == "Full benchmark results":                    # one wide table per page
            h.paragraph_format.page_break_before = True
        sub = 0
        for b in blocks:
            kind = b[0]
            if kind == "h2":
                sub += 1
                h = d.add_paragraph(f"{si}.{sub}   {b[1]}", style="Heading 2")
                if len(b) > 2:
                    h.paragraph_format.page_break_before = True
            elif kind == "p":
                p = d.add_paragraph()
                # a long URL would stretch a justified line
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if "http" in b[1] else WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.keep_together = True          # never split a paragraph over two pages
                if b[1].rstrip().endswith(":"):
                    p.paragraph_format.keep_with_next = True     # stay with the list or code it introduces
                rich(p, b[1])
            elif kind == "decision":
                p = d.add_paragraph(style="Design Decision")
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.keep_together = True          # never split the box over two pages
                add_run(p, "Project decision. ", bold=True)
                rich(p, b[1])
            elif kind in ("bullets", "numbered"):
                style = "List Bullet" if kind == "bullets" else "List Number"
                for item in b[1]:
                    p = d.add_paragraph(style=style)
                    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                    p.paragraph_format.keep_together = True
                    rich(p, item)
                d.paragraphs[-1].paragraph_format.space_after = Twips(160)
            elif kind == "code":
                lines = b[1].split("\n")
                small = max(len(ln) for ln in lines) > 92   # smaller font so no command wraps
                for li, line in enumerate(lines):
                    p = d.add_paragraph(line, style="Code Block")
                    if small:
                        for r in p.runs:
                            r.font.size = Pt(7.5)
                    if li == 0:
                        p.paragraph_format.space_before = Twips(60)
                    p.paragraph_format.keep_with_next = li < len(lines) - 1
                spacing(d.add_paragraph(), 0, 60)
            elif kind == "ref":
                p = d.add_paragraph()
                p.paragraph_format.left_indent = Twips(500)
                p.paragraph_format.first_line_indent = Twips(-500)
                p.paragraph_format.space_after = Twips(80)
                # keep the whole reference list on one page
                p.paragraph_format.keep_together = True
                p.paragraph_format.keep_with_next = b[1] < N_REFS[0]
                add_run(p, f"[{b[1]}]\t")
                add_run(p, b[2])
            elif kind == "table":
                _, head, rows, cap = b[:4]
                widths = b[4] if len(b) > 4 else None
                n_tab += 1 if cap else 0
                tb = data_table(d, head, rows, f"Table {n_tab}. {cap}" if cap else None, widths,
                                b[5] if len(b) > 5 else 8.5)
                for row in tb.rows[1:]:
                    for cell in row.cells:
                        p = cell.paragraphs[0]
                        txt = p.text
                        if "`" in txt or "**" in txt:
                            # re-render with code spans
                            color_bold = [(r.bold, r.font.color.rgb) for r in p.runs][:1]
                            for r in list(p.runs):
                                r._r.getparent().remove(r._r)
                            rich(p, txt, size=8.5)
                            for r in p.runs:
                                if r.font.name != "Consolas":
                                    r.font.color.rgb = color_bold[0][1] if color_bold else rgb(MID)
                                    if color_bold and color_bold[0][0]:
                                        r.bold = True
            elif kind == "img":
                _, img_path, cap, width = b
                if not os.path.isfile(img_path):
                    d.add_paragraph(f"[missing figure: {os.path.basename(img_path)}]")
                    continue
                n_fig += 1
                p = d.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                spacing(p, 120, 0)
                p.paragraph_format.keep_with_next = True
                p.paragraph_format.keep_together = True
                # the two-picture before/after figures are tall; a little narrower lets two share a page
                cap_w = 5.4 if os.path.basename(img_path).startswith("before_after") else 6.2
                p.add_run().add_picture(img_path, width=Inches(min(width, cap_w)))
                d.add_paragraph(f"Figure {n_fig}. {cap}", style="Caption")
    d.save(path)
    return n_fig, n_tab


def write_markdown(path, meta, secs, abstract, key, core, names):
    """The same report in Markdown, so it can be read on GitHub."""
    base = os.path.dirname(os.path.abspath(path))
    out = ["# Parallel Low Pass Filter", "",
           "**Image Blurring with Sequential, OpenMP and MPI Implementations in C++**", "",
           "High Performance Computing (CSE421), Fall 2026, Project #1. Final project report.", ""]
    for label, url in cover_links(meta):
        out += [f"**{label}:** <{url}>", ""]
    if names:
        out += ["| Student name | University ID |", "|---|---|"] + [f"| {n} | {i} |" for n, i, _ in names] + [""]
    out += ["## Abstract", "", abstract, "",
            "| " + " | ".join(big for big, _ in key) + " |", "|" + "---|" * len(key),
            "| " + " | ".join(small for _, small in key) + " |", "",
            "**Core techniques:** " + "; ".join(f"{big} ({small})" for big, small in core) + ".", ""]
    n_fig = n_tab = 0
    for si, (title, blocks) in enumerate(secs, 1):
        out += [f"## {si} {title}", ""]
        sub = 0
        for b in blocks:
            kind = b[0]
            if kind == "h2":
                sub += 1
                out += [f"### {si}.{sub} {b[1]}", ""]
            elif kind == "p":
                out += [b[1], ""]
            elif kind == "decision":
                out += [f"> **Project decision.** {b[1]}", ""]
            elif kind == "bullets":
                out += [f"- {i}" for i in b[1]] + [""]
            elif kind == "numbered":
                out += [f"{n}. {i}" for n, i in enumerate(b[1], 1)] + [""]
            elif kind == "code":
                out += ["```", b[1], "```", ""]
            elif kind == "ref":
                out += [f"[{b[1]}] {b[2]}", ""]
            elif kind == "table":
                head, rows, cap = b[1], b[2], b[3]
                out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows] + [""]
                if cap:
                    n_tab += 1
                    out += [f"*Table {n_tab}. {cap}*", ""]
            elif kind == "img":
                n_fig += 1
                rel = os.path.relpath(b[1], base).replace(os.sep, "/")
                out += [f"![Figure {n_fig}]({rel})", "", f"*Figure {n_fig}. {b[2]}*", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default=os.path.join(ROOT, "benchmarks", "results"))
    ap.add_argument("--figures", default=os.path.join(ROOT, "report", "figures"))
    ap.add_argument("--screenshots", default=os.path.join(ROOT, "report", "screenshots"))
    ap.add_argument("--bin-dir", default=os.path.join(ROOT, "build", "bin", "Release"),
                    help="for the worked example on the 3×3 image")
    ap.add_argument("--images", default=os.path.join(ROOT, "images", "input"))
    ap.add_argument("--image")
    ap.add_argument("--schedule")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--names", help="title file with real names and IDs (keep it out of git)")
    ap.add_argument("--out", default=os.path.join(ROOT, "report", "REPORT.docx"),
                    help="the .docx to write; REPORT.md is written next to it only for the public report")
    a = ap.parse_args(argv)

    meta = MR.read_meta(a.names or os.path.join(HERE, "sections", "title.txt"))
    R = Results(a.results, a.image, a.schedule, a.workers)
    secs, abstract, key, core, names = arrange(R, a, meta)
    n_fig, n_tab = write(a.out, meta, secs, abstract, key, core, names)
    print(f"Wrote {a.out} ({n_fig} figures, {n_tab} tables)")
    if not names:
        md = os.path.splitext(a.out)[0] + ".md"
        write_markdown(md, meta, secs, abstract, key, core, names)
        print(f"Wrote {md}")
    print("Run report/export_pdf.ps1 to fill in the contents and save the PDF (needs Microsoft Word).")


if __name__ == "__main__":
    main()
