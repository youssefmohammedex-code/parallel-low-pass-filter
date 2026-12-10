// mpi/main.cpp - MPI version of the parallel low pass filter (box blur).
//
// Usage:  mpiexec -n P lpf_mpi <input image> <output.png> <odd kernel size>
//
// How the work is split (see docs/SHARED_CODE_GUIDE.md, section 6):
//
//   1. Rank 0 loads the image and broadcasts its size to every rank.
//   2. The rows are split into P contiguous blocks; the first (height % P)
//      blocks get one extra row. Every rank computes the same table.
//   3. MPI_Scatterv sends each rank its own block of rows.
//   4. Each rank swaps r = k/2 "halo" rows with the rank above and below it,
//      so it can blur the rows at the edges of its block.
//   5. Each rank blurs its block with the shared blur_rows().
//   6. MPI_Gatherv collects the blurred blocks on rank 0, which saves the PNG.
//
// Output on success (rank 0 only):
//   time_ms <total>                                  scatter + halo + blur + gather
//   breakdown_ms scatter=.. halo=.. blur=.. gather=..  where the time went
// "blur" is the slowest rank's blur time, because everyone waits for it.
#include <mpi.h>

#include <cstddef>
#include <cstdio>
#include <string>
#include <vector>

#include "args.h"
#include "blur.h"
#include "image_io.h"

namespace {

// Stops every rank with the same exit code. Each rank must reach this on its
// own: if only one rank stopped, the others would wait forever in the next
// collective call.
int finish(int code) {
    MPI_Finalize();
    return code;
}

}  // namespace

int main(int argc, char** argv) {
    MPI_Init(&argc, &argv);
    int rank = 0, P = 1;
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &P);

    // ---- 1. Arguments --------------------------------------------------
    // Every rank gets the same argv, so every rank reaches the same verdict
    // and they can all stop together without talking to each other.
    int k = 0;
    if (argc != 4 || !parse_positive_int(argv[3], k) || !valid_kernel_size(k)) {
        if (rank == 0)
            std::fprintf(stderr, "usage: mpiexec -n P %s <input image> <output.png> <odd kernel size>\n", argv[0]);
        return finish(1);
    }
    const int r = halo_rows(k);

    // ---- 2. Rank 0 loads the image, everyone learns its size -----------
    Image img;  // the full image: only filled on rank 0
    int info[3] = {0, 0, 0};  // width, height, channels; width 0 = "load failed"
    if (rank == 0) {
        std::string err;
        if (load_image(argv[1], img, err)) {
            info[0] = img.width;
            info[1] = img.height;
            info[2] = img.channels;
        } else {
            std::fprintf(stderr, "%s\n", err.c_str());
        }
    }
    MPI_Bcast(info, 3, MPI_INT, 0, MPI_COMM_WORLD);
    const int width = info[0], height = info[1], channels = info[2];
    if (width == 0) return finish(1);  // rank 0 already printed why

    const int row_bytes = width * channels;

    // ---- 3. Split the rows into P blocks --------------------------------
    // rows[p]   rows owned by rank p
    // start[p]  first image row of rank p's block
    // counts / displs are the same in bytes, as Scatterv/Gatherv need.
    const int base = height / P, extra = height % P;
    std::vector<int> rows(P), start(P), counts(P), displs(P);
    for (int p = 0, s = 0; p < P; ++p) {
        rows[p] = base + (p < extra ? 1 : 0);
        start[p] = s;
        counts[p] = rows[p] * row_bytes;
        displs[p] = s * row_bytes;
        s += rows[p];
    }

    // A rank asks only its direct neighbours for halo rows, so every block
    // must have at least r rows. The smallest block has `base` rows.
    if (P > 1 && base < r) {
        if (rank == 0) {
            // The most processes that still give every block at least r rows.
            // If even 2 is too many, the image can only be done by 1 process.
            const int max_procs = height / r;
            std::fprintf(stderr,
                         "error: %d processes on a %d-row image gives blocks of %d row%s, but a %dx%d kernel "
                         "needs at least %d row%s per block. ",
                         P, height, base, base == 1 ? "" : "s", k, k, r, r == 1 ? "" : "s");
            if (max_procs >= 2)
                std::fprintf(stderr, "Use at most %d processes for this kernel size.\n", max_procs);
            else
                std::fprintf(stderr, "The image is too short to split for this kernel size: run it with 1 process.\n");
        }
        return finish(1);
    }

    // ---- 4. Local buffer: [top halo][my rows][bottom halo] -------------
    const int my_rows = rows[rank];
    const int top = (rank == 0) ? 0 : r;           // no rows above the image
    const int bottom = (rank == P - 1) ? 0 : r;    // no rows below the image
    const int buf_rows = top + my_rows + bottom;
    std::vector<unsigned char> buf(static_cast<std::size_t>(buf_rows) * row_bytes);
    std::vector<unsigned char> my_out(static_cast<std::size_t>(my_rows) * row_bytes);
    unsigned char* mine = buf.data() + static_cast<std::size_t>(top) * row_bytes;  // my own rows

    std::vector<unsigned char> result;  // the full blurred image, rank 0 only
    if (rank == 0) result.resize(static_cast<std::size_t>(height) * row_bytes);

    // Start everyone together so the timing doesn't include waiting for
    // rank 0 to finish loading the file.
    MPI_Barrier(MPI_COMM_WORLD);
    const double t0 = MPI_Wtime();

    // ---- 5. Scatter: each rank's rows go straight into the middle of buf
    MPI_Scatterv(rank == 0 ? img.data.data() : nullptr, counts.data(), displs.data(), MPI_UNSIGNED_CHAR,
                 mine, counts[rank], MPI_UNSIGNED_CHAR, 0, MPI_COMM_WORLD);
    const double t1 = MPI_Wtime();

    // ---- 6. Halo exchange with the neighbours ---------------------------
    // MPI_PROC_NULL makes a send/receive with "nobody" do nothing, so the
    // first and last rank need no special case.
    const int up = (rank > 0) ? rank - 1 : MPI_PROC_NULL;
    const int down = (rank < P - 1) ? rank + 1 : MPI_PROC_NULL;
    const int halo_bytes = r * row_bytes;

    // (a) my first r rows go up (they are the bottom halo of the rank above);
    //     my bottom halo arrives from the rank below.
    MPI_Sendrecv(mine, up != MPI_PROC_NULL ? halo_bytes : 0, MPI_UNSIGNED_CHAR, up, 0,
                 mine + static_cast<std::size_t>(my_rows) * row_bytes, bottom * row_bytes, MPI_UNSIGNED_CHAR, down, 0,
                 MPI_COMM_WORLD, MPI_STATUS_IGNORE);
    // (b) my last r rows go down (they are the top halo of the rank below);
    //     my top halo arrives from the rank above.
    const unsigned char* my_last_rows =
        down != MPI_PROC_NULL ? mine + static_cast<std::size_t>(my_rows - r) * row_bytes : mine;
    MPI_Sendrecv(my_last_rows, down != MPI_PROC_NULL ? halo_bytes : 0, MPI_UNSIGNED_CHAR, down, 1,
                 buf.data(), top * row_bytes, MPI_UNSIGNED_CHAR, up, 1,
                 MPI_COMM_WORLD, MPI_STATUS_IGNORE);
    const double t2 = MPI_Wtime();

    // ---- 7. Blur my rows -------------------------------------------------
    // Rows top .. top + my_rows - 1 of buf are mine. Rows outside buf are
    // replicated by blur_rows, which only happens at the real image top
    // (rank 0, top = 0) and bottom (last rank, bottom = 0).
    blur_rows(buf.data(), width, buf_rows, channels, k, top, top + my_rows, my_out.data());
    const double t3 = MPI_Wtime();

    // ---- 8. Gather the blurred blocks on rank 0 -------------------------
    MPI_Gatherv(my_out.data(), counts[rank], MPI_UNSIGNED_CHAR,
                rank == 0 ? result.data() : nullptr, counts.data(), displs.data(), MPI_UNSIGNED_CHAR,
                0, MPI_COMM_WORLD);
    const double t4 = MPI_Wtime();

    // Slowest rank's blur time: the gather can't finish before it does.
    double my_blur = t3 - t2, max_blur = 0.0;
    MPI_Reduce(&my_blur, &max_blur, 1, MPI_DOUBLE, MPI_MAX, 0, MPI_COMM_WORLD);

    // ---- 9. Rank 0 saves the result and reports the times ---------------
    int code = 0;
    if (rank == 0) {
        img.data.swap(result);  // same size and channels; now holds the blurred pixels
        std::string err;
        if (!save_png(argv[2], img, err)) {
            std::fprintf(stderr, "%s\n", err.c_str());
            code = 1;
        } else {
            std::printf("time_ms %.3f\n", (t4 - t0) * 1000.0);
            std::printf("breakdown_ms scatter=%.3f halo=%.3f blur=%.3f gather=%.3f\n",
                        (t1 - t0) * 1000.0, (t2 - t1) * 1000.0, max_blur * 1000.0, (t4 - t3) * 1000.0);
        }
    }
    return finish(code);
}
