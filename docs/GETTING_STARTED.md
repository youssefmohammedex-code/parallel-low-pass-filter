# Getting started

Everything you need to go from nothing to a merged pull request, on Windows with Visual Studio.
Do parts 1–3 once. Part 4 is the routine for every piece of work.

Contents:

1. [Install the tools](#1-install-the-tools)
2. [Get the code](#2-get-the-code)
3. [Open, build and test in Visual Studio](#3-open-build-and-test-in-visual-studio)
4. [Doing your task: branch, commit, pull request](#4-doing-your-task-branch-commit-pull-request)
5. [Running the programs](#5-running-the-programs)
6. [When CI fails](#6-when-ci-fails)
7. [Keeping your branch up to date](#7-keeping-your-branch-up-to-date)
8. [Command line instead of Visual Studio](#8-command-line-instead-of-visual-studio)
9. [Problems and fixes](#9-problems-and-fixes)

---

## 1. Install the tools

| What | Where | Notes |
|---|---|---|
| **Visual Studio Community** (2022 or 2026) | visualstudio.microsoft.com | In the installer, tick the **"Desktop development with C++"** workload. It includes the compiler, CMake and OpenMP. |
| **MS-MPI runtime** `msmpisetup.exe` | Microsoft's "Microsoft MPI" download page | Gives you `mpiexec`. Everyone needs it to run the MPI version. |
| **MS-MPI SDK** `msmpisdk.msi` | Same page | Gives you `mpi.h` and the libraries. Needed to *build* the MPI version. Install both files. |
| **Git** | git-scm.com | Visual Studio also has Git built in, but the standalone one is handy for the terminal. |
| **Python 3** + `pip install numpy pillow` | python.org | For running the program tests locally (`tests/run_tests.py`). To rerun the benchmarks or rebuild the report, also `pip install openpyxl matplotlib python-docx` (see the README). |

Check MS-MPI after installing: open a **new** terminal and run `mpiexec -help`. If it says "not recognized",
sign out and back in, or restart, so Windows picks up the new path.

---

## 2. Get the code

You need to have accepted the GitHub invitation to the repository first (check your email).

**In Visual Studio:** on the start window choose **Clone a repository**, paste

```
https://github.com/youssefmohammedex-code/parallel-low-pass-filter
```

pick a folder **without** OneDrive in its path (OneDrive can lock build files), then **Clone**.

**Or in a terminal:**

```
git clone https://github.com/youssefmohammedex-code/parallel-low-pass-filter
```

---

## 3. Open, build and test in Visual Studio

1. **File → Open → Folder** and choose the project folder. (It's a CMake project, so there's no `.sln` file.
   Visual Studio reads `CMakeLists.txt` and sets everything up. Wait for "CMake generation finished" in
   the Output window.)
2. **Build → Build All** (Ctrl+Shift+B). It should end with "Build All succeeded".
3. **Test → Test Explorer → Run All.** `test_blur` should turn green. These are the unit tests of the shared code.
4. **Add a Release configuration** (needed for timing, since Debug runs 5–10× slower):
   click the **x64-Debug** dropdown at the top → **Manage Configurations** → **+** → **x64-Release** →
   save (Ctrl+S). Switch between them with the same dropdown.

Programs are built to `out\build\x64-Debug\bin\` or `out\build\x64-Release\bin\`.
The `out/` folder is ignored by git, so it never gets committed.

A folder with no `.cpp` files yet (for example `openmp/` before M3 starts) is simply skipped.
The build still works.

---

## 4. Doing your task: branch, commit, pull request

`main` is protected: nobody can push to it directly. All work goes through a **branch** and a **pull request (PR)**,
and a PR can only be merged when CI (the automatic build and tests) passes.

### a. Start from an up-to-date `main`

At the bottom right of Visual Studio, click the branch name. Make sure you're on **main**, then use
**Git → Pull** (or the ↓ arrow in the Git Changes tab).

### b. Create your branch

Click the branch name at the bottom right → **New Branch**. Name it after your task:
`m2-sequential`, `m3-openmp`, `m5-benchmarks`, `m1-...`. Keep **Checkout branch** ticked → **Create**.
The bottom bar now shows your branch.

### c. Add your code

- Your code goes in your folder: `sequential/`, `openmp/` or `mpi/`.
  Right-click the folder in Solution Explorer → **Add → New File** → for example `main.cpp`.
- Delete the empty `.gitkeep` file in that folder. It only existed so git would keep the empty folder.
- **Project → Delete Cache and Reconfigure.** CMake only notices *new* files after reconfiguring.
  Your program (`lpf_sequential.exe`, `lpf_openmp.exe`) then appears in the target dropdown at the top.
- Follow your section of [SHARED_CODE_GUIDE.md](SHARED_CODE_GUIDE.md). `mpi/main.cpp` is a finished,
  commented example of a version using the shared code.
- **Bonus: the kernel size k must be dynamic.** Read it from the command line and pass it to `blur_rows`.
  Never hard-code 3 or 1/9. See
  [the bonus section of the guide](SHARED_CODE_GUIDE.md#the-bonus-dynamic-kernel-size).

### d. Commit and push

Open the **Git Changes** tab (next to Solution Explorer):

1. Check the list of changed files. Only your files should be there.
2. Write a short message saying what you did, for example "Add sequential version".
3. **Commit All**, then **Push** (↑ arrow). The first push of a new branch creates it on GitHub.

Commit small steps often. Pushing is your backup.

### e. Open a pull request

After pushing, open the repository on GitHub. A yellow bar offers **Compare & pull request**.
(Or go to **Pull requests → New pull request**, base `main`, compare your branch.)

- Title: what it is ("Sequential version"). Description: what you did and how you tested it.
- **Create pull request.** CI starts automatically (the `build-and-test` check, about 30 seconds).
- Tell your review partner. They read the code and ask questions in the PR (see the team rules in the README).

### f. Merge

When the check is green, click **Merge pull request** → **Confirm**, then **Delete branch**.
Back in Visual Studio, switch to `main` and pull, so you have the merged code.

---

## 5. Running the programs

The green ▶ button runs a program **once, as a single process**. It's fine for the sequential and
OpenMP versions. Set the arguments with: target dropdown → your program → **Debug → Debug and Launch
Settings for ...**, then add `"args": [ "images\\input\\test.png", "images\\output\\out.png", "3" ]`.

For anything else, use Visual Studio's terminal: **View → Terminal** (it's a Developer PowerShell,
already in the project folder). Use the Release build for timing:

```
out\build\x64-Release\bin\lpf_sequential.exe images\input\photo.png images\output\seq.png 7
out\build\x64-Release\bin\lpf_openmp.exe     images\input\photo.png images\output\omp.png 7 8
mpiexec -n 4 out\build\x64-Release\bin\lpf_mpi.exe images\input\photo.png images\output\mpi.png 7
```

Each prints `time_ms <number>` (the filtering time only). MPI also prints a `breakdown_ms` line.
`images/output/` is ignored by git, so results there never get committed.

The last number is the kernel size k (the bonus). Change it to see the blur get stronger and slower:

```
out\build\x64-Release\bin\lpf_sequential.exe images\input\photo.png images\output\k3.png  3
out\build\x64-Release\bin\lpf_sequential.exe images\input\photo.png images\output\k15.png 15
```

k must be odd. An even k like 4 is rejected with the usage message.

### Run the same tests as CI, on your machine

```
python tests\run_tests.py --bin-dir out\build\x64-Release\bin
```

It creates test images, runs every program you've built (OpenMP with 1–8 threads, MPI with 1–4 processes,
kernel sizes 3, 5, 7), and checks the outputs against the sequential version pixel by pixel.
Run it before pushing, and you'll know CI will pass. To test more kernel sizes for the bonus, add
`--kernels 1,3,5,7,15`.

---

## 6. When CI fails

On the PR page, the check shows a red ✗. Click **Details** to see the log.

| Failing step | What it means | What to do |
|---|---|---|
| **Build** | The code doesn't compile on Linux (GCC). | Read the first `error:` line. Usual causes: a Windows-only header or function, a missing `#include` that Visual Studio added for you. |
| **Unit tests (shared blur)** | Someone changed `common/` and broke the blur. | Run Test Explorer locally and fix it. |
| **Program tests** | Your program crashed, printed an error, or its output differs from the sequential one. | The log names the image, k and thread/process count, e.g. `FAIL openmp ... threads=3: 214 pixels differ`. Run `tests/run_tests.py` locally to reproduce it. |

Fix it on the same branch, commit and push. The PR updates and CI runs again by itself.
**Don't open a new PR.**

---

## 7. Keeping your branch up to date

If `main` changes while you're working (someone merged their PR) and you need those changes,
or GitHub says your PR "has conflicts":

1. Commit your current work.
2. **Git → Manage Branches**, right-click **main** → **Merge 'main' into '<your branch>'**.
   (Terminal: `git fetch` then `git merge origin/main`.)
3. If there are conflicts, Visual Studio lists the files. Open each one, choose which lines to keep, then commit.
4. Push.

Never use force push. It's blocked on `main` anyway, and on your own branch it can erase work.

---

## 8. Command line instead of Visual Studio

In a **Developer PowerShell for VS** (Start menu), in the project folder:

```
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
python tests\run_tests.py --bin-dir build\bin
```

Here the programs end up in `build\bin\Release\`. `build/` is also ignored by git.

---

## 9. Problems and fixes

| Problem | Fix |
|---|---|
| `mpiexec` is not recognized | Install the MS-MPI **runtime**, then open a new terminal (or restart). |
| CMake says it can't find MPI | Install the MS-MPI **SDK** (`msmpisdk.msi`), then **Project → Delete Cache and Reconfigure**. |
| My new `.cpp` isn't built | **Project → Delete Cache and Reconfigure**. |
| `cmake` is not recognized | Use **View → Terminal** inside Visual Studio, or "Developer PowerShell for VS" from the Start menu, not a plain PowerShell. |
| Times look very slow | You're on x64-Debug. Switch to **x64-Release**. |
| MPI hangs and never finishes | One process stopped early while the others wait in a collective call. Every rank must reach the same `MPI_*` calls. Press Ctrl+C, then see section 6 of the shared code guide. |
| Push rejected for `main` | You're on `main`. Create a branch (part 4b); your commits come with you. |
| Files from `out/` or `.vs/` show up in Git Changes | They shouldn't: they're in `.gitignore`. Make sure you opened the project folder itself, not a folder above it. |
