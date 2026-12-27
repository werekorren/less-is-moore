# Coordinated pause and simplified workflow — December 2026

This release changes recovery, profiling and the command-line workflow,
not the graph search, residual symmetry, propagation, or validation rules.

## Quick start (Linux/WSL)

```bash
make run K=10
```

Defaults: CHECK=1, optimized CPU algorithm, C11/GCC/OpenMP,
-O3 -march=native -mtune=native -flto, status every 30 seconds, compact
status detail, automatic depth bins, exact depth-node accounting for
K<=11, approximate sampled depth accounting at higher degrees. The
runner detects available logical CPUs, requests 128 jobs per worker,
sets OMP_DYNAMIC=false, OMP_PLACES=cores, OMP_PROC_BIND=close (only when
not explicitly specified in the environment), and with the Makefile
uses deterministic shuffle seed 57. Periodic checkpoints every 120
seconds. New runs use run_k10/ (or run_k<K>/ with another degree).
Use a native Linux run directory in WSL for reliable fsync/rename/lock.

Recommended explicit examples (starting points, not measured optima):

```bash
make run K=10 THREADS=12 JOBS=3072 RUN_DIR=~/moore_runs/k10_laptop
make run K=10 THREADS=32 JOBS=4096 RUN_DIR=~/moore_runs/k10_desktop
```

Press Ctrl+C once, wait for the coordination/commit acknowledgement,
then repeat the command. `make resume` is an alias for `make run`.
Existing runs retain their exact pinned executable and requested
frontier size. Threads, shuffle and checkpoint interval may change,
but an explicitly different target will be rejected. A changed compile
option does not change an existing run's pinned binary; choose a fresh
RUN_DIR if you intentionally want to benchmark another solver build.

```bash
make audit K=10 RUN_DIR=~/moore_runs/k10_desktop
```

The audit returns nonzero for an incomplete search. A normal deliberate
pause exits with status 130, not success/exhaustion. GNU make may report
a nonzero or interrupted recipe status after the runner has safely
paused; inspect the `PAUSED` acknowledgement rather than interpreting
make's exit status as an invalid checkpoint.

To disable *periodic* writes but keep the final coordinated checkpoint:
`make run K=10 CHECKPOINT_SECONDS=0`. Use CHECKPOINT_SECONDS=60 or
another positive value for more frequent recovery after unplanned
power loss. Bare binary invocation remains nonpersistent; for deliberate
or accidental recovery always use run.py or make run/pilot.

## What Ctrl+C does

The POSIX signal handler only sets a lock-free atomic flag. No file
operations, allocations, locks or stdio occur in the C signal handler.
Workers already poll for stop at the safe top of the iterative DFS loop.
At the next such poll (at most 1,024 DFS node entries), each active worker
writes the current entire continuation, decision frames, reversible
state, counts, and sampled or exact histogram cursor. It fsyncs the
temporary file, atomically renames it, fsyncs the directory, and returns
a distinct paused result. fsync interrupted by a signal is retried.
A worker that exhausts its subtree before reaching the poll writes its
normal durable completion record. No new frontier job is started once
a worker observes the pause flag. Already queued jobs remain queued.
The parallel region joins before a pause is acknowledged.

SIGTERM has the same cooperative behavior. The Python supervisor installs
its own handler, forwards a targeted or process-group signal to the
child, and waits for the solver instead of abandoning it on
KeyboardInterrupt. It blocks SIGINT/SIGTERM across exec until the child's
handlers are installed, eliminating the exec/startup signal race. Both
processes remain in the same process group, so an actual SIGKILL acts
as before. Multiple Ctrl+C requests are idempotent while the handlers
are active. Do not send SIGKILL or close/kill the machine before the
acknowledgement if you intend a zero-rework stop.

The user-visible lines include individual durable pauses:

```text
Paused job 17: nodes=... assignments=... frames=... (durable)
PAUSED frontier: ... active jobs saved at safe DFS boundaries
PAUSED: active DFS continuations committed and audited; rerun the same command to continue.
```

Pause is never labeled an exhausted search or "No graph found". The
wrapper audits the complete manifest and all genuine completion records
and active snapshots after the workers have joined. The per-job saved
counts are identical to the worker's exit counts. The previous checkpoint
remains the fallback in case of an involuntary interruption during the
save. No hard real-time latency is guaranteed if a single search node
or filesystem I/O is slow. The zero-rework property concerns accepted
worker DFS nodes/assignments; frontier construction, root replay,
validation, and loading state are repeated on restart. At a sampled
depth stride, the partial heatmap at pause is only a preview; the
restored final histogram matches the uninterrupted reference.

## Simplified profiling and tuning

No compiler PGO instrumentation is necessary for these parameter
measurements. The standard optimized executable always collects the
search/worker counters and depth profile. Defaults retain CHECK=1.

```bash
make profile K=9 CORES=6
# On the 16-core machine:
make profile K=9 CORES=16
# Shorter sweep with separate filename:
make profile K=9 CORES=6 TUNE_REPEATS=2 TUNE_OUTPUT=laptop.csv
```

The alias `make tune` behaves identically. The tuner detects available
physical core groups from Linux topology when CORES is omitted and
limits prespecified thread counts to available logical CPUs. These
sweeps exhaust K=8 or K=9; using a full sweep at K=10 is intentionally
rejected by the Makefile. The default profile file is
`moore_k9_tuning.csv` (degree-adjusted), with raw logs in its
corresponding directory. Select parameters based on median wall time
rather than nodes/s alone.

For longer workloads, a timed persistent pilot is safer:

```bash
make pilot K=10 THREADS=32 JOBS=4096 PILOT_SECONDS=300 RUN_DIR=~/moore_runs/pilot32
```

The default duration is 300 seconds. GNU timeout sends SIGINT, never
SIGKILL by default. Allow time beyond the specified duration for all
workers to save and for the audit. The same directory can later be
resumed for full search. For paired hardware comparisons use distinct
run directories, the same binary/target and shuffle seed, and compare
actual work, complete job-duration distribution and censored partial
jobs. The K=9 tuner is useful for overall settings but not a proof of
the optimum for K=10.

Every persistent run automatically stores:

| File | Meaning |
|---|---|
| solver | Exact executable used by this run; independent of later builds |
| run.log | Appended solver status and termination messages |
| job_profile.csv | Every frontier ID, state exhausted/saved_partial/queued, nodes, assignments, worker seconds, worker throughput and path |
| run_history.csv | One row per acknowledged invocation: threads, requested/actual frontier, wall time, completed and saved counts, newly durable node/assignment work, result |
| moore_k10_depth.csv/.tex/.png | Depth profile produced at normal termination or deliberate pause (partial if paused) |
| config.json, frontier.txt, done/, active/ | Authoritative identity and durable coverage data |

The profiling CSVs are automatically updated at audit/start and after
a successful acknowledged stop; run history is appended at stop. They
are summaries, not authoritative recovery state. After a sudden crash,
the profile files may be stale until the next audit. An acknowledged
pause has exact newly durable progress; elapsed worker times include
overhead and exclude work lost after a prior unplanned interruption.
Keep backups of the entire stopped run directory including solver.
The runner also performs a protocol handshake against the binary before
supervising it, so it cannot silently assume an older executable handles
SIGINT correctly. Old native snapshots remain tied to their old binary
and runner; finish an existing old-version run with its original tools,
or migrate only genuine completed records using the documented migration
tool (do not discard active snapshots accidentally).

## Verification

The full reference regression and prior SIGKILL tests passed with the
new protocol. K=7 independently checked; K=8 and K=9 exact counts at
CHECK=0/1/2 retained. K=9 at target128 and CHECK=2:
117 real frontier paths, 170,707 nodes and 631,790 assignments.

Three actual stop/restart tests:

| Signal | Threads | Periodic interval | Forced saved jobs | Signal-to-audited-stop (s) |
|---|---:|---:|---:|---:|
| Process-group SIGINT (repeated) | 4 | 0 | 4 | 0.0688 |
| SIGTERM targeted to Python supervisor | 2 | 0 | 1 | 0.0638 |
| Process-group SIGINT | 1 | 0.005 s | 1 | 0.0639 |

In the first pause the durable completed jobs held 13,344 nodes and the
four snapshots held 10,240 nodes, totaling the exact reported 23,584
nodes. The 96,979 assignments likewise exactly matched. At every pause,
each forced snapshot's nodes/assignments equaled the corresponding
exiting worker's counters. After final resume (four threads, using
the pinned solver rather than the original build path), all 117 job
records and every depth bin exactly matched the uninterrupted reference.
Older snapshots waiting in the queue remained intact after worker count
changes. A migration of 78 previous-version completions plus 39 new
searches again yielded the same exact results.

## Performance

Tests on the same virtual AMD EPYC 9V45 host as before, not either physical
target system. K=9 target128, CHECK=1, four workers, five repeats per arm,
paired alternating runs. All 170,707 nodes / 631,790 assignments identical.

| Version | Median C wall (s) | Observed range (s) | Median whole runner elapsed (s) |
|---|---:|---:|---:|
| Prior checkpoint-enabled version | 1.147945 | 1.119526–1.190560 | 1.220110 |
| Coordinated pause version | 1.136563 | 1.113277–1.208932 | 1.215188 |

No measurable steady-state slowdown relative to the prior release.
The added signal check is one relaxed atomic load at the pre-existing
1,024-node poll point. During normal execution it performs no I/O.
Profile export happens outside the search, not per node. A separate
five-repeat interval stress test measured:

| Interval | Median wall (s) | Observed range (s) |
|---|---:|---:|
| Disabled | 1.131723 | 1.087247–1.229646 |
| 120 seconds | 1.090797 | 1.051294–1.204057 |
| 0.05 seconds | 1.144757 | 1.108651–1.270113 |

These short tests have timing variation; they do not prove zero overhead.
The default interval does not fire during K=9 short jobs. The previous
K=10 identical-subtree measurements provide actual write latency:
2.93 ms mean durable commit time, with 1-second stress interval
incurring about 6% wall penalty. The latest coordinated pause adds
no new periodic writes relative to that implementation.

Reproduce with:
```bash
make test
make test-checkpoints
python3 graceful_tests.py --output graceful_test
python3 graceful_tests.py --output sampled_test --stride 65536
python3 graceful_probe10.py --output graceful_job10
python3 checkpoint_tests.py --benchmark --output ckbench9
python3 checkpoint_compare_previous.py --previous-source ../previous_solver --output comparison
python3 graceful_tests.py --output pilot10_test --pilot 90 --threads 6 --target 768
```
All output directories must be new. See benchmarks/graceful/ for raw logs.

## Updated K=10 evidence and runtime estimate

A real shuffled production pilot used six workers, CHECK=1,
target 768 / actual 487 jobs (same exact frontier SHA256 as the previous
release), seed 57 and a 90-second deliberate interruption. The new
wrapper reported:

| Quantity | Value |
|---|---:|
| Exhausted jobs | 3/487 |
| Saved active jobs | 6 |
| Previously exhausted nodes | 2,664,836 |
| Saved active nodes | 13,360,128 |
| Total durable nodes | 16,024,964 |
| Total durable assignments | 62,221,987 |
| C wall time | 90.276 s |
| Actual runner wall time | 90.278 s |
| Forced checkpoint bytes | 234,740 |
| Aggregate worker commit time | 0.028521 s |
| SIGINT to acknowledged audited stop | 0.0671 s |

The six saved continuations match their actual worker exit counts.
The three finished jobs took 11.8, 24.4 and 71.2 worker-seconds.
Four active jobs were already at 90 seconds; their eventual durations
are unknown. The other active ages were 18.8 and 53.8 seconds.
It would be incorrect to extrapolate 3/487 completions as an exact
fraction of total computation. This test provides a measured aggregate
durable rate of about 177,500 nodes/s for those six virtual-host workers,
not a measured total node count for K=10.

The previous laptop/desktop historical run was incomplete after
61d22h04m, 412/487 jobs and about 2.064e12 visited nodes. The earlier CPU
algorithm-engineering release measured a 23.51x complete K=9 wall-time
speedup and a 24.2x speedup in three matched, smaller K=10 subtrees
(see BENCHMARKS.md). The latter are deliberately selected deeper
subtrees, not an unbiased full-search speedup estimate. This pause
release does not alter the search tree or intentionally speed up search.

A useful planning scenario assumes a prior full K=10 runtime of
60–90 days (user's 2–3 month working estimate, not an observed completion)
on the 16-core/32-thread machine. For possible end-to-end speedup S,
the desktop runtime is that historical duration divided by S. The
6-core/12-thread laptop column additionally assumes similar effective
throughput per physical core and ideal scaling by 16/6.

| Assumed full-K10 speedup | Desktop (days) | Laptop (days) |
|---|---:|---:|
| 10x | 6–9 | 16–24 |
| 20x | 3–4.5 | 8–12 |
| 23.5x | 2.6–3.8 | 6.8–10.2 |
| 30x | 2–3 | 5.3–8 |

For practical planning I would tentatively use about 4 days on the
desktop and 10–12 days on the laptop, conditional on a roughly 20x
whole-search improvement and comparable per-core speed. This is a
scenario, not a statistically calibrated confidence interval or a
guaranteed ETA. The real runtime can substantially exceed these values,
particularly if the hard tail dominates. The checkpoint layer makes the
actual measurement feasible without losing a multi-day experiment.
A 6–12 hour randomized/shuffled pilot on the real hardware followed by
analysis of job_profile.csv (including the censored saved jobs) is the
next step; do not treat early cheap jobs as representative or count only
exhausted jobs for a throughput estimate.

## Additional final checks

* Fixed K10 job 17: actual SIGINT with periodic writes disabled forced
  one durable save at 65,536 nodes / 302,310 assignments. Acknowledgement
  latency 0.0649 s. Resuming yielded 1,170,317 nodes, 5,427,622 assignments,
  depth digest af813faab6784e4c and all raw histogram bins equal to the
  previous uninterrupted reference. Only this one subtree was exhausted.
* The complete K9 exact-depth and sampled-depth (stride 65,536) test
  suites were repeated after the status-percentile correction. All 117
  paths matched the uninterrupted reference exactly. In one earlier
  sampled test the stop arrived between jobs, so no worker needed a
  forced save; completed records were durable and final reference counts
  were identical. The test was corrected to allow this legitimate case.
* Genuine process-group SIGINT sent to `make run K=10` saved all four
  workers: 151,552 nodes; GNU make returned an interrupt status only
  after the runner's acknowledged pause. The automatic timed pilot
  saved all four workers at 308,224 nodes and exited the recipe normally.
  Tested cached identical builds, audit, resuming with the original build
  executable removed (pinned copy retained), and a short tuning CSV sweep.
* Final status change: consistent upper-tail percentile indexing for
  small sample counts; no effect on the search rules or the safe-point
  snapshot path. The earlier timed comparison predates this status-only
  correction. The full exact and sampled pause tests were rerun afterward.

Use `make test-graceful` for the default automated K9 SIGINT/SIGTERM
integration test, or `GRACEFUL_TEST_DIR=some_new_directory` to choose
its location.
