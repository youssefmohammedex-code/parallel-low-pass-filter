# Parallel Low Pass Filter (Blurring)

HPC Fall 2026, Project #1. A blur filter for images, built three ways:

- **Sequential**: the reference version
- **OpenMP**: threads on one machine
- **MPI**: processes, with the image split into row blocks

All three call the same shared filtering function, so their outputs must match pixel for pixel.
The bonus is supported: any odd kernel size k (3, 5, 7, ...), where every kernel value is 1/k².

**Deadline:** LMS submission on 19 Dec 2026, 11:59 pm. Discussions start on 20 Dec.

## Folders

| Folder | Contents | Owner |
|---|---|---|
| `common/` | Image read/write (course template), kernel, border handling, arguments, timing | M1 |
| `sequential/` | Sequential version | M2 |
| `openmp/` | OpenMP version | M3 |
| `mpi/` | MPI version | M4 |
| `tools/` | Pixel-by-pixel compare tool | M1 |
| `benchmarks/` | Run scripts and result tables | M5 |
| `images/input/`, `images/output/` | Test images and results | M2 |
| `report/` | Report, charts and screenshots | M5 |
| `docs/` | Team plan | |

## Team rules

- Work on your own branch (`m1-common`, `m3-openmp`, ...) and open a pull request into `main`.
  Your review partner approves it before it's merged.
- No parallel result counts until the compare tool shows zero differing pixels against the sequential output.
- Time only the filtering and data movement, not reading or writing the image file.
- Write your own code. The course treats copied or AI-generated code without permission as cheating.
