#!/usr/bin/env python3
"""Builds the Excel workbook of benchmark results, with charts (Member 5).

Reads benchmarks/results/summary.csv and runs.csv (from run_benchmarks.py) and writes
benchmarks/results/results.xlsx with these sheets:

    Read me          where the numbers come from and how speedup/efficiency are defined
    Scaling k=..     one sheet per kernel size, on the largest image: time, speedup and
                     efficiency against threads/processes, with three charts
    Kernel size      time and speedup against k at a fixed worker count (the bonus)
    Image size       speedup on every image at a fixed worker count
    MPI breakdown    scatter / halo / blur / gather per process count (stacked bars)
    OpenMP schedules static vs dynamic vs guided (only if more than one was measured)
    Summary          every setting (one row each), with a filter
    Raw runs         every single measured run

Speedup and efficiency in the scaling, kernel and image sheets are Excel formulas
(=sequential/parallel and =speedup/workers), so anyone can see how they were computed.

Usage:  python benchmarks/make_excel.py [--image 4k_color.png] [--workers 8]
"""
import argparse
import csv
import os
import sys

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench_data import LABEL, Results  # noqa: E402

# Colours: one per version, the same in every chart (and in make_charts.py).
COLOR = {"sequential": "257DE0", "openmp": "F47230", "mpi": "00B894", "ideal": "999999"}
PARTS = [("scatter_ms", "Scatter", "257DE0"), ("halo_ms", "Halo exchange", "F47230"),
         ("blur_ms", "Blur (slowest rank)", "00B894"), ("other_ms", "Gather + waiting", "F2A600")]

HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="404040")
TITLE = Font(bold=True, size=14)
NOTE = Font(italic=True, color="666666")


def header(ws, row, values, col=1):
    for i, v in enumerate(values):
        c = ws.cell(row=row, column=col + i, value=v)
        c.font, c.fill = HEAD, HEAD_FILL
        c.alignment = Alignment(horizontal="center", wrap_text=True)


def widths(ws, w):
    for i, x in enumerate(w, start=1):
        ws.column_dimensions[get_column_letter(i)].width = x


def style_line(series, color, dashed=False):
    series.graphicalProperties.line.solidFill = color
    series.graphicalProperties.line.width = 22000  # EMU, about 1.75 pt
    if dashed:
        series.graphicalProperties.line.dashStyle = "dash"
    series.marker.symbol = "circle"
    series.marker.size = 6
    series.marker.graphicalProperties = GraphicalProperties(solidFill=color)
    series.marker.graphicalProperties.line.solidFill = color
    series.smooth = False


def line_chart(title, x_title, y_title, log_y=False):
    ch = LineChart()
    ch.title, ch.x_axis.title, ch.y_axis.title = title, x_title, y_title
    ch.height, ch.width = 7.5, 13
    ch.legend.position = "b"
    ch.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="E0E0E0"))
    ch.y_axis.scaling.min = 0
    if log_y:
        ch.y_axis.scaling.logBase = 10
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    return ch


# ------------------------------------------------------------------ sheets

def sheet_readme(wb, R):
    ws = wb.active
    ws.title = "Read me"
    ws["A1"] = "Parallel Low Pass Filter: benchmark results"
    ws["A1"].font = TITLE
    lines = [
        "",
        "Where the numbers come from",
        *R.machine.splitlines(),
        "",
        "How they were measured",
        "Each program prints time_ms: the filtering and data movement only, not reading or writing the PNG.",
        "Every setting was run once to warm up (not timed), its output was checked pixel by pixel "
        "against the sequential output, and then it was run several times; the tables show the average.",
        "",
        "Definitions",
        "Speedup = sequential time ÷ parallel time (the separate sequential program is the baseline "
        "for both OpenMP and MPI).",
        "Efficiency = speedup ÷ number of threads or processes. 1.0 would be perfect scaling.",
        "",
        "Choices used in the charts",
        f"Main image for the scaling charts: {R.main_image} ({R.image_label(R.main_image)})",
        f"OpenMP schedule compared with MPI: {R.schedule}",
        f"Fixed worker count for the kernel-size and image-size sheets: {R.fixed}",
        "",
        f"Settings measured: {len(R.rows)}, of which {len(R.ok)} ran correctly. "
        f"Wrong outputs: {len(R.wrong_outputs())}.",
    ]
    for i, text in enumerate(lines, start=2):
        ws.cell(row=i, column=1, value=text)
        if text in ("Where the numbers come from", "How they were measured", "Definitions",
                    "Choices used in the charts"):
            ws.cell(row=i, column=1).font = Font(bold=True)
    fails = R.failures()
    if fails:
        r0 = len(lines) + 4
        ws.cell(row=r0, column=1, value="Settings that did not run (expected for tiny images with many "
                                         "processes: each MPI block needs at least k/2 rows)").font = Font(bold=True)
        header(ws, r0 + 1, ["Image", "k", "Version", "Workers", "Reason"])
        for i, r in enumerate(fails, start=r0 + 2):
            for j, v in enumerate([r["image"], r["k"], r["version"], r["workers"], r["status"]], start=1):
                ws.cell(row=i, column=j, value=v)
    widths(ws, [18, 6, 10, 9, 90])


def sheet_scaling(wb, R, k):
    """Time, speedup and efficiency against workers for one k, on the main image."""
    ws = wb.create_sheet(f"Scaling k={k}")
    img = R.main_image
    ws["A1"] = f"Scaling on {img} ({R.image_label(img)}), kernel {k}×{k}"
    ws["A1"].font = TITLE
    ws["A2"] = f"OpenMP schedule: {R.schedule}. Speedup and efficiency are formulas from the time columns."
    ws["A2"].font = NOTE
    header(ws, 4, ["Threads / processes", "Sequential (ms)", "OpenMP (ms)", "MPI (ms)",
                   "OpenMP speedup", "MPI speedup", "Ideal speedup",
                   "OpenMP efficiency", "MPI efficiency", "Ideal efficiency"])
    seq = R.time(img, k, "sequential")
    first = 5
    for i, w in enumerate(R.workers):
        r = first + i
        ws.cell(row=r, column=1, value=w)
        ws.cell(row=r, column=2, value=seq)
        ws.cell(row=r, column=3, value=R.time(img, k, "openmp", w))
        ws.cell(row=r, column=4, value=R.time(img, k, "mpi", w))
        ws.cell(row=r, column=5, value=f'=IF(ISNUMBER(C{r}),$B{r}/C{r},NA())')
        ws.cell(row=r, column=6, value=f'=IF(ISNUMBER(D{r}),$B{r}/D{r},NA())')
        ws.cell(row=r, column=7, value=f"=A{r}")
        ws.cell(row=r, column=8, value=f'=IF(ISNUMBER(E{r}),E{r}/A{r},NA())')
        ws.cell(row=r, column=9, value=f'=IF(ISNUMBER(F{r}),F{r}/A{r},NA())')
        ws.cell(row=r, column=10, value=1)
        for c in (2, 3, 4):
            ws.cell(row=r, column=c).number_format = "0.0"
        for c in (5, 6, 7, 8, 9, 10):
            ws.cell(row=r, column=c).number_format = "0.00"
    last = first + len(R.workers) - 1
    widths(ws, [12, 13, 12, 12, 12, 12, 12, 12, 12, 12])
    cats = Reference(ws, min_col=1, min_row=first, max_row=last)

    def add(chart, cols, keys, anchor):
        for col, key in zip(cols, keys):
            chart.add_data(Reference(ws, min_col=col, min_row=4, max_row=last), titles_from_data=True)
            style_line(chart.series[-1], COLOR[key], dashed=(key in ("ideal", "sequential")))
        chart.set_categories(cats)
        ws.add_chart(chart, anchor)

    add(line_chart(f"Time, k={k}", "Threads / processes", "Time (ms)"),
        [2, 3, 4], ["sequential", "openmp", "mpi"], f"A{last + 3}")
    add(line_chart(f"Speedup, k={k}", "Threads / processes", "Speedup (×)"),
        [5, 6, 7], ["openmp", "mpi", "ideal"], f"F{last + 3}")
    add(line_chart(f"Efficiency, k={k}", "Threads / processes", "Efficiency"),
        [8, 9, 10], ["openmp", "mpi", "ideal"], f"K{last + 3}")


def sheet_kernel(wb, R):
    ws = wb.create_sheet("Kernel size")
    img, w = R.main_image, R.fixed
    ws["A1"] = f"Effect of kernel size (bonus): {img}, {w} threads / processes"
    ws["A1"].font = TITLE
    header(ws, 3, ["k", "Sequential (ms)", f"OpenMP {w}T (ms)", f"MPI {w}P (ms)",
                   "OpenMP speedup", "MPI speedup", "Work per pixel (k²)"])
    first = 4
    for i, k in enumerate(R.kernels):
        r = first + i
        ws.cell(row=r, column=1, value=k)
        ws.cell(row=r, column=2, value=R.time(img, k, "sequential")).number_format = "0.0"
        ws.cell(row=r, column=3, value=R.time(img, k, "openmp", w)).number_format = "0.0"
        ws.cell(row=r, column=4, value=R.time(img, k, "mpi", w)).number_format = "0.0"
        ws.cell(row=r, column=5, value=f'=IF(ISNUMBER(C{r}),B{r}/C{r},NA())').number_format = "0.00"
        ws.cell(row=r, column=6, value=f'=IF(ISNUMBER(D{r}),B{r}/D{r},NA())').number_format = "0.00"
        ws.cell(row=r, column=7, value=f"=A{r}^2")
    last = first + len(R.kernels) - 1
    widths(ws, [8, 14, 14, 14, 14, 14, 14])
    cats = Reference(ws, min_col=1, min_row=first, max_row=last)

    ch = line_chart(f"Time against kernel size ({w} workers)", "Kernel size k", "Time (ms)")
    for col, key in zip([2, 3, 4], ["sequential", "openmp", "mpi"]):
        ch.add_data(Reference(ws, min_col=col, min_row=3, max_row=last), titles_from_data=True)
        style_line(ch.series[-1], COLOR[key])
    ch.set_categories(cats)
    ws.add_chart(ch, f"A{last + 3}")

    bar = BarChart()
    bar.type, bar.grouping = "col", "clustered"
    bar.title, bar.x_axis.title, bar.y_axis.title = f"Speedup against kernel size ({w} workers)", "Kernel size k", "Speedup (×)"
    bar.height, bar.width = 7.5, 13
    bar.legend.position = "b"
    bar.x_axis.delete = bar.y_axis.delete = False
    bar.y_axis.scaling.min = 0
    for col, key in zip([5, 6], ["openmp", "mpi"]):
        bar.add_data(Reference(ws, min_col=col, min_row=3, max_row=last), titles_from_data=True)
        bar.series[-1].graphicalProperties.solidFill = COLOR[key]
        bar.series[-1].graphicalProperties.line.solidFill = "FFFFFF"
    bar.set_categories(cats)
    ws.add_chart(bar, f"F{last + 3}")


def sheet_image_size(wb, R):
    ws = wb.create_sheet("Image size")
    w = R.fixed
    ws["A1"] = f"Speedup on every image, {w} threads / processes"
    ws["A1"].font = TITLE
    cols = ["Image", "Size", "Pixels"]
    for k in R.kernels:
        cols += [f"Seq k={k} (ms)", f"OpenMP k={k} (ms)", f"MPI k={k} (ms)",
                 f"OpenMP speedup k={k}", f"MPI speedup k={k}"]
    header(ws, 3, cols)
    first = 4
    images = [n for n in R.images if R.time(n, R.kernels[0], "sequential")]
    for i, name in enumerate(images):
        r = first + i
        wd, ht, _ = R.image_info[name]
        ws.cell(row=r, column=1, value=name)
        ws.cell(row=r, column=2, value=R.image_label(name))
        ws.cell(row=r, column=3, value=wd * ht).number_format = "#,##0"
        for j, k in enumerate(R.kernels):
            c0 = 4 + j * 5
            L = get_column_letter
            ws.cell(row=r, column=c0, value=R.time(name, k, "sequential")).number_format = "0.00"
            ws.cell(row=r, column=c0 + 1, value=R.time(name, k, "openmp", w)).number_format = "0.00"
            ws.cell(row=r, column=c0 + 2, value=R.time(name, k, "mpi", w)).number_format = "0.00"
            ws.cell(row=r, column=c0 + 3,
                    value=f'=IF(ISNUMBER({L(c0+1)}{r}),{L(c0)}{r}/{L(c0+1)}{r},NA())').number_format = "0.00"
            ws.cell(row=r, column=c0 + 4,
                    value=f'=IF(ISNUMBER({L(c0+2)}{r}),{L(c0)}{r}/{L(c0+2)}{r},NA())').number_format = "0.00"
    last = first + len(images) - 1
    widths(ws, [18, 18, 12] + [13] * (5 * len(R.kernels)))

    anchor_row = last + 3
    for j, k in enumerate([R.kernels[0], R.kernels[-1]] if len(R.kernels) > 1 else R.kernels):
        c0 = 4 + R.kernels.index(k) * 5
        bar = BarChart()
        bar.type, bar.grouping = "col", "clustered"
        bar.title = f"Speedup by image, k={k}, {w} workers"
        bar.y_axis.title = "Speedup (×)"
        bar.height, bar.width = 8, 18
        bar.legend.position = "b"
        bar.x_axis.delete = bar.y_axis.delete = False
        bar.y_axis.scaling.min = 0
        for col, key in zip([c0 + 3, c0 + 4], ["openmp", "mpi"]):
            bar.add_data(Reference(ws, min_col=col, min_row=3, max_row=last), titles_from_data=True)
            bar.series[-1].graphicalProperties.solidFill = COLOR[key]
            bar.series[-1].graphicalProperties.line.solidFill = "FFFFFF"
        bar.set_categories(Reference(ws, min_col=2, min_row=first, max_row=last))
        ws.add_chart(bar, f"A{anchor_row + j * 18}")


def sheet_mpi_breakdown(wb, R):
    if not R.procs:
        return
    ws = wb.create_sheet("MPI breakdown")
    img = R.main_image
    ws["A1"] = f"Where the MPI time goes: {img}"
    ws["A1"].font = TITLE
    ws["A2"] = ("Blur is the slowest rank's blur time. 'Gather + waiting' is the total minus scatter, "
                "halo and blur: collecting the results and waiting for the slowest rank.")
    ws["A2"].font = NOTE
    row = 4
    for k in [R.kernels[0], R.kernels[-1]] if len(R.kernels) > 1 else R.kernels:
        ws.cell(row=row, column=1, value=f"k = {k}").font = Font(bold=True)
        header(ws, row + 1, ["Processes"] + [p[1] for p in PARTS] + ["Total (ms)", "Not blurring (%)"])
        first = row + 2
        for i, p in enumerate(R.procs):
            r = first + i
            s = R.get(img, k, "mpi", p)
            ws.cell(row=r, column=1, value=str(p))
            if s:
                other = max(0.0, s["mean_ms"] - (s["scatter_ms"] or 0) - (s["halo_ms"] or 0) - (s["blur_ms"] or 0))
                vals = [s["scatter_ms"], s["halo_ms"], s["blur_ms"], other, s["mean_ms"]]
                for j, v in enumerate(vals, start=2):
                    ws.cell(row=r, column=j, value=round(v, 3)).number_format = "0.0"
                ws.cell(row=r, column=7, value=f"=(F{r}-D{r})/F{r}").number_format = "0%"
        last = first + len(R.procs) - 1
        bar = BarChart()
        bar.type, bar.grouping, bar.overlap = "col", "stacked", 100
        bar.title = f"MPI time split, k={k}"
        bar.x_axis.title, bar.y_axis.title = "Processes", "Time (ms)"
        bar.height, bar.width = 8, 14
        bar.legend.position = "b"
        bar.x_axis.delete = bar.y_axis.delete = False
        bar.y_axis.scaling.min = 0
        for j, (_, _, color) in enumerate(PARTS):
            bar.add_data(Reference(ws, min_col=2 + j, min_row=row + 1, max_row=last), titles_from_data=True)
            bar.series[-1].graphicalProperties.solidFill = color
            bar.series[-1].graphicalProperties.line.solidFill = "FFFFFF"
        bar.set_categories(Reference(ws, min_col=1, min_row=first, max_row=last))
        ws.add_chart(bar, f"I{row}")
        row = max(last + 3, row + 18)
    widths(ws, [11, 11, 13, 18, 16, 11, 14])


def sheet_schedules(wb, R):
    if len(R.schedules) < 2:
        return
    ws = wb.create_sheet("OpenMP schedules")
    img = R.main_image
    ws["A1"] = f"OpenMP scheduling: {img}"
    ws["A1"].font = TITLE
    row = 3
    palette = ["257DE0", "F47230", "00B894"]
    for n, k in enumerate(R.kernels):
        ws.cell(row=row, column=1, value=f"k = {k}").font = Font(bold=True)
        header(ws, row + 1, ["Threads"] + [f"{s} (ms)" for s in R.schedules])
        first = row + 2
        for i, t in enumerate(R.threads):
            ws.cell(row=first + i, column=1, value=t)
            for j, s in enumerate(R.schedules, start=2):
                ws.cell(row=first + i, column=j, value=R.time(img, k, "openmp", t, s)).number_format = "0.0"
        last = first + len(R.threads) - 1
        ch = line_chart(f"OpenMP schedules, k={k}", "Threads", "Time (ms)")
        for j, s in enumerate(R.schedules):
            ch.add_data(Reference(ws, min_col=2 + j, min_row=row + 1, max_row=last), titles_from_data=True)
            style_line(ch.series[-1], palette[j % 3])
        ch.set_categories(Reference(ws, min_col=1, min_row=first, max_row=last))
        ws.add_chart(ch, f"F{row}")
        row = max(last + 3, row + 17)
    widths(ws, [10, 13, 13, 13])


def sheet_csv(wb, title, path):
    ws = wb.create_sheet(title)
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        return
    header(ws, 1, rows[0])
    for i, row in enumerate(rows[1:], start=2):
        for j, v in enumerate(row, start=1):
            try:
                v = int(v) if v.lstrip("-").isdigit() else float(v)
            except ValueError:
                pass
            ws.cell(row=i, column=j, value=v)
    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = "A2"
    for j, name in enumerate(rows[0], start=1):
        ws.column_dimensions[get_column_letter(j)].width = max(9, min(28, len(name) + 3))
    ws.column_dimensions["A"].width = 18


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default="benchmarks/results")
    ap.add_argument("--image", help="image for the scaling charts (default: the largest)")
    ap.add_argument("--schedule", help="OpenMP schedule to compare with MPI (default: guided if measured)")
    ap.add_argument("--workers", type=int, default=8, help="fixed thread/process count for the k and image sheets")
    ap.add_argument("--out", help="output file (default: <results>/results.xlsx)")
    a = ap.parse_args()

    R = Results(a.results, a.image, a.schedule, a.workers)
    wb = Workbook()
    sheet_readme(wb, R)
    for k in R.kernels:
        sheet_scaling(wb, R, k)
    sheet_kernel(wb, R)
    sheet_image_size(wb, R)
    sheet_mpi_breakdown(wb, R)
    sheet_schedules(wb, R)
    sheet_csv(wb, "Summary", os.path.join(a.results, "summary.csv"))
    sheet_csv(wb, "Raw runs", os.path.join(a.results, "runs.csv"))
    for ws in wb.worksheets:  # print each sheet one page wide, landscape
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
    out = a.out or os.path.join(a.results, "results.xlsx")
    wb.save(out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
