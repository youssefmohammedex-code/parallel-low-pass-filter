# Parallel Low Pass Filter (Blurring)

High Performance Computing (CSE421), Fall 2026, Project #1. A box-blur filter for images, written in C++
three ways:

- **Sequential**: the reference version
- **OpenMP**: threads on one machine, sharing the image's rows
- **MPI**: processes, each sent a block of rows plus the halo rows it needs from its neighbours

All three call the same shared filtering function, so their outputs match pixel for pixel. The kernel size
is chosen at run time and can be any odd number (the bonus).

**Status: complete.** All three versions and the bonus are done and tested on every pull request. The final
benchmarks and the final report are in the repository.

## Results at a glance

**The final report:** [report/REPORT.pdf](report/REPORT.pdf), also [REPORT.docx](report/REPORT.docx) and
[REPORT.md](report/REPORT.md) to read here on GitHub.

- **Correctness:** all 589 parallel settings that ran gave exactly the same pixels as the sequential version.
- **Speedup** on the 3840×2160 RGB image with k = 15, on an 8-core laptop: **6.84×** with OpenMP
  (16 threads, guided scheduling) and **5.58×** with MPI (16 processes).
- **630 settings planned, 619 measured, 11 skipped** (the 3×3 image is too small to split between that many
  MPI processes): 10 images from 3×3 to 4K, k = 3, 7 and 15, 1 to 16 threads or processes, and the
  static, dynamic and guided OpenMP schedules. Every setting is in section 13 of the report and in
  `benchmarks/results/results.xlsx`.
- Bigger kernels and bigger images scale better. On small images MPI is slower than the sequential version,
  because sending the image out and back costs more than the blur.

## Where to read more

1. **[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)**: install the tools, open the project in Visual Studio,
   and the branch → commit → pull request routine.
2. **[docs/SHARED_CODE_GUIDE.md](docs/SHARED_CODE_GUIDE.md)**: how the shared code and the blur work, and how
   each version uses them.
3. **[The report](report/REPORT.md)**: design, testing, all the results and the conclusion.

## Bonus: dynamic kernel size

From the project PDF: *"make it work on a dynamic kernel filter size instead of fixed 3x3."*
The kernel size **k** is the third command-line argument of every version, and the kernel is k×k with every
value 1/k². k must be odd (1, 3, 5, 7, ..., 15, ...) so the kernel has a centre pixel; an even or invalid k is
rejected with a clear message.

- Only `blur_rows` uses k. No version hard-codes 3, 9 or 1/9.
- MPI exchanges `halo_rows(k)` (= k/2) rows with each neighbour.
- CI tests k = 3, 5 and 7 on every pull request; the benchmarks use k = 3, 7 and 15.
- The report shows the same photo with k = 3, 9 and 15, and the time and speedup against k (section 10.3).

Details: [section 3 of the shared code guide](docs/SHARED_CODE_GUIDE.md#the-bonus-dynamic-kernel-size).

## Status

| Part | Owner | Status |
|---|---|---|
| Shared code (`common/`) + unit tests | M1 | Done |
| Compare tool (`tools/compare_images.py`) | M1 | Done |
| Sequential version | M2 | Done; the reference that CI compares OpenMP and MPI against |
| Test images (`images/input/`) | M2 | Done: 10 images from 3×3 to 4K, gray, RGB and RGBA |
| OpenMP version | M3 | Done. Row chunks with `parallel for`; schedule (static/dynamic/guided) chosen at run time |
| MPI version | M4 | Done. `Scatterv`, halo exchange with `Sendrecv`, `Gatherv`; prints a time breakdown |
| Benchmarks | M5 | Done: final run of 630 settings (619 measured, 11 skipped), Excel workbook and charts |
| Report | M5 | Done: `report/REPORT.pdf` |

## Benchmarks and report (M5)

Needs Python with `numpy pillow openpyxl matplotlib python-docx`
(`pip install numpy pillow openpyxl matplotlib python-docx`). Run from the project folder, after a Release build,
on **one** computer, plugged in, in Best performance mode, with other programs closed:

```
python benchmarks/run_benchmarks.py --bin-dir build/bin/Release --runs 5 --schedules static,dynamic,guided
python benchmarks/make_excel.py          # benchmarks/results/results.xlsx (tables + charts)
python benchmarks/make_charts.py         # report/figures/*.png
python report/make_screenshots.py --bin-dir build/bin/Release   # report/screenshots/*.png
python report/make_report.py --bin-dir build/bin/Release        # report/REPORT.docx and REPORT.md
powershell -ExecutionPolicy Bypass -File report/export_pdf.ps1  # report/REPORT.pdf (needs Microsoft Word)
```

With Visual Studio the programs are in `out/build/x64-Release/bin` instead. `run_benchmarks.py --quick` is a
one-minute dry run. The benchmark checks every parallel output against the sequential one before timing it.

Every number in the report is read from `benchmarks/results/summary.csv`, so the report, the workbook and the
charts always agree. `report/make_report.py` builds the content (each version's description comes from
`report/sections/sequential.md`, `openmp.md` and `mpi.md`), and `report/make_final_report.py` arranges and styles
it. `export_pdf.ps1` opens the .docx in Word, fills in the table of contents and the lists of figures and tables,
and saves the PDF.

**Names stay out of the repository.** The committed report lists the parts of the project, not who did them.
For the copy handed in on the LMS, keep a names file on your own computer (same format as
`report/sections/title.txt`, with real `memberN: Name (ID): part` lines) in a folder git ignores, and run:

```
python report/make_final_report.py --names <names file> --out <somewhere outside git>/report.docx
powershell -ExecutionPolicy Bypass -File report/export_pdf.ps1 -Docx <somewhere outside git>/report.docx
```

## Folders

| Folder | Contents | Owner |
|---|---|---|
| `common/` | Shared code: image read/write (stb), blur, arguments, timing | M1 |
| `sequential/` | Sequential version | M2 |
| `openmp/` | OpenMP version | M3 |
| `mpi/` | MPI version | M4 |
| `tests/` | Unit tests of the shared code, and the program tests CI runs | M1 |
| `benchmarks/` | Run scripts and result tables | M5 |
| `images/input/`, `images/output/` | Test images and results (output is not committed) | M2 |
| `report/` | Final report (`REPORT.pdf`, `.docx`, `.md`), its generators, charts and screenshots | M5 |
| `docs/` | Getting started, shared code guide, team plan | |

## Shared code (`common/`)


Every version uses the same files, so any speedup comes only from how the work is split:

| File | What it gives you |
|---|---|
| `image_io.h` | `Image` (flat array, row by row, channels side by side), `load_image`, `save_png` |
| `blur.h` | `blur_rows(...)` computes any range of rows. Also `valid_kernel_size(k)` and `halo_rows(k)` |
| `timer.h` | `Timer`, for timing the filtering only |
| `args.h` | `parse_positive_int`, for reading numbers from the command line |

Choices built into `blur_rows`, so all versions match pixel for pixel:

- **Borders:** replication (pixels outside the image copy the nearest edge pixel).
- **Channels:** each image keeps its own channel count (gray = 1, RGB = 3, RGBA = 4).
- **Arithmetic:** whole-number sum of the k×k pixels, divided once and rounded to the nearest value. There is no floating point, so results are exact.

How each version calls it:

- **Sequential:** `blur_rows(in, w, h, c, k, 0, h, out)`, computing all rows at once.
- **OpenMP:** each thread calls it on its own range of rows of the whole image.
- **MPI:** each process calls it on its block plus `halo_rows(k)` real rows from each neighbour.
  Rows past the buffer are replicated, which is only correct at the real top and bottom of the image.
  So the halo rows must be there wherever a neighbour exists.

## Command lines (the tests depend on these)

```
lpf_sequential <input> <output> <kernel size>
lpf_openmp     <input> <output> <kernel size> <threads> [static|dynamic|guided]
mpiexec -n P lpf_mpi <input> <output> <kernel size>
```

The programs read PNG, JPEG or BMP images and write PNG. Each prints `time_ms <number>`, the filtering time
only; MPI also prints a `breakdown_ms` line with the scatter, halo, blur and gather times.

## Build and test

CMake builds every `.cpp` file in `common/` into each version, and each version from its own folder.
A folder with no code yet is skipped.

```
cmake -S . -B build
cmake --build build --config Release
python tests/run_tests.py --bin-dir build/bin
```

The tests need Python with `numpy` and `pillow`. They check two things:

1. The sequential output matches a reference blur computed by the test (within 1 grey level),
   using either zero padding or border replication, with kernel sizes 3, 5 and 7.
2. Every OpenMP run (1, 2, 3, 4 and 8 threads) and every MPI run (1, 2, 3 and 4 processes)
   gives exactly the same pixels as the sequential version.

GitHub Actions runs the same build and tests on every pull request (`.github/workflows/ci.yml`).
A pull request can only be merged into `main` when the `build-and-test` check passes.

## Team rules

- Work on your own branch (`m1-common`, `m3-openmp`, ...) and open a pull request into `main`.
  Direct pushes to `main` are blocked. The pull request can be merged once its tests pass.
- **Libraries: only for reading and writing images.** The TA's rule: a library may load and save the image
  (we use stb_image and stb_image_write, only in `common/image_io.cpp`), but **everything else must be our
  own code**. No OpenCV, no `blur()` or `filter2D()`, no other image-processing or math libraries in the
  programs. The C++ standard library, OpenMP and MPI are fine. Python helpers in `tests/`, `tools/` and
  `benchmarks/` (numpy, Pillow) are fine because they only check or time the programs, never run inside them.
- No parallel result counts until the tests show zero differing pixels against the sequential output.
- Time only the filtering and data movement, not reading or writing the image file.
- Don't copy code from other teams. That counts as cheating. AI help is allowed, but you must understand
  and be able to explain every line of your part in the discussion.
