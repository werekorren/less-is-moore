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
#define MOORE_AUDIT_INTERVAL (1ULL << 16)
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

/* Exact depth-two support constraints. The dense dual masks and small
   matching kernel are intentionally restricted to the small benchmark
   degrees by default; K=57 keeps the original sparse search strategy. */
#ifndef PATH_COVERAGE
#define PATH_COVERAGE (K <= 11 && K >= 4)
#endif
#ifndef PATH_MIN_DEGREE
#define PATH_MIN_DEGREE 4
#endif
#ifndef PATH_PAIRS
#define PATH_PAIRS 1
#endif
#ifndef PATH_FULL_HALL
#define PATH_FULL_HALL 0
#endif
#ifndef PATH_ROW_HALL
#define PATH_ROW_HALL 1
#endif
#ifndef PATH_DUAL
#define PATH_DUAL 1
#endif
/* Experimental exact sum-to-J propagation and grid symmetry. */
#ifndef SUMJ_DIRTY
/* Paired laptop ablations favored the original scan for short parallel
 * K=7..9 searches. Preserve the measured K=10 configuration, and leave
 * the defaults for other degrees unchanged. Both modes are exact.
 * An explicit -DSUMJ_DIRTY=0 or =2 overrides this policy. */
#if K >= 7 && K <= 9
#define SUMJ_DIRTY 0
#else
#define SUMJ_DIRTY 2
#endif
#endif
#if SUMJ_DIRTY < 0 || SUMJ_DIRTY > 2
#error "SUMJ_DIRTY must be 0, 1 or 2"
#endif
#ifndef SUMJ_MIN_DEGREE
#define SUMJ_MIN_DEGREE PATH_MIN_DEGREE
#endif
#ifndef DUAL_BLOCK_MATCH
#define DUAL_BLOCK_MATCH 0
#endif
#ifndef TRANSPOSE_CANON
#define TRANSPOSE_CANON 0
#endif
#if DUAL_BLOCK_MATCH && (!PATH_COVERAGE || !PATH_DUAL)
#error "DUAL_BLOCK_MATCH requires PATH_COVERAGE and PATH_DUAL"
#endif
/* Composed-permutation incremental propagation (small-degree paths only).
   0: full scan, 1: coarse epoch invalidation,
   2: batched exact forward dependencies, conservative restoration,
   3: as 2, with watched inverse-side restoration dependencies,
   4: node-local coarse stamps, no tracking outside the path fixed point. */
#ifndef COMPOSED_INCREMENTAL
#define COMPOSED_INCREMENTAL 0
#endif
#if COMPOSED_INCREMENTAL < 0 || COMPOSED_INCREMENTAL > 4
#error "COMPOSED_INCREMENTAL must be 0..4"
#endif
#ifndef COMPOSED_AUDIT_MASK
#define COMPOSED_AUDIT_MASK 1023u
#endif
/* Independent cache experiments, exact (never hash-only). */
#ifndef COMPOSED_NOOP_CACHE
#define COMPOSED_NOOP_CACHE 0
#endif
#ifndef COMPOSED_SLOT_CACHE
#define COMPOSED_SLOT_CACHE 0
#endif
/* Fuse the first endpoint-coverage pass with composition; a separate
   experiment from the cross-state caches. */
#ifndef COMPOSED_FUSED
#define COMPOSED_FUSED 0
#endif
#ifndef COMPOSED_PACKED
#define COMPOSED_PACKED 0
#endif
#if COMPOSED_PACKED && !COMPOSED_NOOP_CACHE
#error "COMPOSED_PACKED requires COMPOSED_NOOP_CACHE"
#endif
/* Exact nonempty-incidence check and reversible monotone certificates. */
#ifndef COMPOSED_NONEMPTY
#define COMPOSED_NONEMPTY 0
#endif
#ifndef COMPOSED_CERTIFICATE
#define COMPOSED_CERTIFICATE 0
#endif
#if COMPOSED_CERTIFICATE && !COMPOSED_NONEMPTY
#error "COMPOSED_CERTIFICATE requires COMPOSED_NONEMPTY"
#endif
#ifndef COMPOSED_STATS
#define COMPOSED_STATS 0
#endif
/* Exact structural conflict experiment. 0: chronological; 1: lazy Hall
   witnesses/backjump; 2: additionally store bounded job-local nogoods; 3: unit propagation. */
#ifndef CONFLICT_MODE
#define CONFLICT_MODE 0
#endif
#ifndef CONF_CACHE_SIZE
#define CONF_CACHE_SIZE 32u
#endif
#ifndef CONF_MAX_LITS
#define CONF_MAX_LITS 16u
#endif
#if CONFLICT_MODE && (!PATH_COVERAGE || K>11 || CONFLICT_MODE>3)
#error "Conflict certificates require the small-degree path kernel"
#endif
/* 0: degree impact, 1: cross-incidence support pressure, 2: endpoint
   discrimination within an impact shortlist, 3: failure-weighted impact. */
#ifndef BRANCH_HEURISTIC
#define BRANCH_HEURISTIC 0
#endif
#if BRANCH_HEURISTIC && (!PATH_COVERAGE || BRANCH_HEURISTIC>3)
#error "Endpoint heuristics require the small-degree path kernel"
#endif
#ifndef DEEP_FRONTIER_ISO
#define DEEP_FRONTIER_ISO 0
#endif
#ifndef ISO_SEARCH_LIMIT
#define ISO_SEARCH_LIMIT 20000u
#endif
#if DEEP_FRONTIER_ISO && (K>11 || !ENABLE_STATIC_SYMMETRY_PREFIX)
#error "Unrooted frontier isomorphism requires small degree and static prefix"
#endif
/* CPU representation experiments. Keep all logical bits exact. */
#ifndef CPU_PACK_MASKS
#define CPU_PACK_MASKS 0
#endif
#ifndef CPU_COLUMN_LAYOUT
#define CPU_COLUMN_LAYOUT 0
#endif
#ifndef CPU_SIMD_COMPOSE
#define CPU_SIMD_COMPOSE 0
#endif
#if CPU_PACK_MASKS && Q>16
#error "Packed domain masks require Q<=16"
#endif
#if CPU_COLUMN_LAYOUT && (!CPU_PACK_MASKS || !PATH_COVERAGE)
#error "Column-major reach storage requires packed path masks"
#endif
#if CPU_SIMD_COMPOSE && !CPU_COLUMN_LAYOUT
#error "SIMD composition requires column-major packed reach storage"
#endif
#ifndef PATH_BRANCHING
#define PATH_BRANCHING 1
#endif
#ifndef FAST_BLOCK_MATCH
#define FAST_BLOCK_MATCH (K <= 11)
#endif
#ifndef FAST_DIRTY
#define FAST_DIRTY (K <= 11)
#endif
#ifndef PATH_AUDIT_MASK
#define PATH_AUDIT_MASK 1023u
#endif
#if MOORE_CHECK_LEVEL < 0 || MOORE_CHECK_LEVEL > 2
#error "CHECK must be 0, 1 or 2"
#endif
#if PATH_COVERAGE && Q > 10
#error "The new path filter is currently validated only for Q<=10"
#endif

void moore_ng_initialize(void);
void moore_install_pause_handlers(void);
int moore_ng_find(void);
int moore_ng_find_parallel(int threads, int target_jobs);
void moore_ng_print_state(void);
int moore_ng_verify_solution(void);
void moore_ng_print_sage(void);
uint64_t moore_ng_num_nodes(void);
uint64_t moore_ng_num_assignments(void);

#endif
