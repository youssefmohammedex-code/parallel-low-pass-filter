// test_blur.cpp - unit tests for the shared blur in common/blur.cpp.
//
// Run by CI on every pull request (ctest). Exit code 0 = all passed.
#include "blur.h"
#include "image_io.h"

#include <algorithm>
#include <cstdio>
#include <random>
#include <string>
#include <vector>

static int failures = 0;

static void check(bool ok, const char* what) {
    std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++failures;
}

// Blurs a whole image in one call, as the sequential version does.
static std::vector<unsigned char> blur_whole(const std::vector<unsigned char>& img, int w, int h, int c, int k) {
    std::vector<unsigned char> out(img.size());
    blur_rows(img.data(), w, h, c, k, 0, h, out.data());
    return out;
}

// 3x3 gray image with values 0..8, worked out by hand.
static void test_hand_example() {
    const std::vector<unsigned char> img = {0, 1, 2,
                                            3, 4, 5,
                                            6, 7, 8};
    auto out = blur_whole(img, 3, 3, 1, 3);
    // Centre: (0+1+...+8) / 9 = 36 / 9 = 4.
    check(out[4] == 4, "hand example: centre pixel is 4");
    // Top-left corner with replication, the window is
    //   0 0 1
    //   0 0 1
    //   3 3 4   -> sum 12, 12 / 9 = 1.33 -> 1
    check(out[0] == 1, "hand example: corner pixel uses border replication (1)");
    // Bottom-right corner: window 4 5 5 / 7 8 8 / 7 8 8 = 60, 60 / 9 = 6.67 -> 7
    check(out[8] == 7, "hand example: corner rounds to nearest (7, not 6)");
}

// A single bright pixel: 5 / 9 = 0.56 must round up to 1, not down to 0.
static void test_rounding() {
    std::vector<unsigned char> img(5 * 5, 0);
    img[2 * 5 + 2] = 5;
    auto out = blur_whole(img, 5, 5, 1, 3);
    check(out[2 * 5 + 2] == 1, "rounding: 5/9 rounds to 1");
    check(out[0] == 0, "rounding: pixels out of reach stay 0");
}

// k = 1 is a 1x1 kernel: the image must come back unchanged.
static void test_identity(const std::vector<unsigned char>& img, int w, int h, int c) {
    check(blur_whole(img, w, h, c, 1) == img, "k = 1 returns the image unchanged");
}

// A flat image must stay flat for any k, even k wider than the image.
static void test_constant() {
    bool ok = true;
    for (int k : {3, 5, 9, 15}) {
        std::vector<unsigned char> img(6 * 4 * 3, 200);
        ok = ok && blur_whole(img, 6, 4, 3, k) == img;
    }
    check(ok, "flat image stays flat for k = 3, 5, 9, 15 (incl. k wider than the image)");
}

// The property the MPI version depends on: split the rows into P blocks the
// way MPI_Scatterv would, give each block halo_rows(k) real rows from its
// neighbours, blur each block on its own, and the result must be exactly the
// same as blurring the whole image.
static void test_split_matches_whole() {
    std::mt19937 rng(2026);
    std::uniform_int_distribution<int> byte(0, 255);
    bool ok = true;
    int cases = 0;
    for (int c : {1, 3, 4}) {
        const int w = 37, h = 29;
        std::vector<unsigned char> img(static_cast<size_t>(w) * h * c);
        for (auto& v : img) v = static_cast<unsigned char>(byte(rng));
        if (c == 3) test_identity(img, w, h, c);

        for (int k : {3, 5, 7, 9}) {
            const auto whole = blur_whole(img, w, h, c, k);
            const int r = halo_rows(k);
            const int stride = w * c;
            for (int P = 1; P <= 6; ++P) {
                std::vector<unsigned char> joined(img.size());
                int start = 0;
                for (int p = 0; p < P; ++p) {
                    // First (h % P) blocks get one extra row.
                    const int rows = h / P + (p < h % P ? 1 : 0);
                    // Halo: up to r rows above and below, only where a neighbour exists.
                    const int top = std::min(r, start);
                    const int bottom = std::min(r, h - (start + rows));
                    const int buf_rows = top + rows + bottom;
                    std::vector<unsigned char> buf(img.begin() + static_cast<long>(start - top) * stride,
                                                   img.begin() + static_cast<long>(start - top + buf_rows) * stride);
                    blur_rows(buf.data(), w, buf_rows, c, k, top, top + rows,
                              joined.data() + static_cast<long>(start) * stride);
                    start += rows;
                }
                ok = ok && joined == whole;
                ++cases;
            }
        }
    }
    char msg[160];
    std::snprintf(msg, sizeof msg, "blurring in 1-6 blocks with halo rows equals blurring whole (%d cases, 1/3/4 channels, k = 3-9)", cases);
    check(ok, msg);
}

// Saving as PNG and loading back must give the same size, channels and bytes.
static void test_png_round_trip() {
    bool ok = true;
    for (int c : {1, 3, 4}) {
        Image img;
        img.width = 13;
        img.height = 7;
        img.channels = c;
        img.data.resize(img.row_bytes() * img.height);
        for (size_t i = 0; i < img.data.size(); ++i) img.data[i] = static_cast<unsigned char>(i * 37 % 256);
        std::string err;
        Image back;
        const std::string path = "round_trip_" + std::to_string(c) + ".png";
        ok = ok && save_png(path, img, err) && load_image(path, back, err);
        ok = ok && back.width == img.width && back.height == img.height && back.channels == c && back.data == img.data;
        if (!err.empty()) std::printf("      %s\n", err.c_str());
        std::remove(path.c_str());
    }
    std::string err;
    Image missing;
    ok = ok && !load_image("does_not_exist.png", missing, err) && !err.empty();
    check(ok, "PNG save + load keeps every byte (1, 3, 4 channels); missing file reports an error");
}

int main() {
    test_png_round_trip();
    check(valid_kernel_size(3) && valid_kernel_size(1) && valid_kernel_size(15), "odd kernel sizes are valid");
    check(!valid_kernel_size(0) && !valid_kernel_size(4) && !valid_kernel_size(-3), "even, zero and negative sizes are rejected");
    check(halo_rows(3) == 1 && halo_rows(7) == 3, "halo rows = k / 2");
    test_hand_example();
    test_rounding();
    test_constant();
    test_split_matches_whole();
    std::printf("\n%s\n", failures == 0 ? "All tests passed." : "Some tests FAILED.");
    return failures == 0 ? 0 : 1;
}
