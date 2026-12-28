# Licensing and attribution

Copyright (c) Paul Stankovski Wagner, where rights are held by the author.

This repository uses separate licenses for research software and experimental evidence.

| Material | License |
|---|---|
| Author-owned software, including the original human-developed code, AI-assisted implementations, measured historical revisions, utilities, build and verification scripts, tests, and accompanying software documentation | [MIT](LICENSE) (`MIT`) |
| Author-owned experimental data, raw measurement and result records, benchmark archives, derived statistics, graph witnesses, numerical/graphical figure data and original figures (including within `ai_optimized/data/`, `ai_optimized/solver/benchmarks/`, `ai_optimized/solver/evidence/`, `ai_optimized/validation/`, and archived copies) | [Creative Commons Attribution 4.0 International](LICENSE-DATA) (`CC-BY-4.0`) ([license website](https://creativecommons.org/licenses/by/4.0/)) |

These categories describe the material, not merely its directory: executable analysis and plotting code within data directories is MIT-licensed; result records and figures alongside software remain CC BY 4.0. Embedded benchmark archives follow the same distinction. The integrity manifest identifies archived payloads; it does not change their license. These permissions apply to the author's material in the current repository and its preserved historical revisions. The four original utility notices have been updated with the owner's approval; older commits retain their original wording for provenance, and the author-owned code in those commits is also available under MIT. No history has been rewritten.

## Third-party material

External dependencies and third-party material remain subject to their own terms. GenReg, girthDiamGen (GPL-3.0 upstream), OR-Tools, PySAT, SAT backends, GCC/OpenMP and Python are not bundled as executables or vendored dependencies. Their names and compiler/solver output document the experiments; the project does not relicense third-party software or third-party notices. The original `utils/bittwiddling.c` refers to Sean Eron Anderson's [Bit Twiddling Hacks](https://graphics.stanford.edu/~seander/bithacks.html), whose individual snippets are described there as public domain unless otherwise noted. That reference and the original copyright attribution are retained. The licenses grant only rights the author can grant and do not license a separately published manuscript or third-party content.

## How to cite

Cite the particular software version and the associated scientific paper separately, where applicable. [CITATION.cff](CITATION.cff) provides machine-readable software citation information. For evidence reused under CC BY 4.0, identify the creator (Paul Stankovski Wagner), title, version, source, applicable license and any changes. For code, retain the MIT copyright notice and license as required by its terms. Academic citation is encouraged independently of the license conditions.
