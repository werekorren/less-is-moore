# Independent exact-solver comparison (degrees 7, 8 and 9)

This directory contains separate, independently formulated models for the normalized rooted Moore structure, public-software wrappers, raw measurements, output adjacency matrices, verified results, and analysis code. It intentionally does not distribute third-party executables or Python package wheels. None of the models uses the Hoffman–Singleton degree restriction to prune the search.

## Reproduce

From this directory, create a Python environment, install the pinned packages, and build a copy of the specialized solver. The source directory below refers to the solver in the anonymous repository. The Overleaf evidence directory contains the same experiment files but not the full specialized solver; obtain that source from the accompanying review artifact.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install 'ortools==9.15.6755' 'python-sat==1.9.dev27'

mkdir -p specialized
cp ../../solver/{Makefile,main.c,moore_matrix.c,moore_matrix.h,checkpoint.inc,snapshot.inc,conflict_experiment.inc,branch_experiment.inc,deep_symmetry.inc,verify_moore_output.py} specialized/
make -C specialized K=7 CHECK=1
make -C specialized K=8 CHECK=1
```

Choose one available logical CPU, replacing 0 below if needed. To preserve the archived logs, run in a fresh copy or rename the logs directory first. Do not execute other CPU-intensive benchmarks simultaneously.

```bash
taskset -c 0 ./run_suite.sh
```

For GenReg, obtain the Linux x86-64 binary from the original distribution:
https://sourceforge.net/projects/genreg/files/x86_64/linux/GenReg/download

Save it as `GenReg` here, check the exact SHA-256 of the archived test binary, and run:

```bash
echo '162636c7a81efb8542ac246122cde12f8df1ebebe3ca9dbc9ccce7067e2c986b  GenReg' | sha256sum -c -
chmod +x GenReg
for r in 1 2 3 4 5; do taskset -c 0 python3 run_genreg.py 7 "r$r" 60; done
taskset -c 0 python3 run_genreg.py 8 r1 60
taskset -c 0 python3 run_genreg.py 8 long600 600
python3 summarize.py
python3 verify_all.py
```

Both GenReg K=8 runs (60 and 600 seconds) are censored. The extended 600-second observation is reported in the manuscript; neither is a proof of nonexistence. GenReg K=7 completes enumeration of the one isomorphism class; the other K=7 solvers stop after one solution. CP-SAT uses a 60-second solver limit, with a 62-second external process safety cap; the SAT wrappers use the latter process cap. No decision solver reached a time limit in the archived runs.

## Timing boundaries

The primary result for SAT/CP-SAT starts the clock after Python imports but before construction of the instance, includes solver setup/presolve and search, and stops when the solver returns. The C program's own timer covers frontier construction and worker search, excluding initial setup and final graph verification/printing. GenReg timing is whole-process elapsed time (enumeration, output). Whole-process timings for every method, including interpreter startup, are also archived. The primary table is not a same-search-tree comparison; encodings and algorithmic strategies differ. This is an empirical comparison on three instances, not a universal ranking of solver technologies.

## Models

The Boolean formulation allocates an edge literal for each admissible pair of leaves and one path-slot endpoint literal for each two-step slot and endpoint. Exact-one constraints enforce block permutations, Sum-to-J, and the composed constraints. Binary edge conjunctions imply their actual endpoint. SAT uses pairwise clauses for exact-one; CP-SAT uses native exact-one. The independent integer CP-SAT model uses inverse permutations, AllDifferent, and element constraints. Both fix the same static prefix as the C solver. The scripts do not import the C search or use it to prune the independent models.

## Data

`results.csv` is reconstructed from `logs/` by summarize.py. Each degree-7 matrix is checked by the existing independent verifier. The CPU was a virtual AMD EPYC 9V45 96-Core Processor, one logical CPU (0), GCC 14.2.0 and Python 3.12.16; OR-Tools CP-SAT 9.15.6755, CaDiCaL 1.9.5, Kissat 4.0.4, PySAT 1.9.dev27; GenReg Linux binary August 2019. For the original degree-7/8 experiments, five repetitions each except GenReg K=8 (two censored runs, including the subsequent 600-second extension). The first exploratory unpinned runs were not included. Four Kissat trials were rerun because the PySAT backend did not expose a statistics method; the corrected wrapper catches this exception without changing its model or solver configuration. No third-party solver binaries or interpreter environments are embedded.

## Degree 9 extension

The degree-9 experiment uses the same encodings, solver versions, specialized
solver source, and validation level as above. It deliberately omits the
arithmetic degree restriction. Build with `make -C specialized K=9 CHECK=1`.
The archived screen uses separate pinned logical cores 0–5, each with a
single-threaded solver: C on CPU 0, integer CP-SAT on CPU 1, Boolean CP-SAT
on CPU 2, CaDiCaL on CPU 3, Kissat on CPU 4, and GenReg on CPU 5. The
screen ran the five external methods concurrently, rather than waiting through up to five sequential ten-minute timeouts. This
is not an isolated timing protocol like the earlier degree-7/8 runs.

Each external degree-9 trial has a **600-second whole-process** wall-time
limit; CP-SAT's internal solve limit is 599 seconds to allow Python setup.
If it stops without UNSAT, or the wrapper kills its process at the cap,
the outcome is recorded as TIMEOUT; the elapsed time is not treated as
a completed search time. GenReg uses `82 9 5 -a stdout` and the same cap.
Both initial CP-SAT trials and CaDiCaL completed, so four more of each
were run sequentially on their respective pinned CPUs. Kissat completed its first trial in over four minutes, so it was
repeated once in the initial screen; three more Kissat trials were run concurrently in a separate batch on pinned CPUs 4, 6 and 8 (same virtual CPU model and software). GenReg receives one screening trial.
The C solver has five runs during the screen and five separately after the
external methods finish. It must exhaust exactly 117/117 jobs, 170,707
search nodes and 631,790 assignments per run (128 requested jobs).

To reproduce all degree-9 trials, including the three additional Kissat runs (using the already downloaded GenReg
binary and pinned Python environment from above):

```bash
make -C specialized K=9 CHECK=1
mkdir -p logs
./run_suite_k9.sh
python3 verify_all.py
```

The `results.csv` fields `protocol`, `cpu`, `limit_seconds` distinguish the
parallel screen from isolated timing. The degree-9 screening and isolated
C medians are reported separately. Kissat r3--r5 are pooled with r1--r2
for the screening median; they are not isolated timings. CPU assignments
for the archived runs are recorded in the summary script. For a reproduction
on a host with different CPU numbering, adjust both the script arguments
and the CPU metadata if necessary. An empty `model_search_wall` on a
TIMEOUT is intentional; `process_wall` and the original log preserve the
censoring information. The degree-7/8 completed results remain unchanged; both GenReg degree-8 timeouts have blank completion-time fields.
The screening C pilot (`specialized_k9_pilot.log`) is also archived but
excluded from the reported medians. A timeout is not a nonexistence proof.

A separate degree-9 functional check compiled with `CHECK=2` and repeated
the same 128-requested-job search. Its raw build log and result are archived
as `logs/check2_k9_build.log` and `logs/check2_k9_verification.log`. This
functional run is excluded from all time comparisons. The graph verifier
and summary script also check these exhaustive counts.

The 600-second degree-8 run was made on 26 December 2026 on the same host, pinned to CPU 0 with the same GenReg binary. Its elapsed time was 600.001922 s; see genreg_k8_600sec_benchmark.txt and the raw log files.

To reproduce only the added Kissat batch, in a fresh copy run

    ./run_kissat_k9_extension.sh

The commands use the same 600-second wall-time limit as the initial screen.
The other completed timings are unchanged.
