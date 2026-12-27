# Final paired laptop ablation: Sum-to-J dirty checking

The linear Sum-to-J constraint and matching propagation remain part of
both implementations. Mode 0 evaluates the eligible reference-group
constraint in the usual scan; mode 2 can skip it when the relevant
domains have not changed. Mode 2 adds dirty-mask bookkeeping, does not
change the constraint semantics or discard any additional completions,
and in the tests reproduces the same search tree. The independent pass
(mode 1) remains an experimental alternative, not a default.

The laptop experiment used GCC 11.4.0, WSL on a six-core/twelve-logical-
processor Intel i7-10750H, validation level 1, exact depth bins, the same
source working tree with explicit mode 0/2 overrides, 128t requested
jobs and 20 alternating pairs per configuration. Logs report identical
other algorithm switches. The exact working-tree hash was not captured.
All raw runs and paired results can be checked in data/dirty_ablation/.

| K | Workers | Median off (s) | Median on (s) | Paired median change | Mode-2 wins |
|---|---:|---:|---:|---:|---:|
|7|1|0.021298|0.0205215|-3.67%|11/20|
|7|6|0.020934|0.021559|+3.54%|7/20|
|7|12|0.028081|0.029085|+3.08%|8/20|
|8|1|0.0653375|0.061922|-3.23%|15/20|
|8|6|0.2461785|0.2509325|+1.55%|8/20|
|8|12|0.6319185|0.6381305|+2.08%|7/20|
|9|1|6.3414545|6.2872995|-0.96%|14/20|
|9|6|1.171721|1.182964|+1.36%|6/20|
|9|12|1.1788085|1.196462|+1.10%|6/20|

Positive paired change means mode 2 is slower. These are medians of
within-pair ratios, not ratios of separate medians. A nominal 95.86%
order-statistic interval for the median paired change contains zero
in eight of nine configurations; this is descriptive and assumes
independent pairs, without correction for multiple comparisons.

For K=9, the median frontier-build times for 6 and 12 workers are
0.2945/0.3050 and 0.5755/0.5995 s (off/on), respectively. The paired
median changes of remaining wall time are -0.29% and -0.75%, while
total wall time increases. With one worker post-frontier change is
-0.92%. This suggests a construction-cost/worker-search trade-off,
not a demonstrated synchronization effect. Requested job counts also
change, so thread count alone cannot be identified as the cause.
The rounded frontier timing and the subtraction are not direct
isolated microbenchmarks.

Policy: use mode 0 by default for K=7,8,9 because the intended short
benchmarks normally use parallel workers and mode 2 did not yield
a consistent wall-time benefit. This is a conservative engineering
choice rather than a claim of statistically established superiority.
Preserve the measured mode 2 for K=10: the long completed run used
it, and earlier matched long subtrees gave a small benefit. Do not
extrapolate that benefit to a full mode-0 K=10 comparison. Defaults
at other degrees are unchanged; they have not been retuned.

Override either setting explicitly:

    make K=9 CHECK=1 EXTRA='-DSUMJ_DIRTY=2'
    make K=10 CHECK=1 EXTRA='-DSUMJ_DIRTY=0'

Always use a new persistent run directory when changing the build.
Existing run directories can only be resumed with their original
pinned executable and compatible native snapshot state.
