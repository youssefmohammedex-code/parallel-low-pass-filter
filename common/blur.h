// blur.h - the low pass (box blur) filter shared by all three versions.
//
// The kernel is k x k with every value 1/k^2, so each output pixel is the
// average of the k x k pixels around it. k must be odd (3, 5, 7, ...) so the
// kernel has a centre pixel. r = k / 2 is the "radius": how many pixels the
// kernel reaches on each side of the centre.
//
// Choices every version gets automatically by calling blur_rows:
//   * Borders: replication. A pixel outside the image takes the value of the
//     nearest edge pixel.
//   * Arithmetic: the k*k values are summed as whole numbers and divided once,
//     rounding to the nearest value. No floating point, so the result is exact
//     and identical no matter how the work is split between threads/processes.
#pragma once

// True if k is a usable kernel size: odd and at least 1.
bool valid_kernel_size(int k);

// Number of rows a block needs from each neighbour for a k x k kernel (= k / 2).
// The MPI version sends this many "halo" rows above and below each block.
int halo_rows(int k);

// Blurs some rows of a buffer of image rows.
//
//   in        : `in_rows` rows of `width * channels` bytes each.
//   row_begin,
//   row_end   : which rows of `in` to compute: row_begin <= y < row_end.
//   out       : receives (row_end - row_begin) rows; out row 0 is in row row_begin.
//
// Rows outside the buffer are treated as copies of the buffer's first/last row
// (replication). This gives the right answer in both cases that matter:
//   * The buffer is the whole image (sequential, OpenMP): rows outside it
//     really are outside the image, so replication is correct.
//   * The buffer is one MPI block plus its halo rows: the halo rows hold the
//     neighbours' real pixels, so no replication happens inside the image.
//     Only the first block (no rows above) and the last block (no rows below)
//     replicate, which is exactly the real image top and bottom.
// So an MPI block must carry halo_rows(k) real rows on each side that has a
// neighbour, or the pixels next to the block edge will come out wrong.
//
// Columns are never split, so the left and right edges are always real image
// edges and are always replicated.
//
// Examples (w = width, h = height, c = channels):
//
//   Whole image (sequential):
//       blur_rows(in, w, h, c, k, 0, h, out);
//
//   Rows [a, b) of the whole image (one OpenMP thread's share):
//       blur_rows(in, w, h, c, k, a, b, out + (size_t)a * w * c);
//     `in` is still the whole image, so the rows above a and below b are
//     available and nothing extra is needed. Note the output pointer is moved
//     to row a, because out row 0 is in row row_begin.
//
//   One MPI block of `rows` rows with `top` halo rows above and `bottom` below:
//       buffer holds top + rows + bottom rows
//       blur_rows(buffer, w, top + rows + bottom, c, k, top, top + rows, my_out);
//     my_out receives exactly `rows` rows, ready for MPI_Gatherv.
//     top    = (first block) ? 0 : halo_rows(k)
//     bottom = (last block)  ? 0 : halo_rows(k)
//
// It is safe to call from many threads at once, as long as each call writes a
// different part of `out`. It only reads `in` and keeps no shared state.
// Call it once per thread on a range of rows rather than once per row: each
// call allocates a small array of k row pointers.
void blur_rows(const unsigned char* in, int width, int in_rows, int channels, int k,
               int row_begin, int row_end, unsigned char* out);
