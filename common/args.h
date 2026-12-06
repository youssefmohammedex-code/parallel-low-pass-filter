// args.h - reading numbers from the command line safely.
#pragma once

#include <cerrno>
#include <climits>
#include <cstdlib>

// Parses a whole positive integer ("8" yes; "8x", "-2", "0", "" no).
// Returns false instead of crashing or silently returning 0 like atoi does.
inline bool parse_positive_int(const char* text, int& value) {
    if (!text || !*text) return false;
    errno = 0;
    char* end = nullptr;
    long v = std::strtol(text, &end, 10);
    if (errno != 0 || *end != '\0' || v < 1 || v > INT_MAX) return false;
    value = static_cast<int>(v);
    return true;
}
