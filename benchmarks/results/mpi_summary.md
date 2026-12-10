# MPI benchmark results

- Date: 2026-12-10 11:44
- Machine: AMD64 Family 23 Model 96 Stepping 1, AuthenticAMD, 16 logical CPUs, Windows 11
- 3 measured runs per setting after 1 warm-up; table shows the mean `time_ms`.
- Speedup = sequential mean / MPI mean. Efficiency = speedup / processes.
- "refused" = too many processes for the image height and k (each block needs k/2 rows).

## tiny_test.png (3×3, 1 channel)

| k | Sequential | MPI n=1 | MPI n=2 | MPI n=4 | MPI n=8 | MPI n=16 |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 0.0 ms | 0.0 ms (0.03×) | 0.1 ms (0.01×) | refused | refused | refused |
| 7 | 0.0 ms | 0.0 ms (0.04×) | refused | refused | refused | refused |
| 15 | 0.0 ms | 0.0 ms (0.11×) | refused | refused | refused | refused |

## small_gray.png (256×256, 1 channel)

| k | Sequential | MPI n=1 | MPI n=2 | MPI n=4 | MPI n=8 | MPI n=16 |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 0.5 ms | 0.5 ms (1.05×) | 0.5 ms (0.95×) | 0.6 ms (0.82×) | 1.4 ms (0.36×) | 3.5 ms (0.15×) |
| 7 | 1.8 ms | 1.7 ms (1.02×) | 1.3 ms (1.38×) | 1.1 ms (1.69×) | 1.7 ms (1.04×) | 3.9 ms (0.45×) |
| 15 | 8.0 ms | 7.7 ms (1.04×) | 4.4 ms (1.81×) | 2.8 ms (2.87×) | 3.3 ms (2.41×) | 4.9 ms (1.63×) |

## small_color.png (256×256, 3 channels)

| k | Sequential | MPI n=1 | MPI n=2 | MPI n=4 | MPI n=8 | MPI n=16 |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 1.3 ms | 1.3 ms (0.99×) | 1.2 ms (1.1×) | 1.0 ms (1.33×) | 1.7 ms (0.74×) | 4.2 ms (0.31×) |
| 7 | 5.4 ms | 5.3 ms (1.01×) | 3.7 ms (1.43×) | 2.3 ms (2.37×) | 2.8 ms (1.89×) | 5.2 ms (1.04×) |
| 15 | 23.4 ms | 23.5 ms (1.0×) | 12.0 ms (1.95×) | 7.7 ms (3.04×) | 7.9 ms (2.98×) | 7.9 ms (2.98×) |

## medium_gray.png (1280×720, 1 channel)

| k | Sequential | MPI n=1 | MPI n=2 | MPI n=4 | MPI n=8 | MPI n=16 |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 6.5 ms | 7.0 ms (0.93×) | 4.4 ms (1.49×) | 4.3 ms (1.52×) | 3.3 ms (1.97×) | 5.5 ms (1.19×) |
| 7 | 26.5 ms | 24.3 ms (1.09×) | 12.5 ms (2.11×) | 6.8 ms (3.88×) | 8.4 ms (3.16×) | 8.5 ms (3.13×) |
| 15 | 100.9 ms | 100.3 ms (1.01×) | 51.9 ms (1.94×) | 29.3 ms (3.45×) | 28.3 ms (3.57×) | 25.0 ms (4.04×) |

## lena.png (512×512, 4 channels)

| k | Sequential | MPI n=1 | MPI n=2 | MPI n=4 | MPI n=8 | MPI n=16 |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 7.4 ms | 6.9 ms (1.08×) | 4.1 ms (1.8×) | 3.1 ms (2.41×) | 4.1 ms (1.82×) | 5.7 ms (1.3×) |
| 7 | 29.0 ms | 27.8 ms (1.04×) | 14.4 ms (2.02×) | 11.0 ms (2.65×) | 9.6 ms (3.03×) | 9.3 ms (3.13×) |
| 15 | 121.1 ms | 119.5 ms (1.01×) | 60.9 ms (1.99×) | 32.0 ms (3.78×) | 35.9 ms (3.37×) | 32.1 ms (3.77×) |

## large_gray.png (1920×1080, 1 channel)

| k | Sequential | MPI n=1 | MPI n=2 | MPI n=4 | MPI n=8 | MPI n=16 |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 15.5 ms | 15.4 ms (1.0×) | 9.1 ms (1.7×) | 5.4 ms (2.85×) | 7.2 ms (2.15×) | 9.5 ms (1.63×) |
| 7 | 52.1 ms | 52.7 ms (0.99×) | 27.3 ms (1.91×) | 15.6 ms (3.35×) | 17.4 ms (2.99×) | 16.1 ms (3.23×) |
| 15 | 225.6 ms | 234.3 ms (0.96×) | 120.0 ms (1.88×) | 61.5 ms (3.67×) | 60.8 ms (3.71×) | 56.3 ms (4.0×) |

## medium_color.png (1280×720, 3 channels)

| k | Sequential | MPI n=1 | MPI n=2 | MPI n=4 | MPI n=8 | MPI n=16 |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 18.2 ms | 18.5 ms (0.98×) | 10.6 ms (1.71×) | 6.2 ms (2.95×) | 7.6 ms (2.4×) | 9.9 ms (1.83×) |
| 7 | 72.1 ms | 72.1 ms (1.0×) | 37.4 ms (1.93×) | 20.2 ms (3.56×) | 23.1 ms (3.13×) | 20.3 ms (3.55×) |
| 15 | 304.7 ms | 303.1 ms (1.01×) | 153.5 ms (1.99×) | 79.2 ms (3.85×) | 76.2 ms (4.0×) | 72.9 ms (4.18×) |

## large_color.png (1920×1080, 3 channels)

| k | Sequential | MPI n=1 | MPI n=2 | MPI n=4 | MPI n=8 | MPI n=16 |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 39.6 ms | 41.2 ms (0.96×) | 23.2 ms (1.71×) | 13.5 ms (2.93×) | 14.7 ms (2.7×) | 15.2 ms (2.61×) |
| 7 | 161.1 ms | 161.8 ms (1.0×) | 84.0 ms (1.92×) | 44.4 ms (3.63×) | 43.2 ms (3.73×) | 43.8 ms (3.68×) |
| 15 | 687.2 ms | 683.6 ms (1.01×) | 343.2 ms (2.0×) | 177.8 ms (3.86×) | 133.1 ms (5.16×) | 140.0 ms (4.91×) |

## 4k_gray.png (3840×2160, 1 channel)

| k | Sequential | MPI n=1 | MPI n=2 | MPI n=4 | MPI n=8 | MPI n=16 |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 58.5 ms | 61.6 ms (0.95×) | 34.2 ms (1.71×) | 19.5 ms (3.0×) | 19.2 ms (3.05×) | 20.1 ms (2.92×) |
| 7 | 206.4 ms | 208.6 ms (0.99×) | 108.3 ms (1.91×) | 58.3 ms (3.54×) | 43.3 ms (4.77×) | 54.0 ms (3.82×) |
| 15 | 888.4 ms | 902.7 ms (0.98×) | 457.2 ms (1.94×) | 275.7 ms (3.22×) | 176.9 ms (5.02×) | 167.0 ms (5.32×) |

## 4k_color.png (3840×2160, 3 channels)

| k | Sequential | MPI n=1 | MPI n=2 | MPI n=4 | MPI n=8 | MPI n=16 |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 157.7 ms | 164.5 ms (0.96×) | 90.2 ms (1.75×) | 53.0 ms (2.98×) | 53.3 ms (2.96×) | 46.6 ms (3.38×) |
| 7 | 641.2 ms | 639.1 ms (1.0×) | 330.7 ms (1.94×) | 172.6 ms (3.71×) | 126.4 ms (5.07×) | 115.1 ms (5.57×) |
| 15 | 2710.1 ms | 2693.8 ms (1.01×) | 1371.2 ms (1.98×) | 703.4 ms (3.85×) | 476.1 ms (5.69×) | 406.9 ms (6.66×) |
