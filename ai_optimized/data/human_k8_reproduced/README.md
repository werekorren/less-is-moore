# Human-developed Moore baseline, degree 8: V and L1 reproduction
The V measurement was run with one logical CPU pinned (CPU 0) using:
```sh
taskset -c 0 python3 human_baseline/reproduce.py --output results/human_k8_V --k 8 --profile V --repeats 1 --allow-long
```
This command is intended for the full manuscript reproduction repository; the included reproduction script is copied for provenance. Both measured runs use the same search source and compatibility headers, archived in source/. Only K was changed from 7 to 8. No assertions were disabled. Exact flags, compiler/CPU and executable hashes are included; the compiled binaries are not included. The V time is a single complete process wall-time observation, including initialization and output but excluding the compile. The historical log excerpt contains only degree-8 maximum-depth milestones and exhaustion lines. Neither the historic nor the reproduced log contains the final iteration count; matching milestones support, but do not formally certify, identical complete search trees.

To validate this archive, run `python3 verify_results.py`. The previous five V single-CPU final solver runs come from the archived external comparison. Their process wall times are directly comparable as a timing metric, but the runs were performed in separate batches on a virtual host, not paired contemporary trials. The four-worker V result in the main manuscript table is not a single-core comparison.
