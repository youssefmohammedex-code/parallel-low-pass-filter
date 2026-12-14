# MPI version (Member 4)

## Implementation

In MPI every process has its own memory, so unlike OpenMP no process can read
another one's pixels: the image has to be split up and sent out, and each
process has to be given the extra rows it needs to blur its own. The program is
run as `mpiexec -n P lpf_mpi <input> <output> <kernel size>` and works in six
steps:

1. **Load and broadcast the size.** Rank 0 loads the image and sends its width,
   height and channel count to every rank with `MPI_Bcast`. If loading fails,
   rank 0 broadcasts a width of 0, so every rank stops together instead of
   waiting forever for data that will never arrive.
2. **Split the rows.** The image is cut into P blocks of whole rows. Each rank
   gets `height / P` rows and the first `height % P` ranks get one extra, so the
   block sizes differ by at most one row. Every rank computes the same table, so
   this step needs no communication.
3. **Scatter.** `MPI_Scatterv` sends each rank its block. The `v` version is
   needed because the blocks are not all the same size; the counts and offsets
   are given in bytes (rows × width × channels).
4. **Halo exchange.** To blur the first and last rows of its block, a rank needs
   r = k / 2 rows from the rank above and r rows from the rank below. Two
   `MPI_Sendrecv` calls swap these "halo" rows: one sends a rank's first r rows
   up while receiving its bottom halo from below, the other sends its last r
   rows down while receiving its top halo from above. `MPI_Sendrecv` cannot
   deadlock the way a plain send followed by a receive can. The first and last
   ranks use `MPI_PROC_NULL` as their missing neighbour, which turns that half
   of the exchange into a no-op, so they need no special case.
5. **Blur.** Each rank's buffer is laid out as [top halo][own rows][bottom
   halo], and the shared `blur_rows` function blurs only the rank's own rows.
   At the real top and bottom of the image there is no halo, and `blur_rows`
   repeats the edge row instead, exactly as the sequential version does.
6. **Gather.** `MPI_Gatherv` collects the blurred blocks back into one image on
   rank 0, which saves the PNG.

The kernel size is read at run time and never hard-coded, which is what makes
the bonus (any odd kernel size) work. The only place k matters to the MPI logic
is the halo size: a bigger kernel needs more halo rows. Because each rank only
talks to its direct neighbours, every block must have at least r rows. When
there are too many processes for the image and kernel (for example 4 processes
on a 3-row image), all ranks detect it from the same numbers and stop with a
message that says how many processes would work, instead of producing wrong
pixels.

Timing starts after an `MPI_Barrier`, once rank 0 has loaded the file, and
stops after the gather, so file loading and saving are not measured. Besides
the total, the program prints how long each step took, which is used below.

## Correctness

The output is byte-for-byte identical to the sequential version. The test suite
checks this on every pull request for 1 to 4 processes and kernel sizes 3, 5 and
7 on images with odd sizes, so the blocks are uneven and every halo case occurs.
A unit test also runs the same split-plus-halo arithmetic without MPI for 1 to 6
blocks, 1, 3 and 4 channels and k from 3 to 9, and checks that it matches
blurring the whole image.

## Results

Measured on a laptop with an AMD Ryzen 7 4750U (8 physical cores, 16 logical
processors), MS-MPI, Release build, Windows Balanced power mode, plugged in. Each
setting was run once to warm up and then 3 times; the tables show the average.
Speedup is the sequential version's time divided by the MPI time; efficiency is
speedup divided by the number of processes. Full results for all 10 test images
are in `benchmarks/results/`.

**4K colour image (3840 × 2160, RGB):**

| Processes | k = 3 | Speedup | k = 15 | Speedup | Efficiency (k = 15) |
|---:|---:|---:|---:|---:|---:|
| Sequential | 157.7 ms | 1.00 | 2710.1 ms | 1.00 | 1.00 |
| 1  | 164.5 ms | 0.96 | 2693.8 ms | 1.01 | 1.01 |
| 2  |  90.2 ms | 1.75 | 1371.2 ms | 1.98 | 0.99 |
| 4  |  53.0 ms | 2.98 |  703.4 ms | 3.85 | 0.96 |
| 8  |  53.3 ms | 2.96 |  476.1 ms | 5.69 | 0.71 |
| 16 |  46.6 ms | 3.38 |  406.9 ms | 6.66 | 0.42 |

**Speedup at 8 processes, by image size and kernel size:**

| Image | k = 3 | k = 7 | k = 15 |
|---|---:|---:|---:|
| 256 × 256 gray | 0.36 | 1.04 | 2.41 |
| 1280 × 720 colour | 2.40 | 3.13 | 4.00 |
| 1920 × 1080 colour | 2.70 | 3.73 | 5.16 |
| 3840 × 2160 colour | 2.96 | 5.07 | 5.69 |

MPI with 1 process takes within 5 percent of the sequential time on every
setting that takes longer than 100 ms, and within 10 percent on every setting
longer than 5 ms, so the MPI setup itself costs almost nothing.

## Where the time goes

The program reports how long the scatter, the halo exchange and the blur took.
Blur is the slowest rank's blur time, because the gather cannot finish before
that rank does. Everything in the total that is not blurring (sending the data
out, swapping halos, collecting the results and waiting for the slowest rank)
is the total minus the blur time.

| 4K colour | Scatter | Halo | Blur (slowest rank) | Total | Not blurring |
|---|---:|---:|---:|---:|---:|
| k = 3, 8 processes  |  9.0 ms | 0.2 ms |  40.7 ms |  53.3 ms | 12.6 ms (24%) |
| k = 3, 16 processes | 14.4 ms | 1.0 ms |  24.4 ms |  46.6 ms | 22.2 ms (48%) |
| k = 15, 8 processes |  8.3 ms | 0.1 ms | 462.7 ms | 476.1 ms | 13.4 ms (3%)  |

Three things stand out:

- **The halo exchange is almost free.** It moves only 2r rows per rank: under
  0.25 ms on the 4K colour image with up to 8 processes, and a few milliseconds
  at most with 16, where processes share cores and sometimes wait for each other.
- **The communication costs about the same whatever k is,** because the scatter
  and gather always move the whole image once. With 8 processes it is about
  13 ms for both kernel sizes, but that is 3 percent of the total at k = 15 and
  24 percent at k = 3, where the blur itself is short. This is why a small
  kernel stops speeding up after 4 processes while a large one keeps going.
- **Scatter gets slower as processes are added** (about 4 ms with 1 process to
  14 to 18 ms with 16 on the 4K image), because rank 0 sends the blocks one by
  one.

## Effect of kernel size (bonus)

A larger kernel gives a much better speedup. Every output pixel averages k²
input values, so k = 15 does 25 times the arithmetic of k = 3 (225 values against
9), while the data scattered, gathered and swapped grows hardly at all. The
communication is a fixed cost, so the more work there is to share out, the
smaller its share of the total. At 8 processes on the 4K colour image, the
speedup goes from 2.96 at k = 3 to 5.07 at k = 7 and 5.69 at k = 15.

The same effect shows with image size. On the 256 × 256 image with k = 3 the
whole blur takes half a millisecond, less than it costs to send the image out
with 8 processes, so MPI makes it slower (speedup 0.36 at 8 processes and 0.15
at 16). MPI only pays off when each process has enough work to outweigh the
cost of sending it its data.

## Limits of scaling

Up to 4 processes the speedup on large work is close to ideal (3.85 at k = 15,
efficiency 0.96). Beyond that it falls off:

- **8 physical cores.** At 16 processes, pairs of processes share a core through
  hyperthreading, and two processes on one core do not do twice the work.
- **Shared memory bandwidth and clock speed.** All processes on the laptop share
  the same memory, and the processor runs at a lower clock speed when all cores
  are busy than when only one or two are.
- **Rank 0 does extra work.** It sends every block and receives every result, so
  scatter and gather grow with the number of processes while the blur shrinks.

On a real cluster, where each process has its own node and its own memory, the
first two limits would not apply in the same way, but the scatter and gather
would go over the network instead of through memory and would cost more.

## Notes on these numbers

These are the first results, taken with the Balanced power mode and 3 runs per
setting. A few settings varied by up to 1.6 times between runs, mostly with 8
and 16 processes, where the laptop's other programs compete for the cores. The
final comparison of all three versions should be timed on one computer in Best
performance mode with more runs, so that sequential, OpenMP and MPI are measured
under the same conditions.
