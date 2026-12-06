# P4 addendum: the 20 pairs by scene

Paired difference backward - forward, single depth frame. The pairs of one scene share the objects and the reference frame, so the scene is the independent unit; the interval resamples the 5 scenes (all 3,125 resamples).

| measure | scene 1 | scene 2 | scene 3 | scene 4 | scene 5 | mean | scene bootstrap 95% | leave-one-scene-out | pairs with backward lower |
|---|---|---|---|---|---|---|---|---|---|
| unfilled (points) | -12.5 | -20.2 | -16.5 | -13.0 | -15.1 | -15.5 | -18.0 to -13.2 | -16.2 to -14.3 | 20/20 |
| high-frequency ratio | -0.49 | -0.38 | -0.53 | -0.50 | -0.61 | -0.50 | -0.57 to -0.43 | -0.53 to -0.47 | 20/20 |
| colour error | -2.5 | -1.4 | -3.2 | -3.2 | -2.1 | -2.5 | -3.1 to -1.9 | -2.8 to -2.3 | 20/20 |

## High-frequency ratio: lower is not the same as closer to the real frame

Forward above 1 in 20/20 pairs, backward below 1 in 20/20. Backward is closer to 1 in 10/20 pairs (by view: {'B': 2, 'C': 4, 'D': 4, 'E': 0}); mean absolute deviation from 1: forward 0.29, backward 0.21.
So the forward output has too much high-frequency content (speckle) and the backward output too little (smoothing); neither is uniformly closer to the real frame on this measure.
