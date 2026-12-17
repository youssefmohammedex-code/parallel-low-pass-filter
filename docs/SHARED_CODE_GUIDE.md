# Guide to the shared code

Read this before you write your version. It explains what each shared file does, how the blur works
inside, and exactly how each member should use it.

New to the project? Set up first with [GETTING_STARTED.md](GETTING_STARTED.md): tools, Visual Studio,
branches and pull requests.

Contents:

1. [What's in `common/`](#1-whats-in-common)
2. [How the blur works](#2-how-the-blur-works)
3. [The rules every version follows](#3-the-rules-every-version-follows), including
   [the bonus: dynamic kernel size](#the-bonus-dynamic-kernel-size)
4. [M2: sequential](#4-m2-sequential)
5. [M3: OpenMP](#5-m3-openmp)
6. [M4: MPI](#6-m4-mpi)
7. [M5: benchmarks and report](#7-m5-benchmarks-and-report)
8. [M1: owning the shared code](#8-m1-owning-the-shared-code)
9. [Building and testing](#9-building-and-testing)
10. [Common mistakes](#10-common-mistakes)

---

## 1. What's in `common/`

| File | What you use from it |
|---|---|
| `image_io.h` | `Image` struct, `load_image(path, img, err)`, `save_png(path, img, err)` |
| `blur.h` | `blur_rows(...)`, `valid_kernel_size(k)`, `halo_rows(k)` |
| `timer.h` | `Timer t; ... t.elapsed_ms()` |
| `args.h` | `parse_positive_int(text, value)` |
| `third_party/` | stb_image and stb_image_write (public domain). Don't edit or include these yourself. |

CMake builds all of `common/` into one library (`lpf_common`) and links it into every version.
In your `.cpp` you only write `#include "image_io.h"`, `#include "blur.h"` and so on.

### The `Image` struct

```cpp
struct Image {
    int width, height, channels;
    std::vector<unsigned char> data;   // width * height * channels bytes
    size_t row_bytes() const;          // width * channels
};
```

Pixels are stored row by row, with each pixel's channels side by side:

```
data:  [R G B][R G B][R G B] ... (row 0) [R G B][R G B] ... (row 1) ...
index of pixel (x, y), channel ch  =  (y * width + x) * channels + ch
start of row y                     =  y * row_bytes()
```

Because rows are back to back, **a block of rows is one contiguous piece of memory.**
That's why OpenMP can hand out row ranges and MPI can send blocks of rows with a single call.

`channels` is whatever the file has: 1 = gray, 3 = RGB, 4 = RGBA. Never assume 3.

---

## 2. How the blur works

The low pass filter replaces each pixel with the **average of the k×k pixels around it**
(the kernel is k×k with every value 1/k²). k is odd (3, 5, 7, ...), and `r = k / 2` is how far the
kernel reaches on each side of the centre.

`blur_rows` does this for each output row `y` it is asked to compute:

1. **Find the k input rows** `y - r ... y + r`. Any row number below 0 or past the last row is
   *clamped* to the first or last row. That clamping is the border replication.
2. For every pixel `x` and every channel:
   - **Add up** the k×k values (whole numbers, `int`).
   - **Divide once with rounding**: `(sum + k*k/2) / (k*k)`. Adding half the divisor first turns
     "cut off the decimals" into "round to nearest".
3. Columns near the left and right edges also clamp `x`. Inner columns (the vast majority) can't
   reach outside the image, so they run a separate loop with no checks. That's faster, and the
   result is identical.

### Worked example (from `tests/test_blur.cpp`)

3×3 gray image, k = 3:

```
0 1 2        top-left output pixel: window with replication
3 4 5          0 0 1
6 7 8          0 0 1      sum = 12, (12 + 4) / 9 = 1
               3 3 4
```

Centre pixel: (0+1+...+8) = 36, (36 + 4) / 9 = 4.

### Why whole numbers instead of `float`

All kernel values are equal, so "multiply by 1/9 and add" is the same as "add, then divide by 9".
With whole numbers there's no rounding error, so the result is **exactly the same in every version
no matter how the rows are split**. The tests rely on that: they demand zero differing pixels.

---

## 3. The rules every version follows

- **No libraries except for image reading and writing** (the TA's rule). Loading and saving go through
  `load_image` / `save_png`, which use stb. Everything else is our own code: the C++ standard library,
  OpenMP and MPI only. Never include OpenCV or any other image-processing or math library.
- **Command lines** (the CI tests call your program exactly like this):

  ```
  lpf_sequential <input> <output> <kernel size>
  lpf_openmp     <input> <output> <kernel size> <threads>
  mpiexec -n P lpf_mpi <input> <output> <kernel size>
  ```

- Output is always PNG (`save_png`). PNG is lossless, so outputs can be compared byte for byte.
- Check the arguments with `parse_positive_int` and `valid_kernel_size`. Print a clear message and
  return 1 if they're wrong.
- **Time only the filtering and the data movement**, not `load_image` or `save_png`.
  Print the time on one line, for example `time_ms 12.345`, so M5's script can read it.
- On an error, print to `stderr` and return a non-zero exit code. The tests treat a non-zero exit as
  a failure.
- Put your `.cpp` file(s) in your folder (`sequential/`, `openmp/`, `mpi/`). CMake finds them.
  One of them must contain `main`.
- **The kernel size k is dynamic** (the bonus, below). It comes from the command line, never from your code.

### The bonus: dynamic kernel size

The project PDF's bonus: *"make it work on a dynamic kernel filter size instead of fixed 3x3."*
**We are doing it, and every version must support it.**

**What it means.** The user picks k when running the program, and the kernel is k×k with every value 1/k²:

| k | Kernel | Each output pixel is the average of | Halo rows (MPI) |
|---|---|---|---|
| 1 | 1×1 | itself (the image comes out unchanged) | 0 |
| 3 | 3×3, values 1/9 | 9 pixels | 1 |
| 5 | 5×5, values 1/25 | 25 pixels | 2 |
| 15 | 15×15, values 1/225 | 225 pixels | 7 |

k must be **odd**, so the kernel has a centre pixel to place on the pixel being computed.
Bigger k means a stronger blur, and k² more work per pixel.

**How the shared code supports it.** Nothing about the kernel is fixed anywhere:

- `blur_rows(..., k, ...)` takes k as an argument. It looks at the k rows and k columns around each
  pixel, and divides the sum by k·k. There is no stored kernel array, because every value is the same 1/k².
- `valid_kernel_size(k)` says whether k is usable (odd and at least 1).
- `halo_rows(k)` gives k/2, the number of rows a block needs from each neighbour.
- Border replication works for any k, even k wider than the image: positions past the edge are clamped
  to the edge pixel.

**What your version must do:**

1. Read k as the 3rd argument with `parse_positive_int`, and check it with `valid_kernel_size`
   (see "The part every version shares" below). On a bad value, print the usage line and return 1.
2. Pass that same `k` to every `blur_rows` call.
3. **Never hard-code 3, 9, 1/9, or a 3×3 array.** If your code would still be correct with the literal 3
   replaced by 15, you're fine.
4. Test with at least k = 1, 3, 5, 7 and 15. CI checks 3, 5 and 7 on every pull request, and
   `tests/run_tests.py --kernels 1,3,5,7,15` checks more locally.

**How to show it** (so the graders notice it):

- **Pictures:** one photo blurred with k = 3, 9 and 15 side by side in the report.
- **Timing:** time against k (3, 7, 15) for each version. The work per pixel grows with k², so a bigger
  kernel gives each thread or process more work for the same amount of communication. The parallel
  speedup should therefore improve as k grows. That's a strong point to make in the conclusion.
- **Discussion:** run the program live with two different k values.

### The part every version shares

```cpp
#include "args.h"
#include "blur.h"
#include "image_io.h"
#include "timer.h"
#include <cstdio>
#include <string>

int main(int argc, char** argv) {
    int k = 0;
    if (argc != 4 || !parse_positive_int(argv[3], k) || !valid_kernel_size(k)) {
        std::fprintf(stderr, "usage: %s <input> <output> <odd kernel size>\n", argv[0]);
        return 1;
    }
    Image in;
    std::string err;
    if (!load_image(argv[1], in, err)) { std::fprintf(stderr, "%s\n", err.c_str()); return 1; }
    Image out = in;   // same size; every pixel will be overwritten

    Timer t;
    // ---- your version's work goes here ----
    double ms = t.elapsed_ms();

    if (!save_png(argv[2], out, err)) { std::fprintf(stderr, "%s\n", err.c_str()); return 1; }
    std::printf("time_ms %.3f\n", ms);
    return 0;
}
```

---

## 4. M2: sequential

**Status: done and merged** ([PR #7](https://github.com/youssefmohammedex-code/parallel-low-pass-filter/pull/7)).
The code is in [`sequential/main.cpp`](../sequential/main.cpp), and the test images are in `images/input/`.
It matches an independent reference blur exactly on all 10 test images for k = 1, 3, 7 and 15, and
rejects bad arguments, missing files and unwritable outputs with exit code 1.

Your version is the reference that the others are compared against, and it's the shortest.

- Start from the shared part above.
- The work is one call that computes all rows of the whole image:

  ```cpp
  blur_rows(in.data.data(), in.width, in.height, in.channels, k, 0, in.height, out.data.data());
  ```

- `k` comes from the command line (the bonus, section 3). Don't fix it to 3.
- Check it by hand on a tiny image (the worked example in section 2 is a good one), then compare it
  with an image editor's box blur on a real photo. Try k = 1 too: the output must equal the input.
- You also own the test images (`images/input/`): small, medium, large and 4K+, colour and gray.
  Images over ~10 MB shouldn't go in git. Write down in the README where to download them.

---

## 5. M3: OpenMP

The whole image is in shared memory, so every thread can read any row. The only question is
**which rows each thread computes**.

- Read k as the 3rd argument, exactly like the sequential version (the bonus, section 3). Every
  thread passes the same `k` to `blur_rows`.
- Read the thread count as the 4th argument (`parse_positive_int`) and call
  `omp_set_num_threads(threads)` before the parallel region.
- Each thread computes its own range of rows `[a, b)` of the whole image:

  ```cpp
  blur_rows(in.data.data(), in.width, in.height, in.channels, k,
            a, b, out.data.data() + (size_t)a * in.row_bytes());
  ```

  - `in` is the **whole** image and `in_rows` is the **whole** height. That way the rows above `a`
    and below `b` are available and the blur is correct at the edges of each range with no extra work.
  - The output pointer moves to row `a`, because output row 0 is input row `row_begin`.
- Two ways to split the rows. Try both and explain the difference in the report:
  1. **By hand:** inside `#pragma omp parallel`, use `omp_get_thread_num()` and
     `omp_get_num_threads()` to work out `[a, b)`, splitting rows evenly like MPI does (section 6),
     and make one call per thread.
  2. **With `#pragma omp parallel for schedule(...)`** over chunks of rows (for example blocks of 16
     rows, with one `blur_rows` call per chunk). Compare `static`, `dynamic` and `guided`.
- Don't call `blur_rows` once per single row inside the loop. Each call allocates a small array, so
  calling it per row adds overhead. Use ranges or chunks.
- Nothing needs locks or `critical`: threads write to different rows of `out` and only read `in`.
- Time with `Timer` (or `omp_get_wtime()`) around the parallel region only.

---

## 6. M4: MPI

**Status: done and merged** ([PR #2](https://github.com/youssefmohammedex-code/parallel-low-pass-filter/pull/2)).
The code is in [`mpi/main.cpp`](../mpi/main.cpp). Its numbered comments (`---- 1. Arguments`, `---- 2. ...`)
follow the steps below. It's also the best example of a complete version that uses the shared code:
argument checks, loading, timing, calling `blur_rows`, saving and error handling.

**Bonus:** k is dynamic here too. It's read from the command line, the halo is `halo_rows(k)` = k/2 rows,
and it was tested with k = 1, 3, 5, 7 and 15.

Each process has its own memory, so the image has to be **sent** to the processes and the results
**collected**. `test_split_matches_whole` in `tests/test_blur.cpp` does exactly the splitting and halo
logic below, without MPI, and checks it gives the same pixels as blurring the whole image.

### How it works, step by step

1. **`MPI_Init`, rank, size.** Only rank 0 reads the arguments' image with `load_image`.
   (Every rank can parse `k` from `argv`; only rank 0 touches the file.)
2. **Broadcast the sizes.** Rank 0 puts `width, height, channels` into an `int[3]` and every rank
   calls `MPI_Bcast` on it. Now every rank knows the image size and can allocate buffers.
   If loading failed, broadcast a 0 width and have every rank exit cleanly. Otherwise the other ranks
   hang waiting.
3. **Split the rows** (every rank computes the same table, so no need to send it):

   ```
   base = height / P,  extra = height % P
   rows[p]  = base + (p < extra ? 1 : 0)        // first `extra` ranks get one more row
   start[p] = rows[0] + ... + rows[p-1]
   ```

   `MPI_Scatterv` / `MPI_Gatherv` count in **bytes** (`MPI_UNSIGNED_CHAR`), so:

   ```
   counts[p] = rows[p]  * row_bytes
   displs[p] = start[p] * row_bytes
   ```

4. **Allocate the local buffer with room for halos.** With `r = halo_rows(k)`:

   ```
   top    = (rank == 0)     ? 0 : r
   bottom = (rank == P - 1) ? 0 : r
   buffer = (top + rows[rank] + bottom) * row_bytes bytes

   layout:  [ top halo rows ][ my rows ][ bottom halo rows ]
             ^ buffer         ^ buffer + top * row_bytes
   ```

5. **Scatter** each rank's own rows straight into the middle of its buffer:
   `MPI_Scatterv(in, counts, displs, MPI_UNSIGNED_CHAR, buffer + top*row_bytes, counts[rank], ...)`.
   Don't scatter overlapping pieces to get the halos. MPI says a scatter shouldn't read the same
   bytes twice.
6. **Exchange halos with your neighbours** (`up = rank - 1`, `down = rank + 1`, `MPI_PROC_NULL` at
   the ends so the first and last rank need no special code). Two `MPI_Sendrecv` calls:
   - Send my **first** r own rows **up**, and receive my **bottom** halo from **down**.
   - Send my **last** r own rows **down**, and receive my **top** halo from **up**.

   With `MPI_PROC_NULL` the send and receive simply do nothing, and that rank's `top` or `bottom`
   is 0 anyway.
7. **Blur your rows:**

   ```cpp
   blur_rows(buffer, width, top + rows[rank] + bottom, channels, k,
             top, top + rows[rank], my_out);   // my_out: rows[rank] * row_bytes bytes
   ```

   At the real top of the image (rank 0) there are no rows above, so `blur_rows` replicates the
   first row, which is correct. Same for the last rank at the bottom. Everywhere else the halo rows
   are the neighbours' real pixels, so nothing is replicated inside the image.
8. **Gather** with `MPI_Gatherv(my_out, counts[rank], ..., out, counts, displs, ...)` to rank 0,
   then rank 0 calls `save_png`.
9. **Timing:** `MPI_Barrier`, then `MPI_Wtime()` from just before the scatter to just after the
   gather, printed by rank 0 as `time_ms`. A second line, `breakdown_ms scatter=.. halo=.. blur=.. gather=..`,
   shows where the time went. `blur` is the slowest rank's blur time, found with `MPI_Reduce(..., MPI_MAX, ...)`,
   because the gather can't finish before the slowest rank does.

### The process limit

Step 6 only asks the **direct** neighbour for halo rows. That works only if every block has at least
`r` rows, meaning `height / P >= r`. With many processes, a short image and a big k, it would give
wrong pixels. The program checks this on every rank before scattering. If it's violated, rank 0
prints a clear error (for example "Use at most 4 processes for this kernel size") and every rank exits
with code 1, so nothing hangs. For real photos this never matters: a 1080-row image with k = 15 allows
up to 154 processes.

### How it was tested

- **118 runs compared byte for byte** with an independent reference blur (border replication,
  rounding to nearest): gray, RGB and RGBA images, k = 1, 3, 5, 7, 15, 1–6 processes, including an
  image narrower than the kernel. All identical.
- **Error cases:** too many processes, even or invalid k, missing arguments, missing input file and
  unwritable output all exit with a message and don't hang.
- CI runs `tests/run_tests.py` on every PR: 1–4 processes, k = 3, 5, 7, compared with the sequential
  output.

### First timings (4K RGB image, k = 7, Release, one 16-thread laptop)

These were quick early checks. The final measurements (5 runs per setting, all images and kernel sizes)
are in the report, section 10, and in `benchmarks/results/results.xlsx`.

| Processes | Total | Speedup | Scatter + gather | Blur (slowest rank) |
|---|---|---|---|---|
| 1 | 640 ms | 1.0× | 9 ms | 632 ms |
| 2 | 332 ms | 1.9× | 13 ms | 322 ms |
| 4 | 178 ms | 3.6× | 16 ms | 169 ms |
| 8 | 134 ms | 4.8× | 26 ms | 124 ms |
| 16 | 118 ms | 5.4× | 23 ms | 101 ms |

The blur part keeps shrinking as processes are added, but scattering and gathering the image doesn't,
so the speedup levels off. Above 8 processes, they also compete for the laptop's shared cores and
memory bandwidth.

---

## 7. M5: benchmarks and report

**Done.** The final results are in `benchmarks/results/` and the final report is `report/REPORT.pdf`
(also `REPORT.docx`, and `REPORT.md` to read on GitHub). How to rerun everything is in the README,
under "Benchmarks and report". The notes below are what the benchmarks were designed around.

- Every program prints `time_ms <number>` on success. Your script should read that line, not time
  the whole program, because loading and saving the PNG would swamp the result.
- The MPI version also prints `breakdown_ms scatter=.. halo=.. blur=.. gather=..`. Record it too:
  a stacked bar of communication vs. computation per process count explains the MPI speedup curve.
- Run each setting 3–5 times and report the average. Close other programs while timing.
- Settings to cover: image size (small to 4K+) × k (3, 7, 15) × threads (1, 2, 4, 8, 16) or
  processes (1, 2, 4, 8).
- Report: **speedup** = sequential time ÷ parallel time; **efficiency** = speedup ÷ threads or
  processes.
- **Bonus section of the report (dynamic kernel size, see section 3):**
  - the same photo with k = 3, 9 and 15 side by side, with the input next to them
  - a chart of time against k (3, 7, 15) for each version at a fixed thread/process count
  - the speedup for each k: it should grow with k, because there's more computation for the same
    communication. Explain that in the conclusion.
- Expect MPI to lose on small images and with more processes than cores, because sending the image
  around costs more than the blur. Say so and explain it: it's a strong point for the conclusion.

---

## 8. M1: owning the shared code

- You own `common/` from now on. Any change to `blur_rows` changes all three versions at once, so
  open a pull request and tell the team.
- Don't change the blur's behaviour (border method, rounding) without telling everyone. The tests
  and every version's output depend on it.
- Keep `blur_rows` working for any odd k (the bonus). The unit tests check k = 1, 3, 5, 7 and 9, and
  wider-than-image kernels up to 15.
- If you add a `.cpp` to `common/`, CMake picks it up automatically.
- Be ready to explain `blur.cpp` line by line in the discussion; section 2 is the summary.

---

## 9. Building and testing

```
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure      # unit tests of the shared code
python tests/run_tests.py --bin-dir build/bin              # tests your programs
```

On Windows you need a C++ compiler (Visual Studio 2022 "Desktop development with C++" includes
CMake) and, for MPI, both MS-MPI packages (runtime `msmpisetup.exe` and SDK `msmpisdk.msi`).
The Python tests need `pip install numpy pillow`.

Every pull request runs the same build and tests on GitHub. It can only be merged when they pass.

---

## 10. Common mistakes

| Mistake | What happens |
|---|---|
| Assuming 3 channels | Gray images crash or come out garbled. Always use `in.channels` / `row_bytes()`. |
| Forgetting to move the output pointer to row `a` | Every thread writes over the top of the image. |
| Passing a block as `in` to OpenMP's `blur_rows` | The rows at block edges are replicated instead of real: wrong pixels at every boundary. |
| MPI: no halo rows, or `top`/`bottom` swapped | Wrong pixels in the k/2 rows at each block boundary. The tests report them. |
| MPI: counts and displacements in rows instead of bytes | Scrambled or cut-off image. |
| MPI: only rank 0 exits on an error | The other ranks hang forever. |
| Timing `load_image` / `save_png` | Times dominated by file I/O, so the speedups look meaningless. |
| Calling `blur_rows` once per row in a loop | Slower, because each call allocates a small array. |
| Hard-coding k = 3 (a 3×3 array, `/ 9`, `1.0/9`, `- 1 ... + 1` loops) | Loses the bonus, and CI fails for k = 5 and 7. Always read k from the command line and pass it to `blur_rows`. |
| Using a library for anything except reading or writing the image (OpenCV, `blur()`, `filter2D()`, ...) | Breaks the TA's rule. Only `common/image_io.cpp` may use a library. Everything else must be our own code. |
