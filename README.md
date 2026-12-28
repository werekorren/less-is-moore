# Less is Moore

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25730753.svg)](https://doi.org/10.5281/zenodo.25730753)

**Reproducible algorithms for diameter-two Moore graph search.**

C/OpenMP solver implementations, exact-search experiments, archived raw evidence and independent verification tools by Paul Stankovski Wagner. The software constructs degree-7 Moore graphs and benchmarks exhaustive constructive searches at degrees 8–10 without using the known degree restriction as an exclusion shortcut. The unresolved degree-57 problem is the broader motivation; this repository does not claim to resolve it.

## Start here

| What you want to do | Where to go |
|---|---|
| Review or verify the current manuscript's computational evidence | **[Reviewer guide](REVIEWERS.md)** — one command and a self-explaining report |
| Run the current solver, reproduce a specific experiment or inspect the raw records | [Current implementation and experiments](ai_optimized/README.md) |
| Inspect the existing validation record | [Validation record](ai_optimized/VALIDATION.md) |
| Reproduce the original [arXiv preprint](https://arxiv.org/abs/2610.04815) | [Original arXiv code](ai_optimized/v1_arxiv/) |

## One-command verification

From the repository root on Linux or Ubuntu under WSL, with Python 3.9+, GCC/OpenMP and GNU Make installed:

```sh
python3 verify.py
```

This runs the same **reviewer audit** as GitHub Actions. It checks every archived payload, reconstructs the available experimental evidence (including the paired girthDiamGen comparison), verifies graph witnesses, regenerates figure coordinates, builds and tests both solver versions, checks matching filters and recovery, and regenerates the degree-10 frontier plus three selected job replays. The original source and data are not modified; the tests run in a clean temporary copy.

Open the printed output directory's `report.md` for a human-readable explanation of each result. `report.json` is suitable for automated checking, and `logs/` and `evidence/` preserve commands, observed results and newly generated data. The command exits nonzero if any selected check fails.

For a fast audit of archived records without compiler tests:

```sh
python3 verify.py --profile data
```

You can also find the latest workflow runs under [Actions → Reproducibility audit](https://github.com/werekorren/less-is-moore/actions/workflows/reproducibility.yml). Each run publishes the report in its job summary and provides a downloadable evidence artifact.

**Important:** this audit verifies the available historical records and freshly executes bounded checks. It does not rerun the entire degree-10 search, reproduce historical timing on identical hardware, certify external UNSAT outcomes, or prove degree-57 non-existence. The [reviewer guide](REVIEWERS.md) explains the distinction and links to the full rerun procedures.

## Repository map

```text
README.md                  Start here
REVIEWERS.md               Reviewer instructions and evidence interpretation
verify.py                  Local and CI audit entry point
ai_optimized/              Current manuscript companion
  solver/                  Recommended solver implementation
  human_baseline/          Reproduction copy used in current experiments
  versions/                Required measured revisions; see versions/README.md
  scripts/                 Reproduction and verification tools
  data/                    Raw records, timing data and independent checks
  validation/              Archived verification records
  v1_arxiv/                Original arXiv implementation (unchanged)
human_baseline/            Earlier baseline at its historical path (unchanged)
utils/                     Earlier utilities (license notices updated)
```

The current audit covers the current artifact, not the separate `v1_arxiv/`
snapshot. See the [solver-version audit](ai_optimized/versions/README.md)
for the reason each historical implementation is retained. The original
arXiv layout is also accessible at [the original commit](https://github.com/werekorren/less-is-moore/tree/21a943a2b2e228dc5d2f2b62e8cead78209933eb).

## Citation and release status

For the revised manuscript's reproducibility artifact, use [v2.1](https://github.com/werekorren/less-is-moore/releases/tag/v2.1). This release adds the [paired girthDiamGen benchmark](ai_optimized/data/external_comparison/girthdiamgen/) with 44 final trial records, an offline audit included in the one-command verifier, and exact upstream source provenance. 

> Stankovski Wagner, P. (2026). *Less Is Moore: Code and Computational Evidence* (version 2.1). Zenodo. [10.5281/zenodo.25730753](https://doi.org/10.5281/zenodo.25730753).

The v2.0 archive and tag remain unchanged:

> Stankovski Wagner, P. (2026). *Less Is Moore: Code and Computational Evidence* (version 2.0). Zenodo. [10.5281/zenodo.25718526](https://doi.org/10.5281/zenodo.25718526).

For machine-readable citation metadata, see [CITATION.cff](CITATION.cff), and cite the version-specific Zenodo DOI above. See [release notes](RELEASE_NOTES.md) for scope. Cite the associated manuscript separately; for the earlier implementation, see the [arXiv preprint](https://arxiv.org/abs/2610.04815). Repository releases are independent of any journal decision.

## License

Original software is licensed under the [MIT License](LICENSE); original experimental data and figures under [CC BY 4.0](LICENSE-DATA). See [licensing and attribution](LICENSES.md) for precise scope and third-party terms.
