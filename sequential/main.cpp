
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

    if (!load_image(argv[1], in, err)) {
        std::fprintf(stderr, "%s\n", err.c_str());
        return 1;
    }

    Image out = in;

    Timer t;

    blur_rows(in.data.data(), in.width, in.height, in.channels,
              k, 0, in.height, out.data.data());

    double ms = t.elapsed_ms();

    if (!save_png(argv[2], out, err)) {
        std::fprintf(stderr, "%s\n", err.c_str());
        return 1;
    }

    std::printf("time_ms %.3f\n", ms);

    return 0;
}
