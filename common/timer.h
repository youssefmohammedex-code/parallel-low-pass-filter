// timer.h - wall-clock timing used the same way by every version.
//
// Time only the filtering and data movement, never reading or writing the
// image file:
//     Timer t;
//     ... work ...
//     double ms = t.elapsed_ms();
// (The MPI version may use MPI_Wtime instead; it measures the same thing.)
#pragma once

#include <chrono>

class Timer {
public:
    Timer() : start_(std::chrono::steady_clock::now()) {}

    void restart() { start_ = std::chrono::steady_clock::now(); }

    double elapsed_ms() const {
        return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start_).count();
    }

private:
    std::chrono::steady_clock::time_point start_;
};
