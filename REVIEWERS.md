# Reviewer guide

This guide is the shortest path to checking the computational evidence accompanying the current Less is Moore manuscript. The one-command audit and the GitHub workflow execute the same checks and create the same report. The current artifact in `ai_optimized/` retains the current solver, its necessary historical measured revisions and the archived evidence. Only a redundant development revision has been moved out of the active tree; see the [version audit](ai_optimized/versions/README.md).

## 1. Get the code

Use the exact release tag or commit cited by the manuscript. For the revised manuscript, download the v2.1 source ZIP from [GitHub Releases](https://github.com/werekorren/less-is-moore/releases), extract it, or use:

```sh
git clone --branch v2.1 https://github.com/werekorren/less-is-moore.git
cd less-is-moore
```

The original arXiv implementation in `ai_optimized/v1_arxiv/` is a separate, unchanged snapshot and is not part of this verification procedure.

## 2. Run the audit

The default reviewer profile requires Linux (including Ubuntu under WSL), Python 3.9+, GCC with OpenMP, GNU Make, and standard command-line tools. No third-party Python package, SAT solver, internet connection or GPU is needed after obtaining the repository. On Ubuntu, if these tools are not already installed:

```sh
sudo apt install build-essential python3 git
```

From the repository root, run:

```sh
python3 verify.py
```

The command writes a uniquely named report directory below `reviewer-results/` and prints each check's status. All tests run in a temporary copy of the checksum-listed artifact, so earlier build products and future local experiments cannot silently substitute for archived records. The verifier checks the original and the tested copy again at the end.

If you only want to inspect archived data without compiling C:

```sh
python3 verify.py --profile data
```

For an automated or repeatable invocation, specify a new output directory:

```sh
python3 verify.py --output reviewer-results/run-01
```

The output path must not already exist. An exit code of 0 means every check selected by that profile passed; a nonzero exit code means failure or inability to perform the audit. A data-only pass does not imply that omitted compiler tests passed. `--help` lists the options.

## 3. Read the report and evidence

| Output | How to use it |
|---|---|
| `report.md` | Clear pass/fail/skip table, actual observed values, what each check establishes, and limitations |
| `report.json` | Versioned machine-readable summary, profile, completion flag, revision, toolchain, per-check results, evidence type and relative paths |
| `logs/` | Full commands and raw stdout/stderr. These contain diagnostic details, recorded statistics and assertion messages. |
| `evidence/` | Regenerated CSVs, figure coordinates, new graph/search logs, frontier files, checkpoint accounting and available textual build flags |

For example, after a successful default audit, the JSON should report `schema_version: 1`, `complete: true`, `status: PASS`, `environment.profile: reviewer`, and a summary with zero failures and skips. The process exit code is the primary automation contract; validate both the profile and `complete` field before consuming JSON. Reports are updated as steps finish, including when a check fails. The output directory does not contain a second copy of the entire archive or generated executables.

## 4. What is checked

| Evidence group | What the automatic reviewer profile does | Interpretation |
|---|---|---|
| File integrity and coverage | Checks each SHA-256 payload; in a Git clone ensures every tracked current-artifact file in `ai_optimized/` is covered (except the manifest itself and the separate `v1_arxiv/` subtree). Rechecks the original and test copy after execution. | Confirms exact available bytes and completeness of the archived file list, not the truth of every claim. |
| Archived timing and experimental records | Recomputes primary statistics, checks raw logs and verified matrices, checks the degree-10 L6/L12 job accounting, reconstructs external comparison CSVs, checks all 60 cumulative-kernel repeated logs and the 360-run dirty-check experiment. | Reanalysis of existing evidence; not new timing trials. Censored external trials remain censored. |
| Symmetry and partial extendibility | Checks 46,200 prefix permutations, 304 witnessed deletions, 932 capped tests, 49 independently labelled two-block classes and associated archived trial results. | Independent finite checks of the recorded structures and graph witnesses, not a proof of every possible pruning case. |
| Figure coordinates | Regenerates ablation and degree-10 matched-work distribution CSVs. | Reproducible numerical input for plotting, not an automatic check of manuscript typesetting. |
| Fresh small-degree searches | Builds the measured `sum_to_j` and latest solver at CHECK=2; verifies the degree-7 matrices and requires complete degree-8 and degree-9 exhaustion with exact work counters. Builds the human baseline and independently verifies its new degree-7 graph. | Fresh constructive evidence at small degrees; elapsed times need not match the manuscript's machines. |
| Matching and regression | Checks 24,000 path/block matching instances against exhaustive subset-DP oracles and runs the solver regressions at CHECK=0, 1 and 2. | Fresh bounded implementation checks. |
| Recovery | Exercises SIGINT/SIGTERM recovery and compares the resumed degree-9 search with an uninterrupted reference. | Demonstrates exact checkpoint recovery on the test cases. |
| Degree 10 | Regenerates all 932 ordered frontier paths byte-for-byte, then replays jobs 0, 345 and 346 at CHECK=2 and matches paths, nodes and assignments to records. | A limited fresh replay plus archival coverage/accounting audit. Not a complete fresh degree-10 search. |

The report distinguishes archived record checks, independent verification, new executions and limited fresh replays. Its numerical observations come from the program output or regenerated files, rather than a static assertion that each experiment was successful.

## 5. GitHub Actions (no local installation)

Open [Actions → Reproducibility audit](https://github.com/werekorren/less-is-moore/actions/workflows/reproducibility.yml) or the check on the manuscript's pull request. Select the workflow run for the revision you are reviewing. The job summary renders `report.md`; the **Artifacts** section provides a ZIP containing the report, JSON, logs and generated evidence. A failed run also publishes its partial report and available logs. Reports are kept for the artifact retention period, so save a copy if needed for permanent reference.

The workflow calls exactly `python3 verify.py --profile reviewer --output reviewer-results/ci` for normal pull requests and main-branch pushes. Once the workflow is on the default branch, manual workflow dispatch can select the data-only profile. The workflow also runs unit tests for the audit driver itself. Local and hosted verification therefore share one executable definition of the checking procedure.

## 6. Reproducing individual experiments or the complete search

The [archived artifact guide](ai_optimized/README.md) maps the manuscript's tables and figures to their source files and contains the detailed commands for exact historical revisions, external solvers, matched comparisons and longer searches. Consult the [validation record](ai_optimized/VALIDATION.md) to distinguish new experiments from archived measurements. The solver's [Makefile](ai_optimized/solver/Makefile) and the historical Makefiles specify build and validation settings.

The full degree-10 calculation is intentionally not an automatic audit step: it is a long-running, checkpointable computation. Follow the [degree-10 instructions](ai_optimized/README.md#degree-10-quick-audit-vs-full-rerun) if a complete independent rerun is desired. Preserve the resulting pinned executable, full frontier, durable records and logs. A selected replay or an accounting check alone does not provide a full independent UNSAT certificate.

## 7. Limitations and reporting issues

- Historical timings are machine-dependent; the default procedure checks functional results, not reproduction of numerical runtimes on unrelated hardware. External SAT/CP-SAT/GenReg and girthDiamGen solvers are not reinstalled or freshly rerun by default.
- Some historical records and the original degree-10 executable are unavailable; they are identified in the [artifact guide](ai_optimized/README.md) and [data README](ai_optimized/data/README.md). The degree-10 L6 durable ledger and archived L12 profile are checked to the extent available.
- No formal proof of every pruning decision, complete independent UNSAT certificate for degree 10 or proof of degree-57 non-existence is claimed by this audit.
- Current solver code and raw experimental records are unchanged; the checksum manifest covers the curated current artifact. The original arXiv snapshot and root-level automation are versioned separately. Report output is never part of the archived source snapshot.

When reporting a discrepancy, provide the exact Git revision, audit profile, `report.json` and the relevant log(s), plus any requested generated evidence. Do not edit the archival data or checksum manifest to make a test pass.

The v2.1 [paired girthDiamGen comparison](ai_optimized/data/external_comparison/girthdiamgen/) is audited in both profiles. Ten graph witnesses, 44 final trial records and the derived statistics are checked, including the two degree-10 timeouts and two allocation-related errors; no external tool is needed for verification. The report includes the reconstructed CSV and exact source-hash check. Use that directory’s README for optional fresh runs.
