// openmp/main.cpp - OpenMP version of the parallel low pass filter (box blur).
//
// Usage:  lpf_openmp <input image> <output.png> <odd kernel size> <threads> [schedule]
//         schedule is optional: static (default), dynamic or guided.
//
// The whole image sits in shared memory, so every thread can read any row.
// The only thing to decide is which rows each thread blurs. We hand out
// chunks of rows with "#pragma omp parallel for" and let OpenMP's scheduler
// give each thread a chunk. Each chunk is one blur_rows() call on a range of
// rows of the *whole* image, so the rows just above and below a chunk are
// real pixels and the edges come out right with no extra work.
//
// Threads write to different output rows and only read the input, so there is
// nothing to lock.
#include <omp.h>

#include <cstddef>
#include <cstdio>
#include <cstring>
#include <string>

#include "args.h"
#include "blur.h"
#include "image_io.h"
#include "timer.h"

int main(int argc, char** argv) {
    // ---- Arguments -----------------------------------------------------
    int k = 0;
    int threads = 0;
    if (argc < 5 || argc > 6 ||
        !parse_positive_int(argv[3], k) || !valid_kernel_size(k) ||
        !parse_positive_int(argv[4], threads)) {
        std::fprintf(stderr,
                     "usage: %s <input> <output> <odd kernel size> <threads> [schedule]\n"
                     "       schedule: static (default), dynamic or guided\n",
                     argv[0]);
        return 1;
    }

    // Optional 5th argument picks the OpenMP schedule so M5 can compare them.
    const char* schedule = (argc == 6) ? argv[5] : "static";
    if (std::strcmp(schedule, "static") != 0 &&
        std::strcmp(schedule, "dynamic") != 0 &&
        std::strcmp(schedule, "guided") != 0) {
        std::fprintf(stderr, "error: schedule must be static, dynamic or guided\n");
        return 1;
    }

    // ---- Load the image ------------------------------------------------
    Image in;
    std::string err;
    if (!load_image(argv[1], in, err)) {
        std::fprintf(stderr, "%s\n", err.c_str());
        return 1;
    }
    Image out = in;  // same size and channels; every pixel gets overwritten

    const int width = in.width;
    const int height = in.height;
    const int channels = in.channels;
    const std::size_t row_bytes = in.row_bytes();

    omp_set_num_threads(threads);

    // We blur the image in chunks of CHUNK rows. One blur_rows() call per
    // chunk, not per row, because each call allocates a small array of row
    // pointers. 16 rows is a good balance: enough work to amortise that cost,
    // small enough that dynamic/guided can still balance uneven threads.
    const int CHUNK = 16;

    // ---- Blur (timed) --------------------------------------------------
    Timer t;

    // The loop runs over chunk starts: 0, CHUNK, 2*CHUNK, ... Each iteration
    // blurs rows [a, b) of the whole image. Choosing the schedule at runtime
    // needs three near-identical loops; the body is the same in all of them.
#define BLUR_CHUNK                                                             \
    for (int a = 0; a < height; a += CHUNK) {                                  \
        int b = a + CHUNK;                                                     \
        if (b > height) b = height;                                            \
        blur_rows(in.data.data(), width, height, channels, k, a, b,            \
                  out.data.data() + static_cast<std::size_t>(a) * row_bytes);  \
    }

    if (std::strcmp(schedule, "static") == 0) {
#pragma omp parallel for schedule(static)
        BLUR_CHUNK
    } else if (std::strcmp(schedule, "dynamic") == 0) {
#pragma omp parallel for schedule(dynamic)
        BLUR_CHUNK
    } else {  // guided
#pragma omp parallel for schedule(guided)
        BLUR_CHUNK
    }
#undef BLUR_CHUNK

    double ms = t.elapsed_ms();

    // ---- Save and report ----------------------------------------------
    if (!save_png(argv[2], out, err)) {
        std::fprintf(stderr, "%s\n", err.c_str());
        return 1;
    }

    std::printf("time_ms %.3f\n", ms);
    return 0;
}
