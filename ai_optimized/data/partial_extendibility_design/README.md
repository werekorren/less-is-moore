# Design of the degree-7 partial-structure extendibility experiment

This directory contains the original reference-labelled design. The completed performance experiment is in `../partial_extendibility_benchmark/`. It does not change the Less-is-Moore solver and does not use
the excluded-degree shortcut; reference labels use uniqueness only. It concerns ordinary Moore graphs,
not almost Moore graphs.

## Candidate generation and independent labels

Let q=6. Retain the normalized radius-two tree and identity blocks P_1j.
Prescribe P_23=p and P_24=r (twelve additional physical leaf edges). Each is
a derangement of the six leaf coordinates; require p(a) != r(a) for every
a. The Python script enumerates all 265 derangements, the 21,280 ordered
compatible pairs, and their 49 orbits under simultaneous coordinate
conjugation by S_6. The lexicographically least pair is the representative.
These are not claimed to be full unrooted partial-graph isomorphism classes.
A direct adjacency test confirms that each representative partial graph has
neither triangles nor quadrangles. This check is invariant under relabeling.

The independent labels use the uniqueness of the Hoffman–Singleton graph
(Hoffman and Singleton, 1960), not the Less-is-Moore search. For every choice
of root, reference neighbor (group 1) and distinct ordered groups 2, 3 and
4, express the leaves in the common coordinates determined by their
matching to group 1. Read the resulting two permutations from physical
edges, and find their simultaneous conjugacy orbit. The 42,000 root/role
choices exhaust all possibilities, because there are 50 roots, seven
reference choices and 6*5*4 subsequent choices; the six coordinate labels
are arbitrary and accounted for by conjugation. Exactly one orbit is
observed (case 2, size 120), and the remaining 48 have no embedding. Any
Moore completion at k=7 would be isomorphic to the verified graph, so
these are exact reference labels. There are 120 extendible ordered pairs
and 21,160 nonextendible ordered pairs before coordinate relabeling.

The classifier independently verifies degree, symmetry, loops and unique
short paths of its input matrix, and was executed against the archived SAT
and CP-SAT adjacency matrices. They produce identical case labels and
counts. For the extendible representative, the CSV includes an explicit
root/role choice and simultaneous coordinate relabeling as a witness.
The two matrices are isomorphic by uniqueness; this is a cross-check on
the oracle implementation, not evidence about two distinct graph types.

Reproduce from repository root (Python 3, no solver dependencies):

    python3 scripts/verify_partial_extendibility_design.py

Or generate the candidates directly:

    python3 data/partial_extendibility_design/design.py \
        --graph data/external_comparison/logs/cadical195_k7_r1.matrix \
        --output /tmp/partial_candidates.csv

## Original protocol for the solver experiment

1. Run each of the 49 representatives as a separate degree-7 completion
   instance, with the twelve prescribed leaf edges treated as mandatory.
   Compare a short-cycle/ordinary-block CSP configuration to the final
   structure-exploiting kernel, and optionally the existing Boolean SAT
   model with the same pins as unit clauses.
2. Insert pins after identity normalization, before search. Disable any
   additional normalization, orbit pruning or canonical merging that does
   not preserve the *set of prescribed constraints*. In particular, the
   existing group-2 first-row prefix normalization cannot blindly be
   combined with arbitrary prescribed blocks. Use a proved stabilizer
   or disable the affected symmetry, identically in compared configurations.
   The same caveat applies to the archived SAT model's first-row unit
   clauses. A fresh solver per case avoids cross-instance learning.
3. Use one worker and validation level 2 for the initial correctness
   run; independently verify the positive graph and all twelve mandatory
   edges, and check each exhausted case against the oracle. Timeouts
   must be reported as unknown, never UNSAT. The known graph may be used
   for the oracle only, not to constrain or seed the search.
4. Benchmark at validation level 1, same options and hardware, e.g.
   five repeats when short, a fixed per-case timeout (start with 10 s),
   and randomized execution order. Report setup/propagation time, total
   wall time, DFS nodes, assignments and whether root propagation alone
   resolves a negative case. Avoid comparing worker-only cost if the
   winning kernel spends more time in setup. Summarize positive and
   negative cases separately; there is one distinct positive class.
5. Present a compact table (solved/unknown, contradictions during
   initialization, total search nodes, median per-case wall time and
   full suite wall time). A paired scatter of node counts per negative
   case can show pruning effects. Optional relabeled copies test
   invariance, but do not count as additional independent instances.

This test targets completion of *locally admissible* partial structures
at a degree with a known positive existence result. It is not a new
existence theorem, a claim of first classification, or a claim of performance based only on the reference classification. See the completed benchmark for performance measurements.
