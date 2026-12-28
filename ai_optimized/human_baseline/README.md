# Human-developed baseline

The original main.c, moore_matrix.c and moore_matrix.h are preserved
byte-for-byte. The compatibility headers implement Windows-specific
logging, keyboard and assertion interfaces for Linux/WSL. No search
logic was changed.

The original header defines K=7. From the artifact root (`ai_optimized/` in the full repository):

    python3 human_baseline/reproduce.py --output results/human7 --repeats 10

This copies the sources, builds them with the same flags requested for
the L1 experiment, times complete process invocations with a
high-resolution timer, and verifies each adjacency matrix independently.

The V build recipe with its additional compiler flags is available as
`--profile V --repeats 5`; the five archived V solutions and run times
are in this directory.

The reproduced K=8 experiment changes only K in the **copied** header:

    python3 human_baseline/reproduce.py --output results/human8 --k 8 --repeats 1 --allow-long

Measured K=8 wall times: 738.7960327000001 s on L1 and 272.937157051 s on V1 (one complete process run each). The original historical 12 h 37 min 26 s log is kept for provenance only; compiler/build settings are unknown. All 74 maximum-depth milestones match the reproduced runs. See ../data/human_k8_reproduced/ for exact evidence. The historic
simulation log has had its local Windows path redacted. There are no
completed baseline runs for K=9 or K=10 in this artifact. Do not equate
an unsuccessful or interrupted baseline run with proof of impossibility.
