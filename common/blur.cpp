// blur.cpp - box blur with border replication and exact integer arithmetic.
//
// For each output pixel we add up the k x k input values around it and divide
// by k*k. Two details keep it fast without changing the result:
//   1. Row pointers. For each output row we look up the k input rows it needs
//      once (clamping at the buffer edges), instead of clamping per pixel.
//   2. Inner columns. Only the r columns at each side can reach outside the
//      image horizontally. All other columns run a loop with no edge checks.
#include "blur.h"

#include <algorithm>
#include <vector>

bool valid_kernel_size(int k) { return k >= 1 && k % 2 == 1; }

int halo_rows(int k) { return k / 2; }

namespace {

// Rounds sum / area to the nearest whole number (sum is never negative).
// Adding area / 2 before the integer division turns "cut off" into "round".
inline unsigned char average(int sum, int area) {
    return static_cast<unsigned char>((sum + area / 2) / area);
}

}  // namespace

void blur_rows(const unsigned char* in, int width, int in_rows, int channels, int k,
               int row_begin, int row_end, unsigned char* out) {
    const int r = k / 2;
    const int area = k * k;                 // at most 255 * area per sum: fits an int for any sensible k
    const int stride = width * channels;    // bytes per row

    // Columns [x_in_begin, x_in_end) never reach past the left/right edge.
    // If the image is narrower than the kernel the range is empty and every
    // column takes the slow, clamped path.
    const int x_in_begin = std::min(r, width);
    const int x_in_end = std::max(x_in_begin, width - r);

    std::vector<const unsigned char*> rows(k);

    for (int y = row_begin; y < row_end; ++y) {
        // The k input rows this output row needs, top to bottom.
        // std::clamp is the replication: rows past the edge reuse the edge row.
        for (int dy = -r; dy <= r; ++dy) {
            int src = std::clamp(y + dy, 0, in_rows - 1);
            rows[dy + r] = in + static_cast<long long>(src) * stride;
        }
        unsigned char* dst = out + static_cast<long long>(y - row_begin) * stride;

        // Edge columns: clamp the column too.
        auto blur_edge_column = [&](int x) {
            for (int c = 0; c < channels; ++c) {
                int sum = 0;
                for (int i = 0; i < k; ++i) {
                    for (int dx = -r; dx <= r; ++dx) {
                        int sx = std::clamp(x + dx, 0, width - 1);
                        sum += rows[i][sx * channels + c];
                    }
                }
                dst[x * channels + c] = average(sum, area);
            }
        };

        for (int x = 0; x < x_in_begin; ++x) blur_edge_column(x);

        // Inner columns: the k values of each kernel row are next to each
        // other in memory (every `channels` bytes), so this loop is simple and
        // cache friendly.
        for (int x = x_in_begin; x < x_in_end; ++x) {
            for (int c = 0; c < channels; ++c) {
                int sum = 0;
                const int first = (x - r) * channels + c;  // leftmost pixel of the window
                for (int i = 0; i < k; ++i) {
                    const unsigned char* p = rows[i] + first;
                    for (int j = 0; j < k; ++j) sum += p[j * channels];
                }
                dst[x * channels + c] = average(sum, area);
            }
        }

        for (int x = x_in_end; x < width; ++x) blur_edge_column(x);
    }
}
