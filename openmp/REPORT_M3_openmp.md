# OpenMP version (Member 3)

## Implementation

The OpenMP version keeps the whole image in shared memory, so every thread can
read any input row and the only decision is which output rows each thread
computes. The program reads the kernel size and the thread count from the
command line (`lpf_openmp <input> <output> <kernel size> <threads>`), calls
`omp_set_num_threads`, and then blurs the image in chunks of 16 rows with a
`#pragma omp parallel for`. Each chunk is one call to the shared `blur_rows` on
a range of rows of the whole image. Because the buffer passed in is always the
complete image, the rows just above and below a chunk are real pixels, so the
pixels at a chunk boundary come out correct with no extra work and no copying.

Two details keep it both correct and fast. First, the kernel size is never
hard-coded: it is read at run time and passed straight to `blur_rows`, which is
what makes the bonus (any odd kernel size) work in this version. Second,
`blur_rows` is called once per 16-row chunk rather than once per row, because
each call allocates a small array of row pointers and a per-row call would pay
that cost thousands of times. The version needs no locks or critical sections,
since every thread writes to a different range of output rows and only reads the
input. The output is byte-for-byte identical to the sequential version, which
the test suite confirms for 1, 2, 3, 4 and 8 threads across kernel sizes 3, 5
and 7.

The scheduling strategy can be chosen at run time with an optional fifth
argument (`static`, `dynamic` or `guided`, defaulting to `static`), so all three
could be compared on the same binary.

## Scheduling comparison

All three schedules were measured on a 4K RGB image (3840×2160) on a machine
with 8 physical cores and 12 logical processors, in Release mode, timing only
the blur. The table below gives the average time in milliseconds. The speedup
column is this table's own 1-thread time (the fastest schedule at 1 thread:
171.7 ms for k = 3, 2796.3 ms for k = 15) divided by the fastest schedule at
that thread count, so the text and the numbers come from the same table. This
is a self-relative speedup against one thread, not against the separate
sequential program; see the note at the end.

**Kernel size k = 3 (average of 5 runs):**

| Threads | static | dynamic | guided | Speedup |
|--------:|-------:|--------:|-------:|--------:|
| 1  | 204.0 | 171.7 | 177.6 | 1.00 |
| 2  |  83.9 |  78.3 |  83.1 | 2.19 |
| 4  |  64.4 |  46.3 |  42.7 | 4.02 |
| 8  |  48.3 |  39.2 |  34.0 | 5.05 |
| 16 |  31.4 |  32.4 |  32.5 | 5.47 |

**Kernel size k = 15 (average of 3 runs):**

| Threads | static | dynamic | guided | Speedup |
|--------:|-------:|--------:|-------:|--------:|
| 1  | 2796.3 | 2875.7 | 2891.8 | 1.00 |
| 2  | 1218.5 | 1214.9 | 1201.5 | 2.33 |
| 4  |  670.6 |  606.3 |  598.8 | 4.67 |
| 8  |  505.7 |  481.8 |  480.3 | 5.82 |
| 16 |  442.9 |  422.7 |  459.1 | 6.62 |

No schedule wins decisively. The blur does almost exactly the same amount of
work on every row, so the load is already balanced and `static`'s low overhead
roughly cancels out `dynamic` and `guided`'s ability to rebalance. In the middle
of the range (4 to 8 threads) `dynamic` and `guided` are about 10 to 25 percent
faster than `static`; the likely reason is the operating system and background
work occasionally delaying one thread's static share, which the dynamic
schedules absorb by letting idle threads take more chunks. At 16 threads the
three converge, because the machine has only 8 physical cores and past that the
threads compete for cores and memory bandwidth, making the schedule choice
almost irrelevant. For this workload `guided` (or `dynamic`) is the sensible
default: never meaningfully slower than `static`, and a little faster where it
matters.

## Scaling

Speedup rises steadily up to 8 threads, the physical core count, and then nearly
flattens from 8 to 16 threads, which is the expected behaviour once the thread
count passes the number of real cores. Parallel efficiency (speedup divided by
threads) at 8 threads is 0.63 for k = 3 and 0.73 for k = 15. The shortfall below
1.0 comes from the memory bandwidth that all threads share, the cost of starting
the threads and waiting for the slowest one at the end of the loop, and the
processor running at a lower clock speed when all cores are busy than when only
one is. (The output buffer is allocated before the timer starts, so it is not
part of the measured time.)

The most interesting result is that a larger kernel scales better: at 8 threads
the speedup is 5.82× for k = 15 versus 5.05× for k = 3. Every output pixel
averages k² input values, so k = 15 does 25 times the arithmetic of k = 3 (225
values against 9), while the amount of data read from memory per pixel barely
changes. The work becomes more compute-bound and the threads spend less of
their time waiting on memory. In other words, the blur becomes a
better fit for parallel hardware as the kernel grows, which is the same effect
seen in the MPI version where more computation per pixel offsets a fixed
communication cost.

## Note for the combined report (baseline)

The speedups above are **self-relative**: parallel time at 1 thread divided by
parallel time at N threads, using the same OpenMP binary. The MPI report, by
contrast, measures speedup against the separate sequential program. For the
final combined report the two should use the **same** baseline — the sequential
program's time — so sequential, OpenMP and MPI are directly comparable. That
needs all three versions timed on one machine under the same conditions (which
is M5's benchmarking job), so these OpenMP numbers are not re-anchored here.
Re-anchoring to the sequential time would shift every speedup value, but the
shape of the curve and every conclusion stay the same.
