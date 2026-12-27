# Less is Moore

**Reproducible algorithms for diameter-two Moore graph search.**

C/OpenMP solver implementations, exact-search experiments, archived raw evidence and independent verification tools by Paul Stankovski Wagner. The software constructs degree-7 Moore graphs and benchmarks exhaustive constructive searches at degrees 8–10 without using the known degree restriction as an exclusion shortcut. The unresolved degree-57 problem is the broader motivation; this repository does not claim to resolve it.

## Start here

| What you want to do | Where to go |
|---|---|
| Review or verify the JGAA manuscript's computational evidence | **[Reviewer guide](REVIEWERS.md)** — one command and a self-explaining report |
| Run the current solver, reproduce a specific experiment or inspect the raw records | [JGAA artifact guide](jgaa/README.md) |
| Inspect the existing validation record | [JGAA validation](jgaa/VALIDATION.md) |
| Reproduce the original [arXiv preprint](https://arxiv.org/abs/2610.04815) | [Original `ai_optimized/` code](ai_optimized/) |

## One-command verification (JGAA)

From the repository root on Linux or Ubuntu under WSL, with Python 3.9+, GCC/OpenMP and GNU Make installed:

```sh
python3 verify_jgaa.py
```

This runs the same **reviewer audit** as GitHub Actions. It checks every archived payload, reconstructs the available experimental evidence, verifies graph witnesses, regenerates figure coordinates, builds and tests both solver versions, checks matching filters and recovery, and regenerates the degree-10 frontier plus three selected job replays. The original source and data are not modified; the tests run in a clean temporary copy.

Open the printed output directory's `report.md` for a human-readable explanation of each result. `report.json` is suitable for automated checking, and `logs/` and `evidence/` preserve commands, observed results and newly generated data. The command exits nonzero if any selected check fails.

For a fast audit of archived records without compiler tests:

```sh
python3 verify_jgaa.py --profile data
```

You can also find the latest workflow runs under [Actions → JGAA reproducibility](https://github.com/werekorren/less-is-moore/actions/workflows/jgaa-verify.yml). Each run publishes the report in its job summary and provides a downloadable evidence artifact.

**Important:** this audit verifies the available historical records and freshly executes bounded checks. It does not rerun the entire degree-10 search, reproduce historical timing on identical hardware, certify external UNSAT outcomes, or prove degree-57 non-existence. The [reviewer guide](REVIEWERS.md) explains the distinction and links to the full rerun procedures.

## Repository map

```text
README.md                  Start here
REVIEWERS.md               Reviewer instructions and evidence interpretation
verify_jgaa.py             Local and CI audit entry point
jgaa/                      Self-contained JGAA Cycle 6 artifact
  solver/                  Recommended solver implementation
  human_baseline/         Original human search used in the experiments
  versions/               Historical measured implementation snapshots
  scripts/                Reproduction and verification tools
  data/                   Raw records, timing data and independent checks
  validation/             Archived verification records
ai_optimized/              Original arXiv implementation (preserved)
human_baseline/            Earlier baseline at its historical path (preserved)
utils/                     Earlier utilities (preserved)
```

## Citation and release status

For the earlier implementation, cite the [arXiv preprint](https://arxiv.org/abs/2610.04815). The JGAA materials are a submission-stage companion. Use the exact commit or, once assigned, the immutable manuscript release tag. The repository-level software distribution license has not yet been specified.
