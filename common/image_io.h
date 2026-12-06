// image_io.h - reading and writing images.
//
// Pixels are kept in one flat array, row by row, with the channels of each
// pixel side by side. For an RGB image the bytes are:
//     row 0: R G B R G B ...   (width * channels bytes)
//     row 1: R G B R G B ...
// so the pixel at (x, y), channel c is   data[(y * width + x) * channels + c].
//
// Images keep the channel count they have on disk: 1 (gray), 2 (gray + alpha),
// 3 (RGB) or 4 (RGBA). Nothing is converted, so a gray image costs a third of
// the work of a colour one.
//
// Typical use (every version starts and ends like this):
//
//     Image in;
//     std::string err;
//     if (!load_image(argv[1], in, err)) { std::fprintf(stderr, "%s\n", err.c_str()); return 1; }
//
//     Image out = in;                 // same width, height, channels; pixels get overwritten
//     ... blur in.data.data() into out.data.data() ...
//
//     if (!save_png(argv[2], out, err)) { std::fprintf(stderr, "%s\n", err.c_str()); return 1; }
//
// Useful sizes:
//     in.row_bytes()                  bytes in one row  = width * channels
//     in.row_bytes() * in.height      bytes in the image = in.data.size()
//
// MPI note: only process 0 should call load_image / save_png. The other
// processes never touch the file; they receive their rows with MPI.
#pragma once

#include <cstddef>
#include <string>
#include <vector>

struct Image {
    int width = 0;
    int height = 0;
    int channels = 0;
    std::vector<unsigned char> data;  // width * height * channels bytes

    // Bytes in one row of pixels.
    std::size_t row_bytes() const { return static_cast<std::size_t>(width) * channels; }
};

// Loads PNG, JPG, BMP, TGA, ... into `img`.
// Returns false and fills `error` if the file can't be read.
bool load_image(const std::string& path, Image& img, std::string& error);

// Writes `img` as a PNG file (lossless, so outputs can be compared exactly).
// Returns false and fills `error` if the file can't be written.
bool save_png(const std::string& path, const Image& img, std::string& error);
