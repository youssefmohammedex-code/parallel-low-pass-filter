# Review of the MPI version (mpi/main.cpp) — by Member 3

Per the review rotation (M3 reviews M4, M4 reviews M3). I read `mpi/main.cpp`
against `common/blur.h`/`blur.cpp` and the `test_split_matches_whole` unit test.

**Verdict: approve.** The code is correct, well commented, and handles the edge
cases. The notes below are things I checked and a few small suggestions, none
blocking.

## What I checked and found correct

1. **Argument handling is collective-safe.** Every rank parses `argv` and
   reaches the same verdict, so on a bad kernel size they all call `finish(1)`
   together. No rank is left hanging. The usage message prints on rank 0 only.

2. **Load failure is broadcast, not just returned.** Rank 0 sets `info` to
   `{0,0,0}` on a failed load; every rank reads `width == 0` after the `Bcast`
   and exits via `finish(1)`. This is the classic MPI deadlock trap and it's
   handled. Good.

3. **Row split matches the shared contract.** `base = height/P`,
   `extra = height%P`, first `extra` ranks get one extra row. This is exactly
   what `test_split_matches_whole` replicates and verifies against the whole
   blur, so the pixels are guaranteed identical to sequential.

4. **Counts/displacements are in bytes, not rows.** `counts[p] = rows[p]*row_bytes`,
   `displs[p] = start[p]*row_bytes`, with `MPI_UNSIGNED_CHAR`. This is the most
   common Scatterv/Gatherv mistake and it's done right.

5. **Scatter writes into the middle of the buffer.** `mine = buf + top*row_bytes`,
   and the scatter targets `mine`, so each rank's own rows land between its
   halo regions with no overlapping reads. Matches the MPI rule about scatter
   not reading the same bytes twice.

6. **Halo exchange is correct.** I traced both `MPI_Sendrecv` calls by hand:
   - (a) first `r` rows go `up`, bottom halo arrives from `down`.
   - (b) last `r` rows go `down`, top halo arrives from `up`.
   `MPI_PROC_NULL` at the two ends makes the first/last rank's missing
   neighbour a no-op, and `top`/`bottom` are 0 there anyway, so the send/recv
   counts collapse to 0. First and last rank need no special case. Correct, and
   the tags (0 and 1) keep the two exchanges from being mismatched.

7. **The blur call is right.** `blur_rows(buf, width, buf_rows, channels, k,
   top, top+my_rows, my_out)` blurs only the owned rows; rows outside `buf` are
   replicated by `blur_rows`, which only happens at the real image top (rank 0,
   top=0) and bottom (last rank, bottom=0). Everywhere else the halos are real
   neighbour pixels, so nothing is wrongly replicated inside the image.

8. **The process limit is checked on every rank before scattering.** `P>1 &&
   base<r` catches the case where a block would be shorter than the halo it
   needs. All ranks evaluate the same condition and exit together; rank 0 prints
   a helpful message with the max usable process count. This prevents both wrong
   pixels and a hang.

9. **Timing is fair.** `MPI_Barrier` then `MPI_Wtime` from just before scatter
   to just after gather, so file I/O is excluded. The `blur` component uses
   `MPI_Reduce(MPI_MAX)` because the gather waits on the slowest rank — the
   right statistic to report.

## Minor suggestions (optional, non-blocking)

- **`base < r` vs `base <= r`?** The guard is `base < r`. With `base == r` every
  block has exactly `r` rows, which is the minimum the halo exchange needs, so
  `<` is correct. I confirmed this is intentional, just flagging it since it's
  the kind of boundary that's easy to misread. No change needed.

- **`int` byte counts.** `counts[p]` and `halo_bytes` are `int`. For a 4K RGB
  block that's ~25 MB, well within `int` range, and MPI counts are `int` by API
  anyway. Fine for this project; worth a one-line comment that a single block
  must stay under 2 GB if anyone ever reuses this for huge images.

- **`my_last_rows` when `down == MPI_PROC_NULL`.** It's set to `mine` (a valid
  pointer) and the send count is forced to 0, so nothing is read. Safe, but a
  one-word comment ("dummy pointer, count is 0") would save the next reader a
  double-take.

## Discussion prep (for me)

I can explain: why counts are in bytes, why the scatter targets the middle of
the buffer, why both Sendrecv calls are needed and what each one moves, and why
`MPI_PROC_NULL` removes the first/last-rank special cases. The property that the
whole thing is correct is pinned down by `test_split_matches_whole`, which does
the same split+halo math without MPI and checks it equals the whole-image blur.
