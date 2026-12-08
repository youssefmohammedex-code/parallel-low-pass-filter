# Parallel Low Pass Filter (Blurring)

HPC Fall 2026, Project #1. A blur filter for images, built three ways:

- **Sequential**: the reference version
- **OpenMP**: threads on one machine
- **MPI**: processes, with the image split into row blocks

All three call the same shared filtering function, so their outputs must match pixel for pixel.
The bonus is supported: any odd kernel size k (3, 5, 7, ...), where every kernel value is 1/k².

**Deadline:** LMS submission on 19 Dec 2026, 11:59 pm. Discussions start on 20 Dec.

## Start here

1. **[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)**: install the tools, open the project in Visual Studio,
   and the branch → commit → pull request routine.
2. **[docs/SHARED_CODE_GUIDE.md](docs/SHARED_CODE_GUIDE.md)**: how the shared code works, and step-by-step
   instructions for each member's task.

## Status

| Part | Owner | Status |
|---|---|---|
| Shared code (`common/`) + unit tests | M1 | Done |
| MPI version | M4 | Done |
| Sequential version | M2 | Next. CI compares the others against it once it's merged. |
| OpenMP version | M3 | Not merged yet |
| Benchmarks and report | M5 | Not merged yet |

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
