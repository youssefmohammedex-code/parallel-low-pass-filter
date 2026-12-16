"""Reads benchmarks/results/summary.csv and answers the questions the charts and the report ask.

Shared by make_excel.py, make_charts.py and report/make_report.py, so all three use
the same numbers and the same choices (which image, which schedule, which worker count).
"""
import csv
import os

VERSIONS = ("sequential", "openmp", "mpi")
LABEL = {"sequential": "Sequential", "openmp": "OpenMP", "mpi": "MPI"}


def _num(v, cast=float):
    try:
        return cast(v)
    except (TypeError, ValueError):
        return None


class Results:
    def __init__(self, results_dir="benchmarks/results", image=None, schedule=None, fixed_workers=8):
        self.dir = results_dir
        path = os.path.join(results_dir, "summary.csv")
        if not os.path.isfile(path):
            raise SystemExit(f"{path} not found. Run benchmarks/run_benchmarks.py first.")
        with open(path, newline="") as f:
            self.rows = list(csv.DictReader(f))
        for r in self.rows:
            for key in ("width", "height", "channels", "pixels", "k", "workers", "runs", "pixels_differ"):
                r[key] = _num(r.get(key), int)
            for key in ("mean_ms", "min_ms", "max_ms", "std_ms", "speedup", "efficiency",
                        "scatter_ms", "halo_ms", "blur_ms", "gather_ms"):
                r[key] = _num(r.get(key))
        self.ok = [r for r in self.rows if r["status"] == "ok"]

        self.kernels = sorted({r["k"] for r in self.ok})
        self.threads = sorted({r["workers"] for r in self.ok if r["version"] == "openmp"})
        self.procs = sorted({r["workers"] for r in self.ok if r["version"] == "mpi"})
        self.workers = sorted(set(self.threads) | set(self.procs))
        self.schedules = sorted({r["schedule"] for r in self.ok if r["version"] == "openmp"})

        # Images, smallest work first. Name -> (width, height, channels)
        seen = {}
        for r in self.rows:
            seen.setdefault(r["image"], (r["width"], r["height"], r["channels"]))
        self.images = sorted(seen, key=lambda n: seen[n][0] * seen[n][1] * seen[n][2])
        self.image_info = seen

        # The image used for the main scaling charts: the one with the most work
        # (largest width x height x channels) unless one is named.
        self.main_image = image or (self.images[-1] if self.images else None)

        # OpenMP schedule used when comparing against MPI. Guided is what M3 recommends;
        # fall back to whatever was measured.
        if schedule:
            self.schedule = schedule
        elif "guided" in self.schedules:
            self.schedule = "guided"
        elif "static" in self.schedules:
            self.schedule = "static"
        else:
            self.schedule = self.schedules[0] if self.schedules else ""

        # Fixed worker count for the kernel-size and image-size comparisons.
        common = [w for w in self.workers if w in self.threads and w in self.procs]
        self.fixed = fixed_workers if fixed_workers in common else (max(common) if common else None)

        self.machine = ""
        mpath = os.path.join(results_dir, "machine.txt")
        if os.path.isfile(mpath):
            with open(mpath, encoding="utf-8") as f:
                self.machine = f.read().strip()

    # ---- lookups ---------------------------------------------------------
    def get(self, image, k, version, workers=1, schedule=None):
        """The summary row for one setting, or None if it wasn't measured or failed."""
        if version == "openmp" and schedule is None:
            schedule = self.schedule
        for r in self.ok:
            if (r["image"] == image and r["k"] == k and r["version"] == version
                    and (version == "sequential" or r["workers"] == workers)
                    and (version != "openmp" or r["schedule"] == schedule)):
                return r
        return None

    def time(self, image, k, version, workers=1, schedule=None):
        r = self.get(image, k, version, workers, schedule)
        return r["mean_ms"] if r else None

    def speedup(self, image, k, version, workers, schedule=None):
        s = self.time(image, k, "sequential")
        t = self.time(image, k, version, workers, schedule)
        return s / t if s and t else None

    def efficiency(self, image, k, version, workers, schedule=None):
        sp = self.speedup(image, k, version, workers, schedule)
        return sp / workers if sp else None

    def best_speedup(self, image, k, version):
        """(speedup, workers) of the best worker count."""
        best = (None, None)
        for w in (self.threads if version == "openmp" else self.procs):
            sp = self.speedup(image, k, version, w)
            if sp and (best[0] is None or sp > best[0]):
                best = (sp, w)
        return best

    def failures(self):
        return [r for r in self.rows if r["status"] != "ok"]

    def wrong_outputs(self):
        return [r for r in self.rows if str(r["status"]).startswith("wrong")]

    def image_label(self, name):
        w, h, c = self.image_info[name]
        kind = {1: "gray", 2: "gray+alpha", 3: "RGB", 4: "RGBA"}.get(c, f"{c} ch")
        return f"{w}×{h} {kind}"
