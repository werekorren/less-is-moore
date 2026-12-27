# Degree-10 exhaustion evidence

The four files config.json, frontier.txt, job_profile.csv, run_history.csv
are the original user-provided files, unmodified. The three
k10_*.csv files contain transcriptions of the completed computation’s terminal output and are retained for cross-checks.

Run:

    python3 verify_frontier.py
    python3 verify_summary.py

The manifest hash, exact 932 replay paths, IDs and statuses, worker seconds,
and both durable-work increments agree. The two recorded wall times sum
to 55,875.553225 s. This is the cumulative recorded execution time, not the
time between start and end on a wall clock including the interruption.
The regeneration and three validation-level-2 replay checks are recorded
in regenerated_frontier.txt and replay_job_*.log. The regeneration used
the archived Sum-to-J revision and target 1536 with one worker. This is
a byte-for-byte frontier reproduction but not a verification of the
original laptop binary hash, since the original pinned executable has
not been supplied. Job 0 was immediately contradictory; jobs 345 and 346
reproduced nonzero counts. Only these three subtrees were rerun, not the
entire search. The profile accounting is an audit of the reported data,
not a certificate for every DFS pruning decision.

Archive the original done/ records, pinned solver, source/build flags,
run.log, and complete moore_k10_depth.csv before public release for
maximum reproducibility. Do not substitute any earlier pilot histogram.
The run directory can be audited on the original machine with
`make audit K=10 RUN_DIR=run_k10`.
