# P4: the two warps on real LiDAR depth (iPhone 16 Pro Max, Stray Scanner), image level

25 of 25 clips with a board pose; 20 displaced views warped into view A of their scene (5 scenes, static arm, no policy). Images: central 192x192 crop of the 256x192 depth grid.

## Camera displacement measured from the board

| scene | view | rotation (deg) | moved (cm) | board corners | reprojection (px) |
|---|---|---|---|---|---|
| 1 | B | 12.9 | 28 | 24 | 0.71 |
| 1 | C | 26.0 | 50 | 24 | 0.77 |
| 1 | D | 36.5 | 72 | 24 | 0.81 |
| 1 | E | 7.3 | 20 | 24 | 0.51 |
| 2 | B | 12.5 | 25 | 24 | 0.70 |
| 2 | C | 26.0 | 43 | 24 | 0.78 |
| 2 | D | 38.5 | 62 | 24 | 0.85 |
| 2 | E | 4.2 | 21 | 24 | 0.62 |
| 3 | B | 14.5 | 29 | 24 | 0.71 |
| 3 | C | 24.0 | 49 | 24 | 0.79 |
| 3 | D | 35.4 | 69 | 24 | 0.80 |
| 3 | E | 2.6 | 16 | 24 | 0.80 |
| 4 | B | 14.6 | 31 | 24 | 0.68 |
| 4 | C | 30.1 | 50 | 24 | 0.77 |
| 4 | D | 44.3 | 70 | 24 | 0.86 |
| 4 | E | 6.9 | 11 | 24 | 0.71 |
| 5 | B | 17.3 | 32 | 24 | 0.85 |
| 5 | C | 27.9 | 51 | 24 | 0.80 |
| 5 | D | 37.6 | 71 | 24 | 0.85 |
| 5 | E | 5.8 | 20 | 24 | 0.84 |

## Warp comparison (mean over the displaced views; paired difference backward - forward with a bootstrap over the pairs)

| depth | metric | forward | backward | backward - forward (95%) |
|---|---|---|---|---|
| single frame | untransferred share (%) | 29.85 | 14.14 | -15.71 [-19.91, -11.40] |
| single frame | fragmentation (speckle relative to the real view) | 1.24 | 0.79 | -0.46 [-0.55, -0.37] |
| single frame | colour error, whole image (0-255) | 36.89 | 34.44 | -2.45 [-3.01, -1.91] |
| single frame | colour error, pixels both warps transferred | 21.95 | 20.80 | -1.15 [-1.43, -0.92] |
| temporal median | untransferred share (%) | 29.84 | 14.15 | -15.70 [-19.80, -11.44] |
| temporal median | fragmentation (speckle relative to the real view) | 1.25 | 0.79 | -0.47 [-0.56, -0.37] |
| temporal median | colour error, whole image (0-255) | 36.89 | 34.43 | -2.46 [-3.05, -1.90] |
| temporal median | colour error, pixels both warps transferred | 22.06 | 20.90 | -1.15 [-1.42, -0.93] |
| single frame, low-confidence pixels removed | untransferred share (%) | 58.02 | 35.42 | -22.60 [-25.42, -19.84] |
| single frame, low-confidence pixels removed | fragmentation (speckle relative to the real view) | 0.91 | 0.76 | -0.16 [-0.18, -0.13] |
| single frame, low-confidence pixels removed | colour error, whole image (0-255) | 40.31 | 38.75 | -1.55 [-2.09, -1.05] |
| single frame, low-confidence pixels removed | colour error, pixels both warps transferred | 14.16 | 13.55 | -0.61 [-0.72, -0.51] |

Uncorrected displaced image against the real view A: colour error 52.2.

## By view (single frame)

| view | n | rotation (deg) | untransferred fwd / bwd (%) | fragmentation fwd / bwd | colour error fwd / bwd |
|---|---|---|---|---|---|
| B | 5 | 14.4 | 22.3 / 10.7 | 1.16 / 0.78 | 32.2 / 29.8 |
| C | 5 | 26.8 | 36.9 / 13.3 | 1.31 / 0.75 | 38.8 / 35.4 |
| D | 5 | 38.5 | 46.6 / 22.0 | 1.46 / 0.77 | 51.8 / 48.6 |
| E | 5 | 5.4 | 13.6 / 10.6 | 1.06 / 0.85 | 24.8 / 23.9 |

## The device's depth error (medians over the clips)

- Temporal noise of a static scene: 2.53 mm (high-confidence pixels); the error model's noise term matches it at k = 1.65.
- Board plane (known geometry) at 0.94 m: bias -36.8 mm, RMS 37.3 mm (the model's sigma at that distance for k = 1 is 1.8 mm, so k = 21.3 by this measure).
- Missing depth: 0.00% of pixels. Depth-edge band (model's definition): 10.1% of pixels; 81% of them have the lowest confidence.
- Confidence 0 / 1 / 2: 37% / 19% / 44% of pixels.
- Board scale: LiDAR depth at the board corners / depth from the board pose with 55 mm squares = 0.922 (range 0.895-0.939 over the clips). The analysis uses squares of 54.8 mm (scale 0.996); with that scale the residual ratio at the board centre is 0.925.
- Colour error of the backward warp (views B-D, temporal-median depth) against the assumed board scale: 0.86: 29.4, 0.89: 27.4, 0.92: 25.5, 0.95: 24.0, 0.98: 23.3, 1.00: 23.3, 1.03: 23.8.
