// image_io.cpp - thin wrapper around the stb single-file libraries.
//
// stb_image and stb_image_write are "header-only": the header holds the whole
// library, and exactly one .cpp file in the program must define the
// *_IMPLEMENTATION macro before including it. This is that file.
#define STB_IMAGE_IMPLEMENTATION
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "third_party/stb_image.h"
#include "third_party/stb_image_write.h"

#include "image_io.h"

#include <cstring>

bool load_image(const std::string& path, Image& img, std::string& error) {
    int w = 0, h = 0, c = 0;
    // Last argument 0 = keep the file's own channel count.
    unsigned char* pixels = stbi_load(path.c_str(), &w, &h, &c, 0);
    if (!pixels) {
        error = "cannot read '" + path + "': " + stbi_failure_reason();
        return false;
    }
    img.width = w;
    img.height = h;
    img.channels = c;
    img.data.assign(pixels, pixels + static_cast<std::size_t>(w) * h * c);
    stbi_image_free(pixels);  // stb allocated it with malloc; we keep our own copy
    return true;
}

bool save_png(const std::string& path, const Image& img, std::string& error) {
    if (img.width <= 0 || img.height <= 0 || img.data.size() != img.row_bytes() * img.height) {
        error = "cannot write '" + path + "': image is empty or its size is inconsistent";
        return false;
    }
    // stride = bytes per row; our rows are packed with no padding.
    int ok = stbi_write_png(path.c_str(), img.width, img.height, img.channels,
                            img.data.data(), static_cast<int>(img.row_bytes()));
    if (!ok) {
        error = "cannot write '" + path + "'";
        return false;
    }
    return true;
}
