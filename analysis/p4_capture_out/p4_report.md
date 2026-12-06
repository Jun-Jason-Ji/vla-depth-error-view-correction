# P4: the two warps on real LiDAR depth (iPhone 16 Pro Max, Stray Scanner), image level

25 of 25 clips with a board pose; 20 displaced views warped into view A of their scene (5 scenes, static arm, no policy). Images: central 192x192 crop of the 256x192 depth grid.

## Camera displacement measured from the board

| scene | view | rotation (deg) | moved (cm) | board corners | reprojection (px) |
|---|---|---|---|---|---|
| 1 | B | 12.9 | 27 | 24 | 0.71 |
| 1 | C | 26.0 | 49 | 24 | 0.77 |
| 1 | D | 36.5 | 70 | 24 | 0.81 |
| 1 | E | 7.3 | 19 | 24 | 0.51 |
| 2 | B | 12.5 | 24 | 24 | 0.70 |
| 2 | C | 26.0 | 43 | 24 | 0.78 |
| 2 | D | 38.5 | 61 | 24 | 0.85 |
| 2 | E | 4.2 | 21 | 24 | 0.62 |
| 3 | B | 14.5 | 29 | 24 | 0.71 |
| 3 | C | 24.0 | 48 | 24 | 0.79 |
| 3 | D | 35.4 | 68 | 24 | 0.80 |
| 3 | E | 2.6 | 16 | 24 | 0.80 |
| 4 | B | 14.6 | 30 | 24 | 0.68 |
| 4 | C | 30.1 | 49 | 24 | 0.77 |
| 4 | D | 44.3 | 68 | 24 | 0.86 |
| 4 | E | 6.9 | 11 | 24 | 0.71 |
| 5 | B | 17.3 | 31 | 24 | 0.85 |
| 5 | C | 27.9 | 50 | 24 | 0.80 |
| 5 | D | 37.6 | 70 | 24 | 0.85 |
| 5 | E | 5.8 | 19 | 24 | 0.84 |

## Warp comparison (mean over the displaced views; paired difference backward - forward with a bootstrap over the pairs)

| depth | metric | forward | backward | backward - forward (95%) |
|---|---|---|---|---|
| single frame | untransferred share (%) | 29.52 | 14.06 | -15.46 [-19.62, -11.20] |
| single frame | fragmentation (speckle relative to the real view) | 1.29 | 0.79 | -0.50 [-0.62, -0.40] |
| single frame | colour error, whole image (0-255) | 36.61 | 34.14 | -2.48 [-3.11, -1.88] |
| single frame | colour error, pixels both warps transferred | 21.67 | 20.49 | -1.19 [-1.47, -0.95] |
| temporal median | untransferred share (%) | 29.50 | 14.08 | -15.42 [-19.46, -11.20] |
| temporal median | fragmentation (speckle relative to the real view) | 1.29 | 0.79 | -0.51 [-0.62, -0.40] |
| temporal median | colour error, whole image (0-255) | 36.62 | 34.15 | -2.48 [-3.12, -1.87] |
| temporal median | colour error, pixels both warps transferred | 21.79 | 20.57 | -1.22 [-1.48, -0.99] |
| single frame, low-confidence pixels removed | untransferred share (%) | 57.73 | 35.22 | -22.51 [-25.28, -19.77] |
| single frame, low-confidence pixels removed | fragmentation (speckle relative to the real view) | 0.94 | 0.76 | -0.18 [-0.21, -0.15] |
| single frame, low-confidence pixels removed | colour error, whole image (0-255) | 39.87 | 38.26 | -1.62 [-2.24, -1.04] |
| single frame, low-confidence pixels removed | colour error, pixels both warps transferred | 13.36 | 12.70 | -0.66 [-0.76, -0.56] |

Uncorrected displaced image against the real view A: colour error 52.2.

## By view (single frame)

| view | n | rotation (deg) | untransferred fwd / bwd (%) | fragmentation fwd / bwd | colour error fwd / bwd |
|---|---|---|---|---|---|
| B | 5 | 14.4 | 22.0 / 10.6 | 1.18 / 0.78 | 31.7 / 29.3 |
| C | 5 | 26.8 | 36.6 / 13.4 | 1.35 / 0.74 | 38.6 / 35.3 |
| D | 5 | 38.5 | 46.1 / 21.8 | 1.57 / 0.77 | 51.7 / 48.4 |
| E | 5 | 5.4 | 13.3 / 10.4 | 1.06 / 0.85 | 24.4 / 23.6 |

## The device's depth error (medians over the clips)

- Temporal noise of a static scene: 2.53 mm (high-confidence pixels); the error model's noise term matches it at k = 1.65.
- Board plane (known geometry) at 0.92 m: bias -30.7 mm, RMS 31.7 mm (the model's sigma at that distance for k = 1 is 1.7 mm, so k = 18.5 by this measure).
- Missing depth: 0.00% of pixels. Depth-edge band (model's definition): 10.1% of pixels; 81% of them have the lowest confidence.
- Confidence 0 / 1 / 2: 37% / 19% / 44% of pixels.
- Board scale: LiDAR depth at the board corners / depth from the board pose with 55 mm squares = 0.922 (range 0.895-0.939 over the clips). The analysis uses squares of 53.6 mm (scale 0.975); with that scale the residual ratio at the board centre is 0.945.
- Colour error of the backward warp (views B-D, temporal-median depth) against the assumed board scale: 0.86: 29.4, 0.89: 27.4, 0.92: 25.5, 0.95: 24.0, 0.98: 23.3, 1.00: 23.3, 1.03: 23.8.
