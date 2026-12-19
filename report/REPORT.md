# Parallel Low Pass Filter

**Image Blurring with Sequential, OpenMP and MPI Implementations in C++**

High Performance Computing (CSE421), Fall 2026, Project #1. Final project report.

**Source code (GitHub):** <https://github.com/youssefmohammedex-code/parallel-low-pass-filter>

## Abstract

This project implements a low-pass (box blur) image filter in C++ in three versions: a sequential reference, an OpenMP version for shared memory and an MPI version for distributed memory. All three call one shared filtering function that uses border replication and exact integer arithmetic, so their outputs can be compared pixel for pixel. For the bonus, the kernel size is chosen at run time and can be any odd number. The programs were tested automatically on every change and benchmarked on 10 images, from a 3×3 test pattern to 4K, with kernel sizes 3, 7, 15, 1 to 16 threads or processes and three OpenMP schedules: 630 settings planned, 619 measured and 11 skipped because the image was too small to split between the MPI processes. Every one of the 589 parallel settings that ran produced exactly the same pixels as the sequential version. On the 3840×2160 RGB image with k = 15, OpenMP reached a speedup of 6.84× with 16 threads and the guided schedule, and MPI 5.58× with 16 processes on an 8-core laptop. Speedup grew with the amount of work per worker: larger kernels and larger images scaled better, while on small images MPI was slower than the sequential version because moving the data cost more than the blur. On one computer OpenMP was faster and simpler; MPI pays for copying data, but it is the version that can grow beyond one machine.

| 589 / 589 | 6.84× | 5.58× | 619 |
|---|---|---|---|
| parallel outputs identical to sequential | OpenMP speedup (16 threads, guided scheduling) | MPI speedup (16 processes) | settings measured (630 planned, 11 skipped) |

**Core techniques:** C++17 (all three versions); OpenMP (parallel for over row chunks); MPI (Scatterv, halo exchange, Gatherv); Any odd k (dynamic kernel size (bonus)).

## 1 Introduction and objectives

A low-pass filter smooths an image by replacing every pixel with the average of the pixels around it. Fine detail and noise are removed and the picture looks blurred. The filter does the same small calculation for every pixel, and no pixel depends on another pixel's result, so the work can be split between many workers. That makes it a good first problem for parallel programming. This project is Project #1 of the High Performance Computing course (CSE421) [1].

We built the filter three ways: a **sequential** version that is the reference, an **OpenMP** version that splits the rows between threads sharing one memory, and an **MPI** version that splits the rows between processes that each have their own memory and must send data to each other. All three call the same filtering function, so they produce exactly the same pixels, and any difference in speed comes only from how the work is shared out. We also did the bonus: the kernel size is not fixed at 3×3 but chosen on the command line.

### 1.1 Objectives

- Implement the low-pass (box blur) filter in C++ as a sequential program that serves as the reference.
- Parallelise it with OpenMP for shared memory and with MPI for distributed memory, with the number of threads or processes and the image size chosen at run time.
- Make sure every parallel version gives exactly the same pixels as the sequential one.
- Support any odd kernel size, not only 3×3 (the bonus).
- Measure and compare the time taken by each approach and explain the results.

### 1.2 Structure of this report

Section 2 describes the filter and the two parallel programming models. Section 3 lists the requirements and how the team divided the work. Sections 4 to 7 describe the shared design and the three implementations, Section 8 how correctness was tested and Section 9 the input and output images. Section 10 compares the time taken by each approach, and Section 11 gives the limitations and our conclusion. Section 13 records the result of every benchmark setting.

## 2 Background

Smoothing with an averaging (box) filter is one of the basic spatial filters of image processing [4].

### 2.1 Convolution with a box kernel

The filter is a convolution with a k×k kernel in which every value is 1/k². For each output pixel we add up the k×k input pixels centred on it and divide by k². For the basic 3×3 kernel that means the average of the pixel and its 8 neighbours, each weighted 1/9. k must be odd so that the kernel has a centre pixel, and the programs reject an even or invalid k with a clear message.

Colour images are filtered one channel at a time: red is averaged only with red, green with green, and so on. An image keeps its own number of channels (1 for grayscale, 3 for RGB, 4 for RGBA), and the output has the same size and channels as the input.

### 2.2 Border pixels

Near the edge of the image part of the kernel falls outside it. We use **border replication**: a pixel outside the image takes the value of the nearest edge pixel. Unlike zero padding, this does not darken the edges of the output. All three versions use the same rule because it lives inside the shared function.

### 2.3 Exact integer arithmetic

The sum of the k×k values is a whole number, and we divide it by k² only once, rounding to the nearest value. There is no floating point, so the result does not depend on the order in which threads or processes do the work. This is why the sequential, OpenMP and MPI outputs can be compared pixel for pixel and must be identical, not just close.

> **Project decision.** Border replication and a single rounded integer division per pixel, inside one function that all three versions call. With no floating point, the parallel outputs must match the sequential output exactly, which makes correctness easy to check.

### 2.4 A worked example

The 3×3 test image below was blurred by our sequential program with k = 3. Take the top-left pixel. With replication its 3×3 neighbourhood uses the corner value 4 times, its two neighbours twice each and the diagonal pixel once: (4×0 + 2×1 + 2×3 + 4) / 9 = 12 / 9, which rounds to 1. The centre pixel sees no border at all: the sum of all nine values is 36, and 36 / 9 = 4. These are exactly the values our program produced.

|  | Column 0 | Column 1 | Column 2 |
|---|---|---|---|
| Input row 0 | 0 | 1 | 2 |
| Input row 1 | 3 | 4 | 5 |
| Input row 2 | 6 | 7 | 8 |
| Output row 0 | 1 | 2 | 3 |
| Output row 1 | 3 | 4 | 5 |
| Output row 2 | 5 | 6 | 7 |

*Table 1. The 3×3 test image and the program's output with k = 3.*

### 2.5 Parallel programming models

**OpenMP** [2] parallelises a program on one computer. Threads share the program's memory, and a directive such as `#pragma omp parallel for` divides the iterations of a loop between them. The schedule clause decides how: `static` gives each thread fixed blocks, while `dynamic` and `guided` hand out chunks while the loop runs.

**MPI** [3] runs several processes, each with its own memory, that cooperate only by sending messages. The data must be split and sent explicitly, but the processes can run on different computers. We used Microsoft MPI [6] on Windows.

**Speedup** is the sequential time divided by the parallel time, and **efficiency** is the speedup divided by the number of workers. Any part of the work that is not parallel, such as copying data or starting workers, limits the speedup that more workers can give [7].

## 3 Requirements and planning

### 3.1 Requirements

The project description [1] sets the requirements below. The last column gives the section of this report where each one is covered.

| Requirement | How it is met | Section |
|---|---|---|
| Sequential version (compulsory) | `lpf_sequential`, also the reference for testing and speedup | 5 |
| OpenMP version (compulsory) | `lpf_openmp`, rows shared between threads | 6 |
| MPI version (compulsory) | `lpf_mpi`, row blocks with halo exchange | 7 |
| Dynamic number of threads and processes | Thread count is an argument; process count comes from `mpiexec -n` | 6, 7 |
| Dynamic input size | Width, height and channels are read from the image file | 4 |
| Border pixels handled | Border replication | 2 |
| Screenshots of input and output | Before and after images for all three versions | 9 |
| Time comparison and conclusion | 619 measured settings, tables and charts | 10, 11, 13 |
| Tested on several images and worker counts | 10 images, 1 to 16 threads and processes, all recorded | 8, 10, 13 |
| Bonus: dynamic kernel size | Any odd k from the command line | 2, 10 |
| Core in C++; library only for image files | C++17; stb_image [5] only to read and write images | 4 |

*Table 2. Project requirements and where they are met.*

### 3.2 Team organisation

The work was split so that each member owned one part, with the shared code written first so that the three versions could be built on it in parallel.

| Part | Main contributions |
|---|---|
| Shared code and integration | Shared code in `common/`: image loading and saving, the `blur_rows` filter function, argument checks and the timer; the build setup and integration of the three versions. |
| Sequential version and test images | Sequential version, the reference for correctness and speedup; the set of test images. |
| OpenMP version | OpenMP version: row chunks shared between threads, with the static, dynamic and guided schedules. |
| MPI version | MPI version: row blocks, scatter and gather, halo exchange and the time breakdown. |
| Benchmarks and report | Benchmark scripts, Excel workbook, charts, screenshots and this report. |

*Table 3. Parts of the project, each owned by one team member.*

### 3.3 Development workflow

The code is kept in a GitHub repository (Section 12.1). Each part was developed on its own branch and merged through a pull request. The main branch only accepted a pull request after GitHub Actions had built the project and the correctness tests had passed (Section 8), so a change that broke any version could not be merged. The project is built with CMake; on Windows we used Visual Studio's C++ compiler with OpenMP and Microsoft MPI.

## 4 Shared design

The code that all three versions share is in the `common/` folder. Sharing it means the versions differ only in how they split the work:

- `image_io`: loads and saves images with the stb_image library [5]. This is the only library we use, and only for reading and writing files, as the course allows. Everything else is our own code.
- `blur_rows(in, width, rows, channels, k, row_begin, row_end, out)`: computes any range of output rows. It is the only place where the filter is computed.
- `args`: reads and checks numbers from the command line.
- `timer`: times only the filtering and the data movement, never reading or writing the file.

Every program prints its time as `time_ms <number>`, which the benchmark script reads. The command lines are:

```
lpf_sequential <input> <output> <kernel size>
lpf_openmp     <input> <output> <kernel size> <threads> [static|dynamic|guided]
mpiexec -n P lpf_mpi <input> <output> <kernel size>
```

Nothing is hard-coded: the image size comes from the file, k from the command line, the thread count from an argument and the process count from `mpiexec -n`.

> **Project decision.** All versions split the image by rows. A block of whole rows is contiguous in memory, so each OpenMP thread works on its own part of the output and each MPI process can be sent one block, plus only k/2 rows from each neighbour.

## 5 Sequential implementation

The sequential version is the reference that the two parallel versions are checked against, so it is kept as simple as possible. It is run as `lpf_sequential <input> <output> <kernel size>`. It reads the kernel size from the command line and rejects anything that is not a positive odd number. It then loads the image and makes an output image with the same width, height and number of channels. The whole image is blurred with one call to the shared function, `blur_rows(..., 0, height, ...)`, which computes every row from the first to the last.

The timer starts just before that call and stops just after it, so loading and saving the PNG are not part of the measured time. The program prints the time as `time_ms <number>` and saves the result. Because all three versions call the same `blur_rows` function, any difference in speed between them comes only from how the work is split. The sequential time is also the baseline for every speedup in this report.

## 6 OpenMP implementation

The OpenMP version keeps the whole image in shared memory, so every thread can read any input row. The only decision is which output rows each thread computes. The program reads the kernel size and the thread count from the command line (`lpf_openmp <input> <output> <kernel size> <threads> [schedule]`) and calls `omp_set_num_threads`. It then blurs the image in chunks of 16 rows with `#pragma omp parallel for`. Each chunk is one call to the shared `blur_rows` on a range of rows of the whole image. The buffer passed in is always the complete image, so the rows just above and below a chunk are real pixels. That means the pixels at a chunk boundary come out right with no extra work and no copying.

`blur_rows` is called once per 16-row chunk rather than once per row. Each call sets up a small array of row pointers, and a call per row would pay that cost thousands of times. No locks or critical sections are needed, because every thread writes to its own rows of the output and only reads the input. The scheduling strategy (`static`, `dynamic` or `guided`) can be chosen with an optional fifth argument, so all three were compared using the same program.

## 7 MPI implementation

In MPI every process has its own memory, so a process cannot read another process's pixels. The image has to be split up and sent out, and each process needs the extra rows around its block to blur its edge rows. The program is run as `mpiexec -n P lpf_mpi <input> <output> <kernel size>` and works in six steps:

1. **Load and broadcast the size.** Rank 0 loads the image and sends its width, height and channel count to every rank with `MPI_Bcast`. If loading fails, rank 0 broadcasts a width of 0, so every rank stops together instead of waiting for data that will never arrive.
2. **Split the rows.** Each rank gets `height / P` rows, and the first `height % P` ranks get one extra row. Block sizes therefore differ by at most one row, and the split works for any P, including odd numbers. Every rank computes the same table, so this needs no communication.
3. **Scatter.** `MPI_Scatterv` sends each rank its block. The `v` version is needed because the blocks are not all the same size.
4. **Halo exchange.** To blur the first and last rows of its block, a rank needs r = k/2 rows from each neighbour. Two `MPI_Sendrecv` calls swap these halo rows. Unlike a plain send followed by a receive, `MPI_Sendrecv` cannot deadlock. The first and last ranks use `MPI_PROC_NULL` as their missing neighbour, so they need no special case.
5. **Blur.** Each rank's buffer is laid out as [top halo][own rows][bottom halo], and `blur_rows` blurs only its own rows. At the real top and bottom of the image there is no halo, and `blur_rows` repeats the edge row, exactly as the sequential version does.
6. **Gather.** `MPI_Gatherv` collects the blurred blocks on rank 0, which saves the PNG.

The only place k matters to the MPI logic is the halo size. Every block must have at least r rows, so if there are too many processes for the image and kernel (for example 4 processes on a 3-row image), all ranks detect it and stop with a clear message instead of producing wrong pixels. Timing starts after an `MPI_Barrier`, once rank 0 has loaded the file, and stops after the gather. The program also prints how long the scatter, halo exchange, blur and gather took, which is used in the results section.

> **Project decision.** `MPI_Scatterv` and `MPI_Gatherv` so that any number of processes works even when the rows do not divide evenly, and `MPI_Sendrecv` for the halo so that the exchange cannot deadlock. The program refuses to run with more processes than the image can be split into, rather than produce wrong pixels.

## 8 Testing and correctness

A parallel result only counts if it matches the sequential output exactly. We checked this in three ways:

- **Automatic tests on every pull request.** GitHub Actions builds the project and runs `tests/run_tests.py`. It checks the sequential output against an independent reference blur, then checks that every OpenMP run (1, 2, 3, 4 and 8 threads) and every MPI run (1, 2, 3 and 4 processes) gives identical pixels, for k = 3, 5 and 7, on images with odd sizes so that the row blocks are uneven. A pull request could not be merged unless all of these passed.
- **A compare tool** (`tools/compare_images.py`) that counts the pixels that differ between two output images.
- **Inside the benchmarks.** Before timing a setting, the benchmark script compared its output with the sequential output. Of 600 recorded parallel settings, 589 matched and completed timing, 0 produced mismatched outputs, 11 were skipped, and 0 failed to run or complete timing.

We tested 10 images. `lena.png` is the image supplied with the course for this project; we added the other 9 to cover more sizes and channel counts. The `small`, `medium`, `large` and `4k` images each come as a colour file and a grayscale copy of it.

The table below counts the benchmark settings checked for each image. Every image was tested with k = 3, 7, 15, with 1, 2, 4, 8, 16 OpenMP threads under each of the 3 schedules, and with 1, 2, 4, 8, 16 MPI processes.

| Image | Size | Sequential run | OpenMP run | MPI run | Pixels that differ |
|---|---|---|---|---|---|
| tiny_test.png | 3×3 gray | 3 of 3 | 45 of 45 | 4 of 15 | 0 |
| small_gray.png | 256×256 gray | 3 of 3 | 45 of 45 | 15 of 15 | 0 |
| small_color.png | 256×256 RGB | 3 of 3 | 45 of 45 | 15 of 15 | 0 |
| medium_gray.png | 1280×720 gray | 3 of 3 | 45 of 45 | 15 of 15 | 0 |
| lena.png | 512×512 RGBA | 3 of 3 | 45 of 45 | 15 of 15 | 0 |
| large_gray.png | 1920×1080 gray | 3 of 3 | 45 of 45 | 15 of 15 | 0 |
| medium_color.png | 1280×720 RGB | 3 of 3 | 45 of 45 | 15 of 15 | 0 |
| large_color.png | 1920×1080 RGB | 3 of 3 | 45 of 45 | 15 of 15 | 0 |
| 4k_gray.png | 3840×2160 gray | 3 of 3 | 45 of 45 | 15 of 15 | 0 |
| 4k_color.png | 3840×2160 RGB | 3 of 3 | 45 of 45 | 15 of 15 | 0 |

*Table 4. Benchmark settings run on each image. The settings not run are MPI runs on the 3×3 image.*

The MPI version also refuses to run when there are more processes than the image can be split into. Each block needs at least k/2 rows for the halo exchange.

## 9 Input and output images

The figures below show input images and the filter's output with different kernel sizes.

![Figure 1](screenshots/before_after_medium_gray.png)

*Figure 1. A grayscale image before and after the filter (k = 7).*

![Figure 2](screenshots/before_after_large_color.png)

*Figure 2. A colour image before and after the filter (k = 7). Each channel is filtered separately.*

![Figure 3](screenshots/same_output.png)

*Figure 3. The same image filtered by all three versions. The OpenMP and MPI outputs are identical to the sequential one, pixel for pixel.*

![Figure 4](screenshots/kernel_compare.png)

*Figure 4. Bonus: the same image with k = 3, 9 and 15. A larger kernel averages over a wider area, so the blur is stronger, and it takes longer.*

![Figure 5](screenshots/zoom_lena.png)

*Figure 5. Close-up of the centre of the previous figure.*

## 10 Performance evaluation

### 10.1 Experimental setup

All timings were taken on one computer, so the three versions are measured under the same conditions: AMD Ryzen 7 PRO 4750U laptop processor (8 cores), 16 logical CPUs, Windows 11, Release build. Each setting was run once to warm up (not timed) and then 5 times; the tables show the average. Only the filtering and the data movement are timed.

The computer is a laptop, so the timings vary from run to run, because other work on the laptop and its cooling compete with the measurement. Leaving out the 3×3 image, the slowest run was more than 30% slower than the fastest in 143 of 540 parallel settings (26%), most often with 8 workers, and in one setting a single run took almost four times as long as the others. Some averages are therefore out of line with their neighbours (for example, a 2-thread time that is barely faster than 1 thread). The minimum and maximum of every setting are in the workbook. The largest image was measured again after letting the laptop cool down, because the first measurement of it, at the end of a 25-minute run, was much slower and less consistent, most likely because the laptop had heated up. The main trends described below show up across the images and kernel sizes; single values should be read with this variation in mind.

**Speedup** is the sequential time divided by the parallel time. Both OpenMP and MPI are compared against the same separate sequential program. **Efficiency** is the speedup divided by the number of threads or processes; 1.0 would mean every worker was fully used.

| Image | Size | Channels | Pixels | Sequential, k=3 | Sequential, k=15 |
|---|---|---|---|---|---|
| tiny_test.png | 3×3 | gray | 9 | <0.01 ms | <0.01 ms |
| small_gray.png | 256×256 | gray | 65,536 | 0.49 ms | 7.88 ms |
| small_color.png | 256×256 | RGB | 65,536 | 1.31 ms | 23.3 ms |
| medium_gray.png | 1280×720 | gray | 921,600 | 6.68 ms | 100.9 ms |
| lena.png | 512×512 | RGBA | 262,144 | 6.86 ms | 120.0 ms |
| large_gray.png | 1920×1080 | gray | 2,073,600 | 15.4 ms | 294.3 ms |
| medium_color.png | 1280×720 | RGB | 921,600 | 23.1 ms | 306.3 ms |
| large_color.png | 1920×1080 | RGB | 2,073,600 | 39.8 ms | 679.5 ms |
| 4k_gray.png | 3840×2160 | gray | 8,294,400 | 58.9 ms | 911.4 ms |
| 4k_color.png | 3840×2160 | RGB | 8,294,400 | 157.8 ms | 2,727 ms |

*Table 5. Test images, from a 3×3 test pattern to 4K.*

Settings measured: kernel sizes 3, 7, 15; 1, 2, 4, 8, 16 OpenMP threads; 1, 2, 4, 8, 16 MPI processes; OpenMP schedules dynamic, guided, static. Unless stated otherwise, OpenMP results use the `guided` schedule. Section 13 lists the average time of every setting on every image; `benchmarks/results/results.xlsx` also has every single run.

### 10.2 Scaling on the largest image

The charts below use 4k_color.png (3840×2160 RGB), the image with the most work, so the parallel versions have the best chance to pay off.

| Workers | OpenMP time | Speedup | Efficiency | MPI time | Speedup | Efficiency |
|---|---|---|---|---|---|---|
| 1 | 155.5 ms | 1.01× | 1.01 | 171.9 ms | 0.92× | 0.92 |
| 2 | 79.1 ms | 1.99× | 1.00 | 93.8 ms | 1.68× | 0.84 |
| 4 | 40.1 ms | 3.93× | 0.98 | 55.4 ms | 2.85× | 0.71 |
| 8 | 30.1 ms | 5.25× | 0.66 | 49.1 ms | 3.22× | 0.40 |
| 16 | 29.3 ms | 5.38× | 0.34 | 42.8 ms | 3.69× | 0.23 |

*Table 6. 4k_color.png, k = 3. Sequential time: 157.8 ms.*

![Figure 6](figures/scaling_k3.png)

*Figure 6. Time, speedup and efficiency on 4k_color.png, k = 3. The dashed grey line is ideal scaling.*

| Workers | OpenMP time | Speedup | Efficiency | MPI time | Speedup | Efficiency |
|---|---|---|---|---|---|---|
| 1 | 709.4 ms | 0.90× | 0.90 | 794.3 ms | 0.81× | 0.81 |
| 2 | 620.5 ms | 1.03× | 0.52 | 404.7 ms | 1.59× | 0.79 |
| 4 | 191.5 ms | 3.35× | 0.84 | 210.3 ms | 3.05× | 0.76 |
| 8 | 117.3 ms | 5.47× | 0.68 | 137.6 ms | 4.66× | 0.58 |
| 16 | 111.6 ms | 5.75× | 0.36 | 127.8 ms | 5.02× | 0.31 |

*Table 7. 4k_color.png, k = 7. Sequential time: 641.7 ms.*

![Figure 7](figures/scaling_k7.png)

*Figure 7. Time, speedup and efficiency on 4k_color.png, k = 7. The dashed grey line is ideal scaling.*

| Workers | OpenMP time | Speedup | Efficiency | MPI time | Speedup | Efficiency |
|---|---|---|---|---|---|---|
| 1 | 2,712 ms | 1.01× | 1.01 | 3,176 ms | 0.86× | 0.86 |
| 2 | 1,375 ms | 1.98× | 0.99 | 1,607 ms | 1.70× | 0.85 |
| 4 | 721.0 ms | 3.78× | 0.95 | 847.2 ms | 3.22× | 0.80 |
| 8 | 433.9 ms | 6.29× | 0.79 | 592.9 ms | 4.60× | 0.57 |
| 16 | 398.7 ms | 6.84× | 0.43 | 489.0 ms | 5.58× | 0.35 |

*Table 8. 4k_color.png, k = 15. Sequential time: 2,727 ms.*

![Figure 8](figures/scaling_k15.png)

*Figure 8. Time, speedup and efficiency on 4k_color.png, k = 15. The dashed grey line is ideal scaling.*

With 8 workers, OpenMP is 5.25× faster than the sequential version for k = 3 and 6.29× for k = 15; MPI reaches 3.22× and 4.60×. For k = 15 the speedup peaked at 6.84× with OpenMP (16 threads, `guided` schedule) and 5.58× with MPI (16 processes). The `dynamic` schedule was slightly faster still, at 6.88× with 16 threads (Section 10.6).

Speedup grows quickly at first and then levels off: going from 8 to 16 threads only took OpenMP (k = 15) from 6.29× to 6.84×, although the number of threads doubled.

Efficiency falls as workers are added, for three reasons. All workers share the same memory bandwidth. The processor runs at a lower clock speed when all its cores are busy. And once there are more workers than cores, they have to take turns on the same cores (through hyperthreading on processors that have it), so adding workers adds no new computing power.

With a single worker the parallel versions should take the same time as the sequential one, and the difference shows their overhead. For k = 15, MPI with one process took 3,176 ms and OpenMP with one thread 2,712 ms, against 2,727 ms for the sequential version. MPI was 16% slower here. Copying the data in and out took only 7.77 ms; the rest of the difference is in the blur itself, which took 3,168 ms in the MPI program although it calls the same function on the same pixels. We did not find the cause. It did not go away after rebuilding the MPI program, running it without mpiexec, or switching to the Best performance power mode. Because of it, the MPI speedups in this report are probably lower than they would be without this slowdown.

### 10.3 Effect of kernel size (bonus)

| k | Values per pixel (k²) | Sequential | OpenMP 8T | Speedup | MPI 8P | Speedup |
|---|---|---|---|---|---|---|
| 3 | 9 | 157.8 ms | 30.1 ms | 5.25× | 49.1 ms | 3.22× |
| 7 | 49 | 641.7 ms | 117.3 ms | 5.47× | 137.6 ms | 4.66× |
| 15 | 225 | 2,727 ms | 433.9 ms | 6.29× | 592.9 ms | 4.60× |

*Table 9. 4k_color.png, 8 threads or processes.*

![Figure 9](figures/kernel_size.png)

*Figure 9. Time and speedup against kernel size on 4k_color.png, 8 workers.*

Every output pixel averages k² values, so k = 15 does 25 times the arithmetic of k = 3. The sequential time grew from 157.8 ms to 2,727 ms (17.3 times), a little less than that because part of the time goes on reading memory, which does not grow with k.

Both versions speed up more with a bigger kernel. With 8 workers MPI goes from 3.22× at k = 3 to 4.60× at k = 15, and OpenMP from 5.25× to 6.29×. The amount of data each worker reads, or each MPI process is sent, hardly changes with k, but the arithmetic grows with k². So the fixed cost of moving data becomes a smaller part of the total, and the work becomes limited by computation rather than by memory, which shares out well.

### 10.4 Effect of image size

| Image | Sequential k=3 | OpenMP k=3 | MPI k=3 | OpenMP k=15 | MPI k=15 |
|---|---|---|---|---|---|
| 256×256 gray | 0.49 ms | 0.67× | 0.36× | 3.45× | 2.32× |
| 256×256 RGB | 1.31 ms | 1.64× | 0.82× | 3.98× | 2.90× |
| 1280×720 gray | 6.68 ms | 2.85× | 1.82× | 5.74× | 3.03× |
| 512×512 RGBA | 6.86 ms | 2.77× | 1.72× | 3.42× | 3.07× |
| 1920×1080 gray | 15.4 ms | 4.43× | 2.12× | 6.52× | 4.05× |
| 1280×720 RGB | 23.1 ms | 4.08× | 2.02× | 5.70× | 3.74× |
| 1920×1080 RGB | 39.8 ms | 3.49× | 2.55× | 4.46× | 4.27× |
| 3840×2160 gray | 58.9 ms | 6.03× | 3.50× | 6.14× | 3.82× |
| 3840×2160 RGB | 157.8 ms | 5.25× | 3.22× | 6.29× | 4.60× |

*Table 10. Speedup with 8 threads or processes.*

![Figure 10](figures/image_size.png)

*Figure 10. Speedup by image size, 8 workers. Below the dotted line the parallel version is slower than the sequential one.*

Parallelism does not always pay off. On the smallest image (256×256 gray) with k = 3 the whole sequential blur takes only 0.49 ms. With 8 processes MPI was slower than the sequential version on 256×256 gray and 256×256 RGB at k = 3: sending the image to the processes and collecting it again costs more than the blur saves. OpenMP was also slower on 256×256 gray, because starting and synchronising the threads costs more than such a small blur. As the image grows, each worker gets more rows to compute for the same fixed start-up cost, and the speedup rises: MPI reaches 3.22× on 3840×2160 RGB.

### 10.5 Where the MPI time goes

| k | Processes | Scatter | Halo | Blur (slowest) | Gather + wait | Total | Not blurring |
|---|---|---|---|---|---|---|---|
| 3 | 1 | 4.05 ms | 0.01 ms | 163.8 ms | 4.04 ms | 171.9 ms | 5% |
| 3 | 2 | 5.91 ms | 0.10 ms | 83.1 ms | 4.69 ms | 93.8 ms | 11% |
| 3 | 4 | 6.89 ms | 0.06 ms | 42.5 ms | 6.01 ms | 55.4 ms | 23% |
| 3 | 8 | 9.06 ms | 0.07 ms | 35.8 ms | 4.19 ms | 49.1 ms | 27% |
| 3 | 16 | 13.3 ms | 0.06 ms | 25.5 ms | 3.89 ms | 42.8 ms | 40% |
| 15 | 1 | 3.86 ms | 0.01 ms | 3,168 ms | 3.90 ms | 3,176 ms | 0% |
| 15 | 2 | 5.63 ms | 0.17 ms | 1,597 ms | 4.34 ms | 1,607 ms | 1% |
| 15 | 4 | 7.95 ms | 0.19 ms | 833.8 ms | 5.29 ms | 847.2 ms | 2% |
| 15 | 8 | 9.03 ms | 0.12 ms | 580.9 ms | 2.90 ms | 592.9 ms | 2% |
| 15 | 16 | 16.7 ms | 0.81 ms | 469.6 ms | 1.85 ms | 489.0 ms | 4% |

*Table 11. MPI time split on 4k_color.png.*

![Figure 11](figures/mpi_breakdown.png)

*Figure 11. MPI time split on 4k_color.png. The percentage above each bar is the share of time not spent blurring.*

- **The halo exchange is cheap.** It moves only k/2 rows to each neighbour: at most 0.81 ms on average in every setting on this image.
- **Communication costs about the same whatever k is**, because the scatter and gather always move the whole image once. With 8 processes it was 13.3 ms for k = 3 and 12.1 ms for k = 15. But that is 27% of the total at k = 3 and only 2% at k = 15, where the blur is long.
- **The scatter gets slower as processes are added** (4.05 ms with 1 process to 13.3 ms with 16), because rank 0 sends every block and receives every result itself.

### 10.6 OpenMP scheduling

| Threads | dynamic | guided | static |
|---|---|---|---|
| 1 | 2,713 ms | 2,712 ms | 2,748 ms |
| 2 | 1,376 ms | 1,375 ms | 1,380 ms |
| 4 | 703.1 ms | 721.0 ms | 711.5 ms |
| 8 | 407.2 ms | 433.9 ms | 505.3 ms |
| 16 | 396.4 ms | 398.7 ms | 399.8 ms |

*Table 12. OpenMP time by schedule on 4k_color.png, k = 15.*

![Figure 12](figures/openmp_schedules.png)

*Figure 12. OpenMP schedules on 4k_color.png.*

Over all multi-threaded settings on this image, `dynamic` was fastest most often (6 of 12), and the gap between the fastest and slowest schedule was 9% on average (median). No schedule wins by much, because the blur does the same amount of work on every row: the load is already balanced, so `static`'s low overhead is roughly cancelled out by `dynamic` and `guided`'s ability to give more rows to a thread that is running ahead. Where `dynamic` or `guided` help, it is because the operating system sometimes delays one thread, and the dynamic schedules let the other threads take over its remaining rows.

### 10.7 OpenMP compared with MPI

| k | OpenMP speedup (8T) | MPI speedup (8P) | Faster |
|---|---|---|---|
| 3 | 5.25× | 3.22× | OpenMP |
| 7 | 5.47× | 4.66× | OpenMP |
| 15 | 6.29× | 4.60× | OpenMP |

*Table 13. 4k_color.png, 8 workers.*

On one computer, OpenMP was faster than MPI for k = 3 (5.25× against 3.22×). The threads read the image directly from shared memory, while MPI must first copy every block to its process and copy the results back. For a small kernel the blur is short, so that copying is a large part of the total.

For k = 15 the gap narrows (6.29× for OpenMP against 4.60× for MPI), because the copying is a fixed cost and the blur now takes much longer.

The two models suit different machines. OpenMP is simpler to write (one directive above a loop, no data to send) and is the natural choice on a single computer. MPI needs more code (splitting, halo exchange, gathering) and pays for copying data, but it is the only one of the two that can use several computers, each with its own memory, so it can grow far beyond one machine's cores.

## 11 Limitations and conclusion

### 11.1 Limitations

- **One computer.** All timings come from one 8-core laptop, so the MPI processes shared one memory and never sent data over a network. On a cluster the scatter and gather would cost more, but each process would also have its own memory bandwidth.
- **Run-to-run variation.** Laptop timings varied between runs (Section 10.1). We report the average of five runs, and the minimum and maximum of every setting are in the workbook.
- **Unexplained MPI overhead.** MPI with one process was 16% slower than the sequential version, inside the blur itself (Section 10.2), and we did not find the cause.
- **Rank 0 handles all input and output.** It loads the image, sends every block and collects every result, so its share of the work grows as processes are added.

### 11.2 Future work

- **Run the MPI version on a cluster**, and combine MPI between computers with OpenMP threads inside each one.
- **A faster filter for large kernels.** A box blur can be computed in two passes (rows, then columns) with running sums, so each pixel costs about the same for any k instead of k² additions. We kept the direct k×k sum because it follows the project description and keeps the three versions easy to compare.

### 11.3 Conclusion

We built a box-blur low-pass filter three ways: sequential, OpenMP and MPI. All three share one filtering function with border replication and exact integer arithmetic, so the only difference between them is how the work is shared out. For the bonus, the kernel size is read from the command line, and every version works with any odd size.

Correctness came first: all 589 parallel settings that ran gave exactly the same pixels as the sequential version, and the 11 skipped ones were MPI runs on an image too small to give every process the rows it needs for the halo exchange.

Both parallel versions paid off on large work. On 4k_color.png with k = 15, OpenMP reached 6.84× with 16 threads (`guided` schedule) and MPI reached 5.58× with 16 processes.

What we learned:

- **Parallelism pays when each worker has enough work.** Moving data and starting workers is a roughly fixed cost, so the more arithmetic there is to share, the better the speedup. With 8 workers, a 15×15 kernel gave 6.29× with OpenMP and 4.60× with MPI, against 5.25× and 3.22× for 3×3.
- **Small jobs get slower in parallel.** On the 256×256 gray image with k = 3, the whole blur takes 0.49 ms, and MPI with 8 processes was slower than the sequential version (0.36×): sending the image out and back cost more than the blur it shared.
- **Adding workers stops helping at the core count.** The laptop has 8 cores; going from 8 to 16 threads only took OpenMP from 6.29× to 6.84×, because the extra threads share cores and memory bandwidth instead of adding computing power.
- **On one computer OpenMP is faster and simpler; MPI is the one that can grow.** OpenMP threads read the image straight from shared memory and needed one directive above a loop. MPI had to split the image, exchange halo rows and gather the result, and it pays for that copying, but it is the only one of the two that can spread the work over several computers, each with its own memory.
- **Not everything was explained.** MPI with one process was 16% slower than the sequential version, inside the blur itself rather than in the communication (Section 10.2). We could not find the cause, so the MPI speedups here are probably somewhat lower than MPI can achieve.

## 12 References and repository

[1] CSE421 High Performance Computing, Fall 2026. HPC Project Ideas, Project #1: Parallel Low Pass Filter (Blurring). Course project description, 2026.

[2] OpenMP Architecture Review Board. OpenMP Application Programming Interface, Version 5.2. November 2021.

[3] Message Passing Interface Forum. MPI: A Message-Passing Interface Standard, Version 4.0. June 2021.

[4] R. C. Gonzalez and R. E. Woods. Digital Image Processing, 4th ed. Pearson, 2018. Chapter 3, smoothing spatial filters.

[5] S. Barrett. stb: single-file public domain libraries for C/C++ (stb_image, stb_image_write). https://github.com/nothings/stb

[6] Microsoft. Microsoft MPI (MS-MPI) documentation. https://learn.microsoft.com/message-passing-interface/microsoft-mpi

[7] G. M. Amdahl. Validity of the single processor approach to achieving large scale computing capabilities. AFIPS Spring Joint Computer Conference, 1967, pp. 483–485.

### 12.1 Source repository

The source code, test images, benchmark scripts and full results are at https://github.com/youssefmohammedex-code/parallel-low-pass-filter. The commands below build the project, run the tests and benchmarks, and regenerate the charts, screenshots and report.

```
cmake -S . -B build
cmake --build build --config Release
python tests/run_tests.py --bin-dir build/bin/Release
python benchmarks/run_benchmarks.py --bin-dir build/bin/Release --runs 5 --schedules static,dynamic,guided
python benchmarks/make_excel.py
python benchmarks/make_charts.py
python report/make_screenshots.py --bin-dir build/bin/Release
python report/make_report.py --bin-dir build/bin/Release
powershell -File report/export_pdf.ps1
```

## 13 Full benchmark results

These tables record every setting that was measured: 10 images, 3 kernel sizes, and every number of threads and processes. Times are averages of five runs in milliseconds. T means OpenMP threads and P means MPI processes; "skip" marks the 11 MPI settings where the 3×3 image is too small to split.

### 13.1 Times on every image

| Image | k | Seq. | 1T | 2T | 4T | 8T | 16T | 1P | 2P | 4P | 8P | 16P |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 3×3 gray | 3 | 0.001 | 0.009 | 0.22 | 0.38 | 0.60 | 5.69 | 0.020 | 0.083 | skip | skip | skip |
| 3×3 gray | 7 | 0.001 | 0.009 | 0.22 | 0.38 | 0.77 | 1.28 | 0.022 | skip | skip | skip | skip |
| 3×3 gray | 15 | 0.003 | 0.011 | 0.21 | 0.38 | 0.64 | 1.19 | 0.027 | skip | skip | skip | skip |
| 256×256 gray | 3 | 0.49 | 0.49 | 0.45 | 0.43 | 0.73 | 1.32 | 0.48 | 0.44 | 0.63 | 1.36 | 3.49 |
| 256×256 gray | 7 | 1.83 | 1.77 | 1.28 | 1.10 | 1.14 | 1.18 | 2.06 | 1.41 | 1.41 | 1.55 | 4.14 |
| 256×256 gray | 15 | 7.88 | 7.67 | 4.27 | 2.75 | 2.28 | 2.77 | 8.74 | 4.86 | 2.99 | 3.39 | 4.80 |
| 256×256 RGB | 3 | 1.31 | 1.31 | 1.03 | 0.85 | 0.80 | 1.27 | 1.30 | 1.38 | 1.07 | 1.59 | 3.92 |
| 256×256 RGB | 7 | 5.45 | 5.72 | 3.68 | 2.61 | 2.15 | 2.18 | 6.30 | 3.93 | 2.48 | 2.90 | 4.88 |
| 256×256 RGB | 15 | 23.3 | 22.9 | 12.8 | 7.47 | 5.86 | 6.39 | 26.6 | 14.1 | 7.69 | 8.05 | 8.71 |
| 1280×720 gray | 3 | 6.68 | 6.37 | 3.94 | 2.65 | 2.35 | 2.40 | 6.83 | 4.10 | 2.83 | 3.68 | 5.45 |
| 1280×720 gray | 7 | 23.6 | 22.9 | 12.3 | 6.91 | 4.78 | 5.93 | 27.3 | 14.7 | 8.01 | 8.93 | 8.30 |
| 1280×720 gray | 15 | 100.9 | 100.1 | 51.5 | 27.3 | 17.6 | 19.7 | 118.9 | 60.2 | 31.1 | 33.3 | 28.0 |
| 512×512 RGBA | 3 | 6.86 | 6.53 | 4.03 | 2.56 | 2.47 | 2.44 | 7.16 | 4.30 | 2.84 | 3.99 | 5.50 |
| 512×512 RGBA | 7 | 28.9 | 30.3 | 15.9 | 8.90 | 6.62 | 6.85 | 33.8 | 17.8 | 10.1 | 10.9 | 10.7 |
| 512×512 RGBA | 15 | 120.0 | 136.8 | 92.8 | 53.6 | 35.1 | 25.1 | 149.0 | 121.6 | 67.3 | 39.1 | 39.3 |
| 1920×1080 gray | 3 | 15.4 | 14.8 | 8.05 | 4.76 | 3.46 | 4.31 | 15.8 | 8.86 | 5.63 | 7.26 | 10.1 |
| 1920×1080 gray | 7 | 52.1 | 55.8 | 42.8 | 23.6 | 14.9 | 13.6 | 66.4 | 40.2 | 52.7 | 45.0 | 26.8 |
| 1920×1080 gray | 15 | 294.3 | 257.2 | 156.3 | 64.5 | 45.1 | 60.4 | 287.8 | 145.0 | 127.2 | 72.7 | 70.8 |
| 1280×720 RGB | 3 | 23.1 | 19.2 | 13.3 | 9.46 | 5.67 | 6.78 | 21.3 | 17.7 | 11.5 | 11.5 | 12.3 |
| 1280×720 RGB | 7 | 78.5 | 79.2 | 41.7 | 21.7 | 18.0 | 17.0 | 90.3 | 45.5 | 24.5 | 26.2 | 26.2 |
| 1280×720 RGB | 15 | 306.3 | 307.8 | 158.6 | 87.5 | 53.8 | 53.7 | 361.0 | 186.5 | 94.1 | 81.9 | 82.6 |
| 1920×1080 RGB | 3 | 39.8 | 39.0 | 20.1 | 11.1 | 11.4 | 11.5 | 42.9 | 23.7 | 14.3 | 15.6 | 15.6 |
| 1920×1080 RGB | 7 | 162.7 | 176.7 | 89.3 | 45.5 | 27.4 | 31.9 | 197.9 | 101.4 | 53.3 | 45.2 | 52.3 |
| 1920×1080 RGB | 15 | 679.5 | 679.8 | 345.7 | 191.3 | 152.4 | 130.1 | 802.3 | 405.0 | 207.2 | 159.2 | 153.4 |
| 3840×2160 gray | 3 | 58.9 | 57.2 | 29.4 | 15.6 | 9.77 | 12.5 | 62.9 | 34.2 | 19.7 | 16.8 | 20.9 |
| 3840×2160 gray | 7 | 209.3 | 202.9 | 103.4 | 52.8 | 31.8 | 38.6 | 245.8 | 126.2 | 72.4 | 45.5 | 64.6 |
| 3840×2160 gray | 15 | 911.4 | 921.9 | 468.0 | 239.7 | 148.5 | 147.4 | 1,051 | 532.9 | 291.8 | 238.5 | 209.3 |
| 3840×2160 RGB | 3 | 157.8 | 155.5 | 79.1 | 40.1 | 30.1 | 29.3 | 171.9 | 93.8 | 55.4 | 49.1 | 42.8 |
| 3840×2160 RGB | 7 | 641.7 | 709.4 | 620.5 | 191.5 | 117.3 | 111.6 | 794.3 | 404.7 | 210.3 | 137.6 | 127.8 |
| 3840×2160 RGB | 15 | 2,727 | 2,712 | 1,375 | 721.0 | 433.9 | 398.7 | 3,176 | 1,607 | 847.2 | 592.9 | 489.0 |

*Table 14. Average time in ms: sequential, OpenMP (guided schedule) and MPI.*

### 13.2 Speedups on every image

Each value is the sequential time divided by the parallel time, so below 1 means slower than the sequential version. With the same image, kernel size and number of workers, OpenMP (guided schedule) was faster than MPI in 128 of 135 cases. The 3×3 gray image is left out because its times are too short for the timer to give a meaningful ratio.

| Image | k | 1T | 2T | 4T | 8T | 16T | 1P | 2P | 4P | 8P | 16P |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 256×256 gray | 3 | 1.00 | 1.08 | 1.13 | 0.67 | 0.37 | 1.02 | 1.10 | 0.78 | 0.36 | 0.14 |
| 256×256 gray | 7 | 1.04 | 1.44 | 1.67 | 1.62 | 1.55 | 0.89 | 1.30 | 1.30 | 1.18 | 0.44 |
| 256×256 gray | 15 | 1.03 | 1.85 | 2.87 | 3.45 | 2.85 | 0.90 | 1.62 | 2.64 | 2.32 | 1.64 |
| 256×256 RGB | 3 | 1.00 | 1.27 | 1.53 | 1.64 | 1.03 | 1.01 | 0.95 | 1.22 | 0.82 | 0.33 |
| 256×256 RGB | 7 | 0.95 | 1.48 | 2.09 | 2.54 | 2.50 | 0.86 | 1.39 | 2.20 | 1.88 | 1.12 |
| 256×256 RGB | 15 | 1.02 | 1.82 | 3.12 | 3.98 | 3.65 | 0.88 | 1.66 | 3.04 | 2.90 | 2.68 |
| 1280×720 gray | 3 | 1.05 | 1.70 | 2.52 | 2.85 | 2.79 | 0.98 | 1.63 | 2.36 | 1.82 | 1.23 |
| 1280×720 gray | 7 | 1.03 | 1.91 | 3.41 | 4.93 | 3.98 | 0.86 | 1.60 | 2.94 | 2.64 | 2.84 |
| 1280×720 gray | 15 | 1.01 | 1.96 | 3.69 | 5.74 | 5.12 | 0.85 | 1.68 | 3.25 | 3.03 | 3.60 |
| 512×512 RGBA | 3 | 1.05 | 1.70 | 2.68 | 2.77 | 2.81 | 0.96 | 1.59 | 2.42 | 1.72 | 1.25 |
| 512×512 RGBA | 7 | 0.95 | 1.82 | 3.25 | 4.37 | 4.22 | 0.85 | 1.62 | 2.86 | 2.65 | 2.71 |
| 512×512 RGBA | 15 | 0.88 | 1.29 | 2.24 | 3.42 | 4.78 | 0.81 | 0.99 | 1.78 | 3.07 | 3.06 |
| 1920×1080 gray | 3 | 1.04 | 1.91 | 3.22 | 4.43 | 3.56 | 0.97 | 1.73 | 2.73 | 2.12 | 1.52 |
| 1920×1080 gray | 7 | 0.93 | 1.22 | 2.21 | 3.50 | 3.83 | 0.78 | 1.30 | 0.99 | 1.16 | 1.95 |
| 1920×1080 gray | 15 | 1.14 | 1.88 | 4.56 | 6.52 | 4.87 | 1.02 | 2.03 | 2.31 | 4.05 | 4.16 |
| 1280×720 RGB | 3 | 1.20 | 1.74 | 2.45 | 4.08 | 3.41 | 1.09 | 1.31 | 2.01 | 2.02 | 1.89 |
| 1280×720 RGB | 7 | 0.99 | 1.88 | 3.62 | 4.37 | 4.61 | 0.87 | 1.73 | 3.21 | 2.99 | 2.99 |
| 1280×720 RGB | 15 | 1.00 | 1.93 | 3.50 | 5.70 | 5.70 | 0.85 | 1.64 | 3.26 | 3.74 | 3.71 |
| 1920×1080 RGB | 3 | 1.02 | 1.98 | 3.59 | 3.49 | 3.45 | 0.93 | 1.68 | 2.79 | 2.55 | 2.54 |
| 1920×1080 RGB | 7 | 0.92 | 1.82 | 3.57 | 5.94 | 5.10 | 0.82 | 1.60 | 3.05 | 3.60 | 3.11 |
| 1920×1080 RGB | 15 | 1.00 | 1.97 | 3.55 | 4.46 | 5.22 | 0.85 | 1.68 | 3.28 | 4.27 | 4.43 |
| 3840×2160 gray | 3 | 1.03 | 2.00 | 3.79 | 6.03 | 4.71 | 0.94 | 1.72 | 2.98 | 3.50 | 2.82 |
| 3840×2160 gray | 7 | 1.03 | 2.02 | 3.96 | 6.58 | 5.43 | 0.85 | 1.66 | 2.89 | 4.60 | 3.24 |
| 3840×2160 gray | 15 | 0.99 | 1.95 | 3.80 | 6.14 | 6.18 | 0.87 | 1.71 | 3.12 | 3.82 | 4.35 |
| 3840×2160 RGB | 3 | 1.01 | 1.99 | 3.93 | 5.25 | 5.38 | 0.92 | 1.68 | 2.85 | 3.22 | 3.69 |
| 3840×2160 RGB | 7 | 0.90 | 1.03 | 3.35 | 5.47 | 5.75 | 0.81 | 1.59 | 3.05 | 4.66 | 5.02 |
| 3840×2160 RGB | 15 | 1.01 | 1.98 | 3.78 | 6.29 | 6.84 | 0.86 | 1.70 | 3.22 | 4.60 | 5.58 |

*Table 15. Speedup over the sequential version: OpenMP (guided schedule) and MPI.*

### 13.3 Times with the other OpenMP schedules

| Image | k | D-1T | D-2T | D-4T | D-8T | D-16T | S-1T | S-2T | S-4T | S-8T | S-16T |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3×3 gray | 3 | 0.010 | 0.22 | 0.40 | 0.69 | 1.28 | 0.005 | 0.24 | 0.34 | 0.64 | 1.24 |
| 3×3 gray | 7 | 0.013 | 0.21 | 0.36 | 0.81 | 1.35 | 0.005 | 0.18 | 0.41 | 0.70 | 1.30 |
| 3×3 gray | 15 | 0.011 | 0.28 | 0.43 | 0.81 | 1.29 | 0.008 | 0.21 | 0.37 | 0.76 | 1.36 |
| 256×256 gray | 3 | 0.57 | 0.44 | 0.40 | 0.72 | 1.12 | 0.49 | 0.66 | 0.59 | 0.90 | 1.34 |
| 256×256 gray | 7 | 1.76 | 1.13 | 0.93 | 0.94 | 1.49 | 1.76 | 1.65 | 1.17 | 1.49 | 1.84 |
| 256×256 gray | 15 | 7.69 | 4.54 | 2.69 | 2.44 | 2.55 | 7.73 | 4.73 | 3.39 | 2.98 | 3.09 |
| 256×256 RGB | 3 | 1.25 | 0.95 | 0.83 | 0.83 | 1.38 | 1.28 | 1.07 | 1.08 | 1.28 | 1.89 |
| 256×256 RGB | 7 | 5.73 | 3.24 | 2.66 | 2.12 | 2.11 | 5.76 | 3.65 | 2.65 | 2.42 | 2.64 |
| 256×256 RGB | 15 | 22.9 | 12.6 | 7.13 | 5.53 | 6.40 | 23.4 | 12.3 | 7.84 | 6.17 | 5.43 |
| 1280×720 gray | 3 | 6.40 | 3.92 | 2.70 | 2.35 | 2.13 | 6.41 | 4.16 | 3.21 | 2.91 | 3.15 |
| 1280×720 gray | 7 | 22.9 | 12.2 | 6.87 | 4.65 | 5.84 | 22.7 | 12.4 | 7.03 | 6.87 | 6.32 |
| 1280×720 gray | 15 | 99.4 | 52.2 | 27.5 | 16.0 | 19.7 | 100.9 | 51.8 | 27.6 | 17.9 | 20.1 |
| 512×512 RGBA | 3 | 6.50 | 4.14 | 2.71 | 2.26 | 2.42 | 6.98 | 4.66 | 3.24 | 2.77 | 3.20 |
| 512×512 RGBA | 7 | 30.5 | 15.8 | 9.09 | 6.18 | 6.70 | 30.3 | 16.2 | 9.22 | 7.71 | 7.97 |
| 512×512 RGBA | 15 | 119.2 | 60.9 | 32.5 | 27.4 | 38.4 | 118.1 | 60.3 | 31.4 | 28.8 | 25.5 |
| 1920×1080 gray | 3 | 14.9 | 8.22 | 4.77 | 3.23 | 3.91 | 16.1 | 9.85 | 5.11 | 4.94 | 4.72 |
| 1920×1080 gray | 7 | 51.7 | 26.7 | 14.2 | 9.53 | 12.8 | 52.5 | 27.6 | 15.2 | 13.9 | 13.3 |
| 1920×1080 gray | 15 | 313.6 | 176.8 | 96.9 | 52.5 | 41.7 | 285.7 | 211.3 | 138.1 | 66.9 | 67.9 |
| 1280×720 RGB | 3 | 18.0 | 14.0 | 8.72 | 5.57 | 5.05 | 17.7 | 15.9 | 9.11 | 6.92 | 5.79 |
| 1280×720 RGB | 7 | 79.0 | 41.1 | 21.7 | 12.3 | 16.8 | 81.0 | 40.8 | 21.6 | 15.8 | 17.1 |
| 1280×720 RGB | 15 | 307.4 | 158.6 | 83.2 | 56.2 | 60.6 | 307.9 | 157.4 | 90.1 | 84.6 | 68.7 |
| 1920×1080 RGB | 3 | 38.8 | 20.0 | 10.9 | 7.46 | 9.76 | 39.0 | 20.3 | 11.0 | 8.72 | 10.1 |
| 1920×1080 RGB | 7 | 176.3 | 89.5 | 45.8 | 26.3 | 31.8 | 177.4 | 88.9 | 45.9 | 37.1 | 33.4 |
| 1920×1080 RGB | 15 | 684.8 | 343.5 | 174.8 | 110.2 | 111.5 | 682.8 | 346.0 | 176.1 | 118.2 | 112.8 |
| 3840×2160 gray | 3 | 57.8 | 29.7 | 15.5 | 9.73 | 12.5 | 57.5 | 29.3 | 16.1 | 11.1 | 13.7 |
| 3840×2160 gray | 7 | 203.7 | 103.0 | 52.8 | 31.7 | 38.7 | 203.2 | 103.4 | 53.0 | 34.2 | 39.1 |
| 3840×2160 gray | 15 | 926.3 | 472.8 | 240.9 | 152.8 | 147.8 | 915.2 | 458.3 | 234.3 | 152.8 | 155.6 |
| 3840×2160 RGB | 3 | 156.3 | 78.9 | 40.6 | 33.9 | 31.4 | 156.2 | 79.5 | 41.8 | 41.7 | 30.1 |
| 3840×2160 RGB | 7 | 700.4 | 354.9 | 179.5 | 136.7 | 122.9 | 705.5 | 365.4 | 215.0 | 135.4 | 119.1 |
| 3840×2160 RGB | 15 | 2,713 | 1,376 | 703.1 | 407.2 | 396.4 | 2,748 | 1,380 | 711.5 | 505.3 | 399.8 |

*Table 16. Average OpenMP time in ms with the other schedules: D = dynamic, S = static.*
