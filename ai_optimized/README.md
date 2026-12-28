# Less Is Moore — reproducibility artifact

An archival companion for the algorithm-engineering manuscript. It contains
the original short-cycle rejection baseline, the final CPU solver (including
durable intra-job checkpoints), historical source revisions needed for reproducibility,
archived measurements, verification programs and instructions. The software
constructively searches rooted diameter-two Moore structures: it does not
use the degree theorem to reject benchmark degrees 8, 9 or 10.

## Quick start

Requirements: Linux or Ubuntu under WSL, GCC with OpenMP, GNU Make,
Python 3 (standard library only), and standard POSIX tools. No GPU,
third-party Python packages or internet access is required. GCC 11.4.0
was used on L (six physical cores/twelve logical processors, Intel
Core i7-10750H); V used GCC 14.2.0 on a virtual AMD EPYC 9V45 host.
Wall times are machine-dependent. Choose a native Linux filesystem for
checkpoint directories, not an unreliable network filesystem.

From `ai_optimized/` (or from an extracted standalone current artifact):

```sh
sha256sum -c SHA256SUMS
python3 scripts/verify_data.py
python3 scripts/reproduce.py quick --output results/quick --check 2
python3 human_baseline/reproduce.py --output results/human7 --repeats 10
```

The first two commands verify archive integrity and numerical/graph data
without recompiling. The third builds both archived measured and latest
default implementations, verifies graphs at K=7, and checks complete
exhaustion and deterministic search counters for K=8,9. The fourth
builds the original baseline. The short compiled checks take seconds to
minutes depending on CPU and compiler. All output directories must be new.

## Which version to use?

| Location | Role |
|---|---|
| `solver/` | Latest complete source, normal user-facing solver. Mode 0 at K=7–9; mode 2 at K=10; other defaults unchanged. |
| `versions/next_round_dirty2/` | Earlier latest-source revision with mode 2 as its original default, for historical ablations. |
| `versions/sum_to_j/` | Archived production Sum-to-J revision used to regenerate the laptop K=10 frontier and reproduce the measured laptop configuration. Prefer this for exact reproduction of the reported K=7–10 runs. |
| `versions/composed/` | Exact earlier implementation for incremental composed-permutation experiments and the V timing table. |
| `versions/graceful/` | Earlier common-driver checkpointed implementation, prior-kernel V small-degree results. |
| `versions/path_kernel/` | Earlier path-kernel implementation used for the matched K=9 legacy/optimized comparison. |
| `versions/symmetry_status_v3/` | Earlier full residual-orbit symmetry solver, retained for the historical symmetry and hardware comparisons. |
| `human_baseline/` | Original human search plus small compatibility headers, historical transcript, V graph logs, and baseline timing script. |

The [solver-version audit](versions/README.md) maps each retained revision to its measured results and explains the removed development revision. `v1_arxiv/`, when present in the repository checkout, is the unchanged original arXiv implementation, outside the current checksum manifest.

The archive includes source rather than platform-specific prebuilt binaries.
The later experiments are available for reproduction, not recommended
default replacements. The earlier solver variants are historical
comparisons, not production substitutes. The laptop binary hash is
recorded in the original run configuration; the binary itself was not
supplied. No claim is made that a fresh compilation is byte-identical to it.

## Reproduce the main timing table

### Laptop (L1, L6, L12), final solver

From the artifact root (`ai_optimized/` in the full repository):

```sh
export OMP_DYNAMIC=false OMP_PLACES=cores OMP_PROC_BIND=close
python3 scripts/reproduce.py laptop --output results/laptop --repeats 10
```

This runs the archived production version at validation level 1,
K=7,8,9, t=1,6,12, with 128t requested jobs and ten repeats each.
It asserts the actual job, node and assignment counters against all
nine published configurations; the timings are expected to vary.
Use one repetition to smoke-test quickly. K=7 stops at the first
independently verified graph; K=8,9 require the entire frontier to
be exhausted. The wall time inside the CSP solver excludes final
graph verification and printout; human baseline process timings
include startup and output.

For manual use, e.g.:

```sh
cd versions/sum_to_j
make K=9 CHECK=1
./moore_k9 6 768
```

### Human baseline (L1 and V)

From the artifact root (`ai_optimized/` in the full repository):

```sh
python3 human_baseline/reproduce.py --output results/human_L1 --repeats 10
python3 human_baseline/reproduce.py --output results/human_V --profile V --repeats 5
```

The degree-8 baseline has now been reproduced on both platforms. Run
from the artifact root (`ai_optimized/` in the full repository), using fresh output directories:

```sh
python3 human_baseline/reproduce.py --output results/human_k8_L1 \
    --k 8 --profile L --repeats 1 --allow-long
taskset -c 0 python3 human_baseline/reproduce.py --output results/human_k8_V \
    --k 8 --profile V --repeats 1 --allow-long
python3 data/human_k8_reproduced/verify_results.py
```

Choose an allowed logical CPU ID for the V command. Recorded complete
process times: L1 738.7960327000001 s, V1 272.937157051 s. Both runs
exhausted the search and all 74 recorded maximum-depth milestones coincide
with the historic transcript. The final L1 ordinary-scan median is
0.0653375 s (20 runs); V1 solver wall median is 0.029678 s (five single-CPU
runs), with complete process median 0.030769 s. The corresponding solver
wall-time ratios are approximately 11,300 and 9,200; the V1 process-to-process
ratio is approximately 8,870. The old 45,446 s historical record is retained
only as provenance; original build settings are not archived. The new
baseline observations are one run each, not paired contemporary trials.
There are no completed original baseline K=9 or K=10 runs to divide by.

### V common-driver timing table and paired comparisons

Run from the root (allow several minutes, especially for the early K=9
variants; use an otherwise idle machine):

```sh
python3 versions/composed/timing_table.py --output results/v_table
python3 scripts/reproduce.py paired9 --output results/paired9 --threads 4
```

The timing-table script pools the two effectively identical production
settings only in the data analysis; do not interpret their measurement
difference as an algorithmic speedup. It censors timed-out runs. The
paired9 script uses the historical same-driver variant and identical
requested jobs, validation and status frequency, comparing the original
symmetry-reduced CSP with the faster path kernel. This is the controlled
23.5-fold comparison, not the end-to-end human-baseline comparison.

To reproduce the earlier path-kernel small-degree V measurements,
build `versions/graceful` with K=7 or 8, CHECK=1, ALGO=legacy or
ALGO=optimized, then run each with 4 workers/128 requested jobs
five times. Record wall time and exact worker counts.

## Degree 10: quick audit vs. full rerun

The audit is fast relative to the original calculation:

```sh
python3 data/k10_completion/verify_frontier.py
python3 data/k10_completion/verify_summary.py
python3 scripts/verify_k10_parallel.py
python3 scripts/reproduce.py k10-audit --output results/k10_audit
```

The first two check the original supplied profile and manifest accounting.
The compiled audit regenerates all 932 frontier paths using 1,536
requested jobs, compares the full manifest byte-for-byte, and
replays jobs 0, 345 and 346 at validation level 2, matching their path,
node and assignment counts. These three replays are not a full K=10 rerun.

The completed historical run used 12 workers, level 1, 1,536 requested
jobs, and had 932 actual jobs with durable exhaustion records. The
audited recorded wall time is 55,875.553225 seconds; nodes 4,064,117,862;
assignments 15,549,832,006. Note that this is a record consistency and
selected replay audit, conditional on the correctness of the search and
genuineness of the records. It is not a standalone formal UNSAT certificate.

To rerun the entire search (long-running, potentially many hours or
days, depending on hardware):

```sh
cd versions/sum_to_j
make run K=10 CHECK=1 THREADS=12 JOBS=1536 RUN_DIR="$HOME/moore-review-k10"
```

The command creates a new run with a pinned executable and checkpointing.
Ctrl+C requests an orderly durable pause; wait for its acknowledgement.
Repeat the same command to resume. Never reuse a directory from a
different binary or frontier target. Once finished:

```sh
make audit K=10 THREADS=12 JOBS=1536 RUN_DIR="$HOME/moore-review-k10"
```

The audit must report all jobs exhausted; compare manifest, job profiles,
counts and wall time with the archived evidence. Reproducing CPU timing
exactly is not required for correctness. Do not skip jobs based on a
historical percentage. Keep the newly produced pinned binary, manifest,
complete durable records, logs, depth profile, and build flags.

## Latest paired dirty-check ablation

The additional laptop experiment contains 20 alternating pairs in each of
the nine (K, t) configurations, comparing explicit SUMJ_DIRTY=0 and =2
with CHECK=1. The raw ZIP and its independent analyzer are in
`data/dirty_ablation/`. Run:

```sh
python3 data/dirty_ablation/analyze_dirty_ablation.py --output results/dirty_analysis
python3 scripts/reproduce_dirty.py --output results/dirty_reproduction
```

All 360 runs were checked, including 120 independent graph verifications
and 240 complete negative searches. Work counts and frontier pruning were
identical. On the laptop, all six parallel configurations had small
positive median paired runtime changes with dirty skipping; single-worker
configurations had small negative changes. The larger K=9 parallel
frontiers took longer to construct, while post-frontier time was slightly
lower. The requested jobs change with worker count, so this is not an
isolated scaling experiment, and the intervals are wide. For short
parallel benchmarks the new default is the simpler mode 0 at K=7,8,9;
the completed K=10 run used mode 2 and its production default is unchanged.
Both modes remain available with an explicit EXTRA switch.

Historical table and K=10 data remain tied to their measured mode-2
configuration. The 360 new run logs report matching other switches but
do not record a cryptographic source hash. The fresh reproduction script
uses the archived next-round source, which supports the reported modes.
It records build flags and source hashes for future audit.

## Controlled ablations, matching validation, checkpoints

`solver/experiments/ablation.sh` contains the historical successive source
snapshots for the earlier path-propagation stages. See
`solver/experiments/README.md`; for the original validation-level
choices, consult the raw build logs and `solver/benchmarks/k9_ablation.csv`.
`scripts/figure_data.py --output results/figure_data` generates CSV
coordinates for the two principal empirical plots directly from archived
data. The manuscript's TikZ plots consume these quantities (subsampled
in the printed cumulative-work figure).

To reproduce the Sum-to-J comparisons, incremental composed-permutation
tests, further branching/conflict/layout tests and PGO experiments,
follow these documents. Each describes switches, matched-prefix
protocols, limitations and commands:

* `solver/SUM_TO_J.md`: use the corresponding scripts and source
  in `versions/sum_to_j`; archived raw results are in `solver/evidence/`.
* `solver/COMPOSED_INCREMENTAL.md`: use scripts in `versions/composed`;
  archived evidence is in `solver/evidence/composed/`.
* `solver/NEXT_ROUND.md`: use the historical scripts/source in `versions/next_round_dirty2/`;
  archived evidence is in `solver/evidence/next_round/`.
* `solver/BENCHMARKS.md`, `solver/CHECKPOINTS.md`, and
  `solver/GRACEFUL_PAUSE.md`: earlier experiments and recovery tests.

For the latest production default:

```sh
cd solver
make test-filters
python3 regression.py
python3 checkpoint_tests.py --output ../results/crash9
python3 graceful_tests.py --output ../results/graceful9
```

These check matching filters against independent subset-DP oracles,
graph constraints, node/assignment regressions, and actual interruption
and recovery. The recovery tests deliberately signal child processes
they launch. Use a fresh destination for each. Optional wider tests
include `make test-sumj`, `make test-composed`, and
`make test-next-round`; these can take considerably longer.
See the archived documents for benchmark-specific reference flags.
Use the same validation level for A/B performance comparisons.
Probes run selected subtrees only; they never establish global
nonexistence. Avoid running multiple timing experiments simultaneously.

## Evidence map for the manuscript

| Result | Data |
|---|---|
| Reproduced human K=8 L1 and V1 | `data/human_k8_reproduced/` (logs, source, flags, verification) |
| Human historical K=8 provenance / reproduced K=7 V | `human_baseline/simulation_runs.txt`, `times.txt`, five `human_k7_*.log` files |
| Human K=7 L1 | `data/laptop/human_baseline_k7_L1.csv` and text transcript |
| V baseline-comparison table | `solver/evidence/composed/timing_summary.csv` and `timing_new/`; `data/v_previous_kernel/`; `solver/benchmarks/k9_controlled.csv` |
| Laptop comparison and supplementary table | `data/laptop/laptop_benchmarks.zip`, analyzer, generated CSVs |
| Paired dirty-check comparison | `data/dirty_ablation/` (360 raw logs, paired statistics and analyzer) |
| Path-propagation ablation and figure | `solver/benchmarks/k9_ablation.csv`, corresponding raw logs |
| Sum-to-J comparison | `solver/evidence/benchmark.csv`, associated logs |
| Incremental composed / later ablation tables | `solver/evidence/composed/`, `solver/evidence/next_round/` |
| PGO | `solver/evidence/next_round/pgo9/`, `pgo10/` |
| K=10 work distribution and audit | `data/k10_completion/job_profile.csv`, `frontier.txt`, `config.json`, `run_history.csv`, audit scripts and replay logs |
| Older hardware anecdotes | `data/reported_hardware_results.csv` (transcribed/reported, not a fully archived controlled dataset) |

## Scope, anonymity, and archival limitations

This artifact accompanies a manuscript at submission stage. The original standalone Cycle 6 archive is preserved in Git history. Only the
available evidence is included. The original K=10 pinned executable, full
original L12 on-disk `.done` ledger and complete L12 depth profile, the ten
raw human-L1 solution logs, and some older laptop/16-core raw logs were not
supplied. The later L6 run has a complete durable `.done` ledger and depth
profile in `data/k10_L6/`; its per-job work matches the archived L12 profile. The corresponding records are explicitly
identified as reported or transcribed; no missing results are invented.
Retain these original records for the public archive when available.

Local absolute paths, personal wording, and Windows prompt paths in
text records were replaced with neutral placeholders (see REDACTIONS.txt).
The solver C sources and original human search source were not edited.
The original standalone review package included no Git history, private compilation artifacts, binaries, profile caches,
or identifying repository links. The repository checkout itself is not anonymous. Nested ZIP metadata has
been normalized. Compiler/hardware descriptions and numerical timestamps
are retained as experimental provenance. Source-code similarity or publicly
known prior work may still make identity inferable; anonymity is not a
guarantee. JGAA uses single-blind review; this archive retains the earlier privacy-preserving redactions for reproducibility. The repository licenses original software under MIT and original experimental data and figures under CC BY 4.0. See [licensing and attribution](../LICENSES.md) for scope and third-party terms.

## Paired girthDiamGen benchmark (K=7--10, v2.1)

The independent comparison in [data/external_comparison/girthdiamgen/](data/external_comparison/girthdiamgen/) contains pinned source provenance, build instructions, raw outputs, all 44 final trial records and derived statistics. The repository-level reviewer and data profiles audit these records, including independent positive graph verification and the distinction between completed searches and resource-limited outcomes at degree 10. Run `bash data/external_comparison/girthdiamgen/check.sh` from this directory for the standalone offline audit. See its README for optional fresh runs using the original upstream source.

## External solver comparison (K=7,8)

The additional `data/external_comparison/` directory contains the exact
normalized integer and Boolean models, PySAT and OR-Tools wrappers, GenReg
invocations, fresh C-solver comparisons, raw timing logs, graph matrices,
and a summary CSV. See its README for reproduction and version information.
Recheck all positive graphs and outcome/timing records with:

    python3 data/external_comparison/verify_all.py

All 30 positive degree-7 outputs passed the independent verifier; all 25
degree-8 decision runs returned infeasibility or exhausted the search.
GenReg timed out at degree 8 (60 seconds); that is not an exhaustion result.
The software is not bundled and must be obtained from the specified public
sources. The initial experiment covered degrees 7 and 8; the extension below includes degree 9.

## Degree-9 extension

`data/external_comparison/` now also includes the degree-9 normalized
solver comparisons at a 600-second external time cap. Run the new
`run_suite_k9.sh` there after building the degree-9 C solver and obtaining
the same public solver versions. The screen uses separate pinned CPUs;
the C solver is also measured in isolation. Five repetitions each for
C (both batches), CP-SAT integer, CP-SAT Boolean and CaDiCaL; two for
Kissat; one for GenReg. See the directory README for details.
Run `python3 data/external_comparison/verify_all.py` to check the raw
verifier and outcome records and regenerate all timing summaries.

## Extended GenReg degree-8 observation

The 600-second capped rerun on the same host is now included in the comparison.
The earlier 60-second run remains archived as a separate censored observation.
Reproduce the additional run from data/external_comparison/ with
    taskset -c 0 python3 run_genreg.py 8 long600 600
(adjust CPU number if needed). Run python3 verify_all.py to reconstruct all
85 records. The solver code is unchanged. Neither timeout establishes infeasibility.

## Additional Kissat trials and solver branding

The implementation is named Less-is-Moore in the manuscript. A second
Kissat K=9 screening batch (three concurrent trials on CPUs 4, 6, 8)
completes the five-trial measurement series. The original two results
and all other timing data remain archived. Reproduce the additional
batch with data/external_comparison/run_kissat_k9_extension.sh in a
fresh copy. All 88 timed records are checked by verify_all.py.
The specialized solver source is unchanged.

## Additional unrooted-symmetry experiment

The 3,072-job K=9 extension is archived in solver/evidence/next_round/unrooted_3072/. Reproduce using the historical versions/next_round_dirty2 source and run_3072.py as described in the accompanying README. Five matched full-search pairs, four workers, CHECK=1; all ten completed. Median reference/variant wall times are 1.000140 and 14.714105 s. Original solver code remains unchanged.

## JGAA revision cycle 2: cumulative kernel experiment and source audit

Verify the archived data and reproduce the new measurements separately from any
other CPU-intensive workload:

```sh
python3 scripts/verify_cycle2.py
python3 scripts/verify_symmetry_witnesses.py
python3 scripts/repeat_ablation.py \
    --snapshots versions/path_kernel/experiments \
    --output results/cumulative9 --cpus 0,1,2,3 --repeats 5
python3 scripts/audit_symmetry.py --solver solver --output results/symmetry
```

Choose four allowed logical CPU IDs for the timing experiment (see
`taskset -pc $$`). The symmetry test defaults to the first allowed CPU.
The stage experiment makes a temporary instrumented source copy for an untimed
ordered-frontier manifest; the flag is absent during timed runs. Archived
snapshots are historical experimental implementations, not the current
crash-safe production solver. All 60 runs must exhaust 555 jobs and reproduce
each stage's exact node/assignment counts. Wall times will vary.
`data/jgaa_cycle2/repeated` contains raw logs, full ordered manifests, exact
statistics and compiler configuration. `data/jgaa_cycle2/symmetry` contains
the independent physical-edge witnesses, cap tests and prefix enumeration.
The source audit is in `data/jgaa_cycle2/implementation_audit.md`. These checks
are not a formal unsatisfiability certificate for arbitrary degrees.

### Completed degree-10 L6 measurement and reproduction

For k=10 L6, use the same sum-to-J B variant and the same 1,536 requested
jobs as the completed L12 experiment, not the 128 jobs per thread default.
If the original pinned binary is available, prefer it (SHA-256 recorded
in `data/k10_completion/config.json`); use its original shuffle seed and
a fresh run directory. Otherwise, a documented rebuild is:

```sh
cd versions/sum_to_j
export OMP_DYNAMIC=false OMP_PLACES=cores OMP_PROC_BIND=close
make run K=10 CHECK=1 EXTRA='-DSUMJ_DIRTY=2' THREADS=6 JOBS=1536 \
    SHUFFLE=57 CHECKPOINT_SECONDS=120 RUN_DIR="$HOME/moore_runs/k10_L6"
make audit K=10 RUN_DIR="$HOME/moore_runs/k10_L6"
cmp "$HOME/moore_runs/k10_L6/frontier.txt" ../../data/k10_completion/frontier.txt
```

The expected result is 932/932 durable exhaustion records, 4,064,117,862
worker nodes and 15,549,832,006 assignments. Record the pinned binary hash,
exact flags, full cumulative wall time, manifest and job profile. A new
compilation need not be byte-identical to the historical binary. Do not mix
the old L12 and fresh L6 run directories. Re-run the same make command after
an interruption to resume the L6 search. The completed L6 measurement is now
archived in `data/k10_L6/`. To verify both complete computations, run
`python3 scripts/verify_k10_parallel.py` from the artifact root (`ai_optimized/` in the full repository). The six-worker
run takes 50,194.155274 s; the twelve-worker run takes 55,875.553225 s of
cumulative process wall time. Every per-job node and assignment count agrees.
The timings are one observation per worker configuration; actual affinity and
clock frequencies were not recorded. No additional long run is needed to audit
the reported results.

## Completed partial-structure extendibility benchmark

The 49 reference-labelled degree-7 partial permutation systems include one
extendible and 48 nonextendible simultaneous-coordinate-conjugacy classes.
The reference answers are independently regenerated by
`python3 scripts/verify_partial_extendibility_design.py`.
The actual benchmark, with C and optional CaDiCaL drivers, exact pinned
inputs, and all 2,058 archived trial records, is in
`data/partial_extendibility_benchmark/`. See its README for reproduction
instructions. All C per-case outcomes, nodes and assignments agree on L1
and V1, at both CHECK=1 and CHECK=2; all SAT witnesses pass graph and pin
verification. The three timed C configurations visit 1,860, 1,279 and
1,147 nodes respectively. The final kernel reduces aggregate assignments
from 5,897 to 3,129. The underlying production solver is unchanged.

Verify the full record from the artifact root (`ai_optimized/` in the full repository):

    cd data/partial_extendibility_benchmark
    python3 verify_results.py results/V_check2 results/V_timing \
        results/extendibility_L1_check2 results/extendibility_L1_timing

The main data verifier also calls this audit. Newly archived compiler
command arguments contain neutral placeholders for local paths. The
instrumented source is checked byte-for-byte, compiler switches are
checked, and summary time statistics are compared numerically within
floating-point rounding tolerance across Python versions; exact counts,
labels and per-case raw/log agreement are not relaxed.
