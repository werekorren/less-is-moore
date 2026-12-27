#ifndef MOORE_MATRIX_H
#define MOORE_MATRIX_H

#include <stdint.h>

#ifndef K
#define K 7
#endif

#define Q (K - 1)
#define N ((K) * (K) + 1)
#define NUM_BLOCKS ((K) * (K - 1) / 2)
#define NUM_VARS (NUM_BLOCKS * Q)
#define LEVEL2_VERTICES (K * Q)

#if K > 63
#error "K > 63 is unsupported by the 64-bit domain representation"
#endif
#if K < 2
#error "K must be at least 2"
#endif


/* Correctness checking levels:
   0 = FAST: additional validation compiled out
   1 = CHECKED: cheap local invariants and frontier fingerprint
   2 = PARANOID: level 1 + sparse full-state audits + sampled Regin witnesses */
#ifndef MOORE_CHECK_LEVEL
#define MOORE_CHECK_LEVEL 1
#endif
#ifndef MOORE_AUDIT_INTERVAL
#define MOORE_AUDIT_INTERVAL (1ULL << 20)
#endif
#ifndef MOORE_REGIN_SAMPLE_MASK
#define MOORE_REGIN_SAMPLE_MASK ((1ULL << 12) - 1)
#endif

#ifndef USE_HOFFMAN_SINGLETON_FILTER
#define USE_HOFFMAN_SINGLETON_FILTER 0
#endif
#ifndef ENABLE_MATCHING_PROPAGATION
#define ENABLE_MATCHING_PROPAGATION 1
#endif
#ifndef ENABLE_STATIC_SYMMETRY_PREFIX
#define ENABLE_STATIC_SYMMETRY_PREFIX 1
#endif
#ifndef ENABLE_FRONTIER_SYMMETRY_CANON
#define ENABLE_FRONTIER_SYMMETRY_CANON 1
#endif
#ifndef ENABLE_FULL_ORBIT_SYMMETRY
#define ENABLE_FULL_ORBIT_SYMMETRY 1
#endif
#ifndef ENABLE_SYMMETRY_PARTITION_REFINEMENT
#define ENABLE_SYMMETRY_PARTITION_REFINEMENT 1
#endif
#ifndef ENABLE_FRONTIER_CANON_DEDUP
#define ENABLE_FRONTIER_CANON_DEDUP 1
#endif
#ifndef SYM_AUTOMORPHISM_NODE_LIMIT
#define SYM_AUTOMORPHISM_NODE_LIMIT 200000u
#endif
#ifndef SYM_CANON_NODE_LIMIT
#define SYM_CANON_NODE_LIMIT 200000u
#endif
#ifndef ENABLE_MRV_TIEBREAK
#define ENABLE_MRV_TIEBREAK 1
#endif
#ifndef MRV_TIEBREAK_SCAN
#define MRV_TIEBREAK_SCAN 16
#endif
#ifndef ENABLE_PROGRESS
#define ENABLE_PROGRESS 1
#endif

/* Depth profiling is enabled by default. DEPTH_BIN_SIZE=0 chooses automatically:
   the smallest power-of-two bin width yielding at most about 1024 bins.
   DEPTH_SAMPLE_STRIDE controls sparse attribution and must be a power of two. */
#ifndef DEPTH_BIN_SIZE
#define DEPTH_BIN_SIZE 0
#endif
#ifndef DEPTH_PROFILE_TARGET_BINS
#define DEPTH_PROFILE_TARGET_BINS 1024u
#endif
#ifndef DEPTH_SAMPLE_STRIDE
#define DEPTH_SAMPLE_STRIDE 65536u
#endif
#ifndef PROGRESS_INTERVAL
#define PROGRESS_INTERVAL (1ULL << 22)
#endif

void moore_ng_initialize(void);
int moore_ng_find(void);
int moore_ng_find_parallel(int threads, int target_jobs);
void moore_ng_print_state(void);
void moore_ng_print_sage(void);
uint64_t moore_ng_num_nodes(void);
uint64_t moore_ng_num_assignments(void);

#endif
