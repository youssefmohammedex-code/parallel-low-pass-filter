# Parallel Low Pass Filter (Blurring)

HPC Fall 2026, Project #1. A blur filter for images, built three ways:

- **Sequential**: the reference version
- **OpenMP**: threads on one machine
- **MPI**: processes, with the image split into row blocks

All three call the same shared filtering function, so their outputs must match pixel for pixel.

**Deadline:** LMS submission on 19 Dec 2026, 11:59 pm. Discussions start on 20 Dec.

## Start here

1. **[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)**: install the tools, open the project in Visual Studio,
   and the branch → commit → pull request routine.
2. **[docs/SHARED_CODE_GUIDE.md](docs/SHARED_CODE_GUIDE.md)**: how the shared code works, and step-by-step
   instructions for each member's task.
3. **The bonus below.** Every version must support it, so read it before you start coding.

## Bonus: dynamic kernel size (every version must support it)

From the project PDF: *"make it work on a dynamic kernel filter size instead of fixed 3x3."*
We are doing the bonus. The kernel size **k** is chosen by the user on the command line, and the kernel is
k×k with every value 1/k². k must be odd (1, 3, 5, 7, ..., 15, ...) so the kernel has a centre pixel.

The shared `blur_rows` already handles any k. What each member has to do:

- **Read k from the command line** (3rd argument) with `parse_positive_int`, and check it with
  `valid_kernel_size(k)`. Reject even or invalid values with a clear message.
- **Pass k through** to `blur_rows`. **Never write 3, 9 or 1/9 anywhere in your code.** The only place k
  matters is inside `blur_rows`, and it already uses k.
- **MPI** uses `halo_rows(k)` (= k/2) rows from each neighbour. This is already done in `mpi/main.cpp`.
- **Test with several k.** CI runs k = 3, 5 and 7 on every pull request, and fails if any of them is wrong.
  Also try a big one yourself, for example k = 15.
- **Show it in the report (M5, with everyone's timings):** the same photo with k = 3, 9 and 15 side by side,
  and a table or chart of time against k for each version. See section 7 of the guide.

Details: [section 3 of the shared code guide](docs/SHARED_CODE_GUIDE.md#the-bonus-dynamic-kernel-size).

## Status

| Part | Owner | Status |
|---|---|---|
| Shared code (`common/`) + unit tests | M1 | Done |
| Compare tool (`tools/compare_images.py`) | M1 | Done |
| Sequential version | M2 | Done. CI now compares OpenMP and MPI against it on every pull request. |
| Test images (`images/input/`) | M2 | Done: 10 images from 3×3 to 4K, gray, RGB and RGBA |
| MPI version | M4 | Done, and checked against the sequential version in CI |
| OpenMP version | M3 | Done, and checked against the sequential version in CI. Row chunks with `parallel for`; schedule (static/dynamic/guided) selectable at run time. |
| Benchmarks and report | M5 | Scripts done: benchmark all three versions, Excel workbook with charts, report figures, report generator. Final timing run on one laptop still to do (see below). |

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
```

With Visual Studio the programs are in `out/build/x64-Release/bin` instead. `run_benchmarks.py --quick` is a
one-minute dry run. The benchmark checks every parallel output against the sequential one before timing it.

Every number in the report is read from `benchmarks/results/summary.csv`, so the report, the workbook and the
charts always agree. To change a version's description, edit `report/sections/sequential.md`, `openmp.md` or
`mpi.md` (each implementer owns theirs), and put the team's names in `report/sections/title.txt`. Then rerun
`make_report.py`.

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
| `report/` | Report, charts and screenshots | M5 |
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
lpf_openmp     <input> <output> <kernel size> <threads>
mpiexec -n P lpf_mpi <input> <output> <kernel size>
```

The programs must read and write PNG images.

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
