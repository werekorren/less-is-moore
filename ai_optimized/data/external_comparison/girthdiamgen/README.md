# Less is Moore: independent comparison with girthDiamGen
Date: 2026-12-28. This benchmark is included in v2.1; the published v2.0 release remains unchanged. It supports the paired comparison in the revised manuscript.

## Quick audit (no compilation, no network)

From the repository root, `python3 verify.py` or `python3 verify.py --profile data` includes this check in the main report. To check this comparison alone, run the following in this directory.
```bash
bash check.sh
```
This first checks the archived SHA-256 file manifest, then reads the JSON and raw stdout/stderr for every final trial, checks the command and decision flags, rechecks graph6 and adjacency-matrix witnesses, checks complete frontier/counter records for the specialized solver, verifies the explicit distinction between exhaustion, timeouts and errors, and reconstructs `results.csv` in a temporary file to compare the archived table exactly for labels, counts, classifications and raw elapsed strings, allowing only a 1e-12 absolute/relative rounding tolerance for derived floating-point statistics. The output explains each group and the verification scope. It does **not** certify a negative answer independently of the executables; the two exact algorithms' completed searches are independent computational evidence. `SHA256SUMS` records the contents of the archived evidence; run `sha256sum -c SHA256SUMS` before regenerating files. Pilot records with names `isolated60_r*` used a polling process timer and are retained for transparency, but deliberately excluded from the final comparison.

## Task equivalence

For each degree k=7,8,9,10, query existence of a simple k-regular graph of order n=k²+1, girth 5 and diameter 2. A k-regular graph with girth at least five has k distinct first neighbours and k(k−1) distinct second neighbours about every vertex. At order k²+1 these exhaust all vertices, hence the graph has diameter two. Each second-neighbour vertex has additional edges to other root branches, yielding a 5-cycle (k>2). Thus the girth/diameter generator addresses exactly this decision problem. No arithmetic degree restriction is used. Both stop after the first witness, or search to exhaustion. We do not compare node counts directly because the algorithms define different search states.

## Exact software
- Specialized Less-is-Moore (MooreSearch), published v2.0 source, DOI 10.5281/zenodo.25718526. All ten copied files were checked directly against the GitHub v2.0 tag blob hashes and all nine manuscript benchmark source SHA-256 hashes. The tag hash comparison is recorded in specialized_v2.0_git_blobs.txt. See `specialized_source_sha256.txt`.
- girthDiamGen by Cambie, Goedgebeur, Jooken and Van den Eede, *On the Order-Diameter Ratio of Girth-Diameter Cages*, DMTCS 28(4), article 1 (2026), DOI [10.46298/dmtcs.17595](https://doi.org/10.46298/dmtcs.17595).
- Upstream [exact commit](https://github.com/AGT-Kulak/girthDiamGen/tree/0e510583e339c5524e4e51d753f6456e29ea2afb), dated 2025-09-14, including the distributed nauty static libraries. All 21 retrieved blobs checked against the Git tree blob hashes; SHA-256 also recorded. The upstream unmodified makefile uses GCC, -O4 -march=native -no-pie. The specialized code uses its archived makefile, K=k CHECK=1, including -O3 -march=native -mtune=native -flto -fopenmp. See exact build logs, compiler flags and hashes. No upstream source or binaries are redistributed in this archive.

## Experimental protocol

The same virtual AMD EPYC 9V45 processor model, GCC 14.2.0 and single-core execution, as in the earlier external benchmark methodology. Five repeated trials per degree and method in each reported timing group at degrees 7–9. Degrees 7/8: sequential pairs on logical CPU 0, alternating order, 60-s deadline. Degree 9: concurrent single-core screens on CPUs 0 (MooreSearch) and 1 (girthDiamGen), 600-s deadline, with degree-10 searches on separate CPUs. Five additional degree-9 isolated paired trials were run after the long runs finished, on logical CPU 0 with alternating execution order and the 600-s cap. Degree 10: exploratory screening only (one trial for each configuration), no completed-result medians unless a run actually completes.

The clock is elapsed whole-process wall time, from process launch to exit, including program setup and output but excluding the independent witness checker. For each completed group, report median and sample standard deviation; never compute a completion time from a timeout, segmentation fault, or incomplete run. The two solvers use different internal timers, hence do not compare the generator's internal CPU timer to the specialized solver's internal wall timer. The older paper also archives whole-process times; the main paper's existing SAT/CP/C timing table instead uses model/search boundaries (GenReg whole-process). The new paired table avoids mixing these boundaries and distinguishes contemporaneous trials from older measurements.

The specialized executable is invoked as `./moore_kK 1 128` (same as the original independent comparison). The generator is invoked with `-nN -kK -g5 -d2 -s -v -l7 -L3 -P999999`, using the smallest suitable bitset executable (64 for k=7, 128 for k=8–10). This is the documented one-phase pruning example, adapted to the Moore parameters, with stop-on-first enabled. Verbose output is retained as diagnostic evidence. No claim is made that these pruning settings are the optimal possible tuning. A common per-process 2304 MiB virtual address-space limit was introduced to accommodate concurrent screening without host OOM. Degree 10's bounded-cache `-P20` repeats the query under that same limit; full-cache `-P999999` with 6144 MiB is a separate memory sensitivity experiment. These are configuration changes, not changes to the decision problem. Peak RSS from the wrapper is approximate (including possible fork/exec high-water effects); RAM caps are on virtual address space, not RSS. The full-cache error under the smaller cap is not a timeout or nonexistence result. Exact exit codes, observations, and resource limits are preserved.
 
## Rerun
Requires Linux x86-64, GCC, GNU make, git, Python 3 (standard library only). E.g.:

```bash
git clone --filter=blob:none --no-checkout https://github.com/AGT-Kulak/girthDiamGen.git girth-source
git -C girth-source sparse-checkout init --no-cone
awk '{print "/"$2}' upstream_git_blobs.txt | git -C girth-source sparse-checkout set --no-cone --stdin
git -C girth-source checkout --detach 0e510583e339c5524e4e51d753f6456e29ea2afb
git clone --filter=blob:none --no-checkout --branch v2.0 --depth 1 https://github.com/werekorren/less-is-moore.git moore-source
git -C moore-source sparse-checkout init --no-cone
awk '{print "/ai_optimized/solver/"$2}' specialized_source_sha256.txt | git -C moore-source sparse-checkout set --no-cone --stdin
git -C moore-source checkout --detach v2.0
bash prepare.sh girth-source moore-source/ai_optimized/solver
mv logs archived_logs
mkdir logs
bash reproduce.sh
```

The latter runs the short degrees 7–9 tests; use `bash reproduce.sh --full` instead for the degree-10 screens, bounded-cache run and memory sensitivity. The full runner needs >=5 available logical CPUs and enough free RAM (at least 6 GiB for sensitivity). It may take more than twenty minutes as the higher-memory sensitivity is conservatively run after the matched cap trials. Hardware-dependent time and memory outcomes may differ; the original archived concurrency cannot be reproduced exactly on a different host. Rerunning writes new evidence, not the original archive. For a different core layout the script automatically selects available logical CPUs. Logs contain actual CPU affinity, time/memory limits, commands, exit condition and counts for each trial.

The verification script regenerates the group summary from the raw records. It verifies the complete positive witnesses at degree 7 and expected normal-exhaustion counter values for completed degree 8 and 9 runs; it explicitly treats censored or failed runs as incomplete. On a significantly slower machine short-degrees may time out, and checks for the archived fully completed decision groups will then fail rather than report success for those groups.

### Interpretation of memory-related full-cache failures
At both tested process address-space caps, the full-cache executable exits by signal 11 and nauty emits a null canonical-graph buffer diagnostic. The pinned source's `addToVisitedGraphs` (girthDiamGen.c, around lines 190–210) allocates that buffer with `malloc` and passes it to the canonicalization function without a null check. The observed RSS close to each cap, the repeated diagnostic, and this source-level observation are consistent with allocation failure. There was no instrumented allocation trace, so the raw status remains ERROR, described as an allocation-related failure under the declared cap, not a proof of memory complexity or an assertion about unrestricted runs.

The archived raw measurements and results.csv are unchanged from the original experiment. The offline verification scripts have been adapted for Python 3.9 compatibility and cross-platform floating-point rounding; the source hashes and timing data are unchanged.

Repository packaging omits the private manuscript-assessment note and replaces the temporary absolute build-directory prefix in specialized_build.log with a relative directory name. All raw trial logs, witnesses and derived numerical results remain unchanged.
