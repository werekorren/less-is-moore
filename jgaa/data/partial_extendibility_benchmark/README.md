# Less-is-Moore: degree-7 partial-structure extendibility benchmark

The 49 cases fix the normalized reference-star identity blocks and the
two complete permutation blocks P_23 and P_24. There is 1 extendible and
48 nonextendible classes. The original solver sources have been copied
unchanged from the Cycle 5 reproducibility repository. This standalone
benchmark does not overwrite your regular solver or long-run checkpoints.

## Quick reproduction on Ubuntu/WSL

From the extracted benchmark directory:

    sudo apt update
    sudo apt install build-essential python3

(Only necessary if GCC and Python 3 are missing.)

    mkdir -p "$HOME/moore_runs"
    python3 run.py --output "$HOME/moore_runs/extendibility_L1_check2" \
        --check 2 --repeats 1 --timeout 10
    python3 run.py --output "$HOME/moore_runs/extendibility_L1_timing" \
        --check 1 --repeats 5 --timeout 10
    python3 verify_results.py "$HOME/moore_runs/extendibility_L1_check2" \
        "$HOME/moore_runs/extendibility_L1_timing"

Output directories must not already exist. Use different paths if rerunning.
The runner pins itself and child processes to one allowed logical CPU
(lowest numbered by default); --cpu N chooses another allowed CPU.
It sets OMP_DYNAMIC=false, OMP_PLACES=cores, OMP_PROC_BIND=close,
OMP_NUM_THREADS=1 itself. Every trial is a fresh process. Case/solver
order is reproducibly shuffled, seed 57. Use --cases 0 2 17 48 for a
pilot instead of the full suite if desired. The offline full-suite
verifier requires all 49 cases, so do not pass it a pilot directory.

## Optional independent SAT comparison on the same laptop

The C-only tests use just GCC and standard-library Python. SAT requires
python-sat with CaDiCaL 1.9.5 support. Since SAT is already measured on V,
a laptop C-only reproduction is sufficient as an additional platform check.

    sudo apt install python3-venv
    python3 -m venv "$HOME/moore_runs/extendibility_venv"
    source "$HOME/moore_runs/extendibility_venv/bin/activate"
    python -m pip install python-sat==1.9.dev27
    python run.py --output "$HOME/moore_runs/extendibility_L1_check2_sat" \
        --check 2 --repeats 1 --timeout 10 --sat
    python run.py --output "$HOME/moore_runs/extendibility_L1_timing_sat" \
        --check 1 --repeats 5 --timeout 10 --sat
    python verify_results.py "$HOME/moore_runs/extendibility_L1_check2_sat" \
        "$HOME/moore_runs/extendibility_L1_timing_sat"

If the exact package version is not available for your Python version,
install a supported python-sat version exposing cadical195 and record
the version; the runner records it automatically. No pip package is
needed for the C-only run or offline verification of archived V results.

## Methods and comparability

All configurations start with the same 36 identity assignments and 12 pins.
The C driver bypasses extra first-row normalization and symmetry pruning
that could exclude pinned completions, and uses the production DFS and
filters. It compiles from an exact copy of production moore_matrix.c
modified at one point solely to observe whether the root branches. No
production kernel, branching decision or pruning rule is changed by
that instrumentation.

C configurations, all from the same final archived source:
- short_cycle: PATH_COVERAGE=0, FAST_BLOCK_MATCH=0, FAST_DIRTY=0 (ordinary
  block matching, MRV, singleton propagation, reversible forbid counters).
  This is NOT the original human fixed-order baseline.
- composed: PATH_COVERAGE=1, PATH_DUAL=0, PATH_BRANCHING=0,
  FAST_BLOCK_MATCH=0, FAST_DIRTY=0 (including the reference-group matching
  and composed-path filters in the ordinary coordinate view).
- final: standard retained final-kernel defaults, except the incompatible
  symmetry restrictions disabled identically across all C configurations.
  This is a staged comparison, not a pure one-flag isolation of the dual
  representation, since final changes branching and matching together.
- cadical195: existing independent Boolean encoding, with the five
  incompatible first-row unit clauses removed and the twelve specified
  pin clauses inserted. No HS reference labels enter the solver inputs.

CHECK=2 audits the C pinned root state and successful full state, samples
full state every 16 nodes and enables matching/path witness checks.
CHECK=1 is the normal measured validation mode. The driver verifies pins
after search and graph validity on SAT. The Python runner then independently
verifies every SAT graph, normalized labels and pinned edges. DFS counts
include root visits and propagation assignments after the twelve pins,
but exclude setup assignments. Phase "pins" means contradiction while
inserting mandatory edges; "root" means solved before a first root
branch, "dfs" means the root branched. SAT decisions are a different
metric from C search nodes, so no fictitious comparable node count is
provided.

## Results and time boundaries

Archived V data: AMD EPYC 9V45 virtual CPU, GCC 14.2.0, one logical CPU,
PySAT 1.9.dev27 with CaDiCaL 1.9.5. The V correctness suite has 196 trials;
the V timing suite has 980. All 1,176 classified correctly. No timeouts.
All graph witnesses passed physical edge checks. Work counts agree
exactly per case across validation levels and repetitions.

Wall in raw.csv is internal setup + search in seconds, excluding program
startup and post-search witness printing/verification. Process_wall
is the subprocess elapsed time including startup and output (excluding
the Python runner's separate witness validation). SAT setup includes
CNF construction and solver initialization; Python imports are outside
that internal interval, but included in process wall. The metrics in
summary.csv are sums of per-case median times over repeats, not a
single measured suite wall time. Compare internal times with internal
times, and whole-process times with whole-process times.

Archived V CHECK=1 results, one positive and 48 negative instances combined:
  short_cycle: 1860 nodes, 5897 assignments, 0.020617787 s internal sum,
               0.127561418 s process sum.
  composed:    1279 nodes, 3602 assignments, 0.014245361 s internal sum,
               0.119317822 s process sum.
  final:       1147 nodes, 3129 assignments, 0.009577042 s internal sum,
               0.115473506 s process sum.
  cadical195:  0.670044707 s internal sum, 2.948887338 s process sum.
No case was rejected during pin insertion or resolved before a first
C root branch. Negative runtime sums exclude the one positive case in
the separate summary.csv rows.

The independent labels derive from uniqueness of the Hoffman–Singleton
graph and exhaustive enumeration of rooted group roles. The two archived
verified graph matrices reproduce all reference labels (49 cases).
The reference graph is not used to seed or prune any tested search.

## Additional L1 reproduction and combined audit

The completed L1 runs used a single logical CPU of the Intel Core
i7-10750H laptop under WSL, GCC 11.4.0, no SAT comparison. The 147 CHECK=2
and 735 CHECK=1 trials all agree exactly with V on every case's C
outcome, nodes and assignments. All return witnesses are independently
verified. L1 sums of per-case median times (internal / whole process,
seconds) are short_cycle 0.0234573 / 0.227707, composed 0.0172057 /
0.2248481, final 0.0102231 / 0.2138623.

The original verifier compared the summary CSV byte for byte; Python 3.12
and earlier Python versions may differ in floating-point summation by a
few units in the last place. The revised verifier accepts only numerical
rounding differences (relative tolerance 1e-14, absolute 1e-16 seconds)
in derived timing summaries, not differences in counts or raw records.
It additionally verifies build flags and generated C source. Recorded
timing rows and the solver are unchanged. Archived build commands use
neutral directory placeholders; reproduce fresh builds with run.py.

    python3 verify_results.py results/V_check2 results/V_timing \
        results/extendibility_L1_check2 results/extendibility_L1_timing

## Audit existing V results

    python3 verify_results.py results/V_check2 results/V_timing

The verifier regenerates both candidate CSVs from the two input graphs,
reconciles all log results and raw CSV rows, checks every SAT witness,
verifies completeness and summary statistics, and compares exact per-case
C work at both validation levels. No solver binary is needed for this audit.
Archived raw data and source are included, but not compiled binaries.
Any timeout in a new run is marked UNKNOWN and prevents a successful
full-suite audit. Never treat a timed-out case as UNSAT.

## Files

- run.py: build and benchmark driver (full suite by default).
- pinned_driver.c: test-only interface to production kernel.
- solver/: unchanged original kernel files required by the driver.
- sat_driver.py, reference_boolean.py: optional independent comparison.
- data/: candidate generation and independent labels from two verified matrices.
- verify_results.py: offline audit, including pinned graph checks.
- results/: V and L1 check and timing logs, summary, flags and audit reports.
