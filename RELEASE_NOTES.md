# Less Is Moore — v2.0

The second version is a journal-independent research software and evidence release supporting the substantially extended Less Is Moore manuscript. It retains the original arXiv implementation in `ai_optimized/v1_arxiv/` and the original development history.

## What's included

- Current C/OpenMP solver and the six measured historical solver variants required for reproducibility.
- Active constraints derived from the Moore graph identities, incidence-based branching, matching-based filtering, reversible state, and durable checkpoint/restart.
- Controlled degree-9 ablations, reproduced degree-8 human baseline results on two platforms, independent solver comparisons, and 2,058 archived degree-7 partial-structure extendibility trials covering 49 independently labelled cases.
- Complete degree-10 L6 durable ledger and archived L12 profile, with exact per-job agreement: 932 jobs, 4,064,117,862 nodes and 15,549,832,006 assignments.
- One-command local and CI verification, with machine-readable results and human-readable evidence reports.

## Check the evidence

On Linux (or Ubuntu under WSL), install Python 3.9+, GCC/OpenMP and GNU Make. From an extracted source archive or checked-out repository root run:

```sh
python3 verify.py
```

The default reviewer profile checks archived records, verifies graph witnesses, regenerates numerical figure inputs, runs fresh small-degree searches, independent matching oracles and recovery tests, and replays three selected degree-10 jobs. Open the reported `report.md` and `report.json`. For archived-data checks only, use `python3 verify.py --profile data`.

The complete fresh degree-10 run is deliberately not part of the default check; external UNSAT outcomes and the full degree-10 enumeration are not independently certified by that procedure. The original degree-57 problem remains unresolved. Consult `REVIEWERS.md` for full instructions and limitations.

## Provenance and citation

The computational payload derives from verified commit `983e0b5baefd8d86ded1cf772845fc7c3c0e58e2`. Release metadata, clarified documentation and the four legacy utility license notices do not change the recorded solver source or numerical observations. Cite the exact software release using `CITATION.cff`, and cite the associated paper separately. The earlier preprint is [arXiv:2610.04815](https://arxiv.org/abs/2610.04815). No journal acceptance is implied.

## Licensing

Original software is available under MIT and original experimental data and figures under CC BY 4.0. See `LICENSE`, `LICENSE-DATA`, and `LICENSES.md` for scope and third-party terms. The original utility copyright attributions and the complete Git history are retained.
