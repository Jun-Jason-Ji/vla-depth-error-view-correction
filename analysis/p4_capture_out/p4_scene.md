# P4 addendum: the 20 pairs by scene

Paired difference backward - forward, single depth frame. The pairs of one scene share the objects and the reference frame, so the scene is the independent unit; the interval resamples the 5 scenes (all 3,125 resamples).

| measure | scene 1 | scene 2 | scene 3 | scene 4 | scene 5 | mean | scene bootstrap 95% | leave-one-scene-out | pairs with backward lower |
|---|---|---|---|---|---|---|---|---|---|
| unfilled (points) | -12.6 | -20.7 | -16.7 | -13.2 | -15.4 | -15.7 | -18.4 to -13.4 | -16.5 to -14.5 | 20/20 |
| high-frequency ratio | -0.44 | -0.37 | -0.48 | -0.44 | -0.55 | -0.46 | -0.51 to -0.40 | -0.48 to -0.43 | 20/20 |
| colour error | -2.4 | -1.6 | -3.0 | -3.1 | -2.1 | -2.5 | -2.9 to -2.0 | -2.7 to -2.3 | 20/20 |

## High-frequency ratio: lower is not the same as closer to the real frame

Forward above 1 in 20/20 pairs, backward below 1 in 20/20. Backward is closer to 1 in 7/20 pairs (by view: {'B': 1, 'C': 2, 'D': 4, 'E': 0}); mean absolute deviation from 1: forward 0.24, backward 0.21.
So the forward output has too much high-frequency content (speckle) and the backward output too little (smoothing); neither is uniformly closer to the real frame on this measure.
