# Member 3 (OpenMP) — results and report notes

Scratch notes for the report. Not part of the build. Delete or move into the
final report as you like.

## Machine

8 physical cores, 12 logical processors (hyperthreading). Release build,
gcc/MinGW with `-fopenmp` (OpenMP 4.5). Image: `images/input/4k_color.png`
(3840×2160 RGB). Only the blur is timed (`time_ms`), not file I/O.

## How the work is split

- The image lives in shared memory, so every thread can read any input row.
- `#pragma omp parallel for` hands out chunks of 16 output rows. Each chunk is
  one `blur_rows` call on rows `[a, b)` of the **whole** image, so the rows just
  above and below a chunk are real pixels and the chunk edges come out correct
  with no extra work.
- One `blur_rows` call per chunk, not per row: each call allocates a small array
  of k row pointers, so per-row calls would add overhead.
- No locks or `critical`: threads write different output rows and only read the
  input.
- k is read from the command line and passed straight to `blur_rows`; nothing
  about 3/9/1/9 is hard-coded.

## Timings (average time_ms, lower is better)

### k = 3 (average of 5 runs)

| threads | static | dynamic | guided | speedup (best) |
|--------:|-------:|--------:|-------:|---------------:|
| 1  | 204.0 | 171.7 | 177.6 | 1.00 |
| 2  |  83.9 |  78.3 |  83.1 | 2.19 |
| 4  |  64.4 |  46.3 |  42.7 | 4.02 |
| 8  |  48.3 |  39.2 |  34.0 | 5.05 |
| 16 |  31.4 |  32.4 |  32.5 | 5.47 |

### k = 15 (average of 3 runs)

| threads | static | dynamic | guided | speedup (best) |
|--------:|-------:|--------:|-------:|---------------:|
| 1  | 2796.3 | 2875.7 | 2891.8 | 1.00 |
| 2  | 1218.5 | 1214.9 | 1201.5 | 2.33 |
| 4  |  670.6 |  606.3 |  598.8 | 4.67 |
| 8  |  505.7 |  481.8 |  480.3 | 5.82 |
| 16 |  442.9 |  422.7 |  459.1 | 6.62 |

(Speedup is this table's own 1-thread time — the fastest schedule at 1 thread,
171.7 ms for k=3 and 2796.3 ms for k=15 — ÷ the best schedule at that thread
count, so text and numbers match. It is self-relative, not against the separate
sequential program; M5 should re-anchor to the sequential time for the combined
report.)

## Which schedule is fastest, and why

- **No schedule wins by much.** The blur does nearly identical work on every
  row, so the load is already balanced. With an even workload, `static`'s
  advantage (no runtime bookkeeping) and `dynamic`/`guided`'s advantage
  (balancing uneven threads) mostly cancel out.
- **`dynamic` and `guided` edge ahead in the middle of the range** (4–8 threads),
  by roughly 10–25%. The likely cause is not the blur itself but the other
  things sharing the machine: the OS and background work make some threads
  finish their static share late, and dynamic/guided let idle threads pick up
  the slack.
- **At 16 threads they converge**, because the machine only has 8 physical
  cores. Past that we are oversubscribing, so the schedule matters less than
  the fact that threads are now competing for cores and memory bandwidth.
- **Recommendation:** use `guided` (or `dynamic`). It is never meaningfully
  slower than `static` here and is a little faster at the useful thread counts.
  The program defaults to `static` only so the plain CI command line works; pass
  `guided` as the 5th argument for best results.

## Scaling

- Speedup keeps climbing up to 8 threads (the physical core count), then nearly
  flattens from 8 to 16 — exactly what you expect once you pass the core count.
- **Bigger k scales better.** At k=15, 8 threads reach 5.82× vs 5.05× at k=3.
  A larger kernel does 25× the arithmetic per pixel (k=15: 225 values vs k=3: 9)
  while the memory traffic per
  pixel barely changes, so the work is more compute-bound and threads spend less
  time waiting on memory. Good point for the conclusion: the blur becomes more
  parallel-friendly as the kernel grows.
- Efficiency (speedup ÷ threads) at 8 threads: k=3 → 0.63, k=15 → 0.73. The
  drop below 1.0 is shared memory bandwidth, starting the threads and waiting
  for the slowest one at the end of the loop, and a lower clock speed when all
  cores are busy. Allocating `out` is NOT a cause: it happens before the timer
  starts.

## How to reproduce

```
cmake --build build --config Release
.\build\bin\Release\lpf_openmp.exe images\input\4k_color.png out.png 15 8 guided
```

(With MinGW/Ninja the program is in `build\bin\`; with Visual Studio's CMake
build it is in `build\bin\Release\` or `out\build\x64-Release\bin\`.)

```
```

Arguments: `<input> <output> <odd kernel size> <threads> [schedule]`.
Schedule is optional (static | dynamic | guided), default static.
