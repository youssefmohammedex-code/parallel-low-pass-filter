"""Compare two 8-bit PNG outputs from the low-pass filter, including alpha."""

import argparse
import sys

import numpy as np
from PIL import Image


def read_output(path):
    with Image.open(path) as image:
        if image.format != "PNG" or image.mode not in ("L", "LA", "RGB", "RGBA"):
            raise ValueError(f"{path}: expected a grayscale, grayscale-alpha, RGB, or RGBA output PNG")
        return np.asarray(image).reshape(image.height, image.width, len(image.getbands()))


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Exit codes: 0 for identical pixels, 1 for a mismatch, 2 for an input error.",
    )
    parser.add_argument("reference", help="Sequential output PNG")
    parser.add_argument("candidate", help="OpenMP or MPI output PNG")
    args = parser.parse_args()

    try:
        reference = read_output(args.reference)
        candidate = read_output(args.candidate)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2

    if reference.shape != candidate.shape:
        print(f"Image layouts differ (height, width, channels): {reference.shape} vs {candidate.shape}")
        return 1

    changed = np.any(reference != candidate, axis=2)
    count = np.count_nonzero(changed)
    print(f"Differing pixels: {count} of {changed.size}")
    return int(count != 0)


if __name__ == "__main__":
    sys.exit(main())
