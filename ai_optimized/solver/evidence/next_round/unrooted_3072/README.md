# Unrooted symmetry at degree 9, 3,072 requested jobs

Five matched, alternating full-search timing pairs (four workers, CHECK=1)
with the exact binaries from the earlier unrooted-symmetry experiment.
The original reference and candidate build flags and executable SHA-256
fingerprints are archived. All ten runs exhaust their corresponding
frontier with no graph found. The table reports the median wall times
1.000140 s and 14.714105 s; all raw timings are in results.csv and the logs.

To reproduce, use the historical solver sources in the anonymous repository
under versions/next_round_dirty2/ (not the final production default):
  make K=9 CHECK=1 OUT=/path/to/ref_k9
  make K=9 CHECK=1 OUT=/path/to/new_k9 EXTRA=-DDEEP_FRONTIER_ISO=1

Copy only run_3072.py to a fresh output directory, then run it there so the archived logs are not overwritten:
  python3 run_3072.py /path/to/ref_k9 /path/to/new_k9

The earlier 768-requested-job results and the two degree-10
frontier-construction results remain in the anonymous artifact.
