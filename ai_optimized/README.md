# Moore solver: final status-v3 + depth profiler

This directory contains the balanced-frontier / residual-symmetry solver with executable names `moore_k9`, `moore_k10`, `moore_k57`, etc.

## Build

```bash
make K=10 CHECK=1 STATUS_PRINTOUT=1h
./moore_k10 32 768
```

The defaults remain simple:

```bash
make K=57 CHECK=1
```

`CHECK=0/1/2` selects fast/checked/paranoid validation. `STATUS_PRINTOUT` accepts `sec`, `min`, `h`, and `d` (default `1d`).

## Status-v3

The default status line is deliberately compact. It reports:

- exact scheduler state as `jobs(done/run/queued)`;
- exact completed-task fraction `task_done` (not percent of DFS work);
- total and currently-live worker nodes;
- assignments and recent/average node rate;
- current and peak resident memory (`rss`, `peak`);
- active trail-size p50/p90 and the maximum trail size ever observed;
- active-job age and live-node quantiles;
- ETA only when completed-job durations are sufficiently representative.

If a few cheap jobs have completed but the current active wave is much older than the completed-job p90, the solver prints `ETA=unknown conf=LOW regime=heavier` rather than a misleading extrapolation. When the regime is sufficiently stable, it prints `ETA50` and `ETA90` estimates from completed frontier-job duration quantiles.

Per-thread detail is optional because 32-thread status lines otherwise become unwieldy:

```bash
make K=57 CHECK=0 STATUS_PRINTOUT=30sec STATUS_DETAIL=1
```

The final per-thread work table is still printed at program termination regardless of `STATUS_DETAIL`.

The status code also fixes live-node accounting: `live` now means nodes executed inside the currently active frontier jobs, not cumulative thread-local node counters.

## Depth profiling

`DEPTH_BIN=0` (default) automatically chooses the smallest power-of-two bin width that keeps roughly 1024 bins or fewer. Examples:

- K=9: width 1 (288 bins)
- K=10: width 1 (405 bins)
- K=57: width 128 (699 bins)

Depth attribution piggybacks on the existing publication point, once per 65,536 worker nodes by default; no extra clock read occurs in the DFS hot path. At normal completion the solver writes:

```text
moore_k57_depth.csv
moore_k57_depth.tex
moore_k57_depth.png
```

The CSV is authoritative raw data. The TikZ file is standalone LaTeX. The PNG is generated directly by the C program without external plotting libraries.

## Regression checks after status-v3

The status changes are observational only. Regression results:

- K=9 / 12 threads / 1152 requested jobs: exactly 2,767,847 worker nodes and 10,700,474 assignments (same reference tree).
- K=8 / CHECK=2: UNSAT with exactly 1,591 worker nodes.
- K=7 / CHECK=2: found graph independently verified as n=50, degree 7, girth 5.
