# Less is Moore

Efficient C software for constructing and searching diameter-two Moore graphs, by Paul Stankovski Wagner.

The known possible degrees are 2, 3, 7 and 57; the degree-57 case remains unresolved. The software also supports constructive searches at other degrees to evaluate algorithms without using the known degree restriction as an exclusion shortcut.

## Choose a publication artifact

| Publication | Implementation | Start here |
| --- | --- | --- |
| [arXiv preprint (arXiv:2610.04815)](https://arxiv.org/abs/2610.04815) | [`ai_optimized/`](ai_optimized/) | Original implementation, preserved with its Git history. |
| JGAA manuscript (Cycle 6 review artifact) | [`jgaa/`](jgaa/) | [Reproduction guide](jgaa/README.md) and [validation record](jgaa/VALIDATION.md). |

The original [human baseline](human_baseline/) and [utilities](utils/) remain available at their historical locations. The JGAA artifact is self-contained and includes its own archived baseline, measured and latest solver sources, historical revisions, data and independent verification tools.

## Reproduce the JGAA results

On Linux or Ubuntu under WSL, with GCC/OpenMP, GNU Make and Python 3:

```sh
cd jgaa
sha256sum -c SHA256SUMS
python3 scripts/verify_data.py
python3 scripts/reproduce.py quick --output results/quick --check 2
```

The quick check builds the measured and latest solver, independently verifies degree-7 graphs, and checks exact search counters and exhaustion for degrees 8 and 9. For the degree-10 audit, checkpoint recovery, complete reruns, historical measurements and external solver comparisons, see [the artifact guide](jgaa/README.md).

The degree-10 archived ledger and selected replay audit are not a stand-alone formal UNSAT certificate, and no new full degree-10 rerun or degree-57 nonexistence proof is claimed.

## Citation and release status

Please cite the [arXiv preprint](https://arxiv.org/abs/2610.04815) for the original implementation. The JGAA artifact is a submission-stage companion; use the eventual publication and corresponding immutable Git tag when citing it. No software distribution license has yet been assigned in this repository.
