# Historical solver versions

Use [`../solver/`](../solver/) for new work. These are exact experimental source snapshots, **not** alternative recommended production solvers. Retaining a measured revision is necessary when a later implementation or different compile-time setting cannot be assumed to reproduce the original experiment. The default `../../verify.py` audit is intentionally bounded; the longer commands remain available.

| Revision | Manuscript evidence / reproduction dependency | Decision |
|---|---|---|
| `sum_to_j` | Historical B-mode laptop timing and complete degree-10 L6/L12 computations; `scripts/reproduce.py quick/laptop/k10-audit` and full degree-10 rerun. | Retain |
| `path_kernel` | Matched legacy/optimized degree-9 comparison (23.5-fold); cumulative-kernel repeated source-hash audit (60 runs, 12 stages) and reproduction. `scripts/reproduce.py paired9`, `scripts/verify_cycle2.py`, `scripts/repeat_ablation.py`. | Retain |
| `composed` | V common-driver comparison and incremental composed-permutation ablations; `timing_table.py`, `composed_benchmark.py`. | Retain |
| `graceful` | Prior path-kernel V small-degree benchmark (K=7,8, ALGO=legacy/optimized), specifically documented in the artifact guide; distinct measured kernel/build. | Retain |
| `next_round_dirty2` | Paired dirty-check experiment, further branching/conflict/layout, PGO, and 3,072-requested-job unrooted symmetry experiments; `scripts/reproduce_dirty.py`, `next_round_benchmark.py`, `pgo_eval.py`, and the archived unrooted script. | Retain |
| `symmetry_status_v3` | Exact earlier status/depth solver for the historical symmetry and laptop/16-core observations. Some original logs were not supplied; these measurements are reported provenance, not fully independently verified timing. | Retain |
| `checkpointed` | Intermediate persistence development revision. No current reviewer audit, measured-source reproduction command in the artifact guide, or manuscript timing table requires this snapshot. Current checkpoint/recovery functionality is exercised using `solver/`. Development-specific overhead/migration experiments remain available in the original snapshot. | Remove from active tree; preserve in Git history |

## Preservation and scope

The original unpruned artifact is at commit `5f1b05e73092bc3a29a3b0a1121be14550d22cfa`, path `jgaa/`. To inspect or reproduce the historical checkpoint-development experiments without changing your current checkout:

```sh
git worktree add --detach ../moore-original-artifact 5f1b05e73092bc3a29a3b0a1121be14550d22cfa
cd ../moore-original-artifact/jgaa/versions/checkpointed
```

The 44 tracked files in that revision, including its unique C and recovery code, are preserved at that commit. The current solver, six retained revision trees, experimental data, validation logs and reproduction scripts are unchanged. Identical historical source-stage copies inside retained revisions are intentionally left self-contained, so their documented commands continue to run and their source hashes remain valid.

The original arXiv implementation is preserved separately at `../v1_arxiv/` (original tree `46fca686a8cbc04ba80186ba7599ce248de41f22`). It is not part of the current artifact checksum manifest or reviewer run. The old `ANONYMITY_CHECK.txt`, `REDACTIONS.txt` and `VALIDATION.md` record historical packaging and testing, not a new anonymity certification or new full timing benchmark.
