#define _POSIX_C_SOURCE 200809L
#include "moore_matrix.h"

#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdatomic.h>
#include <time.h>
#include <sys/resource.h>
#include <ctype.h>
#include <math.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#if CPU_SIMD_COMPOSE && (defined(__AVX2__) || defined(__SSE2__))
#include <immintrin.h>
#endif


#ifdef _OPENMP
#include <omp.h>
#endif

#if defined(_MSC_VER)
#include <intrin.h>
static __forceinline unsigned ctz64(uint64_t x) {
    unsigned long i;
# if defined(_M_X64)
    _BitScanForward64(&i, x);
# else
    if ((uint32_t)x) _BitScanForward(&i, (uint32_t)x);
    else { _BitScanForward(&i, (uint32_t)(x >> 32)); i += 32; }
# endif
    return (unsigned)i;
}
static __forceinline unsigned pop64(uint64_t x) { return (unsigned)__popcnt64(x); }
#else
static inline unsigned ctz64(uint64_t x) { return (unsigned)__builtin_ctzll(x); }
static inline unsigned pop64(uint64_t x) { return (unsigned)__builtin_popcountll(x); }
#endif

#define NO_ENTRY ((int8_t)-1)
#define NO_VAR ((int32_t)-1)
#define ASSIGNED_BUCKET ((uint8_t)255)
#define DOMAIN_ALL ((UINT64_C(1) << Q) - UINT64_C(1))
#define SYM_COUNT ((K >= 3) ? (K - 2) : 0)

#ifndef NDEBUG
#define CHECK(x) assert(x)
#else
#define CHECK(x) ((void)0)
#endif

#if MOORE_CHECK_LEVEL >= 1
#define VCHECK(x) do { if (!(x)) { \
    fprintf(stderr, "CORRECTNESS CHECK FAILED: %s (%s:%d)\n", #x, __FILE__, __LINE__); \
    abort(); \
} } while (0)
#else
#define VCHECK(x) ((void)0)
#endif


typedef struct {
    uint16_t block;
    uint8_t row;
    uint8_t col;
    uint32_t prune_mark;
} TrailEntry;

typedef struct {
    uint32_t var;
    uint32_t trail_mark;
    uint64_t remaining;
} DecisionFrame;

#if CPU_PACK_MASKS
typedef uint16_t DomainWord;
#else
typedef uint64_t DomainWord;
#endif
#if CPU_COLUMN_LAYOUT
#define REACH(u,j) S->reach[(j)][(u)]
#define DUAL_REACH(u,j) S->dual_reach[(j)][(u)]
#else
#define REACH(u,j) S->reach[(u)][(j)]
#define DUAL_REACH(u,j) S->dual_reach[(u)][(j)]
#endif

typedef struct SolverState {
    int8_t perm[NUM_BLOCKS][Q];
    int8_t pinv[NUM_BLOCKS][Q];
    uint64_t used_cols[NUM_BLOCKS];

    /* Order-independent short-cycle prohibition counters. */
    uint16_t forbid_count[NUM_BLOCKS][Q][Q];
    DomainWord domain[NUM_VARS];
#if PATH_COVERAGE
#if CPU_COLUMN_LAYOUT
    DomainWord reach[K][LEVEL2_VERTICES+16];
#else
    DomainWord reach[LEVEL2_VERTICES][K];
#endif
#if COMPOSED_INCREMENTAL == 1
    uint64_t comp_source_epoch[1+PATH_DUAL][LEVEL2_VERTICES];
    uint64_t comp_target_epoch[1+PATH_DUAL][K];
    uint64_t comp_seen_source[1+PATH_DUAL][LEVEL2_VERTICES][K];
    uint64_t comp_seen_target[1+PATH_DUAL][LEVEL2_VERTICES][K];
#endif
#if (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
    uint16_t comp_dirty[1+PATH_DUAL][LEVEL2_VERTICES];
    uint16_t comp_pending[1+PATH_DUAL][LEVEL2_VERTICES];
    uint64_t comp_pending_rows[1+PATH_DUAL][(LEVEL2_VERTICES+63)/64];
    uint16_t comp_restored_targets[1+PATH_DUAL];
#if COMPOSED_INCREMENTAL == 3
    uint16_t comp_inverse_watch[1+PATH_DUAL][LEVEL2_VERTICES];
#endif
#endif
#if COMPOSED_INCREMENTAL == 4
    uint64_t comp_local_clock, comp_local_floor;
    uint64_t comp_local_source[1+PATH_DUAL][LEVEL2_VERTICES];
    uint64_t comp_local_target[1+PATH_DUAL][K];
    uint64_t comp_local_seen[1+PATH_DUAL][LEVEL2_VERTICES][K];
    uint8_t comp_local_active;
#endif
#if COMPOSED_NOOP_CACHE
#if COMPOSED_PACKED
    uint64_t comp_raw_lo[1+PATH_DUAL][LEVEL2_VERTICES][K];
#if Q*Q > 64
    uint64_t comp_raw_hi[1+PATH_DUAL][LEVEL2_VERTICES][K];
#endif
#else
    uint16_t comp_raw[1+PATH_DUAL][LEVEL2_VERTICES][K][K];
#endif
    uint8_t comp_raw_valid[1+PATH_DUAL][LEVEL2_VERTICES][K];
#endif
#if COMPOSED_SLOT_CACHE
    uint64_t comp_clock;
    uint64_t comp_row_stamp[1+PATH_DUAL][LEVEL2_VERTICES][K];
    uint64_t comp_block_stamp[1+PATH_DUAL][K][K];
    uint64_t comp_slot_stamp[1+PATH_DUAL][LEVEL2_VERTICES][K][K];
    uint16_t comp_slot_value[1+PATH_DUAL][LEVEL2_VERTICES][K][K];
#endif
#if COMPOSED_NONEMPTY
    /* Number of empty nonreference oriented incidences (both grids). */
    uint16_t comp_empty;
#endif
#if COMPOSED_CERTIFICATE
    uint16_t comp_cert[1+PATH_DUAL][LEVEL2_VERTICES];
    uint16_t comp_cert_count;
    struct {uint16_t key,trail;uint32_t prune;} comp_cert_stack[(1+PATH_DUAL)*LEVEL2_VERTICES*K];
#endif
#if (COMPOSED_INCREMENTAL || COMPOSED_NOOP_CACHE || COMPOSED_SLOT_CACHE || COMPOSED_CERTIFICATE) && MOORE_CHECK_LEVEL >= 2
    uint64_t comp_skip_samples;
#endif
#if COMPOSED_STATS
    uint64_t comp_pairs, comp_filtered, comp_slots, comp_flushes, comp_raw_hits, comp_slot_hits, comp_cert_hits, comp_cert_made;
#endif
#if SUMJ_DIRTY
    uint8_t sumj_dirty[LEVEL2_VERTICES];
#endif
#if PATH_DUAL
#if CPU_COLUMN_LAYOUT
    DomainWord dual_reach[K][LEVEL2_VERTICES+16];
#else
    DomainWord dual_reach[LEVEL2_VERTICES][K];
#endif
#if DUAL_BLOCK_MATCH
    uint8_t dual_dirty[Q][Q];
#endif
#endif
#endif

    /* O(1) MRV buckets keyed by current domain cardinality. */
    int32_t bucket_head[Q + 1];
    int32_t bucket_next[NUM_VARS];
    int32_t bucket_prev[NUM_VARS];
    uint8_t bucket_size[NUM_VARS];

    /* Level-2 graph.  Every vertex eventually has Q neighbours. */
    int16_t adj[LEVEL2_VERTICES][Q];
    uint8_t degree[LEVEL2_VERTICES];

    uint16_t dirty_blocks[NUM_BLOCKS];
    uint8_t dirty_mark[NUM_BLOCKS];
    uint16_t dirty_count;

    TrailEntry trail[NUM_VARS];
    uint32_t trail_size;
    uint32_t max_trail_seen;
    uint32_t *prune_trail;
    uint32_t prune_size;
    uint32_t prune_cap;
    uint32_t base_trail;
    uint8_t symmetry_done;

#if CONFLICT_MODE
    uint32_t conf_root,conf_u;
    uint8_t conf_fault,conf_j,conf_dual;
    uint64_t conf_attempt,conf_proved,conf_jump,conf_skipped,conf_hits,conf_learned,conf_units;
#if CONFLICT_MODE>=2
    unsigned conf_count,conf_next;
    struct {uint8_t len;uint16_t lit[CONF_MAX_LITS];} conf_cache[CONF_CACHE_SIZE];
#endif
#endif
#if BRANCH_HEURISTIC==3
    uint16_t branch_weight[LEVEL2_VERTICES];
    uint32_t branch_conflicts;
#endif
    uint64_t nodes;
    uint64_t assignments;
    uint64_t contradictions;
    uint64_t audits;
    uint64_t regin_samples;
#if PATH_COVERAGE && MOORE_CHECK_LEVEL >= 2
    uint64_t path_samples;
#endif
} SolverState;

static uint16_t block_id[K][K];
static uint8_t block_i[NUM_BLOCKS], block_j[NUM_BLOCKS];
static uint32_t sym_var[SYM_COUNT ? SYM_COUNT : 1];
static uint64_t sym_mask[SYM_COUNT ? SYM_COUNT : 1];
static int indices_built;
static SolverState *serial_state;

#if defined(_MSC_VER)
#define THREAD_LOCAL __declspec(thread)
#else
#define THREAD_LOCAL _Thread_local
#endif
static THREAD_LOCAL SolverState *S;
static THREAD_LOCAL int progress_tid = -1;

#ifndef STATUS_PRINTOUT
#define STATUS_PRINTOUT "1d"
#endif

#ifndef STATUS_PUBLISH_NODE_MASK
#define STATUS_PUBLISH_NODE_MASK ((UINT64_C(1) << 16) - 1)
#endif
#ifndef STATUS_DETAIL
#define STATUS_DETAIL 0
#endif

typedef struct {
    atomic_uint_fast64_t restored_nodes;
    atomic_uint_fast64_t restored_age_ms;
    atomic_uint_fast64_t checkpoint_ms;
    atomic_uint_fast64_t checkpoint_nodes;
    atomic_uint_fast64_t checkpoint_writes;
    atomic_uint_fast64_t done_nodes;
    atomic_uint_fast64_t done_assign;
    atomic_uint_fast64_t live_nodes;
    atomic_uint_fast64_t live_assign;
    atomic_uint_fast64_t jobs_done;
    atomic_uint_fast64_t done_busy_ms;
    atomic_uint_fast64_t current_job;
    atomic_uint_fast64_t current_depth;
    atomic_uint_fast64_t max_depth;
    atomic_uint_fast64_t job_started_ms;
    atomic_int active;
} ProgressSlot;

static ProgressSlot *progress_slots;
static int progress_threads;
static uint64_t progress_total_jobs;
static double progress_start_time;
static uint64_t progress_prior_nodes;
static int progress_checkpoint_enabled;
static double progress_interval_seconds;
static atomic_uint_fast64_t progress_next_report_ms;
static atomic_uint_fast64_t progress_last_report_ms;
static atomic_uint_fast64_t progress_last_report_nodes;
static atomic_uint_fast64_t *progress_job_elapsed_ms;
static THREAD_LOCAL uint64_t progress_job_base_nodes;
static THREAD_LOCAL uint64_t progress_job_base_assign;


#ifndef DEPTH_BIN_SIZE
#define DEPTH_BIN_SIZE 0
#endif
#ifndef DEPTH_PROFILE_TARGET_BINS
#define DEPTH_PROFILE_TARGET_BINS 1024u
#endif
#ifndef DEPTH_SAMPLE_STRIDE
#define DEPTH_SAMPLE_STRIDE 65536u
#endif
#if DEPTH_SAMPLE_STRIDE < 1 || (DEPTH_SAMPLE_STRIDE & (DEPTH_SAMPLE_STRIDE - 1)) != 0
#error "DEPTH_SAMPLE_STRIDE must be a power of two"
#endif

static unsigned depth_bin_width;
static unsigned depth_bin_count;
static uint64_t *depth_profile_nodes_all;
static double *depth_profile_time_all;
static uint64_t *depth_profile_job_nodes_all;
static THREAD_LOCAL uint64_t *depth_profile_nodes_local;
static THREAD_LOCAL double *depth_profile_time_local;
static THREAD_LOCAL uint64_t *depth_profile_job_nodes_local;
static THREAD_LOCAL uint64_t depth_profile_last_node;

static double status_wall_now(void);

static unsigned choose_depth_bin_width(void) {
#if DEPTH_BIN_SIZE > 0
    return (unsigned)DEPTH_BIN_SIZE;
#else
    unsigned need = (unsigned)((NUM_VARS + DEPTH_PROFILE_TARGET_BINS - 1u) / DEPTH_PROFILE_TARGET_BINS);
    unsigned w = 1u;
    while (w < need && w < (1u << 30)) w <<= 1;
    return w;
#endif
}

static inline unsigned depth_to_bin(uint32_t depth) {
    unsigned b = (unsigned)(depth / depth_bin_width);
    return b < depth_bin_count ? b : depth_bin_count - 1u;
}

static inline void depth_profile_job_begin(void) {
    if (!depth_profile_nodes_local || !S) return;
    depth_profile_last_node = S->nodes;
    if (depth_profile_job_nodes_local)
        memset(depth_profile_job_nodes_local, 0, (size_t)depth_bin_count * sizeof(*depth_profile_job_nodes_local));
}

static inline void depth_profile_sample(void) {
    if (!depth_profile_nodes_local || !S) return;
    const uint64_t now_node = S->nodes;
    const uint64_t dn = now_node - depth_profile_last_node;
    const unsigned b = depth_to_bin(S->trail_size);
    depth_profile_nodes_local[b] += dn;
    if (depth_profile_job_nodes_local) depth_profile_job_nodes_local[b] += dn;
    depth_profile_last_node = now_node;
}

static inline void depth_profile_job_end(double job_seconds) {
    if (!depth_profile_nodes_local || !S) return;
    depth_profile_sample();
    if (!depth_profile_time_local || !depth_profile_job_nodes_local || !(job_seconds > 0.0)) return;
    uint64_t job_nodes = 0;
    for (unsigned b=0;b<depth_bin_count;++b) job_nodes += depth_profile_job_nodes_local[b];
    if (!job_nodes) return;
    const double scale = job_seconds / (double)job_nodes;
    for (unsigned b=0;b<depth_bin_count;++b)
        depth_profile_time_local[b] += scale * (double)depth_profile_job_nodes_local[b];
}

static uint32_t png_crc32_update(uint32_t crc, const unsigned char *buf, size_t n) {
    crc = ~crc;
    for (size_t i = 0; i < n; ++i) {
        crc ^= buf[i];
        for (int k = 0; k < 8; ++k)
            crc = (crc >> 1) ^ (UINT32_C(0xedb88320) & (uint32_t)-(int32_t)(crc & 1u));
    }
    return ~crc;
}

static uint32_t png_adler32(const unsigned char *buf, size_t n) {
    uint32_t a = 1u, b = 0u;
    for (size_t i = 0; i < n; ++i) {
        a = (a + buf[i]) % 65521u;
        b = (b + a) % 65521u;
    }
    return (b << 16) | a;
}

static void write_be32(FILE *f, uint32_t x) {
    unsigned char b[4] = {(unsigned char)(x >> 24), (unsigned char)(x >> 16),
                          (unsigned char)(x >> 8), (unsigned char)x};
    fwrite(b, 1, 4, f);
}

static int png_chunk(FILE *f, const char type[4], const unsigned char *data, uint32_t n) {
    write_be32(f, n);
    if (fwrite(type, 1, 4, f) != 4) return 0;
    if (n && fwrite(data, 1, n, f) != n) return 0;
    uint32_t crc = png_crc32_update(0, (const unsigned char *)type, 4);
    if (n) crc = png_crc32_update(crc, data, n);
    write_be32(f, crc);
    return !ferror(f);
}

static void heat_rgb(double v, unsigned char *r, unsigned char *g, unsigned char *b) {
    if (!(v > 0.0)) { *r = *g = *b = 255; return; }
    if (v > 1.0) v = 1.0;
    /* Log-like visual compression: white -> yellow -> orange -> red. */
    double t = log1p(99.0 * v) / log(100.0);
    *r = 255;
    *g = (unsigned char)(255.0 * (1.0 - 0.85 * t));
    *b = (unsigned char)(255.0 * (1.0 - t));
}

static int write_depth_png(const char *path, const uint64_t *nodes, const double *times) {
    const unsigned width = 1400u, height = 180u;
    const size_t rowbytes = 1u + (size_t)width * 3u;
    const size_t raw_n = rowbytes * height;
    unsigned char *raw = (unsigned char *)malloc(raw_n);
    if (!raw) return 0;
    uint64_t maxn = 0; double maxt = 0.0;
    for (unsigned b = 0; b < depth_bin_count; ++b) {
        if (nodes[b] > maxn) maxn = nodes[b];
        if (times[b] > maxt) maxt = times[b];
    }
    for (unsigned y = 0; y < height; ++y) {
        unsigned char *row = raw + (size_t)y * rowbytes;
        row[0] = 0; /* PNG filter: none */
        for (unsigned x = 0; x < width; ++x) {
            unsigned char r=255,g=255,bb=255;
            if ((y >= 18 && y < 78) || (y >= 102 && y < 162)) {
                uint64_t depth = ((uint64_t)x * (uint64_t)NUM_VARS) / width;
                unsigned bin = depth_to_bin((uint32_t)depth);
                double v = y < 78 ? (maxn ? (double)nodes[bin] / (double)maxn : 0.0)
                                  : (maxt > 0.0 ? times[bin] / maxt : 0.0);
                heat_rgb(v, &r, &g, &bb);
            } else if (y == 78 || y == 79 || y == 100 || y == 101 || y == 162 || y == 163) {
                r=g=bb=0;
            }
            size_t o = 1u + (size_t)x * 3u;
            row[o]=r; row[o+1]=g; row[o+2]=bb;
        }
    }

    /* zlib stream with uncompressed DEFLATE blocks: dependency-free PNG output. */
    size_t blocks = (raw_n + 65534u) / 65535u;
    size_t zcap = 2u + raw_n + blocks * 5u + 4u;
    unsigned char *z = (unsigned char *)malloc(zcap);
    if (!z) { free(raw); return 0; }
    size_t zp = 0, rp = 0;
    z[zp++] = 0x78; z[zp++] = 0x01;
    while (rp < raw_n) {
        size_t left = raw_n - rp;
        uint16_t len = (uint16_t)(left > 65535u ? 65535u : left);
        int final = rp + len == raw_n;
        z[zp++] = (unsigned char)(final ? 1 : 0);
        z[zp++] = (unsigned char)(len & 255u); z[zp++] = (unsigned char)(len >> 8);
        uint16_t nlen = (uint16_t)~len;
        z[zp++] = (unsigned char)(nlen & 255u); z[zp++] = (unsigned char)(nlen >> 8);
        memcpy(z + zp, raw + rp, len); zp += len; rp += len;
    }
    uint32_t ad = png_adler32(raw, raw_n);
    z[zp++] = (unsigned char)(ad >> 24); z[zp++] = (unsigned char)(ad >> 16);
    z[zp++] = (unsigned char)(ad >> 8); z[zp++] = (unsigned char)ad;

    FILE *f = fopen(path, "wb");
    if (!f) { free(z); free(raw); return 0; }
    static const unsigned char sig[8] = {137,80,78,71,13,10,26,10};
    fwrite(sig,1,8,f);
    unsigned char ihdr[13] = {
        (unsigned char)(width>>24),(unsigned char)(width>>16),(unsigned char)(width>>8),(unsigned char)width,
        (unsigned char)(height>>24),(unsigned char)(height>>16),(unsigned char)(height>>8),(unsigned char)height,
        8,2,0,0,0};
    int ok = png_chunk(f,"IHDR",ihdr,13) && png_chunk(f,"IDAT",z,(uint32_t)zp) && png_chunk(f,"IEND",NULL,0);
    if (fclose(f) != 0) ok = 0;
    free(z); free(raw); return ok;
}

static int write_depth_outputs(const uint64_t *nodes, const double *times) {
    char csv[64], tex[64], png[64];
    snprintf(csv,sizeof(csv),"moore_k%d_depth.csv",K);
    snprintf(tex,sizeof(tex),"moore_k%d_depth.tex",K);
    snprintf(png,sizeof(png),"moore_k%d_depth.png",K);
    uint64_t totaln = 0; double totalt = 0.0, maxnf = 0.0, maxtf = 0.0;
    for (unsigned b=0;b<depth_bin_count;++b) { totaln += nodes[b]; totalt += times[b]; }
    for (unsigned b=0;b<depth_bin_count;++b) {
        double nf = totaln ? (double)nodes[b]/(double)totaln : 0.0;
        double tf = totalt>0.0 ? times[b]/totalt : 0.0;
        if (nf > maxnf) maxnf = nf;
        if (tf > maxtf) maxtf = tf;
    }
    FILE *f=fopen(csv,"w");
    if(!f) return 0;
    fprintf(f,"bin,depth_lo,depth_hi,attributed_nodes,node_fraction,estimated_seconds,time_fraction\n");
    for(unsigned b=0;b<depth_bin_count;++b){
        unsigned lo=b*depth_bin_width, hi=lo+depth_bin_width-1u;
        if(hi>=NUM_VARS)hi=NUM_VARS-1u;
        fprintf(f,"%u,%u,%u,%llu,%.12g,%.9f,%.12g\n",b,lo,hi,
                (unsigned long long)nodes[b], totaln?(double)nodes[b]/(double)totaln:0.0,
                times[b], totalt>0.0?times[b]/totalt:0.0);
    }
    fclose(f);

    f=fopen(tex,"w");
    if(!f) return 0;
    fprintf(f,"%% Auto-generated depth heatmap for K=%d.\n",K);
    fprintf(f,"%% Approximate depth attribution sampled every %u DFS nodes; bin width=%u. Time is each job runtime distributed by sampled node work.\n",(unsigned)DEPTH_SAMPLE_STRIDE,depth_bin_width);
    fprintf(f,"\\documentclass[tikz,border=4pt]{standalone}\n\\usepackage{xcolor}\n\\usepackage{tikz}\n\\begin{document}\n");
    fprintf(f,"\\begin{tikzpicture}[x=1cm,y=1cm]\n");
    fprintf(f,"\\node[anchor=east] at (-0.12,1.5) {nodes};\\node[anchor=east] at (-0.12,0.5) {time};\n");
    for(unsigned b=0;b<depth_bin_count;++b){
        double x0=14.0*(double)(b*depth_bin_width)/(double)NUM_VARS;
        unsigned dhi=(b+1u)*depth_bin_width; if(dhi>NUM_VARS)dhi=NUM_VARS;
        double x1=14.0*(double)dhi/(double)NUM_VARS;
        double nf=totaln?(double)nodes[b]/(double)totaln:0.0;
        double tf=totalt>0.0?times[b]/totalt:0.0;
        double nv=maxnf>0.0?log1p(99.0*nf/maxnf)/log(100.0):0.0;
        double tv=maxtf>0.0?log1p(99.0*tf/maxtf)/log(100.0):0.0;
        int ni=(int)(100.0*nv+0.5), ti=(int)(100.0*tv+0.5);
        fprintf(f,"\\fill[red!%d!white] (%.6f,1) rectangle (%.6f,2);\n",ni,x0,x1);
        fprintf(f,"\\fill[red!%d!white] (%.6f,0) rectangle (%.6f,1);\n",ti,x0,x1);
    }
    fprintf(f,"\\draw (0,0) rectangle (14,2);\\draw (0,1)--(14,1);\n");
    for(int i=0;i<=8;++i){ double x=14.0*i/8.0; unsigned d=(unsigned)((uint64_t)NUM_VARS*(unsigned)i/8u); fprintf(f,"\\draw (%.6f,0)--++(0,-0.08) node[below,font=\\scriptsize]{%u};\n",x,d); }
    fprintf(f,"\\node at (7,-0.55) {trail depth};\n");
    fprintf(f,"\\node[align=center,font=\\small] at (7,2.35) {K=%d depth heatmap (log-compressed intensity; per-row normalized)};\n",K);
    fprintf(f,"\\end{tikzpicture}\n\\end{document}\n");
    fclose(f);

    int pok=write_depth_png(png,nodes,times);
    fprintf(stderr,"Depth profile: bin=%u (%u bins), sample-stride=%u, files=%s %s %s%s\n",
            depth_bin_width,depth_bin_count,(unsigned)DEPTH_SAMPLE_STRIDE,csv,tex,png,pok?"":" [PNG WRITE FAILED]");
    return pok;
}

static double status_wall_now(void) {
#ifdef _OPENMP
    return omp_get_wtime();
#else
    struct timespec ts;
    if(clock_gettime(CLOCK_MONOTONIC,&ts)) abort();
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
#endif
}

static double parse_status_interval(const char *s) {
    if (!s || !*s) return 86400.0;
    char *end = NULL;
    double x = strtod(s, &end);
    if (end == s || x <= 0.0) return 0.0;
    while (*end && isspace((unsigned char)*end)) ++end;
    if (strcmp(end, "sec") == 0 || strcmp(end, "s") == 0) return x;
    if (strcmp(end, "min") == 0) return x * 60.0;
    if (strcmp(end, "h") == 0) return x * 3600.0;
    if (strcmp(end, "d") == 0) return x * 86400.0;
    fprintf(stderr, "warning: invalid STATUS_PRINTOUT=\"%s\"; using 1d\\n", s);
    return 86400.0;
}

static void format_duration(double seconds, char *buf, size_t n) {
    if (seconds < 0.0 || !isfinite(seconds)) { snprintf(buf, n, "?"); return; }
    uint64_t sec = (uint64_t)(seconds + 0.5);
    uint64_t d = sec / 86400; sec %= 86400;
    uint64_t h = sec / 3600; sec %= 3600;
    uint64_t m = sec / 60; sec %= 60;
    if (d) snprintf(buf, n, "%llud%02lluh%02llum", (unsigned long long)d, (unsigned long long)h, (unsigned long long)m);
    else snprintf(buf, n, "%02llu:%02llu:%02llu", (unsigned long long)h, (unsigned long long)m, (unsigned long long)sec);
}

static void format_timestamp(char *buf, size_t n) {
    time_t now = time(NULL);
    struct tm tmv;
#if defined(_WIN32)
    localtime_s(&tmv, &now);
#else
    localtime_r(&now, &tmv);
#endif
    strftime(buf, n, "%Y-%m-%d %H:%M:%S %z", &tmv);
}

static void progress_publish_current(int tid) {
    if (!progress_slots || tid < 0 || tid >= progress_threads || !S) return;
    ProgressSlot *ps = &progress_slots[tid];
    const uint64_t live_nodes = S->nodes >= progress_job_base_nodes ? S->nodes - progress_job_base_nodes : 0;
    const uint64_t live_assign = S->assignments >= progress_job_base_assign ? S->assignments - progress_job_base_assign : 0;
    atomic_store_explicit(&ps->live_nodes, live_nodes, memory_order_relaxed);
    atomic_store_explicit(&ps->live_assign, live_assign, memory_order_relaxed);
    atomic_store_explicit(&ps->current_depth, S->trail_size, memory_order_relaxed);
    uint64_t old = atomic_load_explicit(&ps->max_depth, memory_order_relaxed);
    while (S->max_trail_seen > old && !atomic_compare_exchange_weak_explicit(
               &ps->max_depth, &old, S->max_trail_seen, memory_order_relaxed, memory_order_relaxed)) {}
}

static void read_process_memory(double *rss_mib, double *peak_mib) {
    *rss_mib = 0.0;
    *peak_mib = 0.0;
#if defined(__linux__)
    FILE *f = fopen("/proc/self/status", "r");
    if (f) {
        char line[256];
        while (fgets(line, sizeof(line), f)) {
            unsigned long kb = 0;
            if (sscanf(line, "VmRSS: %lu kB", &kb) == 1) *rss_mib = (double)kb / 1024.0;
            else if (sscanf(line, "VmHWM: %lu kB", &kb) == 1) *peak_mib = (double)kb / 1024.0;
        }
        fclose(f);
    }
#endif
    if (!(*peak_mib > 0.0)) {
        struct rusage ru;
        if (getrusage(RUSAGE_SELF, &ru) == 0) {
#if defined(__APPLE__)
            *peak_mib = (double)ru.ru_maxrss / (1024.0 * 1024.0);
#else
            *peak_mib = (double)ru.ru_maxrss / 1024.0;
#endif
        }
    }
    if (!(*rss_mib > 0.0)) *rss_mib = *peak_mib;
}

static int cmp_double_asc(const void *a, const void *b) {
    const double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static int cmp_u64_asc(const void *a, const void *b) {
    const uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

static void progress_report_if_due(int tid, int force) {
    if (!progress_slots || progress_interval_seconds <= 0.0) return;
    const double now = status_wall_now();
    const uint64_t now_ms = (uint64_t)((now - progress_start_time) * 1000.0);
    uint64_t due = atomic_load_explicit(&progress_next_report_ms, memory_order_relaxed);
    if (!force && now_ms < due) return;
    if (!force) {
        const uint64_t step = (uint64_t)(progress_interval_seconds * 1000.0);
        const uint64_t next = now_ms + (step ? step : 1);
        if (!atomic_compare_exchange_strong_explicit(&progress_next_report_ms, &due, next,
                                                     memory_order_relaxed, memory_order_relaxed)) return;
    }
    (void)tid;

    uint64_t nodes = 0, live_nodes = 0, assign = 0, jobs = 0;
    uint64_t min_nodes = UINT64_MAX, max_nodes = 0, max_depth_seen = 0;
    int max_tid = -1, active = 0;
    double *ages = (double *)malloc((size_t)progress_threads * sizeof(*ages));
    uint64_t *active_job_nodes = (uint64_t *)malloc((size_t)progress_threads * sizeof(*active_job_nodes));
    uint64_t *depths = (uint64_t *)malloc((size_t)progress_threads * sizeof(*depths));
    int nage = 0, nlive = 0, ndepth = 0;

    uint64_t restored_nodes = 0, checkpoint_writes=0, checkpoint_nodes=0, checkpoint_max_ms=0;
    unsigned checkpointed_active=0;
    for (int t = 0; t < progress_threads; ++t) {
        ProgressSlot *ps = &progress_slots[t];
        restored_nodes += atomic_load_explicit(&ps->restored_nodes,memory_order_relaxed);
        checkpoint_writes += atomic_load_explicit(&ps->checkpoint_writes,memory_order_relaxed);
        const uint64_t dn = atomic_load_explicit(&ps->done_nodes, memory_order_relaxed);
        const uint64_t ln = atomic_load_explicit(&ps->live_nodes, memory_order_relaxed);
        const uint64_t da = atomic_load_explicit(&ps->done_assign, memory_order_relaxed);
        const uint64_t la = atomic_load_explicit(&ps->live_assign, memory_order_relaxed);
        const uint64_t tn = dn + ln;
        nodes += tn;
        live_nodes += ln;
        assign += da + la;
        jobs += atomic_load_explicit(&ps->jobs_done, memory_order_relaxed);
        if (tn < min_nodes) min_nodes = tn;
        if (tn > max_nodes) { max_nodes = tn; max_tid = t; }
        const uint64_t md = atomic_load_explicit(&ps->max_depth, memory_order_relaxed);
        if (md > max_depth_seen) max_depth_seen = md;
        if (atomic_load_explicit(&ps->active, memory_order_relaxed)) {
            ++active;
            const uint64_t started = atomic_load_explicit(&ps->job_started_ms, memory_order_relaxed);
            const double age = ((double)(now_ms > started ? now_ms - started : 0) +
                (double)atomic_load_explicit(&ps->restored_age_ms,memory_order_relaxed)) / 1000.0;
            if(progress_checkpoint_enabled) {
                uint64_t checkpoint=atomic_load_explicit(&ps->checkpoint_ms,memory_order_relaxed);
                uint64_t saved=atomic_load_explicit(&ps->checkpoint_nodes,memory_order_relaxed);
                if(saved) {++checkpointed_active;checkpoint_nodes+=saved;}
                uint64_t since=checkpoint>started?checkpoint:started;
                uint64_t lag=now_ms>since?now_ms-since:0;
                if(lag>checkpoint_max_ms) checkpoint_max_ms=lag;
            }
            const uint64_t dep = atomic_load_explicit(&ps->current_depth, memory_order_relaxed);
            if (ages) ages[nage++] = age;
            if (active_job_nodes) active_job_nodes[nlive++] = ln;
            if (depths) depths[ndepth++] = dep;
        }
    }
    if (min_nodes == UINT64_MAX) min_nodes = 0;
    if (ages && nage > 1) qsort(ages, (size_t)nage, sizeof(*ages), cmp_double_asc);
    if (active_job_nodes && nlive > 1) qsort(active_job_nodes, (size_t)nlive, sizeof(*active_job_nodes), cmp_u64_asc);
    if (depths && ndepth > 1) qsort(depths, (size_t)ndepth, sizeof(*depths), cmp_u64_asc);

    const uint64_t queued = progress_total_jobs > jobs + (uint64_t)active ?
                            progress_total_jobs - jobs - (uint64_t)active : 0;
    const double elapsed = now - progress_start_time;
    const double pct = progress_total_jobs ? 100.0 * (double)jobs / (double)progress_total_jobs : 0.0;

    double age50 = nage ? ages[nage / 2] : 0.0;
    double age90 = nage ? ages[nage-1-nage/10] : 0.0;
    double agemax = nage ? ages[nage - 1] : 0.0;
    uint64_t live50 = nlive ? active_job_nodes[nlive / 2] : 0;
    uint64_t live90 = nlive ? active_job_nodes[nlive-1-nlive/10] : 0;
    uint64_t depth50 = ndepth ? depths[ndepth / 2] : 0;
    uint64_t depth90 = ndepth ? depths[ndepth-1-ndepth/10] : 0;

    /* Completed frontier-job durations give a useful ETA only after the search
       has entered a stable cost regime.  In particular, a few cheap jobs
       followed by a wave of long-running jobs is treated as censored evidence,
       not extrapolated into a false point estimate. */
    double *completed = jobs ? (double *)malloc((size_t)progress_total_jobs * sizeof(*completed)) : NULL;
    uint64_t nc = 0;
    if (completed && progress_job_elapsed_ms) {
        for (uint64_t j = 0; j < progress_total_jobs; ++j) {
            const uint64_t ms = atomic_load_explicit(&progress_job_elapsed_ms[j], memory_order_relaxed);
            if (ms) completed[nc++] = (double)ms / 1000.0;
        }
        if (nc > 1) qsort(completed, (size_t)nc, sizeof(*completed), cmp_double_asc);
    }
    const double job50 = nc ? completed[nc / 2] : 0.0;
    const double job90 = nc ? completed[nc-1-nc/10] : 0.0;
    const int heavier_regime = (nc >= 4 && nage > 0 && age50 > 2.0 * fmax(job90, 0.5));
    const int enough_eta_data = (nc >= 32 || (progress_total_jobs && nc * 10 >= progress_total_jobs));
    const char *regime = heavier_regime ? "heavier" : (nc ? "stable" : "unknown");
    const char *eta_conf = "LOW";
    if (!heavier_regime && enough_eta_data) {
        if (progress_total_jobs && nc * 2 >= progress_total_jobs && nc >= 64) eta_conf = "HIGH";
        else eta_conf = "MED";
    }

    double eta50 = NAN, eta90 = NAN;
    if (jobs >= progress_total_jobs && progress_total_jobs) {
        eta50 = eta90 = 0.0;
        eta_conf = "HIGH";
        regime = "complete";
    } else if (!heavier_regime && enough_eta_data && job50 > 0.0) {
        double rem50 = (double)queued * job50;
        double rem90 = (double)queued * fmax(job90, job50);
        for (int i = 0; i < nage; ++i) {
            rem50 += fmax(0.0, job50 - ages[i]);
            rem90 += fmax(0.0, fmax(job90, job50) - ages[i]);
        }
        const double denom = (double)(progress_threads > 0 ? progress_threads : 1);
        eta50 = rem50 / denom;
        eta90 = rem90 / denom;
    }

    const uint64_t previous_work=progress_prior_nodes+restored_nodes;
    const uint64_t new_nodes=nodes>=previous_work?nodes-previous_work:0;
    const double rate_avg = elapsed > 0.0 ? (double)new_nodes / elapsed : 0.0;
    const uint64_t prev_ms = atomic_exchange_explicit(&progress_last_report_ms, now_ms, memory_order_relaxed);
    const uint64_t prev_nodes = atomic_exchange_explicit(&progress_last_report_nodes, new_nodes, memory_order_relaxed);
    double rate_now = rate_avg;
    if (prev_ms < now_ms && prev_ms != 0)
        rate_now = 1000.0 * (double)(new_nodes >= prev_nodes ? new_nodes-prev_nodes : 0) / (double)(now_ms - prev_ms);

    double rss_mib = 0.0, peak_mib = 0.0;
    read_process_memory(&rss_mib, &peak_mib);

    char ts[64], el[32], e50[32], e90[32], age50s[32], age90s[32], agemaxs[32], j50s[32], j90s[32];
    format_timestamp(ts, sizeof(ts));
    format_duration(elapsed, el, sizeof(el));
    format_duration(eta50, e50, sizeof(e50));
    format_duration(eta90, e90, sizeof(e90));
    format_duration(age50, age50s, sizeof(age50s));
    format_duration(age90, age90s, sizeof(age90s));
    format_duration(agemax, agemaxs, sizeof(agemaxs));
    format_duration(job50, j50s, sizeof(j50s));
    format_duration(job90, j90s, sizeof(j90s));

#pragma omp critical(moore_progress_print)
    {
        fprintf(stderr,
                "[%s] status elapsed=%s jobs(done/run/queued)=%llu/%d/%llu task_done=%.3f%% "
                "nodes=%llu (live=%llu) assign=%llu rate=%.0f now/%.0f avg n/s "
                "rss=%.1fMiB peak=%.1fMiB trail[p50,p90,maxseen]=[%llu,%llu,%llu]/%u "
                "age[p50,p90,max]=[%s,%s,%s] livejob_nodes[p50,p90]=[%.2fM,%.2fM] ",
                ts, el, (unsigned long long)jobs, active, (unsigned long long)queued, pct,
                (unsigned long long)nodes, (unsigned long long)live_nodes,
                (unsigned long long)assign, rate_now, rate_avg, rss_mib, peak_mib,
                (unsigned long long)depth50, (unsigned long long)depth90,
                (unsigned long long)max_depth_seen, (unsigned)NUM_VARS,
                age50s, age90s, agemaxs, (double)live50 / 1e6, (double)live90 / 1e6);
        if (jobs >= progress_total_jobs && progress_total_jobs) {
            fprintf(stderr, "ETA=done conf=HIGH ");
        } else if (heavier_regime || !enough_eta_data) {
            fprintf(stderr, "ETA=unknown conf=LOW regime=%s completed_job[p50,p90]=[%s,%s] ",
                    regime, j50s, j90s);
        } else {
            fprintf(stderr, "ETA_scenario50~%s ETA_scenario90~%s evidence=%s regime=%s completed_job[p50,p90]=[%s,%s] ",
                    e50, e90, eta_conf, regime, j50s, j90s);
        }
        if(restored_nodes) fprintf(stderr,"restored_nodes=%" PRIu64 " ",restored_nodes);
        if(progress_checkpoint_enabled) {
            fprintf(stderr,"ckpt_writes=%" PRIu64 " active_saved=%u/%d ckpt_nodes=%" PRIu64
                    " max_since_ckpt=%.1fs ",checkpoint_writes,checkpointed_active,active,
                    checkpoint_nodes,(double)checkpoint_max_ms/1000.0);
        }
        fprintf(stderr, "core_nodes[min,max]=[%llu,%llu] max=T%d",
                (unsigned long long)min_nodes, (unsigned long long)max_nodes, max_tid);
#if STATUS_DETAIL
        fputs(" |", stderr);
        for (int t = 0; t < progress_threads; ++t) {
            ProgressSlot *ps = &progress_slots[t];
            const uint64_t tj = atomic_load_explicit(&ps->jobs_done, memory_order_relaxed);
            const uint64_t tn = atomic_load_explicit(&ps->done_nodes, memory_order_relaxed) +
                                atomic_load_explicit(&ps->live_nodes, memory_order_relaxed);
            const uint64_t dep = atomic_load_explicit(&ps->current_depth, memory_order_relaxed);
            const int is_active = atomic_load_explicit(&ps->active, memory_order_relaxed);
            const uint64_t started = atomic_load_explicit(&ps->job_started_ms, memory_order_relaxed);
            const double tage = is_active ? ((double)(now_ms > started ? now_ms - started : 0) +
                (double)atomic_load_explicit(&ps->restored_age_ms,memory_order_relaxed))/1000.0 : 0.0;
            char tages[24]; format_duration(tage, tages, sizeof(tages));
            fprintf(stderr, " T%d:J%llu/%lluj/%.2fM/d%llu%s/%s", t,
                    (unsigned long long)atomic_load_explicit(&ps->current_job,memory_order_relaxed),
                    (unsigned long long)tj, (double)tn / 1e6,
                    (unsigned long long)dep, is_active ? "*" : "", is_active ? tages : "idle");
        }
#endif
        fputc('\n', stderr);
        fflush(stderr);
    }
    free(completed);
    free(ages);
    free(active_job_nodes);
    free(depths);
}


static inline uint32_t vid(uint16_t b, int row) { return (uint32_t)b * Q + (uint32_t)row; }
static inline uint16_t bid(int i, int j) {
    if (i > j) { int t = i; i = j; j = t; }
    return block_id[i][j];
}

static inline void mark_dirty(uint16_t b) {
#if ENABLE_MATCHING_PROPAGATION
    if (!S->dirty_mark[b]) {
        S->dirty_mark[b] = 1;
        S->dirty_blocks[S->dirty_count++] = b;
    }
#else
    (void)b;
#endif
}

static inline void clear_dirty(void) {
#if ENABLE_MATCHING_PROPAGATION
    for (uint16_t n = 0; n < S->dirty_count; ++n)
        S->dirty_mark[S->dirty_blocks[n]] = 0;
    S->dirty_count = 0;
#endif
}

static inline void bucket_remove(uint32_t v) {
    uint8_t sz = S->bucket_size[v];
    if (sz == ASSIGNED_BUCKET) return;
    int32_t p = S->bucket_prev[v], n = S->bucket_next[v];
    if (p >= 0) S->bucket_next[p] = n;
    else S->bucket_head[sz] = n;
    if (n >= 0) S->bucket_prev[n] = p;
    S->bucket_prev[v] = S->bucket_next[v] = NO_VAR;
    S->bucket_size[v] = ASSIGNED_BUCKET;
}

static inline void bucket_add(uint32_t v, uint8_t sz) {
    CHECK(S->bucket_size[v] == ASSIGNED_BUCKET);
    int32_t h = S->bucket_head[sz];
    S->bucket_prev[v] = NO_VAR;
    S->bucket_next[v] = h;
    if (h >= 0) S->bucket_prev[h] = (int32_t)v;
    S->bucket_head[sz] = (int32_t)v;
    S->bucket_size[v] = sz;
}

#if PATH_COVERAGE
#if COMPOSED_INCREMENTAL == 1
/* First operands depend on all grid masks of the source; second operands
   and inverse-side restrictions depend on all incoming masks of a target
   group. Counters are changed on deletion AND restoration. */
static inline void composed_epoch_bump(uint64_t *epoch,int dual) {
    if(++*epoch==0) {
        memset(S->comp_seen_source[dual],0,sizeof(S->comp_seen_source[dual]));
        memset(S->comp_seen_target[dual],0,sizeof(S->comp_seen_target[dual]));
        *epoch=1;
    }
}
static inline void composed_epoch_change(int dual,int u,int j) {
    composed_epoch_bump(&S->comp_source_epoch[dual][u],dual);
    composed_epoch_bump(&S->comp_target_epoch[dual][j],dual);
}
#endif
#if (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
#define COMPOSED_GRID_MASK ((uint16_t)((1u<<K)-2u))
/* D(u,j) changed. It is a first operand for all targets of source u,
   and a second operand for sources which can reach u. The latter are
   expanded from the current inverse masks in one batch before scanning.
   The restore bit also covers the extra inverse-side reads of restrict_path. */
static inline void composed_mark(int dual,int u,int j,int restored) {
    uint16_t bit=(uint16_t)(1u<<j);
    S->comp_dirty[dual][u]=COMPOSED_GRID_MASK;
    S->comp_pending[dual][u]|=bit;
    S->comp_pending_rows[dual][u/64]|=UINT64_C(1)<<(u%64);
    if(restored) S->comp_restored_targets[dual]|=bit;
}
#endif
#if COMPOSED_SLOT_CACHE
/* A slot is a row of a Boolean product: its inputs are a row of the
   first block and rows of the second block. A row stamp plus a
   conservative whole-block stamp is enough to detect all changes. */
static inline void composed_slot_change(int dual,int u,int j,uint64_t epoch) {
    S->comp_row_stamp[dual][u][j]=epoch;
    S->comp_block_stamp[dual][u/Q][j]=epoch;
}
#endif
#if COMPOSED_INCREMENTAL == 4
static inline uint64_t composed_local_tick(void) {
    if(++S->comp_local_clock==0) {fputs("composed local epoch overflow\n",stderr);abort();}
    return S->comp_local_clock;
}
static inline void composed_local_change(int dual,int u,int j,uint64_t epoch) {
    S->comp_local_source[dual][u]=epoch;
    S->comp_local_target[dual][j]=epoch;
}
#endif
#if COMPOSED_NONEMPTY
static inline void composed_empty_update(uint64_t old,uint64_t now) {
    if(!old && now) --S->comp_empty;
    else if(old && !now) ++S->comp_empty;
}
#endif
/* Oriented candidate endpoint masks, including fixed edges. */
static inline void reach_replace(uint16_t b, int r, uint64_t old, uint64_t now) {
    int i = block_i[b], j = block_j[b];
    #if COMPOSED_NONEMPTY
    if(i>0) composed_empty_update(old,now);
#endif
    REACH(i*Q+r,j) = (DomainWord)now;
#if SUMJ_DIRTY
    /* The direct constraint reads only grid domains. A source below
       the degree gate remains dirty until first eligible. An unchanged
       mask cannot invalidate an already established matching-support result. */
    if (old!=now && i>0) S->sumj_dirty[i*Q+r] = 1;
#endif
    uint64_t changed = old ^ now, bit = UINT64_C(1) << r;
#if COMPOSED_INCREMENTAL == 4
    uint64_t local_epoch=0;
    if(S->comp_local_active && changed && i>0) {
        local_epoch=composed_local_tick();
        composed_local_change(0,i*Q+r,j,local_epoch);
    }
#endif
#if COMPOSED_SLOT_CACHE
    uint64_t epoch=S->comp_clock;
    if(changed && i>0) {
        epoch=++S->comp_clock;
        if(!epoch) { fputs("composed cache epoch overflow\n",stderr);abort(); }
        composed_slot_change(0,i*Q+r,j,epoch);
    }
#endif
#if COMPOSED_INCREMENTAL == 1
    if(i>0 && changed) composed_epoch_change(0,i*Q+r,j);
#elif (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
    if(i>0 && changed) composed_mark(0,i*Q+r,j,(now&~old)!=0);
#endif
    while (changed) {
        unsigned c = ctz64(changed); changed &= changed-1;
#if COMPOSED_NONEMPTY
        if(i>0) {
            uint64_t before=REACH(j*Q+(int)c,i);
            composed_empty_update(before,before^bit);
        }
#endif
        REACH(j*Q+(int)c,i) ^= (DomainWord)bit;
#if COMPOSED_INCREMENTAL == 4
        if(local_epoch) composed_local_change(0,j*Q+(int)c,i,local_epoch);
#endif
#if COMPOSED_SLOT_CACHE
        if(i>0) composed_slot_change(0,j*Q+(int)c,i,epoch);
#endif
#if COMPOSED_INCREMENTAL == 1
        if(i>0) composed_epoch_change(0,j*Q+(int)c,i);
#elif (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
        if(i>0) composed_mark(0,j*Q+(int)c,i,(now&(UINT64_C(1)<<c))!=0);
#endif
#if SUMJ_DIRTY
        if(i>0) S->sumj_dirty[j*Q+(int)c] = 1;
#endif
#if PATH_DUAL
        /* Grid transpose: physical vertex (branch i, coordinate r)
           becomes (dual branch r+1, dual coordinate i-1).
           Group zero is the identity matching reference, not in the grid. */
        if(i>0 && j>0 && r!=(int)c) {
#if COMPOSED_INCREMENTAL == 4
            if(local_epoch) {
                composed_local_change(1,(r+1)*Q+i-1,(int)c+1,local_epoch);
                composed_local_change(1,((int)c+1)*Q+j-1,r+1,local_epoch);
            }
#endif
#if COMPOSED_SLOT_CACHE
            composed_slot_change(1,(r+1)*Q+i-1,(int)c+1,epoch);
            composed_slot_change(1,((int)c+1)*Q+j-1,r+1,epoch);
#endif
#if COMPOSED_INCREMENTAL == 1
            composed_epoch_change(1,(r+1)*Q+i-1,(int)c+1);
            composed_epoch_change(1,((int)c+1)*Q+j-1,r+1);
#elif (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
            int restored=(now&(UINT64_C(1)<<c))!=0;
            composed_mark(1,(r+1)*Q+i-1,(int)c+1,restored);
            composed_mark(1,((int)c+1)*Q+j-1,r+1,restored);
#endif
#if DUAL_BLOCK_MATCH
            if (r<(int)c) S->dual_dirty[r][c]=1;
            else S->dual_dirty[c][r]=1;
#endif
#if COMPOSED_NONEMPTY
            uint64_t a=DUAL_REACH((r+1)*Q+i-1,c+1);
            uint64_t z=DUAL_REACH(((int)c+1)*Q+j-1,r+1);
            composed_empty_update(a,a^(UINT64_C(1)<<(j-1)));
            composed_empty_update(z,z^(UINT64_C(1)<<(i-1)));
#endif
            DUAL_REACH((r+1)*Q+i-1,c+1) ^= (DomainWord)(UINT64_C(1)<<(j-1));
            DUAL_REACH(((int)c+1)*Q+j-1,r+1) ^= (DomainWord)(UINT64_C(1)<<(i-1));
        }
#endif
    }
}
#endif
static inline void domain_replace(uint32_t v, uint64_t nd) {
    uint64_t od = S->domain[v];
    if (od == nd) return;
#if PATH_COVERAGE
    reach_replace((uint16_t)(v/Q), (int)(v%Q), od, nd);
#endif
    if (S->bucket_size[v] != ASSIGNED_BUCKET) {
        bucket_remove(v);
        S->domain[v] = (DomainWord)nd;
        bucket_add(v, (uint8_t)pop64(nd));
    } else {
        S->domain[v] = (DomainWord)nd;
    }
    mark_dirty((uint16_t)(v / Q));
}

static inline void domain_clear_bit(uint32_t v, int col) {
    uint64_t bit = UINT64_C(1) << col;
    if (S->domain[v] & bit) domain_replace(v, S->domain[v] & ~bit);
}

static inline void domain_set_bit(uint32_t v, int col) {
    uint64_t bit = UINT64_C(1) << col;
    if (!(S->domain[v] & bit)) domain_replace(v, S->domain[v] | bit);
}

static inline void forbid_cell(uint16_t b, int row, int col, int delta) {
    uint16_t *p = &S->forbid_count[b][row][col];
    uint32_t v = vid(b, row);
    if (delta > 0) {
        CHECK(*p < UINT16_MAX);
        if ((*p)++ == 0 && S->perm[b][row] == NO_ENTRY)
            domain_clear_bit(v, col);
    } else {
        CHECK(*p > 0);
        if (--(*p) == 0 && S->perm[b][row] == NO_ENTRY &&
            !(S->used_cols[b] & (UINT64_C(1) << col)))
            domain_set_bit(v, col);
    }
#if !FAST_DIRTY
    mark_dirty(b);
#endif
    /* In the optimized mode, domain_replace already marks the block if
       its matching graph changed. Additional witnesses to an already
       forbidden cell cannot change an AllDifferent result. */
}


static int prune_reserve(void) {
    if (S->prune_size < S->prune_cap) return 1;
    uint32_t nc = S->prune_cap ? S->prune_cap * 2u : 1024u;
    uint32_t *p = (uint32_t *)realloc(S->prune_trail, (size_t)nc * sizeof(*p));
    if (!p) return 0;
    S->prune_trail = p;
    S->prune_cap = nc;
    return 1;
}

static int trail_prune_cell(uint16_t b, int row, int col) {
    if (!prune_reserve()) { fputs("out of memory (prune trail)\n",stderr); abort(); }
    uint32_t cell = ((uint32_t)b * Q + (uint32_t)row) * Q + (uint32_t)col;
    S->prune_trail[S->prune_size++] = cell;
    forbid_cell(b, row, col, +1);
    return 1;
}

static void undo_prunes_to(uint32_t mark) {
    while (S->prune_size > mark) {
        uint32_t cell = S->prune_trail[--S->prune_size];
        int col = (int)(cell % Q); cell /= Q;
        int row = (int)(cell % Q); cell /= Q;
        uint16_t b = (uint16_t)cell;
        forbid_cell(b, row, col, -1);
    }
}

static inline void forbid_vertices(int a, int b, int delta) {
    if (a == b) return;
    int ga = a / Q, ra = a % Q;
    int gb = b / Q, rb = b % Q;
    if (ga == gb) return; /* same-group edges never exist */
    if (ga > gb) {
        int t = ga; ga = gb; gb = t;
        t = ra; ra = rb; rb = t;
    }
    forbid_cell(block_id[ga][gb], ra, rb, delta);
}

/* Add/remove every prohibition whose witness path contains the new edge u-v.
   The graph passed here must NOT yet contain u-v.  With LIFO undo, the graph at
   removal time after deleting u-v is exactly the graph that existed before it
   was added, so the same operation with -1 is perfectly reversible. */
static inline void update_short_paths(int u, int v, int delta) {
    int du = S->degree[u], dv = S->degree[v];

    /* New 2-paths -> future closing edge would make a triangle. */
    for (int ix = 0; ix < du; ++ix) {
        int x = S->adj[u][ix];
        forbid_vertices(x, v, delta);
    }
    for (int iy = 0; iy < dv; ++iy) {
        int y = S->adj[v][iy];
        forbid_vertices(u, y, delta);
    }

    /* New 3-paths with u-v as the final/first edge. */
    for (int ix = 0; ix < du; ++ix) {
        int x = S->adj[u][ix];
        int dx = S->degree[x];
        for (int ia = 0; ia < dx; ++ia) {
            int a = S->adj[x][ia];
            if (a != u) forbid_vertices(a, v, delta);
        }
    }
    for (int iy = 0; iy < dv; ++iy) {
        int y = S->adj[v][iy];
        int dy = S->degree[y];
        for (int ib = 0; ib < dy; ++ib) {
            int b = S->adj[y][ib];
            if (b != v) forbid_vertices(u, b, delta);
        }
    }

    /* New 3-paths x-u-v-y with u-v as the middle edge. */
    for (int ix = 0; ix < du; ++ix) {
        int x = S->adj[u][ix];
        for (int iy = 0; iy < dv; ++iy) {
            int y = S->adj[v][iy];
            forbid_vertices(x, y, delta);
        }
    }
}

static inline void graph_add_edge(int u, int v) {
    CHECK(S->degree[u] < Q && S->degree[v] < Q);
    S->adj[u][S->degree[u]++] = (int16_t)v;
    S->adj[v][S->degree[v]++] = (int16_t)u;
}

static inline void graph_remove_edge(int u, int v) {
    /* LIFO assignment/undo means this edge is the newest incident edge at both ends. */
    CHECK(S->degree[u] > 0 && S->degree[v] > 0);
    CHECK(S->adj[u][S->degree[u] - 1] == v);
    CHECK(S->adj[v][S->degree[v] - 1] == u);
    --S->degree[u];
    --S->degree[v];
}


#if MOORE_CHECK_LEVEL >= 1
static inline int graph_has_edge_local(int u, int v) {
    for (int i = 0; i < S->degree[u]; ++i) if (S->adj[u][i] == v) return 1;
    return 0;
}

/* Independent local test: before u-v is inserted there must be no u-v path of
   length 2 or 3, otherwise this edge closes a triangle or quadrangle. */
static int local_edge_is_short_cycle_free(int u, int v) {
    if (u == v || graph_has_edge_local(u, v)) return 0;
    for (int i = 0; i < S->degree[u]; ++i) {
        int x = S->adj[u][i];
        if (x == v) return 0;
        for (int j = 0; j < S->degree[x]; ++j) {
            int y = S->adj[x][j];
            if (y == v) return 0; /* u-x-v or u-x-y-v */
            if (y == u) continue;
            for (int k = 0; k < S->degree[y]; ++k)
                if (S->adj[y][k] == v) return 0;
        }
    }
    return 1;
}

static inline void check_assignment_local(uint16_t b, int row, int col) {
    uint64_t bit = UINT64_C(1) << col;
    VCHECK(S->perm[b][row] == col);
    VCHECK(S->pinv[b][col] == row);
    VCHECK((S->used_cols[b] & bit) != 0);
    VCHECK(S->bucket_size[vid(b,row)] == ASSIGNED_BUCKET);
}
#endif

#if MOORE_CHECK_LEVEL >= 2
static int audit_full_state(const char *where) {
    (void)where;
    uint64_t used[NUM_BLOCKS];
    memset(used, 0, sizeof(used));
    uint16_t deg[LEVEL2_VERTICES];
    memset(deg, 0, sizeof(deg));

    for (uint16_t b = 0; b < NUM_BLOCKS; ++b) {
        int8_t inv[Q]; memset(inv, 0xff, sizeof(inv));
        for (int r = 0; r < Q; ++r) {
            int c = S->perm[b][r];
            uint32_t v = vid(b,r);
            if (c >= 0) {
                VCHECK(c < Q);
                VCHECK(!(used[b] & (UINT64_C(1) << c)));
                used[b] |= UINT64_C(1) << c;
                inv[c] = (int8_t)r;
                VCHECK(S->bucket_size[v] == ASSIGNED_BUCKET);
                int u = block_i[b] * Q + r, w = block_j[b] * Q + c;
                ++deg[u]; ++deg[w];
            } else {
                uint64_t expected = DOMAIN_ALL & ~S->used_cols[b];
                for (int c2 = 0; c2 < Q; ++c2)
                    if (S->forbid_count[b][r][c2]) expected &= ~(UINT64_C(1) << c2);
                VCHECK(S->domain[v] == expected);
                VCHECK(S->bucket_size[v] == pop64(expected));
            }
        }
        VCHECK(used[b] == S->used_cols[b]);
        for (int c = 0; c < Q; ++c) VCHECK(S->pinv[b][c] == inv[c]);
    }
    for (int u = 0; u < LEVEL2_VERTICES; ++u) {
        VCHECK(S->degree[u] == deg[u]);
        for (int i = 0; i < S->degree[u]; ++i) {
            int v = S->adj[u][i];
            VCHECK(v >= 0 && v < LEVEL2_VERTICES);
            VCHECK(graph_has_edge_local(v,u));
        }
    }
#if PATH_COVERAGE
    for (int u=0;u<LEVEL2_VERTICES;++u) for (int j=0;j<K;++j) {
        int i=u/Q,r=u%Q; uint64_t expected=0;
        if (i<j) {
            uint16_t b=bid(i,j);
            expected=S->perm[b][r]>=0 ? UINT64_C(1)<<S->perm[b][r] : S->domain[vid(b,r)];
        } else if (i>j) {
            uint16_t b=bid(j,i);
            for (int a=0;a<Q;++a) {
                int c=S->perm[b][a];
                if (c==r || (c<0 && (S->domain[vid(b,a)]&(UINT64_C(1)<<r)))) expected|=UINT64_C(1)<<a;
            }
        }
        VCHECK(REACH(u,j)==expected);
    }
#if PATH_DUAL
#if DUAL_BLOCK_MATCH
    memset(S->dual_dirty,1,sizeof(S->dual_dirty));
#endif
    for(int u=Q;u<LEVEL2_VERTICES;++u) for(int j=1;j<K;++j) {
        uint64_t expected=0; int a=u/Q-1, i=u%Q+1;
        if(j!=u/Q) for(int g=1;g<K;++g)
            if(g!=i && (REACH(i*Q+a,g)&(UINT64_C(1)<<(j-1)))) expected|=UINT64_C(1)<<(g-1);
        VCHECK(DUAL_REACH(u,j)==expected);
    }
#endif
#endif
#if PATH_COVERAGE && COMPOSED_NONEMPTY
    unsigned empty=0;
    for(int u=Q;u<LEVEL2_VERTICES;++u) for(int j=1;j<K;++j) if(j!=u/Q) {
        empty+=(REACH(u,j)==0);
#if PATH_DUAL
        empty+=(DUAL_REACH(u,j)==0);
#endif
    }
    VCHECK(empty==S->comp_empty);
#endif
    /* Independently count simple short-path witnesses and all logical
       domain deletions. This catches missing/extra counter updates, not
       just agreement between the domain and its counters. */
#if K <= 11
    uint16_t logical[NUM_BLOCKS][Q][Q]={0};
    for(uint32_t p=0;p<S->prune_size;++p) {
        uint32_t z=S->prune_trail[p];
        unsigned c=z%Q;z/=Q;unsigned r=z%Q;z/=Q;
        VCHECK(z<NUM_BLOCKS);++logical[z][r][c];
    }
    for(uint16_t b=0;b<NUM_BLOCKS;++b) for(int r=0;r<Q;++r) for(int c=0;c<Q;++c) {
        int u=block_i[b]*Q+r,v=block_j[b]*Q+c;
        unsigned n=logical[b][r][c];
        for(int p=0;p<S->degree[u];++p) {
            int x=S->adj[u][p]; if(x==v) continue;
            for(int q=0;q<S->degree[x];++q) {
                int y=S->adj[x][q];if(y==u) continue;
                if(y==v) {++n;continue;}
                for(int t=0;t<S->degree[y];++t) if(S->adj[y][t]==v) ++n;
            }
        }
        VCHECK(n==S->forbid_count[b][r][c]);
    }
#endif
    /* Bucket linkage and cardinality. */
    uint8_t seen[NUM_VARS]; memset(seen,0,sizeof(seen));
    for (int sz=0; sz<=Q; ++sz) {
        int32_t prev = NO_VAR;
        for (int32_t v=S->bucket_head[sz]; v>=0; v=S->bucket_next[v]) {
            VCHECK((uint32_t)v < NUM_VARS); VCHECK(!seen[v]); seen[v]=1;
            VCHECK(S->bucket_prev[v] == prev); VCHECK(S->bucket_size[v] == sz);
            VCHECK(pop64(S->domain[v]) == (unsigned)sz);
            prev=v;
        }
    }
    for (uint32_t v=0; v<NUM_VARS; ++v)
        if (S->bucket_size[v] != ASSIGNED_BUCKET) VCHECK(seen[v]);
    ++S->audits;
    return 1;
}
static inline void maybe_audit(void) {
    if (MOORE_AUDIT_INTERVAL && S->nodes && (S->nodes % MOORE_AUDIT_INTERVAL) == 0)
        audit_full_state("periodic");
}
#else
static inline void maybe_audit(void) {}
#endif

static inline int assign_var(uint32_t v, int col) {
    uint16_t b = (uint16_t)(v / Q);
    int row = (int)(v % Q);
    uint64_t bit = UINT64_C(1) << col;
    if (S->perm[b][row] != NO_ENTRY || !(S->domain[v] & bit)) return 0;
#if MOORE_CHECK_LEVEL >= 1
    VCHECK(S->pinv[b][col] == NO_ENTRY);
    VCHECK((S->used_cols[b] & bit) == 0);
    { int cu = block_i[b] * Q + row, cw = block_j[b] * Q + col; VCHECK(local_edge_is_short_cycle_free(cu, cw)); }
#endif

    clear_dirty();
    uint32_t prune_mark = S->prune_size;
    bucket_remove(v);
#if PATH_COVERAGE
    reach_replace(b, row, S->domain[v], bit);
#endif
    S->perm[b][row] = (int8_t)col;
    S->pinv[b][col] = (int8_t)row;
    S->used_cols[b] |= bit;

    /* AllDifferent for this permutation block. */
    for (int r = 0; r < Q; ++r) {
        if (r != row && S->perm[b][r] == NO_ENTRY)
            domain_clear_bit(vid(b, r), col);
    }

    int u = block_i[b] * Q + row;
    int w = block_j[b] * Q + col;
    update_short_paths(u, w, +1);
    graph_add_edge(u, w);

    CHECK(S->trail_size < NUM_VARS);
    S->trail[S->trail_size++] = (TrailEntry){b, (uint8_t)row, (uint8_t)col, prune_mark};
    if(S->trail_size>S->max_trail_seen) S->max_trail_seen=S->trail_size;
    ++S->assignments;
#if MOORE_CHECK_LEVEL >= 1
    check_assignment_local(b,row,col);
#endif

#if ENABLE_STATIC_SYMMETRY_PREFIX
    if (S->symmetry_done < SYM_COUNT && sym_var[S->symmetry_done] == v)
        ++S->symmetry_done;
#endif
    mark_dirty(b);
    return 1;
}

static inline void unassign_last(void) {
    CHECK(S->trail_size > S->base_trail);
    TrailEntry e = S->trail[--S->trail_size];
    uint16_t b = e.block;
    int row = e.row, col = e.col;
    uint32_t v = vid(b, row);
#if MOORE_CHECK_LEVEL >= 1
    check_assignment_local(b,row,col);
#endif
    int u = block_i[b] * Q + row;
    int w = block_j[b] * Q + col;

    undo_prunes_to(e.prune_mark);

#if ENABLE_STATIC_SYMMETRY_PREFIX
    if (S->symmetry_done > 0 && sym_var[S->symmetry_done - 1] == v)
        --S->symmetry_done;
#endif

    clear_dirty();
    graph_remove_edge(u, w);
    update_short_paths(u, w, -1);

    uint64_t bit = UINT64_C(1) << col;
    S->used_cols[b] &= ~bit;
    S->perm[b][row] = NO_ENTRY;
    S->pinv[b][col] = NO_ENTRY;

    for (int r = 0; r < Q; ++r) {
        if (r != row && S->perm[b][r] == NO_ENTRY && S->forbid_count[b][r][col] == 0)
            domain_set_bit(vid(b, r), col);
    }

    uint64_t d = DOMAIN_ALL & ~S->used_cols[b];
    uint64_t x = d;
    while (x) {
        unsigned c = ctz64(x);
        x &= x - 1;
        if (S->forbid_count[b][row][c]) d &= ~(UINT64_C(1) << c);
    }
#if PATH_COVERAGE
    reach_replace(b, row, bit, d);
#endif
    S->domain[v] = (DomainWord)d;
    bucket_add(v, (uint8_t)pop64(d));
    mark_dirty(b);
}

static inline void undo_to(uint32_t mark) {
    VCHECK(mark >= S->base_trail && mark <= S->trail_size);
#if PATH_COVERAGE && COMPOSED_CERTIFICATE
    uint32_t prune=(mark<S->trail_size)?S->trail[mark].prune_mark:S->prune_size;
    while(S->comp_cert_count) {
        unsigned n=(unsigned)S->comp_cert_count-1;
        if(S->comp_cert_stack[n].trail<=mark && S->comp_cert_stack[n].prune<=prune) break;
        unsigned key=S->comp_cert_stack[n].key;
        unsigned j=key%K;key/=K;
        S->comp_cert[key/LEVEL2_VERTICES][key%LEVEL2_VERTICES]&=(uint16_t)~(1u<<j);
        --S->comp_cert_count;
    }
#endif
    while (S->trail_size > mark) unassign_last();
    VCHECK(S->trail_size == mark);
    clear_dirty();
}

#if ENABLE_MATCHING_PROPAGATION
static int augment_row(uint16_t b, int row, int8_t owner[Q], uint64_t *seen) {
    uint64_t choices = S->domain[vid(b, row)] & ~*seen;
    while (choices) {
        unsigned c = ctz64(choices);
        choices &= choices - 1;
        *seen |= UINT64_C(1) << c;
        if (owner[c] < 0) { owner[c] = (int8_t)row; return 1; }
        int old = owner[c];
        if (augment_row(b, old, owner, seen)) { owner[c] = (int8_t)row; return 1; }
    }
    return 0;
}

static int matching_worthwhile(uint16_t b) {
    if (Q <= 10) return 1;
    unsigned assigned = pop64(S->used_cols[b]);
    if (assigned + 10 >= Q) return 1;
    for (int r = 0; r < Q; ++r) {
        if (S->perm[b][r] == NO_ENTRY && pop64(S->domain[vid(b, r)]) <= 4) return 1;
    }
    return 0;
}

typedef struct {
    uint16_t b;
    int8_t match_row[Q];
    int8_t owner[Q];
    int index[2 * Q];
    int low[2 * Q];
    uint8_t onstack[2 * Q];
    int stack[2 * Q];
    int sp, next_index, comp_count;
    int comp[2 * Q];
} ReginCtx;

static void regin_visit(ReginCtx *c, int node) {
    c->index[node] = c->low[node] = c->next_index++;
    c->stack[c->sp++] = node;
    c->onstack[node] = 1;

    if (node < Q) {
        int r = node;
        if (S->perm[c->b][r] == NO_ENTRY) {
            uint64_t d = S->domain[vid(c->b, r)];
            int mc = c->match_row[r];
            if (mc >= 0) d &= ~(UINT64_C(1) << mc); /* unmatched arcs row -> value */
            while (d) {
                int col = (int)ctz64(d); d &= d - 1;
                int w = Q + col;
                if (c->index[w] < 0) { regin_visit(c, w); if (c->low[w] < c->low[node]) c->low[node] = c->low[w]; }
                else if (c->onstack[w] && c->index[w] < c->low[node]) c->low[node] = c->index[w];
            }
        }
    } else {
        int col = node - Q;
        int r = c->owner[col];
        if (r >= 0) { /* matched arc value -> row */
            int w = r;
            if (c->index[w] < 0) { regin_visit(c, w); if (c->low[w] < c->low[node]) c->low[node] = c->low[w]; }
            else if (c->onstack[w] && c->index[w] < c->low[node]) c->low[node] = c->index[w];
        }
    }

    if (c->low[node] == c->index[node]) {
        for (;;) {
            int w = c->stack[--c->sp];
            c->onstack[w] = 0;
            c->comp[w] = c->comp_count;
            if (w == node) break;
        }
        ++c->comp_count;
    }
}


#if MOORE_CHECK_LEVEL >= 2
/* Independent witness test used sparsely: if row->col is deleted by Regin,
   forcing that edge must make the residual block unmatchable. */
static int matching_exists_with_forced_edge(uint16_t b, int force_row, int force_col) {
    int8_t owner[Q]; memset(owner,0xff,sizeof(owner));
    owner[force_col]=(int8_t)force_row;
    for (int r=0;r<Q;++r) {
        if (S->perm[b][r] != NO_ENTRY || r==force_row) continue;
        uint64_t seen = UINT64_C(1) << force_col;
        if (!augment_row(b,r,owner,&seen)) return 0;
    }
    return 1;
}
#endif

/* Régin filtering for a balanced AllDifferent: obtain one perfect matching,
   orient unmatched edges row->value and matched edges value->row, compute SCCs,
   then remove every unmatched edge that cannot lie on an alternating cycle. */
#if FAST_BLOCK_MATCH
static int augment_fast(uint16_t b,int r,int8_t owner[Q],uint64_t *seen) {
    uint64_t d=S->domain[vid(b,r)]&~*seen;
    while(d) {
        unsigned c=ctz64(d);uint64_t bit=UINT64_C(1)<<c;
        *seen |= bit;
        if(owner[c]<0 || augment_fast(b,owner[c],owner,seen)) {owner[c]=(int8_t)r;return 1;}
        d &= ~*seen;
    }
    return 0;
}
static int block_filter_small(uint16_t b) {
    uint64_t free_cols=DOMAIN_ALL&~S->used_cols[b];
    unsigned n=pop64(free_cols);
    if(!n) return 1;
    int8_t owner[Q];memset(owner,-1,sizeof(owner));
    int8_t match_row[Q];memset(match_row,-1,sizeof(match_row));
    uint64_t available=free_cols, rows=0;
    int full=1;
    for(int r=0;r<Q;++r) if(S->perm[b][r]<0) {
        uint64_t d=S->domain[vid(b,r)];
        if(!d) return 0;
        full &= d==free_cols;
        rows|=UINT64_C(1)<<r;
    }
    if(full) return 1;
    /* Greedy free value first; augment only on failure. */
    for(uint64_t m=rows;m;m&=m-1) {
        int r=(int)ctz64(m);
        uint64_t d=S->domain[vid(b,r)]&available;
        if(d) {
            unsigned c=ctz64(d);owner[c]=(int8_t)r;available&=~(UINT64_C(1)<<c);
        } else {
            uint64_t seen=0;
            if(!augment_fast(b,r,owner,&seen)) return 0;
            available=0;
            for(uint64_t x=free_cols;x;x&=x-1) {
                unsigned c=ctz64(x);if(owner[c]<0) available|=UINT64_C(1)<<c;
            }
        }
    }
    uint64_t reach[Q]={0};
    for(uint64_t m=free_cols;m;m&=m-1) {
        unsigned c=ctz64(m);
        VCHECK(owner[c]>=0);
        match_row[(int)owner[c]]=(int8_t)c;
        reach[c]=S->domain[vid(b,owner[c])];
    }
    for(uint64_t m=free_cols;m;m&=m-1) {
        unsigned p=ctz64(m);uint64_t bit=UINT64_C(1)<<p;
        for(uint64_t x=free_cols;x;x&=x-1) {
            unsigned c=ctz64(x);if(reach[c]&bit) reach[c]|=reach[p];
        }
    }
    /* Preserve ascending row/column deletion order of original Régin filter. */
    for(uint64_t m=rows;m;m&=m-1) {
        int r=(int)ctz64(m);
        uint64_t d=S->domain[vid(b,r)], bit=UINT64_C(1)<<match_row[r];
        while(d) {
            int c=(int)ctz64(d);d&=d-1;
            if(reach[c]&bit) continue;
#if MOORE_CHECK_LEVEL >= 2
            if (((S->regin_samples++) & MOORE_REGIN_SAMPLE_MASK) == 0)
                VCHECK(!matching_exists_with_forced_edge(b,r,c));
#endif
            if(!trail_prune_cell(b,r,c)) return 0;
        }
    }
    return 1;
}
#endif
static int block_filter_alldiff(uint16_t b) {
#if FAST_BLOCK_MATCH
    if(Q<=10) return block_filter_small(b);
#endif
    int8_t owner[Q], match_row[Q];
    memset(owner, 0xff, sizeof(owner));
    memset(match_row, 0xff, sizeof(match_row));

    for (int r = 0; r < Q; ++r) {
        if (S->perm[b][r] != NO_ENTRY) continue;
        uint64_t d = S->domain[vid(b, r)];
        if (!d) return 0;
        uint64_t seen = 0;
        if (!augment_row(b, r, owner, &seen)) return 0;
    }
    for (int col = 0; col < Q; ++col)
        if (owner[col] >= 0) match_row[(int)owner[col]] = (int8_t)col;

    ReginCtx c;
    memset(&c, 0, sizeof(c));
    c.b = b;
    memcpy(c.match_row, match_row, sizeof(match_row));
    memcpy(c.owner, owner, sizeof(owner));
    for (int n = 0; n < 2 * Q; ++n) { c.index[n] = -1; c.comp[n] = -1; }

    for (int r = 0; r < Q; ++r)
        if (S->perm[b][r] == NO_ENTRY && c.index[r] < 0) regin_visit(&c, r);
    for (int col = 0; col < Q; ++col)
        if (!(S->used_cols[b] & (UINT64_C(1) << col)) && c.index[Q + col] < 0) regin_visit(&c, Q + col);

    for (int r = 0; r < Q; ++r) {
        if (S->perm[b][r] != NO_ENTRY) continue;
        uint32_t v = vid(b, r);
        uint64_t d = S->domain[v], keep = 0;
        while (d) {
            int col = (int)ctz64(d); d &= d - 1;
            if (match_row[r] == col || c.comp[r] == c.comp[Q + col])
                keep |= UINT64_C(1) << col;
        }
        if (!keep) return 0;
        uint64_t remove = S->domain[v] & ~keep;
        while (remove) {
            int col = (int)ctz64(remove); remove &= remove - 1;
#if MOORE_CHECK_LEVEL >= 2
            if (((S->regin_samples++) & MOORE_REGIN_SAMPLE_MASK) == 0)
                VCHECK(!matching_exists_with_forced_edge(b, r, col));
#endif
            if (!trail_prune_cell(b, r, col)) return 0;
        }
    }
    return 1;
}

static int dirty_matchings_ok(void) {
    uint16_t nmax = S->dirty_count;
    for (uint16_t n = 0; n < nmax; ++n) {
        uint16_t b = S->dirty_blocks[n];
        if (matching_worthwhile(b) && !block_filter_alldiff(b)) {
#if CONFLICT_MODE
            S->conf_fault=2;S->conf_u=b;
#endif
            return 0;
        }
    }
    return 1;
}
#else
static int dirty_matchings_ok(void) { return 1; }
#endif

static inline int contradiction(void) {
#if CONFLICT_MODE
    if(S->bucket_head[0]!=NO_VAR){S->conf_fault=2;S->conf_u=(uint32_t)S->bucket_head[0]/Q;return 1;}
    return 0;
#else
    return S->bucket_head[0] != NO_VAR;
#endif
}

/* During the short symmetry-individualization prefix we deliberately avoid
   propagating arbitrary singleton variables: assigning one out of sequence
   could bypass the lex-leader restriction.  Once those K-2 variables are
   decided, singleton propagation is unrestricted and order-independent. */
static int stabilize(void) {
    if (contradiction()) return 0;
    if (!dirty_matchings_ok()) return 0;
#if ENABLE_STATIC_SYMMETRY_PREFIX
    if (S->symmetry_done < SYM_COUNT) return 1;
#endif
    for (;;) {
        if (contradiction()) return 0;
        int32_t v = S->bucket_head[1];
        if (v < 0) return 1;
        uint64_t d = S->domain[v];
        if (!d) return 0;
        int col = (int)ctz64(d);
        if (!assign_var((uint32_t)v, col)) return 0;
        if (!dirty_matchings_ok()) return 0;
    }
}

static inline uint64_t candidate_mask(uint32_t v) {
    uint64_t d = S->domain[v];
#if ENABLE_STATIC_SYMMETRY_PREFIX
    if (S->symmetry_done < SYM_COUNT && sym_var[S->symmetry_done] == v)
        d &= sym_mask[S->symmetry_done];
#endif
    return d;
}

static uint32_t select_variable(void) {
#if ENABLE_STATIC_SYMMETRY_PREFIX
    if (S->symmetry_done < SYM_COUNT)
        return sym_var[S->symmetry_done];
#endif
    int sz = 2;
    while (sz <= Q && S->bucket_head[sz] < 0) ++sz;
    if (sz > Q) return UINT32_MAX;
    uint32_t best = (uint32_t)S->bucket_head[sz];
#if ENABLE_MRV_TIEBREAK
    int best_score = -1;
    int32_t cur = S->bucket_head[sz];
    for (int n = 0; cur >= 0 && n < MRV_TIEBREAK_SCAN; ++n, cur = S->bucket_next[cur]) {
        uint32_t v = (uint32_t)cur;
        uint16_t b = (uint16_t)(v / Q);
        int row = (int)(v % Q);
        int u = block_i[b] * Q + row;
        int score = 8 * (int)S->degree[u] + (int)pop64(S->used_cols[b]);
        if (score > best_score) { best_score = score; best = v; }
    }
#endif
    return best;
}

static inline unsigned value_impact(uint32_t v, int col) {
    uint16_t b = (uint16_t)(v / Q);
    int row = (int)(v % Q);
    int u = block_i[b] * Q + row;
    int w = block_j[b] * Q + col;
    unsigned du = S->degree[u], dw = S->degree[w];
    unsigned score = du + dw + du * dw;
    for (unsigned i = 0; i < du; ++i) score += S->degree[S->adj[u][i]];
    for (unsigned i = 0; i < dw; ++i) score += S->degree[S->adj[w][i]];
    return score;
}

static int choose_value(uint32_t v, uint64_t mask) {
    int best = -1;
    unsigned best_score = 0;
    while (mask) {
        int c = (int)ctz64(mask);
        mask &= mask - 1;
        unsigned score = value_impact(v, c);
        if (best < 0 || score > best_score) { best = c; best_score = score; }
    }
    return best;
}

static void build_indices(void) {
    memset(block_id, 0xff, sizeof(block_id));
    unsigned b = 0;
    for (int i = 0; i < K; ++i) {
        for (int j = i + 1; j < K; ++j) {
            block_id[i][j] = block_id[j][i] = (uint16_t)b;
            block_i[b] = (uint8_t)i;
            block_j[b] = (uint8_t)j;
            ++b;
        }
    }
    CHECK(b == NUM_BLOCKS);

#if ENABLE_STATIC_SYMMETRY_PREFIX
    unsigned n = 0;
    if (K >= 3) {
        /* Exact residual first-use rule from the old fixed-order solver for
           P_1j(row=1), j=2..K-1.  After this row all residual labels have been
           individualized and MRV is safe with no remaining label orbit. */
        for (int j = 2; j < K; ++j) {
            uint16_t bb = block_id[1][j];
            sym_var[n] = vid(bb, 1);
            int hi = j;
            if (hi > Q - 1) hi = Q - 1;
            sym_mask[n] = (UINT64_C(1) << (hi + 1)) - 1;
            ++n;
        }
    }
    CHECK(n == SYM_COUNT);
#endif
}

static void init_empty(SolverState *st) {
    uint32_t *saved_prune = st->prune_trail;
    uint32_t saved_cap = st->prune_cap;
    S = st;
    memset(st, 0, sizeof(*st));
    S->prune_trail = saved_prune;
    S->prune_cap = saved_cap;
    memset(S->perm, 0xff, sizeof(S->perm));
    memset(S->pinv, 0xff, sizeof(S->pinv));
    memset(S->adj, 0xff, sizeof(S->adj));
#if PATH_COVERAGE
#if COMPOSED_SLOT_CACHE
    S->comp_clock=1;
#endif
#if COMPOSED_INCREMENTAL == 1
    for(int dual=0;dual<=PATH_DUAL;++dual) {
        for(int u=0;u<LEVEL2_VERTICES;++u) S->comp_source_epoch[dual][u]=1;
        for(int j=0;j<K;++j) S->comp_target_epoch[dual][j]=1;
    }
#elif (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
    for(int dual=0;dual<=PATH_DUAL;++dual)
        for(int u=Q;u<LEVEL2_VERTICES;++u) S->comp_dirty[dual][u]=COMPOSED_GRID_MASK;
#endif
#if SUMJ_DIRTY
    memset(S->sumj_dirty, 1, sizeof(S->sumj_dirty));
#endif
    for (int u=0; u<LEVEL2_VERTICES; ++u)
        for (int j=0; j<K; ++j)
            REACH(u,j) = (j == u/Q) ? 0 : DOMAIN_ALL;
#if PATH_DUAL
    for(int u=Q;u<LEVEL2_VERTICES;++u) for(int j=1;j<K;++j)
        DUAL_REACH(u,j)=(DomainWord)(j==u/Q?0:DOMAIN_ALL&~(UINT64_C(1)<<(u%Q)));
#endif
#endif
    for (int s = 0; s <= Q; ++s) S->bucket_head[s] = NO_VAR;
    for (uint32_t v = 0; v < NUM_VARS; ++v) {
        S->bucket_next[v] = S->bucket_prev[v] = NO_VAR;
        S->bucket_size[v] = ASSIGNED_BUCKET;
        S->domain[v] = DOMAIN_ALL;
        bucket_add(v, Q);
    }
}

static int install_fixed_normalization(void) {
    /* P_0j = I. */
    for (int row = 0; row < Q; ++row) {
        for (int j = 1; j < K; ++j) {
            uint32_t v = vid(block_id[0][j], row);
            if (!assign_var(v, row) || !dirty_matchings_ok()) return 0;
        }
    }
    /* P_1j(0) = j-1. */
    for (int j = 2; j < K; ++j) {
        uint32_t v = vid(block_id[1][j], 0);
        if (!assign_var(v, j - 1) || !dirty_matchings_ok()) return 0;
    }
    S->base_trail = S->trail_size;
    clear_dirty();
    return 1;
}

static int initialize_state(SolverState *st) {
    init_empty(st);
    if (!install_fixed_normalization()) return 0;
    /* Fixed normalization is permanent for this worker.  Undo is not permitted below it. */
    S->nodes = 0;
    S->assignments = 0;
    S->contradictions = S->audits = S->regin_samples = 0;
    return 1;
}

static inline int theorem_excludes_degree(void) {
#if USE_HOFFMAN_SINGLETON_FILTER
    return !(K == 2 || K == 3 || K == 7 || K == 57);
#else
    return 0;
#endif
}


#if PATH_COVERAGE
/* Every pair of vertices in different level-2 branches must be adjacent
   or have a common level-2 neighbour. After normalizing P_0j=I, for
   source (i,a) and target branch j!=i, the path through branch 0 ends
   at coordinate a. The direct path and the paths through each other
   branch must cover each other coordinate exactly once. Union masks
   are overapproximations of possible endpoints; Hall and singleton
   violations in that relaxation are therefore sound contradictions.
   The same argument applies after transposing the nonzero-branch grid.
   For target branch zero, the composed endpoints are simply the
   coordinates of the source's neighbours. */
/* Restrict directed endpoint domain. All deletions use the existing
   reversible prohibition trail, including inverse-side restrictions. */
static inline uint64_t path_domain(int u,int j,int dual) {
#if PATH_DUAL
    if(dual) return DUAL_REACH(u,j);
#else
    (void)dual;
#endif
    return REACH(u,j);
}
#if (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
static inline void composed_flush(int dual) {
#if COMPOSED_STATS
    ++S->comp_flushes;
#endif
    uint16_t restored=S->comp_restored_targets[dual];
    if(restored) {
        for(int u=Q;u<LEVEL2_VERTICES;++u) {
#if COMPOSED_INCREMENTAL == 3
            S->comp_dirty[dual][u]|=(uint16_t)(restored&S->comp_inverse_watch[dual][u]);
#else
            S->comp_dirty[dual][u]|=restored;
#endif
        }
        S->comp_restored_targets[dual]=0;
    }
    for(int word=0;word<(LEVEL2_VERTICES+63)/64;++word) {
        uint64_t rows=S->comp_pending_rows[dual][word];
        S->comp_pending_rows[dual][word]=0;
        while(rows) {
            int x=word*64+(int)ctz64(rows);rows&=rows-1;
            uint16_t targets=S->comp_pending[dual][x];
            S->comp_pending[dual][x]=0;
            /* Current inverse masks are enough. If a former predecessor
               is no longer a candidate, its own first operand changed
               and has already invalidated its entire source row. */
            for(int h=1;h<K;++h) if(h!=x/Q) {
                uint16_t affected=(uint16_t)(targets&~(1u<<h));
                if(!affected) continue;
                uint64_t m=path_domain(x,h,dual);
                while(m) {
                    int y=h*Q+(int)ctz64(m);m&=m-1;
                    S->comp_dirty[dual][y]|=affected;
                }
            }
        }
    }
}
#endif
static inline void restrict_reach(int u, int j, uint64_t allowed,int dual) {
    int i=u/Q, r=u%Q;
    uint64_t remove=path_domain(u,j,dual)&~allowed;
    while(remove) {
        int c=(int)ctz64(remove); remove &= remove-1;
        int gi=i, gj=j, ri=r, rj=c;
        if(dual) { gi=r+1; gj=c+1; ri=i-1; rj=j-1; }
        uint16_t b=bid(gi,gj);
        int row=gi<gj?ri:rj, col=gi<gj?rj:ri;
        if (S->perm[b][row]>=0) {fputs("invalid path deletion of assigned edge\n",stderr);abort();}
        if (!trail_prune_cell(b,row,col)) abort();
    }
}
/* Filter one path slot using any allowed endpoint set. A path through
   branch g can use intermediate c only if c has an endpoint in allowed. */
static inline int restrict_path(int u,int j,int g,uint64_t allowed,int dual) {
    if(g==j) {
        if(!(path_domain(u,j,dual)&allowed)) return 0;
        restrict_reach(u,j,allowed,dual);
        return 1;
    }
    uint64_t m=path_domain(u,g,dual), keep=0;
    while(m) {
        unsigned c=ctz64(m); m &= m-1;
        if(path_domain(g*Q+(int)c,j,dual)&allowed) keep |= UINT64_C(1)<<c;
    }
    if(!keep) return 0;
    restrict_reach(u,g,keep,dual);
    if(!(keep&(keep-1))) {
        int mid=g*Q+(int)ctz64(keep);
        restrict_reach(mid,j,allowed,dual);
    }
    if(!(allowed&(allowed-1))) {
        int w=j*Q+(int)ctz64(allowed);
        restrict_reach(w,g,keep,dual);
    }
    return 1;
}
#if PATH_FULL_HALL || PATH_ROW_HALL || SUMJ_DIRTY || DUAL_BLOCK_MATCH
/* Perfect matching plus alternating-cycle closure, for at most Q<=10
   endpoint slots. Each matched column stands for its matched row. */
static int mask_augment(const uint64_t *a,int r,int8_t *owner,uint64_t *seen) {
    uint64_t d=a[r]&~*seen;
    while(d) {
        unsigned c=ctz64(d); uint64_t bit=UINT64_C(1)<<c;
        *seen |= bit;
        if(owner[c]<0 || mask_augment(a,owner[c],owner,seen)) {
            owner[c]=(int8_t)r; return 1;
        }
        d &= ~*seen;
    }
    return 0;
}
static int path_all_different(uint64_t a[K],int skip) {
    int8_t owner[Q]; memset(owner,-1,sizeof(owner));
    uint64_t free_cols=DOMAIN_ALL;
    for(int r=1;r<K;++r) if(r!=skip) {
        uint64_t d=a[r]&free_cols;
        if(d) {
            unsigned c=ctz64(d); owner[c]=(int8_t)r;
            free_cols &= ~(UINT64_C(1)<<c);
        } else {
            uint64_t seen=0;
            if(!mask_augment(a,r,owner,&seen)) return 0;
            free_cols=0;
            for(int c=0;c<Q;++c) if(owner[c]<0) free_cols|=UINT64_C(1)<<c;
        }
    }
    uint64_t reach[Q];
    for(int c=0;c<Q;++c) reach[c]=owner[c]<0?0:a[(int)owner[c]];
    for(int p=0;p<Q;++p) {
        uint64_t bit=UINT64_C(1)<<p;
        for(int c=0;c<Q;++c) if(reach[c]&bit) reach[c]|=reach[p];
    }
    for(int c=0;c<Q;++c) if(owner[c]>=0) {
        int r=owner[c]; uint64_t d=a[r], keep=0, bit=UINT64_C(1)<<c;
        while(d) {
            unsigned x=ctz64(d);d&=d-1;
            if(reach[x]&bit) keep|=UINT64_C(1)<<x;
        }
        a[r]=keep;
    }
    return 1;
}
#endif
#if MOORE_CHECK_LEVEL >= 2
/* Independent subset-DP witness for sampled endpoint deletions. The
   tested endpoint is forced before checking for a perfect matching.
   Unlike the production filter, this does not use alternating cycles,
   singleton elimination, or Hall pairs. */
static int path_dp_match(const uint64_t a[K],int skip,int force,uint64_t bit) {
    uint8_t dp[1u<<Q]={0}, next[1u<<Q];
    dp[0]=1;
    for(int g=1;g<K;++g) if(g!=skip) {
        memset(next,0,sizeof(next));
        unsigned m=(unsigned)(g==force?bit:a[g]);
        for(unsigned set=0;set<(1u<<Q);++set) if(dp[set]) {
            uint64_t d=m&~set;
            while(d) {
                unsigned c=ctz64(d);d&=d-1;
                next[set|(1u<<c)]=1;
            }
        }
        memcpy(dp,next,sizeof(dp));
    }
    for(unsigned set=0;set<(1u<<Q);++set) if(dp[set]) return 1;
    return 0;
}
static void audit_path_deletions(const uint64_t orig[K],const uint64_t masks[K],int skip,uint64_t base) {
    if((S->path_samples++ & PATH_AUDIT_MASK)!=0) return;
    uint64_t a[K]={0};
    for(int g=1;g<K;++g) a[g]=orig[g]&~base;
    for(int g=1;g<K;++g) if(g!=skip) {
        uint64_t d=a[g]&~masks[g];
        while(d) {
            uint64_t bit=d&-d;d^=bit;
            VCHECK(!path_dp_match(a,skip,g,bit));
        }
    }
}
#endif
#if SUMJ_DIRTY == 1
/* Each nonreference vertex has one neighbour of each coordinate.
   The reference edge already occupies coordinate a. Thus the remaining
   Q-1 direct domains must form a bijection onto the remaining labels.
   Dirty flags are conservative on forward changes AND on rollback. */
static int sumj_filter_dirty(void) {
    for (int u=Q; u<LEVEL2_VERTICES; ++u) {
        if (!S->sumj_dirty[u]) continue;
#if SUMJ_MIN_DEGREE > 0
        if (S->degree[u] < SUMJ_MIN_DEGREE) continue;
#endif
        S->sumj_dirty[u]=0;
        int i=u/Q;
        uint64_t base=UINT64_C(1)<<(u%Q), cover=0;
        uint64_t original[K]={0}, masks[K]={0};
        int all_single=1;
        for (int g=1;g<K;++g) if(g!=i) {
            original[g]=REACH(u,g);
            uint64_t d=original[g]&~base;
            if(!d) return 0;
            masks[g]=d; cover|=d;
            if(d&(d-1)) all_single=0;
        }
        if(cover!=(DOMAIN_ALL&~base)) return 0;
        if(!all_single && !path_all_different(masks,i)) return 0;
#if MOORE_CHECK_LEVEL >= 2
        audit_path_deletions(original,masks,i,base);
#endif
        for(int g=1;g<K;++g) if(g!=i && masks[g]!=original[g])
            restrict_reach(u,g,masks[g],0);
    }
    return 1;
}
#endif
#if DUAL_BLOCK_MATCH
/* Transposed grid blocks are permutations too: one edge from each
   vertex of coordinate a to coordinate b, and vice versa. */
static int dual_block_filter_dirty(void) {
    for(int a=0;a<Q;++a) for(int b=a+1;b<Q;++b) {
        if(!S->dual_dirty[a][b]) continue;
        S->dual_dirty[a][b]=0;
        uint64_t original[K]={0}, masks[K]={0}, cover=0;
        int all_single=1;
        for(int r=0;r<Q;++r) {
            uint64_t d=DUAL_REACH((a+1)*Q+r,b+1);
            if(!d) return 0;
            original[r+1]=masks[r+1]=d;cover|=d;
            if(d&(d-1)) all_single=0;
        }
        if(cover!=DOMAIN_ALL) return 0;
        if(!all_single && !path_all_different(masks,0)) return 0;
#if MOORE_CHECK_LEVEL >= 2
        audit_path_deletions(original,masks,0,0);
#endif
        for(int r=0;r<Q;++r) if(original[r+1]!=masks[r+1])
            restrict_reach((a+1)*Q+r,b+1,masks[r+1],1);
    }
    return 1;
}
#endif
/* Evaluate one relaxed endpoint system, in the original propagation order. */
static inline int path_filter_masks(int u,int j,int dual,uint64_t original[K],uint64_t masks[K]
#if COMPOSED_FUSED
        ,int have_summary,uint64_t cover,uint64_t multi,uint64_t singles
#endif
        ) {
    int i=u/Q;
    uint64_t base=UINT64_C(1)<<(u%Q);
#if COMPOSED_STATS
    if(j>0) ++S->comp_filtered;
#endif
    int changed;
    do {
        changed=0;
#if COMPOSED_FUSED
        if(!have_summary) {
            cover=multi=singles=0;
#else
        uint64_t cover=0,multi=0,singles=0;
#endif
        for(int g=1;g<K;++g) if(g!=i) {
            uint64_t d=masks[g];
            if(!d) return 0;
            if(!(d&(d-1))) {
                if(singles&d) return 0;
                singles|=d;
            }
            multi|=cover&d; cover|=d;
        }
#if COMPOSED_FUSED
        }
        have_summary=0;
#endif
        if(cover!=(DOMAIN_ALL&~base)) return 0;
        uint64_t unique=cover&~multi;
        for(int g=1;g<K;++g) if(g!=i) {
            uint64_t d=masks[g], nd=d;
            if(d&unique) {
                nd=d&unique;
                if(nd&(nd-1)) return 0;
            } else if(d&(d-1)) nd=d&~singles;
            if(!nd) return 0;
            if(nd!=d) { masks[g]=nd; changed=1; }
        }
#if PATH_PAIRS
        for(int g=1;g<K;++g) if(g!=i && pop64(masks[g])==2) {
            for(int h=g+1;h<K;++h) if(h!=i && masks[h]==masks[g]) {
                uint64_t pair=masks[g];
                for(int t=1;t<K;++t) if(t!=i && t!=g && t!=h) {
                    uint64_t d=masks[t],nd=d&~pair;
                    if(!nd) return 0;
                    if(nd!=d) { masks[t]=nd; changed=1; }
                }
            }
        }
#endif
    } while(changed);
#if PATH_FULL_HALL || PATH_ROW_HALL
    if((PATH_FULL_HALL || j==0) && !path_all_different(masks,i)) return 0;
#endif
#if MOORE_CHECK_LEVEL >= 2
    audit_path_deletions(original,masks,i,base);
#endif
    for(int g=1;g<K;++g) if(g!=i && masks[g]!=original[g]) {
        if(j==0) {
            if(!(path_domain(u,g,dual)&masks[g])) return 0;
            restrict_reach(u,g,masks[g],dual);
        } else {
#if COMPOSED_INCREMENTAL == 3
            /* If a singleton allowed endpoint caused an inverse-side
               restriction, restoring arbitrary incoming edges of the
               target group can matter even if the raw unions are unchanged. */
            if(g!=j && !(masks[g]&(masks[g]-1)))
                S->comp_inverse_watch[dual][u]|=(uint16_t)(1u<<j);
#endif
            if(!restrict_path(u,j,g,masks[g],dual)) return 0;
        }
    }
    return 1;
}


static inline uint64_t compose_endpoint(uint64_t m,int g,int j,int dual) {
#if CPU_SIMD_COMPOSE && ((defined(__AVX2__) && Q>8) || (defined(__SSE2__) && Q<=8))
    /* Packed column-major rows of a target block are contiguous. Only
       candidate lanes selected by m survive; padding makes the load safe. */
    if(pop64(m)>=3) {
#if PATH_DUAL
        const DomainWord *p=dual?&DUAL_REACH(g*Q,j):&REACH(g*Q,j);
#else
        const DomainWord *p=&REACH(g*Q,j);
#endif
#if Q>8
        __m256i bit=_mm256_setr_epi16(1,2,4,8,16,32,64,128,256,512,1024,2048,4096,8192,16384,-32768);
        __m256i a=_mm256_loadu_si256((const __m256i_u*)p);
        __m256i x=_mm256_andnot_si256(_mm256_cmpeq_epi16(_mm256_and_si256(bit,_mm256_set1_epi16((short)m)),_mm256_setzero_si256()),a);
        __m128i y=_mm_or_si128(_mm256_castsi256_si128(x),_mm256_extracti128_si256(x,1));
#else
        __m128i bit=_mm_setr_epi16(1,2,4,8,16,32,64,128);
        __m128i a=_mm_loadu_si128((const __m128i_u*)p);
        __m128i y=_mm_andnot_si128(_mm_cmpeq_epi16(_mm_and_si128(bit,_mm_set1_epi16((short)m)),_mm_setzero_si128()),a);
#endif
        y=_mm_or_si128(y,_mm_srli_si128(y,8));y=_mm_or_si128(y,_mm_srli_si128(y,4));y=_mm_or_si128(y,_mm_srli_si128(y,2));
        uint64_t result=(uint16_t)_mm_extract_epi16(y,0);
#if MOORE_CHECK_LEVEL>=2
        uint64_t check=0;for(uint64_t z=m;z;z&=z-1)check|=path_domain(g*Q+(int)ctz64(z),j,dual);VCHECK(check==result);
#endif
        return result;
    }
#endif
    uint64_t d=0;
    while(m) {
        unsigned c=ctz64(m);m&=m-1;
        d|=path_domain(g*Q+(int)c,j,dual);
    }
    return d;
}
static inline uint64_t composed_slot(int u,int g,int j,int dual,uint64_t m) {
#if COMPOSED_SLOT_CACHE
    uint64_t epoch=S->comp_row_stamp[dual][u][g], b=S->comp_block_stamp[dual][g][j];
    if(b>epoch)epoch=b;
    if(!epoch)epoch=1;
    if(S->comp_slot_stamp[dual][u][j][g]==epoch) {
        uint64_t d=S->comp_slot_value[dual][u][j][g];
#if COMPOSED_STATS
        ++S->comp_slot_hits;
#endif
#if MOORE_CHECK_LEVEL >= 2
        if((S->comp_skip_samples++&COMPOSED_AUDIT_MASK)==0)
            VCHECK(d==compose_endpoint(m,g,j,dual));
#endif
        return d;
    }
#else
    (void)u;
#endif
#if COMPOSED_STATS
    ++S->comp_slots;
#endif
    uint64_t d=compose_endpoint(m,g,j,dual);
#if COMPOSED_SLOT_CACHE
    S->comp_slot_stamp[dual][u][j][g]=epoch;
    S->comp_slot_value[dual][u][j][g]=(uint16_t)d;
#endif
    return d;
}
/* Cache only an exact raw vector for which endpoint filtering was a true
   no-op: no clipped base bit and no narrowed endpoint in any slot.
   If a previous evaluation narrowed a mask, equal unions alone do not
   prove that the underlying supports (or inverse-side reads) are unchanged. */
static inline int path_filter_pair(int u,int j,int dual) {
    int i=u/Q;
    uint64_t base=UINT64_C(1)<<(u%Q);
    uint64_t masks[K],original[K];
#if COMPOSED_NOOP_CACHE
#if COMPOSED_PACKED
    uint64_t rawlo=0;
#if Q*Q > 64
    uint64_t rawhi=0;
#endif
#else
    uint16_t raw[K]={0};
#endif
#endif
#if COMPOSED_FUSED
    uint64_t cover=0,multi=0,singles=0;
#endif
#if COMPOSED_CERTIFICATE
    uint64_t cert_cover=0;
    int cert_single=1;
#endif
    for(int g=1;g<K;++g) {
        if(g==i) {masks[g]=original[g]=0;continue;}
        uint64_t m=path_domain(u,g,dual);
        uint64_t d=(g==j || j==0)?m:composed_slot(u,g,j,dual,m);
        original[g]=d;
        masks[g]=d&~base;
        if(!masks[g]) return 0;
#if COMPOSED_CERTIFICATE
        if((d&(d-1)) || d!=masks[g]) cert_single=0;
        cert_cover|=d;
#endif
#if COMPOSED_FUSED
        uint64_t endpoint=masks[g];
        if(!(endpoint&(endpoint-1))) {
            if(singles&endpoint) return 0;
            singles|=endpoint;
        }
        multi|=cover&endpoint;
        cover|=endpoint;
#endif
#if COMPOSED_NOOP_CACHE
#if COMPOSED_PACKED
#if Q*Q > 64
        if(g-1>=64/Q) rawhi|=d<<((g-1-64/Q)*Q);
        else
#endif
            rawlo|=d<<((g-1)*Q);
#else
        raw[g]=(uint16_t)d;
#endif
#endif
    }
#if COMPOSED_CERTIFICATE
    /* A raw singleton complete cover is monotone under domain deletion:
       each slot remains that singleton, since all its input incidences
       are nonempty. It needs no further filtering until rollback crosses
       the certificate's assignment or logical-prune mark. */
    if(j>0 && cert_single) {
        if(cert_cover!=(DOMAIN_ALL&~base)) return 0;
        uint16_t bit=(uint16_t)(1u<<j);
        VCHECK(!(S->comp_cert[dual][u]&bit));
        S->comp_cert[dual][u]|=bit;
        unsigned n=S->comp_cert_count++;
        VCHECK(n<(1+PATH_DUAL)*LEVEL2_VERTICES*K);
        S->comp_cert_stack[n].key=(uint16_t)((dual*LEVEL2_VERTICES+u)*K+j);
        S->comp_cert_stack[n].trail=(uint16_t)S->trail_size;
        S->comp_cert_stack[n].prune=S->prune_size;
#if COMPOSED_STATS
        ++S->comp_cert_made;
#endif
        return 1;
    }
#endif
#if COMPOSED_NOOP_CACHE
    if(j>0 && S->comp_raw_valid[dual][u][j] &&
#if COMPOSED_PACKED
       S->comp_raw_lo[dual][u][j]==rawlo
#if Q*Q > 64
       && S->comp_raw_hi[dual][u][j]==rawhi
#endif
#else
       memcmp(raw,S->comp_raw[dual][u][j],sizeof(raw))==0
#endif
       ) {
#if COMPOSED_STATS
        ++S->comp_raw_hits;
#endif
#if MOORE_CHECK_LEVEL >= 2
        if((S->comp_skip_samples++&COMPOSED_AUDIT_MASK)==0) {
            uint32_t mark=S->prune_size;
            VCHECK(path_filter_masks(u,j,dual,original,masks
#if COMPOSED_FUSED
                ,1,cover,multi,singles
#endif
                ));
            VCHECK(S->prune_size==mark);
            for(int g=1;g<K;++g) VCHECK(masks[g]==original[g]);
        }
#endif
        return 1;
    }
#endif
    if(!path_filter_masks(u,j,dual,original,masks
#if COMPOSED_FUSED
            ,1,cover,multi,singles
#endif
            )) {
#if COMPOSED_NOOP_CACHE
        if(j>0) S->comp_raw_valid[dual][u][j]=0;
#endif
        return 0;
    }
#if COMPOSED_NOOP_CACHE
    if(j>0) {
        int unchanged=1;
        for(int g=1;g<K;++g) if(masks[g]!=original[g]) {unchanged=0;break;}
        S->comp_raw_valid[dual][u][j]=(uint8_t)unchanged;
        if(unchanged) {
#if COMPOSED_PACKED
            S->comp_raw_lo[dual][u][j]=rawlo;
#if Q*Q > 64
            S->comp_raw_hi[dual][u][j]=rawhi;
#endif
#else
            memcpy(S->comp_raw[dual][u][j],raw,sizeof(raw));
#endif
        }
    }
#endif
    return 1;
}

#if (COMPOSED_INCREMENTAL || COMPOSED_CERTIFICATE) && MOORE_CHECK_LEVEL >= 2
static inline void composed_audit_skip(int u,int j,int dual) {
    if((S->comp_skip_samples++&COMPOSED_AUDIT_MASK)!=0) return;
    uint32_t mark=S->prune_size;
#if COMPOSED_INCREMENTAL == 3
    uint16_t watch=S->comp_inverse_watch[dual][u];
#endif
    uint64_t original[K]={0},masks[K]={0};
    uint64_t base=UINT64_C(1)<<(u%Q);
    for(int g=1;g<K;++g) if(g!=u/Q) {
        uint64_t m=path_domain(u,g,dual);
        original[g]=(g==j)?m:compose_endpoint(m,g,j,dual);
        masks[g]=original[g]&~base;
        VCHECK(masks[g]!=0);
    }
    VCHECK(path_filter_masks(u,j,dual,original,masks
#if COMPOSED_FUSED
            ,0,0,0,0
#endif
            ));
    VCHECK(S->prune_size==mark);
#if COMPOSED_INCREMENTAL == 3
    S->comp_inverse_watch[dual][u]=watch;
#endif
}
#endif
static inline int path_coverage_orientation(int dual) {
#if COMPOSED_NONEMPTY
    if(S->comp_empty) return 0;
#endif
#if (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
    composed_flush(dual);
#endif
    for (int u=Q; u<LEVEL2_VERTICES; ++u) {
        int i=u/Q;
        if (S->degree[dual ? (u%Q+1)*Q+u/Q-1 : u] < PATH_MIN_DEGREE) continue;
        for (int j=(SUMJ_DIRTY==1 ? 1 : dual); j<K; ++j) {
            if (j==i) continue;
#if SUMJ_DIRTY == 2
            /* Preserve the original order; skip only a previously
               supported reference-group system with unchanged domains. */
            if(j==0) {
                if(!S->sumj_dirty[u]) continue;
                S->sumj_dirty[u]=0;
            }
#endif
#if COMPOSED_STATS
            if(j>0) ++S->comp_pairs;
#endif
#if COMPOSED_CERTIFICATE
            if(j>0 && (S->comp_cert[dual][u]&(1u<<j))) {
#if COMPOSED_STATS
                ++S->comp_cert_hits;
#endif
#if MOORE_CHECK_LEVEL >= 2
                composed_audit_skip(u,j,dual);
#endif
                continue;
            }
#endif
#if COMPOSED_INCREMENTAL == 1
            if(j>0) {
                uint64_t src=S->comp_source_epoch[dual][u];
                uint64_t tgt=S->comp_target_epoch[dual][j];
                if(S->comp_seen_source[dual][u][j]==src &&
                   S->comp_seen_target[dual][u][j]==tgt) {
#if MOORE_CHECK_LEVEL >= 2
                    composed_audit_skip(u,j,dual);
#endif
                    continue;
                }
                /* Set before filtering: its own deletions invalidate it. */
                S->comp_seen_source[dual][u][j]=src;
                S->comp_seen_target[dual][u][j]=tgt;
            }
#elif (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
            if(j>0) {
                uint16_t bit=(uint16_t)(1u<<j);
                if(!(S->comp_dirty[dual][u]&bit)) {
#if MOORE_CHECK_LEVEL >= 2
                    composed_audit_skip(u,j,dual);
#endif
                    continue;
                }
                S->comp_dirty[dual][u]&=(uint16_t)~bit;
#if COMPOSED_INCREMENTAL == 3
                S->comp_inverse_watch[dual][u]&=(uint16_t)~bit;
#endif
            }
            uint32_t old_prune=S->prune_size;
#elif COMPOSED_INCREMENTAL == 4
            if(j>0) {
                uint64_t stamp=S->comp_local_floor;
                uint64_t src=S->comp_local_source[dual][u],tgt=S->comp_local_target[dual][j];
                if(src>stamp)stamp=src;
                if(tgt>stamp)stamp=tgt;
                if(S->comp_local_seen[dual][u][j]==stamp) {
#if MOORE_CHECK_LEVEL >= 2
                    composed_audit_skip(u,j,dual);
#endif
                    continue;
                }
                S->comp_local_seen[dual][u][j]=stamp;
            }
#endif
            if(!path_filter_pair(u,j,dual)) {
#if BRANCH_HEURISTIC==3
                int physical=dual?(u%Q+1)*Q+u/Q-1:u;
                if(S->branch_weight[physical]<UINT16_MAX)++S->branch_weight[physical];
                if((++S->branch_conflicts&1023u)==0)for(int z=0;z<LEVEL2_VERTICES;++z)S->branch_weight[z]/=2;
#endif
#if CONFLICT_MODE
                S->conf_fault=1;S->conf_u=(uint32_t)u;S->conf_j=(uint8_t)j;S->conf_dual=(uint8_t)dual;
#endif
#if COMPOSED_INCREMENTAL == 1
                if(j>0) S->comp_seen_source[dual][u][j]=0;
#elif (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
                if(j>0) S->comp_dirty[dual][u]|=(uint16_t)(1u<<j);
#elif COMPOSED_INCREMENTAL == 4
                if(j>0) S->comp_local_seen[dual][u][j]=0;
#endif
#if SUMJ_DIRTY == 2
                if(j==0) S->sumj_dirty[u]=1;
#endif
                return 0;
            }
#if COMPOSED_NONEMPTY
            if(S->comp_empty) return 0;
#endif
#if (COMPOSED_INCREMENTAL == 2 || COMPOSED_INCREMENTAL == 3)
            if(S->prune_size!=old_prune) composed_flush(dual);
#endif
        }
    }
    return 1;
}

static int path_coverage_ok(void) {
#if SUMJ_DIRTY == 1
    if(!sumj_filter_dirty()) return 0;
#endif
#if DUAL_BLOCK_MATCH
    if(!dual_block_filter_dirty()) return 0;
#endif
    if(!path_coverage_orientation(0)) return 0;
#if PATH_DUAL
    if(!path_coverage_orientation(1)) return 0;
#endif
    return 1;
}

#endif

#if PATH_COVERAGE && PATH_BRANCHING
/* Branch on an exact-one edge incidence, in either of the two rooted
   coordinate systems. Original row variables remain unchanged for replay. */
static inline void branch_edge(uint32_t key,int c,uint32_t *v,int *col) {
    if(key<NUM_VARS) {*v=key;*col=c;return;}
    uint32_t z=key-NUM_VARS;
    int j=(int)(z%K);z/=K;
    int u=(int)(z%LEVEL2_VERTICES), dual=(int)(z/LEVEL2_VERTICES);
    int i=u/Q,r=u%Q, gi=i,gj=j,ri=r,rj=c;
    if(dual) {gi=r+1;gj=c+1;ri=i-1;rj=j-1;}
    *v=vid(bid(gi,gj),gi<gj?ri:rj);
    *col=gi<gj?rj:ri;
}
static inline uint64_t branch_mask(uint32_t key) {
    if(key<NUM_VARS) return candidate_mask(key);
    uint32_t z=key-NUM_VARS;
    int j=(int)(z%K);z/=K;
    return path_domain((int)(z%LEVEL2_VERTICES),j,(int)(z/LEVEL2_VERTICES));
}
/* Prefer an exact-one incidence with fewer choices; on ties favour
   higher predicted short-path impact at both endpoints. Sum over
   candidate edges so the score compares incidences of equal size. */
static inline unsigned branch_score(uint32_t key,uint64_t m) {
    unsigned score=0;
    while(m) {
        int c=(int)ctz64(m);m&=m-1;
        uint32_t v; int col; branch_edge(key,c,&v,&col);
        uint16_t b=(uint16_t)(v/Q);
        int u=block_i[b]*Q+(int)(v%Q),w=block_j[b]*Q+col;
        unsigned du=S->degree[u],dw=S->degree[w];
        score+=du+dw+du*dw;
#if BRANCH_HEURISTIC==3
        score+=(S->branch_weight[u]+S->branch_weight[w])/2u;
#endif
    }
    return score;
}
#include "branch_experiment.inc"
static inline unsigned branch_rank(uint32_t key,uint64_t m) {
#if BRANCH_HEURISTIC==1
    return branch_score(key,m)+2u*branch_pressure(key,m);
#else
    return branch_score(key,m);
#endif
}
static uint32_t select_branch(void) {
    uint32_t best=select_variable();
    if(best==UINT32_MAX || S->symmetry_done<SYM_COUNT) return best;
    unsigned min=pop64(candidate_mask(best)), score=branch_rank(best,candidate_mask(best));
#if BRANCH_HEURISTIC==2
    BranchCandidate shortlist[SUPPORT_SHORTLIST];unsigned count=0;
    shortlist_insert(shortlist,&count,best,candidate_mask(best),score);
#endif
    for(int dual=0;dual<=PATH_DUAL;++dual) {
        for(int u=Q;u<LEVEL2_VERTICES;++u) {
            int i=u/Q;
            for(int j=1;j<K;++j) if(i!=j) {
                uint64_t d=path_domain(u,j,dual);
                unsigned sz=pop64(d);
                if(sz>min) continue;
                uint32_t key=NUM_VARS+(uint32_t)((dual*LEVEL2_VERTICES+u)*K+j);
                if(sz==1) {
                    uint32_t v;int c;
                    branch_edge(key,(int)ctz64(d),&v,&c);
                    if(S->perm[v/Q][v%Q]>=0) continue;
                }
                unsigned sc=branch_rank(key,d);
#if BRANCH_HEURISTIC==2
                if(sz<min)count=0;
                shortlist_insert(shortlist,&count,key,d,sc);
#endif
                if(sz<min || sc>score) {best=key;min=sz;score=sc;}
                if(min<=1) return best;
            }
        }
    }
#if BRANCH_HEURISTIC==2
    unsigned best_support=0;
    for(unsigned n=0;n<count;++n) {
        unsigned z=endpoint_discrimination(shortlist[n].key,shortlist[n].mask);
        if(n==0||z>best_support){best=shortlist[n].key;best_support=z;}
    }
#endif
    return best;
}
static inline int choose_branch_value(uint32_t key,uint64_t m) {
    if(key<NUM_VARS) return choose_value(key,m);
    int best=-1;unsigned score=0;
    while(m) {
        int c=(int)ctz64(m);m&=m-1;
        uint32_t v;int col;branch_edge(key,c,&v,&col);
        unsigned x=value_impact(v,col);
        if(best<0 || x>score) {best=c;score=x;}
    }
    return best;
}
static inline int assign_branch(uint32_t key,int c) {
    uint32_t v;int col;branch_edge(key,c,&v,&col);
    return assign_var(v,col);
}
#else
#define select_branch select_variable
#define branch_mask candidate_mask
#define choose_branch_value choose_value
#define assign_branch assign_var
#endif

/* SIGINT/SIGTERM never perform I/O in a signal handler. The workers
   cooperate at their existing safe DFS poll boundary. Lock-free atomics
   are required for use from a signal handler on the supported Linux CPUs. */
_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "signal flag must be lock-free");
static atomic_int pause_signal;
static void pause_handler(int signum) {
    atomic_store_explicit(&pause_signal,signum,memory_order_relaxed);
}
void moore_install_pause_handlers(void) {
    struct sigaction action={0};
    action.sa_handler=pause_handler;
    action.sa_flags=SA_RESTART;
    sigemptyset(&action.sa_mask);
    sigaddset(&action.sa_mask,SIGINT);
    sigaddset(&action.sa_mask,SIGTERM);
    if(sigaction(SIGINT,&action,NULL)||sigaction(SIGTERM,&action,NULL)) {
        perror("install pause handlers");abort();
    }
    /* run.py blocks these signals around exec so no signal can arrive
       between exec and handler installation. Unblock before OpenMP starts. */
    if(sigprocmask(SIG_UNBLOCK,&action.sa_mask,NULL)) {
        perror("unblock pause signals");abort();
    }
}
static inline int pause_requested(void) {
    return atomic_load_explicit(&pause_signal,memory_order_relaxed)!=0;
}
/* fsync may return EINTR even with SA_RESTART; never let a deliberate
   shutdown turn an in-flight durable commit into an avoidable failure. */
static int sync_fd_retry(int fd) {
    int r;
    do { r=fsync(fd); } while(r<0 && errno==EINTR);
    return r;
}

#include "snapshot.inc"
#include "conflict_experiment.inc"

static int search_state(atomic_int *stop) {
    DecisionFrame *frames = (DecisionFrame *)malloc(sizeof(*frames) * NUM_VARS);
    if (!frames) { fputs("out of memory (decision frames)\n",stderr); abort(); }
#if CONFLICT_MODE
    S->conf_root=S->trail_size;S->conf_fault=0;
#endif
    uint32_t fd = snapshot_restore(frames);

    for (;;) {
        /* Exactly one additional cheap branch at an existing poll point.
           No allocation, clock call or disk I/O on the ordinary node path. */
        if ((S->nodes & 1023u) == 0) {
            if(pause_requested()) {
                if(!snap.active) {fputs("pause requested without persistent job\n",stderr);abort();}
                snapshot_save(frames,fd,status_wall_now());
                atomic_fetch_add_explicit(&snap_graceful,1,memory_order_relaxed);
                fprintf(stderr,"Paused job %zu: nodes=%" PRIu64 " assignments=%" PRIu64
                        " frames=%u (durable)\n",snap.id,S->nodes-snap.base_nodes,
                        S->assignments-snap.base_assign,fd);
                free(frames);return 3;
            }
            if(stop && atomic_load_explicit(stop, memory_order_relaxed)) {
                free(frames); return 2;
            }
            if(snap.active && snap_interval>0) snapshot_poll(frames,fd);
        }
        ++S->nodes;
        if (depth_profile_nodes_local && (S->nodes & (DEPTH_SAMPLE_STRIDE-1u))==0)
            depth_profile_sample();
        if (progress_tid >= 0 && (S->nodes & STATUS_PUBLISH_NODE_MASK) == 0) {
            progress_publish_current(progress_tid);
            progress_report_if_due(progress_tid, 0);
        }
        maybe_audit();

#if CONFLICT_MODE
        S->conf_fault=0;
#endif
        if (!stabilize()) { ++S->contradictions; goto backtrack; }
#if CONFLICT_MODE>=2
        for(;;) {
            uint32_t cut, mark=S->prune_size;
            if(conflict_lookup(&cut)) {
                unsigned before=fd;while(fd && frames[fd-1].trail_mark>=cut)--fd;
                S->conf_skipped+=before-fd;S->conf_jump+=(before>fd);
                ++S->contradictions;goto backtrack_no_explain;
            }
            if(S->prune_size==mark)break;
            if(!stabilize()) {++S->contradictions;goto backtrack;}
        }
#endif
#if PATH_COVERAGE
#if COMPOSED_INCREMENTAL == 4
        /* No epoch bookkeeping for ordinary assignments or rollback.
           A new search node invalidates all prior clean stamps. */
        S->comp_local_floor=composed_local_tick();
        S->comp_local_active=1;
#endif
        for (;;) {
            uint32_t path_mark=S->prune_size;
            clear_dirty();
            if (!path_coverage_ok()) { ++S->contradictions; goto backtrack; }
            if(S->prune_size==path_mark) break;
            if(!stabilize()) { ++S->contradictions; goto backtrack; }
        }
#if COMPOSED_INCREMENTAL == 4
        S->comp_local_active=0;
#endif
#endif
        if (S->trail_size == NUM_VARS) { free(frames); return 1; }

        {
            uint32_t v = select_branch();
            if (v == UINT32_MAX) { fputs("incomplete state without decision variable\n",stderr); abort(); }
            uint64_t cands = branch_mask(v);
            if (!cands) { ++S->contradictions; goto backtrack; }
            if (fd == 0 && S->nodes == 1) pinbench_root_branch = 1;
            frames[fd++] = (DecisionFrame){v, S->trail_size, cands};
        }

try_frame:
        {
            DecisionFrame *f = &frames[fd - 1];
            undo_to(f->trail_mark);
            if (!f->remaining) { --fd;
#if CONFLICT_MODE
                S->conf_fault=0;
#endif
                goto backtrack; }
            int col = choose_branch_value(f->var, f->remaining);
            f->remaining &= ~(UINT64_C(1) << col);
            if (!assign_branch(f->var, col)) goto try_frame;
#if CONFLICT_MODE
            S->conf_fault=0;
            if (!dirty_matchings_ok()) goto backtrack;
#else
            if (!dirty_matchings_ok()) goto try_frame;
#endif
            continue;
        }

backtrack:
#if CONFLICT_MODE
        {uint32_t cut;if(conflict_explain(&cut)) {
            unsigned before=fd;while(fd && frames[fd-1].trail_mark>=cut)--fd;
            S->conf_skipped+=before-fd;S->conf_jump+=(before>fd);
        }}
        S->conf_fault=0;
#if CONFLICT_MODE>=2
backtrack_no_explain:
#endif
#endif
#if PATH_COVERAGE && COMPOSED_INCREMENTAL == 4
        S->comp_local_active=0;
#endif
        if (fd == 0) { free(frames); return 0; }
        goto try_frame;
    }
}

typedef struct {
    uint32_t var;
    uint8_t col;
} JobDecision;

typedef struct {
    JobDecision *d;
    uint32_t len;
} Job;

typedef struct {
    Job *a;
    size_t n, cap;
} JobVec;

#include "checkpoint.inc"

static void jobs_free(JobVec *v) {
    for (size_t i = 0; i < v->n; ++i) free(v->a[i].d);
    free(v->a); memset(v, 0, sizeof(*v));
}

static int jobs_push(JobVec *v, const JobDecision *d, uint32_t len) {
    if (v->n == v->cap) {
        size_t nc = v->cap ? v->cap * 2 : 64;
        Job *p = (Job *)realloc(v->a, nc * sizeof(*p));
        if (!p) return 0;
        v->a = p; v->cap = nc;
    }
    JobDecision *copy = len ? (JobDecision *)malloc((size_t)len * sizeof(*copy)) : NULL;
    if (len && !copy) return 0;
    if (len) memcpy(copy, d, (size_t)len * sizeof(*copy));
    v->a[v->n++] = (Job){copy, len};
    return 1;
}

static int replay_job(SolverState *st, const Job *job) {
    if (!initialize_state(st)) return 0;
    for (uint32_t i = 0; i < job->len; ++i) {
        if (!stabilize()) return 0;
        uint32_t v = select_variable();
        if (v != job->d[i].var) { fputs("frontier replay variable mismatch\n",stderr); abort(); }
        uint64_t d = candidate_mask(v);
        int col = job->d[i].col;
        if (!(d & (UINT64_C(1) << col))) { fputs("frontier replay value mismatch\n",stderr); abort(); }
        if (!assign_var(v, col) || !dirty_matchings_ok()) return 0;
    }
    return stabilize();
}

#if ENABLE_FRONTIER_SYMMETRY_CANON
/* Residual label action after the fixed normalization.
   Labels 1..Q-1 act simultaneously on coordinate labels and on groups 2..K-1.
   Group 0, group 1, and coordinate 0 are fixed. */
static inline int sym_map_label(int x, const uint8_t map[Q]) {
    return x == 0 ? 0 : (int)map[x];
}

static inline int sym_map_group(int g, const uint8_t map[Q]) {
    return g < 2 ? g : (int)map[g - 1] + 1;
}

static inline int sym_assigned_edge(int gi, int ri, int gj, int rj) {
    if (gi == gj) return 0;
    if (gi < gj) return S->perm[bid(gi, gj)][ri] == rj;
    return S->perm[bid(gj, gi)][rj] == ri;
}

static inline void sym_transform_edge_map(int gi, int ri, int gj, int rj,
                                          const uint8_t map[Q],
                                          int *ogi, int *ori,
                                          int *ogj, int *orj) {
    gi = sym_map_group(gi, map);
    gj = sym_map_group(gj, map);
    ri = sym_map_label(ri, map);
    rj = sym_map_label(rj, map);
    if (gi > gj) {
        int t = gi; gi = gj; gj = t;
        t = ri; ri = rj; rj = t;
    }
    *ogi = gi; *ori = ri; *ogj = gj; *orj = rj;
}

#if ENABLE_FULL_ORBIT_SYMMETRY
static uint64_t sym_active_mask_for_candidate(uint32_t v, int c1, int c2) {
    uint64_t active = 0;
    for (uint32_t ti = S->base_trail; ti < S->trail_size; ++ti) {
        TrailEntry e = S->trail[ti];
        int gi = block_i[e.block], gj = block_j[e.block];
        if (gi >= 2) active |= UINT64_C(1) << (gi - 1);
        if (gj >= 2) active |= UINT64_C(1) << (gj - 1);
        if (e.row > 0) active |= UINT64_C(1) << e.row;
        if (e.col > 0) active |= UINT64_C(1) << e.col;
    }
    uint16_t b = (uint16_t)(v / Q);
    int row = (int)(v % Q);
    int gi = block_i[b], gj = block_j[b];
    if (gi >= 2) active |= UINT64_C(1) << (gi - 1);
    if (gj >= 2) active |= UINT64_C(1) << (gj - 1);
    if (row > 0) active |= UINT64_C(1) << row;
    if (c1 > 0) active |= UINT64_C(1) << c1;
    if (c2 > 0) active |= UINT64_C(1) << c2;
    /* bit zero is not a residual label */
    active &= ~UINT64_C(1);
    return active;
}

#if ENABLE_SYMMETRY_PARTITION_REFINEMENT
/* A cheap automorphism-invariant signature used only to reduce exact
   backtracking.  It never proves symmetry; unequal signatures only prove
   that two labels cannot map to one another. */
static uint64_t sym_label_signature(int label) {
    uint32_t group_occ = 0, coord_occ = 0, with_group1 = 0;
    uint32_t with_zero_coord = 0, repeated_edge = 0;
    for (uint32_t ti = S->base_trail; ti < S->trail_size; ++ti) {
        TrailEntry e = S->trail[ti];
        int gi = block_i[e.block], gj = block_j[e.block];
        int ri = e.row, rj = e.col;
        int hit = 0;
        if (gi >= 2 && gi - 1 == label) { ++group_occ; hit = 1; }
        if (gj >= 2 && gj - 1 == label) { ++group_occ; hit = 1; }
        if (ri == label) { ++coord_occ; hit = 1; }
        if (rj == label) { ++coord_occ; hit = 1; }
        if (hit && (gi == 1 || gj == 1)) ++with_group1;
        if (hit && (ri == 0 || rj == 0)) ++with_zero_coord;
        int n = 0;
        n += (gi >= 2 && gi - 1 == label);
        n += (gj >= 2 && gj - 1 == label);
        n += (ri == label);
        n += (rj == label);
        if (n > 1) ++repeated_edge;
    }
    return ((uint64_t)group_occ) |
           ((uint64_t)coord_occ << 12) |
           ((uint64_t)with_group1 << 24) |
           ((uint64_t)with_zero_coord << 36) |
           ((uint64_t)repeated_edge << 48);
}
#endif

typedef struct {
    uint8_t labels[Q];
    uint8_t n;
    uint8_t map[Q];
    uint8_t used[Q];
    uint32_t v;
    uint8_t from_col, to_col;
    uint32_t nodes;
    uint32_t limit;
#if ENABLE_SYMMETRY_PARTITION_REFINEMENT
    uint64_t sig[Q];
#endif
} SymAutoCtx;

static int sym_map_preserves_state_and_candidate(const SymAutoCtx *ctx) {
    for (uint32_t ti = S->base_trail; ti < S->trail_size; ++ti) {
        TrailEntry e = S->trail[ti];
        int gi = block_i[e.block], gj = block_j[e.block];
        int xg, xr, yg, yr;
        sym_transform_edge_map(gi, e.row, gj, e.col, ctx->map,
                               &xg, &xr, &yg, &yr);
        if (!sym_assigned_edge(xg, xr, yg, yr)) return 0;
    }

    uint16_t b = (uint16_t)(ctx->v / Q);
    int row = (int)(ctx->v % Q);
    int gi = block_i[b], gj = block_j[b];
    int xg, xr, yg, yr;
    sym_transform_edge_map(gi, row, gj, ctx->from_col, ctx->map,
                           &xg, &xr, &yg, &yr);
    return xg == gi && yg == gj && xr == row && yr == ctx->to_col;
}

static int sym_auto_dfs(SymAutoCtx *ctx, unsigned pos) {
    if (++ctx->nodes > ctx->limit) return -1; /* unknown: safely do not prune */
    if (pos == ctx->n)
        return sym_map_preserves_state_and_candidate(ctx) ? 1 : 0;

    int src = ctx->labels[pos];
    for (unsigned j = 0; j < ctx->n; ++j) {
        int dst = ctx->labels[j];
        if (ctx->used[dst]) continue;
#if ENABLE_SYMMETRY_PARTITION_REFINEMENT
        if (ctx->sig[src] != ctx->sig[dst]) continue;
#endif
        ctx->map[src] = (uint8_t)dst;
        ctx->used[dst] = 1;
        int r = sym_auto_dfs(ctx, pos + 1);
        ctx->used[dst] = 0;
        ctx->map[src] = (uint8_t)src;
        if (r != 0) return r;
    }
    return 0;
}

/* Exact search for an automorphism carrying one candidate to another.
   If the node cap is reached the answer is conservatively "not proven". */
static int sym_candidates_equivalent(uint32_t v, int from_col, int to_col) {
    if (from_col == to_col) return 1;
    uint64_t active = sym_active_mask_for_candidate(v, from_col, to_col);
    SymAutoCtx ctx;
    memset(&ctx, 0, sizeof(ctx));
    ctx.v = v;
    ctx.from_col = (uint8_t)from_col;
    ctx.to_col = (uint8_t)to_col;
    ctx.limit = SYM_AUTOMORPHISM_NODE_LIMIT;
    for (int l = 0; l < Q; ++l) ctx.map[l] = (uint8_t)l;
    for (int l = 1; l < Q; ++l) {
        if (active & (UINT64_C(1) << l)) ctx.labels[ctx.n++] = (uint8_t)l;
#if ENABLE_SYMMETRY_PARTITION_REFINEMENT
        ctx.sig[l] = sym_label_signature(l);
#endif
    }
    int r = sym_auto_dfs(&ctx, 0);
    return r > 0;
}
#endif /* ENABLE_FULL_ORBIT_SYMMETRY */

#if !ENABLE_FULL_ORBIT_SYMMETRY
/* Legacy exact transposition check retained for A/B tests. */
static inline int sym_swap_label(int x, int a, int b) {
    if (x == a) return b;
    if (x == b) return a;
    return x;
}
static inline int sym_swap_group(int g, int a, int b) {
    if (g < 2) return g;
    return sym_swap_label(g - 1, a, b) + 1;
}
static inline void sym_transform_edge_swap(int gi, int ri, int gj, int rj,
                                           int a, int b,
                                           int *ogi, int *ori,
                                           int *ogj, int *orj) {
    gi = sym_swap_group(gi, a, b);
    gj = sym_swap_group(gj, a, b);
    if (ri != 0) ri = sym_swap_label(ri, a, b);
    if (rj != 0) rj = sym_swap_label(rj, a, b);
    if (gi > gj) {
        int t = gi; gi = gj; gj = t;
        t = ri; ri = rj; rj = t;
    }
    *ogi = gi; *ori = ri; *ogj = gj; *orj = rj;
}
static int sym_residual_swap_is_automorphism(int a, int b) {
    for (uint32_t ti = S->base_trail; ti < S->trail_size; ++ti) {
        TrailEntry e = S->trail[ti];
        int gi = block_i[e.block], gj = block_j[e.block];
        int xg, xr, yg, yr;
        sym_transform_edge_swap(gi, e.row, gj, e.col, a, b,
                                &xg, &xr, &yg, &yr);
        if (!sym_assigned_edge(xg, xr, yg, yr)) return 0;
    }
    return 1;
}
#endif /* !ENABLE_FULL_ORBIT_SYMMETRY */

static uint64_t frontier_symmetry_reduce(uint32_t v, uint64_t mask,
                                         uint64_t *pruned) {
    if (pop64(mask) < 2 || Q < 3) return mask;
    uint64_t m = mask;

#if ENABLE_FULL_ORBIT_SYMMETRY
    /* Build exact candidate orbits.  Keep the first value encountered in each
       proven orbit.  Pairwise equivalence is enough because automorphism
       orbits are equivalence classes. */
    uint64_t reps = 0;
    uint64_t todo = m;
    while (todo) {
        int rep = (int)ctz64(todo);
        todo &= ~(UINT64_C(1) << rep);
        reps |= UINT64_C(1) << rep;
        uint64_t rest = todo;
        while (rest) {
            int c = (int)ctz64(rest);
            rest &= ~(UINT64_C(1) << c);
            if (sym_candidates_equivalent(v, c, rep)) {
                todo &= ~(UINT64_C(1) << c);
                if (pruned) ++*pruned;
            }
        }
    }
    return reps;
#else
    /* Original transposition-only reduction. */
    uint16_t bb = (uint16_t)(v / Q);
    int row = (int)(v % Q);
    int gi = block_i[bb], gj = block_j[bb];
    for (int hi = Q - 1; hi >= 2; --hi) {
        if (!(m & (UINT64_C(1) << hi))) continue;
        for (int lo = 1; lo < hi; ++lo) {
            if (!(m & (UINT64_C(1) << lo))) continue;
            int xg, xr, yg, yr;
            sym_transform_edge_swap(gi, row, gj, hi, lo, hi,
                                    &xg, &xr, &yg, &yr);
            if (xg != gi || yg != gj || xr != row || yr != lo) continue;
            if (sym_residual_swap_is_automorphism(lo, hi)) {
                m &= ~(UINT64_C(1) << hi);
                if (pruned) ++*pruned;
                break;
            }
        }
    }
    return m;
#endif
}
#else
static inline uint64_t frontier_symmetry_reduce(uint32_t v, uint64_t mask,
                                                uint64_t *pruned) {
    (void)v; (void)pruned; return mask;
}
#endif


#if ENABLE_FRONTIER_CANON_DEDUP && ENABLE_FRONTIER_SYMMETRY_CANON
typedef struct {
    uint32_t *code;
    uint32_t n;
    uint64_t hash;
    int valid;
} CanonKey;

typedef struct {
    uint8_t src[Q];
    uint8_t nlabels;
#if TRANSPOSE_CANON
    int transpose;
#endif
    uint8_t map[Q];
    uint8_t used_target[Q];
    uint32_t nodes, limit;
    uint32_t nedges;
    uint32_t *best;
    uint32_t *tmp;
#if ENABLE_SYMMETRY_PARTITION_REFINEMENT
    uint64_t sig[Q];
    uint8_t class_first[Q], class_last[Q];
#endif
} CanonCtx;

static int cmp_u32(const void *aa, const void *bb) {
    uint32_t a = *(const uint32_t *)aa, b = *(const uint32_t *)bb;
    return (a > b) - (a < b);
}

static uint32_t sym_edge_code(int gi, int ri, int gj, int rj) {
    return ((uint32_t)gi << 18) | ((uint32_t)ri << 12) |
           ((uint32_t)gj << 6) | (uint32_t)rj;
}

static void canon_encode_current(CanonCtx *c) {
    uint32_t n = 0;
    for (uint32_t ti = S->base_trail; ti < S->trail_size; ++ti) {
        TrailEntry e = S->trail[ti];
        int gi = block_i[e.block], gj = block_j[e.block];
        int xg, xr, yg, yr;
        int ri=e.row,rj=e.col;
#if TRANSPOSE_CANON
        if(c->transpose) {
            CHECK(gi>0 && gj>0 && ri!=rj);
            int i=gi,j=gj;
            gi=ri+1;gj=rj+1;ri=i-1;rj=j-1;
        }
#endif
        sym_transform_edge_map(gi, ri, gj, rj, c->map,
                               &xg, &xr, &yg, &yr);
        c->tmp[n++] = sym_edge_code(xg, xr, yg, yr);
    }
    qsort(c->tmp, n, sizeof(*c->tmp), cmp_u32);
    if (!c->best || memcmp(c->tmp, c->best, (size_t)n * sizeof(*c->tmp)) < 0)
        memcpy(c->best, c->tmp, (size_t)n * sizeof(*c->tmp));
}

static void canon_dfs(CanonCtx *c, unsigned pos) {
    if (++c->nodes > c->limit) return;
    if (pos == c->nlabels) { canon_encode_current(c); return; }
    int src = c->src[pos];
    int lo = 1, hi = c->nlabels;
#if ENABLE_SYMMETRY_PARTITION_REFINEMENT
    lo = c->class_first[pos];
    hi = c->class_last[pos];
#endif
    for (int dst = lo; dst <= hi; ++dst) {
        if (c->used_target[dst]) continue;
        c->map[src] = (uint8_t)dst;
        c->used_target[dst] = 1;
        canon_dfs(c, pos + 1);
        c->used_target[dst] = 0;
        if (c->nodes > c->limit) return;
    }
}

static int canonical_key_orientation(CanonKey *out, int transpose) {
    memset(out, 0, sizeof(*out));
    uint64_t active = 0;
    uint32_t nedges = S->trail_size - S->base_trail;
    if (nedges == 0) {
        out->valid = 1; out->hash = UINT64_C(1469598103934665603); return 1;
    }
    for (uint32_t ti = S->base_trail; ti < S->trail_size; ++ti) {
        TrailEntry e = S->trail[ti];
        int gi = block_i[e.block], gj = block_j[e.block];
        if (gi >= 2) active |= UINT64_C(1) << (gi - 1);
        if (gj >= 2) active |= UINT64_C(1) << (gj - 1);
        if (e.row > 0) active |= UINT64_C(1) << e.row;
        if (e.col > 0) active |= UINT64_C(1) << e.col;
    }
    active &= ~UINT64_C(1);

    CanonCtx c; memset(&c, 0, sizeof(c));
    c.limit = SYM_CANON_NODE_LIMIT; c.nedges = nedges;
#if TRANSPOSE_CANON
    c.transpose=transpose;
#else
    (void)transpose;
#endif
    for (int l = 0; l < Q; ++l) c.map[l] = (uint8_t)l;
    for (int l = 1; l < Q; ++l)
        if (active & (UINT64_C(1) << l)) c.src[c.nlabels++] = (uint8_t)l;

#if ENABLE_SYMMETRY_PARTITION_REFINEMENT
    /* Sort source labels by invariant signature; each color class gets a
       canonical contiguous target-label range.  Only permutations within a
       color class need enumeration. */
    for (unsigned i = 0; i < c.nlabels; ++i) {
        uint64_t sig=sym_label_signature(c.src[i]);
#if TRANSPOSE_CANON
        if(transpose) {
            const uint64_t m=UINT64_C(0xfff);
            sig=((sig&m)<<12)|((sig>>12)&m)|
                (((sig>>24)&m)<<36)|(((sig>>36)&m)<<24)|
                (sig&~((UINT64_C(1)<<48)-1));
        }
#endif
        c.sig[c.src[i]]=sig;
    }
    for (unsigned i = 1; i < c.nlabels; ++i) {
        uint8_t x = c.src[i]; unsigned j = i;
        while (j > 0) {
            uint8_t y = c.src[j-1];
            if (c.sig[y] < c.sig[x] || (c.sig[y] == c.sig[x] && y < x)) break;
            c.src[j] = y; --j;
        }
        c.src[j] = x;
    }
    unsigned i = 0; int target = 1;
    while (i < c.nlabels) {
        unsigned j = i + 1;
        while (j < c.nlabels && c.sig[c.src[j]] == c.sig[c.src[i]]) ++j;
        int first = target, last = target + (int)(j - i) - 1;
        for (unsigned z = i; z < j; ++z) { c.class_first[z] = (uint8_t)first; c.class_last[z] = (uint8_t)last; }
        target = last + 1; i = j;
    }
#endif

    c.best = (uint32_t *)malloc((size_t)nedges * sizeof(uint32_t));
    c.tmp  = (uint32_t *)malloc((size_t)nedges * sizeof(uint32_t));
    if (!c.best || !c.tmp) { free(c.best); free(c.tmp); return 0; }
    for (uint32_t z = 0; z < nedges; ++z) c.best[z] = UINT32_MAX;
    canon_dfs(&c, 0);
    if (c.nodes > c.limit) { free(c.best); free(c.tmp); return 0; }

    uint64_t h = UINT64_C(1469598103934665603);
    for (uint32_t z = 0; z < nedges; ++z) { h ^= c.best[z]; h *= UINT64_C(1099511628211); }
    out->code = c.best; out->n = nedges; out->hash = h; out->valid = 1;
    free(c.tmp);
    return 1;
}

static int canonical_keys_equal(const CanonKey *a, const CanonKey *b) {
    return a->valid && b->valid && a->n == b->n && a->hash == b->hash &&
           (a->n == 0 || memcmp(a->code, b->code, (size_t)a->n * sizeof(uint32_t)) == 0);
}

static uint64_t frontier_canonical_dedup(JobVec *jobs, SolverState *tmp) {
    if (jobs->n < 2) return 0;
    CanonKey *keys = (CanonKey *)calloc(jobs->n, sizeof(*keys));
    uint8_t *drop = (uint8_t *)calloc(jobs->n, 1);
    if (!keys || !drop) { free(keys); free(drop); return 0; }
    uint64_t removed = 0;
#if TRANSPOSE_CANON
    uint8_t *full=calloc(jobs->n,1);
    if(!full) {free(keys);free(drop);return 0;}
    uint64_t transpose_removed=0;
#endif
    for (size_t i = 0; i < jobs->n; ++i) {
        if (!replay_job(tmp, &jobs->a[i])) continue;
        if (!canonical_key_orientation(&keys[i],0)) continue;
#if TRANSPOSE_CANON
        full[i]=(S->symmetry_done==SYM_COUNT);
        CanonKey flipped={0};
        if(full[i]) canonical_key_orientation(&flipped,1);
#endif
        for (size_t j = 0; j < i; ++j) {
            if (!drop[j] && canonical_keys_equal(&keys[i], &keys[j])) {
                drop[i] = 1; ++removed; break;
            }
#if TRANSPOSE_CANON
            if(!drop[j] && full[j] && canonical_keys_equal(&flipped,&keys[j])) {
                drop[i]=1; ++removed; ++transpose_removed; break;
            }
#endif
        }
#if TRANSPOSE_CANON
        free(flipped.code);
#endif
    }
#if TRANSPOSE_CANON
    fprintf(stderr,"Grid-transpose frontier dedup: %" PRIu64 " additional jobs\n",transpose_removed);
    free(full);
#endif
    size_t w = 0;
    for (size_t i = 0; i < jobs->n; ++i) {
        if (drop[i]) free(jobs->a[i].d);
        else if (w != i) jobs->a[w++] = jobs->a[i];
        free(keys[i].code);
    }
    jobs->n = w;
    free(keys); free(drop);
    return removed;
}


#endif

#include "deep_symmetry.inc"

/* Build an adaptive frontier: repeatedly split a live job at its current MRV
   variable until there are enough independent subtrees for good load balance. */
static int build_frontier(JobVec *jobs, int target, uint64_t *symmetry_pruned_out) {
    uint64_t symmetry_pruned = 0;
    if (!jobs_push(jobs, NULL, 0)) return 0;
    SolverState *tmp = (SolverState *)calloc(1, sizeof(*tmp));
    if (!tmp) return 0;

    /* Breadth-balanced frontier construction.  The previous implementation
       repeatedly revisited one newly-created child, which deep-split a single
       branch while leaving other shallow (and potentially enormous) siblings
       untouched.  Here a split parent is removed from the live frontier and
       all children are appended at the back of the queue. */
    size_t cursor = 0;
    while ((int)jobs->n < target && cursor < jobs->n) {
        Job parent = jobs->a[cursor];
        if (!replay_job(tmp, &parent)) { ++cursor; continue; }
        if (S->trail_size == NUM_VARS) { ++cursor; continue; }

        uint32_t v = select_variable();
        uint64_t cands = candidate_mask(v);
        cands = frontier_symmetry_reduce(v, cands, &symmetry_pruned);
        unsigned ncands = pop64(cands);
        if (parent.len >= NUM_VARS || ncands == 0) { ++cursor; continue; }

        if (ncands == 1) {
            int col = (int)ctz64(cands);
            uint32_t nl = parent.len + 1;
            JobDecision *seq = (JobDecision *)malloc((size_t)nl * sizeof(*seq));
            if (!seq) { free(tmp->prune_trail); free(tmp); return 0; }
            if (parent.len) memcpy(seq, parent.d, (size_t)parent.len * sizeof(*seq));
            seq[parent.len] = (JobDecision){v, (uint8_t)col};
            free(jobs->a[cursor].d);
            jobs->a[cursor].d = seq;
            jobs->a[cursor].len = nl;
            continue; /* consume forced prefix until a true branch appears */
        }

        /* Materialize all children first. */
        Job *children = (Job *)calloc(ncands, sizeof(*children));
        if (!children) { free(tmp->prune_trail); free(tmp); return 0; }
        unsigned ci = 0;
        uint64_t m = cands;
        while (m) {
            int col = choose_value(v, m);
            m &= ~(UINT64_C(1) << col);
            uint32_t nl = parent.len + 1;
            children[ci].len = nl;
            children[ci].d = (JobDecision *)malloc((size_t)nl * sizeof(JobDecision));
            if (!children[ci].d) {
                for (unsigned z = 0; z < ci; ++z) free(children[z].d);
                free(children); free(tmp->prune_trail); free(tmp); return 0;
            }
            if (parent.len)
                memcpy(children[ci].d, parent.d,
                       (size_t)parent.len * sizeof(JobDecision));
            children[ci].d[parent.len] = (JobDecision){v, (uint8_t)col};
            ++ci;
        }

        /* Remove parent from the live queue. */
        free(jobs->a[cursor].d);
        if (cursor + 1 < jobs->n)
            memmove(&jobs->a[cursor], &jobs->a[cursor + 1],
                    (jobs->n - cursor - 1) * sizeof(Job));
        --jobs->n;

        /* Append children at the tail so every existing shallow leaf gets a
           chance to split before we descend another generation. */
        for (unsigned z = 0; z < ci; ++z) {
            if (jobs->n == jobs->cap) {
                size_t nc = jobs->cap ? jobs->cap * 2 : 64;
                Job *pp = (Job *)realloc(jobs->a, nc * sizeof(*pp));
                if (!pp) {
                    for (unsigned q = z; q < ci; ++q) free(children[q].d);
                    free(children); free(tmp->prune_trail); free(tmp); return 0;
                }
                jobs->a = pp; jobs->cap = nc;
            }
            jobs->a[jobs->n++] = children[z];
        }
        free(children);
        /* cursor intentionally unchanged: process the next old frontier leaf
           that shifted into this slot. */
    }

#if ENABLE_FRONTIER_CANON_DEDUP && ENABLE_FRONTIER_SYMMETRY_CANON
    symmetry_pruned += frontier_canonical_dedup(jobs, tmp);
#endif
#if DEEP_FRONTIER_ISO
    symmetry_pruned += frontier_unrooted_dedup(jobs,tmp);
#endif
    free(tmp->prune_trail);
    free(tmp);
    if (symmetry_pruned_out) *symmetry_pruned_out = symmetry_pruned;
    return 1;
}

void moore_ng_initialize(void) {
    if (!indices_built) { build_indices(); indices_built = 1; }
    if (!serial_state) {
        serial_state = (SolverState *)calloc(1, sizeof(*serial_state));
        if (!serial_state) { fprintf(stderr, "out of memory\n"); abort(); }
    }
    if (!initialize_state(serial_state)) {
        fprintf(stderr, "fixed normalization is inconsistent for K=%d\n", K);
        abort();
    }
}

int moore_ng_find(void) {
    if (!serial_state) moore_ng_initialize();
    if (theorem_excludes_degree()) return 0;
    S = serial_state;
    atomic_int stop; atomic_init(&stop, 0);
    int r = search_state(&stop);
    return r == 1;
}

int moore_ng_find_parallel(int requested_threads, int target_jobs) {
    if (!serial_state) moore_ng_initialize();
    if (theorem_excludes_degree()) {
        fprintf(stderr, "Degree %d excluded by Hoffman-Singleton degree restriction.\n", K);
        return 0;
    }
#ifdef _OPENMP
    int threads = requested_threads > 0 ? requested_threads : omp_get_max_threads();
#else
    int threads = 1; (void)requested_threads;
#endif
    if (threads < 1) threads = 1;
#ifdef _OPENMP
    /* Do not let the OpenMP runtime silently shrink the team. */
    omp_set_dynamic(0);
#endif
    /* DFS subtrees are extremely uneven.  A handful of jobs gives almost no
       useful load balancing.  Over-decompose by default so dynamic scheduling
       can keep all workers busy. */
    if (target_jobs <= 0) target_jobs = threads * 128;
    if (target_jobs < threads * 8) {
        fprintf(stderr,
                "warning: only %d target jobs for %d threads; irregular DFS "
                "usually scales better with >= %d jobs\n",
                target_jobs, threads, threads * 8);
    }
    if (target_jobs < threads) target_jobs = threads;

    JobVec jobs = {0};
    uint64_t frontier_symmetry_pruned = 0;
    const double frontier_t0 = status_wall_now();
    if (!build_frontier(&jobs, target_jobs, &frontier_symmetry_pruned)) {
        fprintf(stderr, "failed to build parallel frontier\n"); jobs_free(&jobs); abort();
    }
    const char *manifest_path=getenv("MOORE_FRONTIER_MANIFEST");
    if(manifest_path) {
        write_manifest(manifest_path,&jobs,target_jobs,frontier_symmetry_pruned);
        jobs_free(&jobs);return 3;
    }
    const char *done_dir=getenv("MOORE_COMPLETION_DIR");
    snapshot_configure(done_dir);
    progress_checkpoint_enabled=snap_dir!=NULL && snap_interval>0;
    if(done_dir && getenv("MOORE_JOB_INDEX")) {fputs("checkpoint requires full frontier\n",stderr);abort();}
    const char *job_text=getenv("MOORE_JOB_INDEX");
    if(job_text) {
        char *end;unsigned long long parsed=strtoull(job_text,&end,10);
        if(!*job_text || *end || parsed>=jobs.n) {fputs("invalid MOORE_JOB_INDEX\n",stderr);abort();}
        size_t id=(size_t)parsed;
        if(id>=jobs.n) abort();
        Job chosen=jobs.a[id];
        jobs.a[id].d=NULL;
        jobs_free(&jobs);
        if(!jobs_push(&jobs,chosen.d,chosen.len)) abort();
        free(chosen.d);
        int steps=getenv("MOORE_PROBE_STEPS")?atoi(getenv("MOORE_PROBE_STEPS")):0;
        if(steps<0 || steps>NUM_VARS) abort();
        uint64_t seed=getenv("MOORE_PROBE_SEED")?strtoull(getenv("MOORE_PROBE_SEED"),NULL,10):1;
        SolverState *tmp=calloc(1,sizeof(*tmp)); if(!tmp) abort();
        Job *job=&jobs.a[0];
        for(int z=0;z<steps;++z) {
            if(!replay_job(tmp,job) || S->trail_size==NUM_VARS) break;
            uint32_t v=select_variable();
            uint64_t mask=candidate_mask(v);
            JobDecision *d=realloc(job->d,(job->len+1)*sizeof(*d)); if(!d) abort();
            job->d=d;
            int success=0;
            while(mask) {
                seed^=seed<<13;seed^=seed>>7;seed^=seed<<17;
                unsigned n=(unsigned)(seed%pop64(mask));
                uint64_t m=mask; while(n--) m&=m-1;
                unsigned col=ctz64(m);
                mask&=~(UINT64_C(1)<<col);
                job->d[job->len++]=(JobDecision){v,(uint8_t)col};
                if(replay_job(tmp,job)) {success=1;break;}
                --job->len;
            }
            if(!success) break;
        }
        fprintf(stderr,"PROBE id=%zu len=%u path=",id,job->len);
        for(unsigned n=0;n<job->len;++n) fprintf(stderr,"%u:%u,",job->d[n].var,job->d[n].col);
        fputc('\n',stderr);
        free(tmp->prune_trail);free(tmp);
    }
    size_t *job_order=malloc((jobs.n?jobs.n:1)*sizeof(*job_order));
    if(!job_order) abort();
    for(size_t j=0;j<jobs.n;++j) job_order[j]=j;
    const char *shuffle=getenv("MOORE_SHUFFLE_SEED");
    if(shuffle) {
        char *end;uint64_t rng=strtoull(shuffle,&end,10);
        if(!*shuffle || *end) {fputs("invalid shuffle seed\n",stderr);abort();}
        if(rng) {
            for(size_t j=jobs.n;j>1;--j) {
                rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;
                size_t p=(size_t)(rng%j),t=job_order[j-1];job_order[j-1]=job_order[p];job_order[p]=t;
            }
            fprintf(stderr,"Job order: deterministic shuffle seed=%s (frontier IDs unchanged)\n",shuffle);
        }
    }
    const double frontier_seconds = status_wall_now() - frontier_t0;
    fprintf(stderr,
            "Balanced search: %d thread(s), %zu adaptive MRV jobs, "
            "frontier symmetry-pruned=%llu equivalent branches, frontier-build=%.3fs\n",
            threads, jobs.n,
            (unsigned long long)frontier_symmetry_pruned, frontier_seconds);

    fprintf(stderr,"Algorithm: path=%d dual=%d incidence-MRV=%d path-min-degree=%d block-bitmatch=%d\n",
            !!PATH_COVERAGE,!!(PATH_COVERAGE&&PATH_DUAL),!!(PATH_COVERAGE&&PATH_BRANCHING),PATH_MIN_DEGREE,!!FAST_BLOCK_MATCH);
    fprintf(stderr,"Composed propagation: dirty=%d noop-cache=%d slot-cache=%d packed=%d fused=%d nonempty=%d certificate=%d\n",
            PATH_COVERAGE?COMPOSED_INCREMENTAL:0,!!(PATH_COVERAGE&&COMPOSED_NOOP_CACHE),!!(PATH_COVERAGE&&COMPOSED_SLOT_CACHE),!!(PATH_COVERAGE&&COMPOSED_PACKED),!!(PATH_COVERAGE&&COMPOSED_FUSED),!!(PATH_COVERAGE&&COMPOSED_NONEMPTY),!!(PATH_COVERAGE&&COMPOSED_CERTIFICATE));
    fprintf(stderr,"Sum-to-J: dirty=%d min-degree=%d dual-block=%d transpose-canon=%d\n",
            (PATH_COVERAGE?SUMJ_DIRTY:0),SUMJ_MIN_DEGREE,!!DUAL_BLOCK_MATCH,!!TRANSPOSE_CANON);
    progress_interval_seconds = parse_status_interval(STATUS_PRINTOUT);
    progress_threads = threads;
    progress_total_jobs = jobs.n;
    progress_start_time = status_wall_now();
    atomic_init(&progress_next_report_ms, (uint64_t)(progress_interval_seconds * 1000.0));
    atomic_init(&progress_last_report_ms, 0);
    atomic_init(&progress_last_report_nodes, 0);
    progress_slots = (ProgressSlot *)calloc((size_t)threads, sizeof(*progress_slots));
    progress_job_elapsed_ms = (atomic_uint_fast64_t *)calloc(jobs.n ? jobs.n : 1u, sizeof(*progress_job_elapsed_ms));
    if (!progress_slots || !progress_job_elapsed_ms) {
        free(progress_slots); progress_slots = NULL;
        free(progress_job_elapsed_ms); progress_job_elapsed_ms = NULL;
        jobs_free(&jobs); abort();
    }
    if (progress_interval_seconds > 0.0)
        fprintf(stderr, "Status printout interval: %s\n", STATUS_PRINTOUT);

    depth_bin_width = choose_depth_bin_width();
    depth_bin_count = (unsigned)((NUM_VARS + depth_bin_width - 1u) / depth_bin_width);
    depth_profile_nodes_all = (uint64_t *)calloc((size_t)threads * depth_bin_count, sizeof(*depth_profile_nodes_all));
    depth_profile_time_all = (double *)calloc((size_t)threads * depth_bin_count, sizeof(*depth_profile_time_all));
    depth_profile_job_nodes_all = (uint64_t *)calloc((size_t)threads * depth_bin_count, sizeof(*depth_profile_job_nodes_all));
    if (!depth_profile_nodes_all || !depth_profile_time_all || !depth_profile_job_nodes_all) {
        fprintf(stderr, "warning: depth profiling disabled (allocation failed)\n");
        free(depth_profile_nodes_all); free(depth_profile_time_all); free(depth_profile_job_nodes_all);
        depth_profile_nodes_all = NULL; depth_profile_time_all = NULL; depth_profile_job_nodes_all = NULL;
    } else {
        fprintf(stderr, "Depth profiling: bin=%u (%u bins), sample stride=%u nodes\n",
                depth_bin_width, depth_bin_count, (unsigned)DEPTH_SAMPLE_STRIDE);
    }

    uint8_t *resume=calloc(jobs.n?jobs.n:1,1);
    if(!resume) abort();
    uint64_t prior_nodes=0,prior_assign=0,prior_jobs=0;
    if(done_dir) for(size_t j=0;j<jobs.n;++j) {
        uint64_t n,a;double seconds;
        if(checkpoint_read(done_dir,j,&jobs.a[j],&n,&a,&seconds)) {
            resume[j]=1;prior_nodes+=n;prior_assign+=a;++prior_jobs;
            atomic_store(&progress_job_elapsed_ms[j],(uint64_t)fmax(1.0,seconds*1000.0));
        }
    }
    if(snap_dir) {
        size_t *ordered=malloc((jobs.n?jobs.n:1)*sizeof(*ordered));
        if(!ordered) abort();
        size_t used=0;
        for(size_t i=0;i<jobs.n;i++) if(!resume[job_order[i]]&&snapshot_exists(job_order[i])) ordered[used++]=job_order[i];
        size_t active_snapshots=used;
        for(size_t i=0;i<jobs.n;i++) if(resume[job_order[i]]||!snapshot_exists(job_order[i])) ordered[used++]=job_order[i];
        free(job_order);job_order=ordered;
        fprintf(stderr,"Intra-job snapshots ready to resume: %zu\n",active_snapshots);
    }
    progress_prior_nodes=prior_nodes;
    atomic_store(&progress_slots[0].done_nodes,prior_nodes);
    atomic_store(&progress_slots[0].done_assign,prior_assign);
    atomic_store(&progress_slots[0].jobs_done,prior_jobs);
    atomic_store(&progress_last_report_nodes,0);
    if(done_dir) fprintf(stderr,"Checkpoint: verified %" PRIu64 "/%zu previously completed jobs, nodes=%" PRIu64 "\n",prior_jobs,jobs.n,prior_nodes);
    atomic_uint_fast64_t exhausted; atomic_init(&exhausted,prior_jobs);
    atomic_int found; atomic_init(&found, 0);
    atomic_uint_fast64_t total_nodes; atomic_init(&total_nodes, prior_nodes);
    atomic_uint_fast64_t total_assign; atomic_init(&total_assign, prior_assign);
    SolverState *winner = (SolverState *)calloc(1, sizeof(*winner));
    if (!winner) {
        free(progress_slots); progress_slots = NULL;
        free(progress_job_elapsed_ms); progress_job_elapsed_ms = NULL;
        jobs_free(&jobs); abort();
    }

#ifdef _OPENMP
    uint64_t *thread_nodes = (uint64_t *)calloc((size_t)threads, sizeof(*thread_nodes));
    uint64_t *thread_assign = (uint64_t *)calloc((size_t)threads, sizeof(*thread_assign));
    uint64_t *thread_jobs = (uint64_t *)calloc((size_t)threads, sizeof(*thread_jobs));
    double *thread_busy = (double *)calloc((size_t)threads, sizeof(*thread_busy));
    if (!thread_nodes || !thread_assign || !thread_jobs || !thread_busy) {
        free(thread_nodes); free(thread_assign); free(thread_jobs); free(thread_busy);
        free(winner); free(progress_slots); progress_slots = NULL;
        free(progress_job_elapsed_ms); progress_job_elapsed_ms = NULL; jobs_free(&jobs);
        abort();
    }

#pragma omp parallel num_threads(threads)
    {
        const int tid = omp_get_thread_num();
        progress_tid = tid;
        depth_profile_nodes_local = depth_profile_nodes_all ? depth_profile_nodes_all + (size_t)tid * depth_bin_count : NULL;
        depth_profile_time_local = depth_profile_time_all ? depth_profile_time_all + (size_t)tid * depth_bin_count : NULL;
        depth_profile_job_nodes_local = depth_profile_job_nodes_all ? depth_profile_job_nodes_all + (size_t)tid * depth_bin_count : NULL;
        SolverState *local = (SolverState *)calloc(1, sizeof(*local));
        uint64_t my_nodes = 0, my_assign = 0, my_jobs = 0;
        double my_busy = 0.0;
        if (!local) { fputs("out of memory (worker state)\n",stderr); abort(); }
        else {
#pragma omp for schedule(dynamic,1)
            for (long long pos = 0; pos < (long long)jobs.n; ++pos) {
                size_t ji=job_order[pos];
                if (resume[ji] || pause_requested() || atomic_load_explicit(&found, memory_order_relaxed)) continue;
                double t0 = omp_get_wtime();
                ProgressSlot *ps = &progress_slots[tid];
                atomic_store_explicit(&ps->restored_age_ms,0,memory_order_relaxed);
                atomic_store_explicit(&ps->checkpoint_ms,0,memory_order_relaxed);
                atomic_store_explicit(&ps->checkpoint_nodes,0,memory_order_relaxed);
                atomic_store_explicit(&ps->active, 1, memory_order_relaxed);
                atomic_store_explicit(&ps->current_job, (uint64_t)ji, memory_order_relaxed);
                atomic_store_explicit(&ps->job_started_ms,
                                      (uint64_t)((t0 - progress_start_time) * 1000.0),
                                      memory_order_relaxed);
                atomic_store_explicit(&ps->live_nodes, 0, memory_order_relaxed);
                atomic_store_explicit(&ps->live_assign, 0, memory_order_relaxed);
                if (!replay_job(local, &jobs.a[ji])) {
                    if(snapshot_exists(ji)) {fputs("snapshot exists for replay contradiction\n",stderr);abort();}
                    double dt = omp_get_wtime() - t0;
                    checkpoint_done(done_dir,(size_t)ji,&jobs.a[ji],0,0,dt,NULL);
                    atomic_fetch_add(&exhausted,1);
                    atomic_fetch_add_explicit(&ps->jobs_done, 1, memory_order_relaxed);
                    atomic_store_explicit(&progress_job_elapsed_ms[ji], (uint64_t)fmax(1.0, dt * 1000.0), memory_order_relaxed);
                    atomic_fetch_add_explicit(&ps->done_busy_ms, (uint64_t)(dt * 1000.0), memory_order_relaxed);
                    atomic_store_explicit(&ps->active, 0, memory_order_relaxed);
                    my_busy += dt;
                    ++my_jobs;
                    progress_report_if_due(tid, 0);
                    continue;
                }
                uint64_t n0 = local->nodes, a0 = local->assignments;
                progress_job_base_nodes = n0;
                progress_job_base_assign = a0;
                progress_publish_current(tid);
                depth_profile_job_begin();
                snapshot_begin(ji,n0,a0,t0);
                int r = search_state(&found);
                uint64_t dn = local->nodes - n0;
                uint64_t da = local->assignments - a0;
                my_nodes += dn; my_assign += da; if(r==0) ++my_jobs;
                progress_publish_current(tid);
                atomic_store_explicit(&ps->live_nodes, 0, memory_order_relaxed);
                atomic_store_explicit(&ps->live_assign, 0, memory_order_relaxed);
                atomic_fetch_add_explicit(&ps->done_nodes, dn, memory_order_relaxed);
                atomic_fetch_add_explicit(&ps->done_assign, da, memory_order_relaxed);
                double invocation_dt = omp_get_wtime() - t0;
                double job_dt = snap.previous_seconds + invocation_dt;
                if(r==0) atomic_store_explicit(&progress_job_elapsed_ms[ji], (uint64_t)fmax(1.0, job_dt * 1000.0), memory_order_relaxed);
                depth_profile_job_end(job_dt);
                if(r==0) {
                    checkpoint_done(done_dir,(size_t)ji,&jobs.a[ji],dn,da,job_dt,depth_profile_job_nodes_local);
                    snapshot_remove(ji);
                    atomic_fetch_add(&exhausted,1);
                    atomic_fetch_add_explicit(&ps->jobs_done,1,memory_order_relaxed);
                }
                atomic_fetch_add_explicit(&ps->done_busy_ms, (uint64_t)(job_dt * 1000.0), memory_order_relaxed);
                atomic_store_explicit(&ps->current_depth, 0, memory_order_relaxed);
                atomic_store_explicit(&ps->active, 0, memory_order_relaxed);
                progress_report_if_due(tid, 0);
                my_busy += invocation_dt;
                atomic_fetch_add_explicit(&total_nodes, dn, memory_order_relaxed);
                atomic_fetch_add_explicit(&total_assign, da, memory_order_relaxed);
                if (r == 1) {
#if MOORE_CHECK_LEVEL >= 2
                    audit_full_state("winning worker");
#endif
                    int expected = 0;
                    if (atomic_compare_exchange_strong(&found, &expected, 1))
                        memcpy(winner, local, sizeof(*winner));
                }
            }
            free(local->prune_trail);
            free(local);
        }
        thread_nodes[tid] = my_nodes;
        thread_assign[tid] = my_assign;
        thread_jobs[tid] = my_jobs;
        thread_busy[tid] = my_busy;
    }

    progress_report_if_due(0, 1);
    fprintf(stderr, "Per-thread search work:\n");
    for (int t = 0; t < threads; ++t)
        fprintf(stderr, "  T%02d jobs=%6llu nodes=%12llu assignments=%12llu busy=%9.3fs\n",
                t, (unsigned long long)thread_jobs[t],
                (unsigned long long)thread_nodes[t],
                (unsigned long long)thread_assign[t], thread_busy[t]);
    free(thread_nodes); free(thread_assign); free(thread_jobs); free(thread_busy);
#else
    SolverState *local = (SolverState *)calloc(1, sizeof(*local));
    if (!local) { fputs("out of memory (worker state)\n",stderr); abort(); }
    else {
        depth_profile_nodes_local = depth_profile_nodes_all;
        depth_profile_time_local = depth_profile_time_all;
        depth_profile_job_nodes_local = depth_profile_job_nodes_all;
        for (size_t pos = 0; pos < jobs.n && !pause_requested() && !atomic_load(&found); ++pos) {
            size_t ji=job_order[pos];
            if(resume[ji]) continue;
            if (!replay_job(local, &jobs.a[ji])) {
                if(snapshot_exists(ji)) {fputs("snapshot exists for replay contradiction\n",stderr);abort();}
                checkpoint_done(done_dir,ji,&jobs.a[ji],0,0,0,NULL);
                atomic_fetch_add(&exhausted,1);continue;
            }
            uint64_t n0 = local->nodes, a0 = local->assignments;
            depth_profile_job_begin();
            double job_t0 = status_wall_now();
            snapshot_begin(ji,n0,a0,job_t0);
            int r = search_state(&found);
            double job_dt=snap.previous_seconds+status_wall_now()-job_t0;
            depth_profile_job_end(job_dt);
            if(r==0) {
                checkpoint_done(done_dir,ji,&jobs.a[ji],local->nodes-n0,local->assignments-a0,job_dt,depth_profile_job_nodes_local);
                snapshot_remove(ji);
                atomic_fetch_add(&exhausted,1);
            }
            atomic_fetch_add(&total_nodes, local->nodes - n0);
            atomic_fetch_add(&total_assign, local->assignments - a0);
            if (r == 1) {
#if MOORE_CHECK_LEVEL >= 2
                audit_full_state("winning worker");
#endif
                memcpy(winner, local, sizeof(*winner)); atomic_store(&found, 1);
            }
        }
        free(local->prune_trail);
        free(local);
    }
#endif

    if(snap_dir) fprintf(stderr,"Intra-job checkpoint summary: writes=%" PRIuFAST64 " bytes=%" PRIuFAST64
        " worker_write_seconds=%.6f restores=%" PRIuFAST64 " restored_nodes=%" PRIuFAST64 " graceful_saves=%" PRIuFAST64 "\n",
        atomic_load(&snap_writes),atomic_load(&snap_bytes),(double)atomic_load(&snap_us)/1e6,
        atomic_load(&snap_restores),atomic_load(&snap_restored_nodes),atomic_load(&snap_graceful));
    int result = atomic_load(&found);
    uint64_t done_count=atomic_load(&exhausted);
    if(result==0 && done_count!=jobs.n) {
        if(pause_requested() && snap_dir) {
            result=4; /* interrupted, NOT UNSAT */
            fprintf(stderr,"PAUSED frontier: %" PRIu64 "/%zu jobs exhausted; %" PRIuFAST64
                    " active jobs saved at safe DFS boundaries\n",done_count,jobs.n,
                    atomic_load(&snap_graceful));
        } else {
            fprintf(stderr,"ERROR: only %" PRIu64 "/%zu jobs exhausted\n",done_count,jobs.n);abort();
        }
    }
    if(result==0) fprintf(stderr,"EXHAUSTED %s: %" PRIu64 "/%zu jobs\n",job_text?"selected subtree":"frontier",done_count,jobs.n);
    free(resume);free(job_order);
    if (result == 1) {
        free(serial_state->prune_trail);
        memcpy(serial_state, winner, sizeof(*winner));
        serial_state->prune_trail = NULL;
        serial_state->prune_size = serial_state->prune_cap = 0;
    }
    serial_state->nodes = atomic_load(&total_nodes);
    serial_state->assignments = atomic_load(&total_assign);
    S = serial_state;
    fprintf(stderr, "Correctness mode: level %d\n", MOORE_CHECK_LEVEL);
    if (depth_profile_nodes_all && depth_profile_time_all) {
        uint64_t *hn = (uint64_t *)calloc(depth_bin_count, sizeof(*hn));
        double *ht = (double *)calloc(depth_bin_count, sizeof(*ht));
        if (hn && ht) {
            for (int t=0;t<threads;++t) for (unsigned b=0;b<depth_bin_count;++b) {
                hn[b] += depth_profile_nodes_all[(size_t)t*depth_bin_count+b];
                ht[b] += depth_profile_time_all[(size_t)t*depth_bin_count+b];
            }
            write_depth_outputs(hn,ht);
        } else fprintf(stderr,"warning: could not aggregate depth profile\n");
        free(hn); free(ht);
    }
    free(depth_profile_nodes_all); depth_profile_nodes_all=NULL;
    free(depth_profile_time_all); depth_profile_time_all=NULL;
    free(depth_profile_job_nodes_all); depth_profile_job_nodes_all=NULL;
    depth_profile_nodes_local=NULL; depth_profile_time_local=NULL; depth_profile_job_nodes_local=NULL;
    free(winner); jobs_free(&jobs);
    free(progress_slots); progress_slots = NULL;
    free(progress_job_elapsed_ms); progress_job_elapsed_ms = NULL;
    progress_tid = -1;
    return result;
}

uint64_t moore_ng_num_nodes(void) { return serial_state ? serial_state->nodes : 0; }
uint64_t moore_ng_num_assignments(void) { return serial_state ? serial_state->assignments : 0; }

static int map_vertex(int i, int j, int row) {
    if (i == j) return -1;
    uint16_t b = bid(i, j);
    return i < j ? S->perm[b][row] : S->pinv[b][row];
}

void moore_ng_print_state(void) {
    if (!serial_state) return;
    S = serial_state;
    printf("Moore permutation blocks:\n");
    for (int i = 0; i < K; ++i) {
        for (int r = 0; r < Q; ++r) {
            for (int j = 0; j < K; ++j) {
                if (i >= j) printf("   ");
                else printf("%2d ", S->perm[block_id[i][j]][r]);
            }
            putchar('\n');
        }
        putchar('\n');
    }
}

static int adjacency_full(int a, int b) {
    if (a == b) return 0;
    if (a > b) { int t = a; a = b; b = t; }
    if (a == 0) return b >= 1 && b <= K;
    if (a <= K) {
        if (b <= K) return 0;
        int g = (b - (K + 1)) / Q;
        return g == a - 1;
    }
    int ga = (a - (K + 1)) / Q, ra = (a - (K + 1)) % Q;
    int gb = (b - (K + 1)) / Q, rb = (b - (K + 1)) % Q;
    if (ga == gb) return 0;
    return map_vertex(ga, gb, ra) == rb;
}

/* Check regularity and exactly one path of length 1 or 2 between
   distinct vertices. O(n*k^2) via adjacency lists, done only on SAT. */
int moore_ng_verify_solution(void) {
    S=serial_state;
    int (*nbr)[K]=calloc(N,sizeof(*nbr));
    if(!nbr) abort();
    for(int u=0;u<N;++u) {
        int d=0;
        for(int v=0;v<N;++v) if(adjacency_full(u,v)) {
            if(u==v || d>=K || !adjacency_full(v,u)) {free(nbr);return 0;}
            nbr[u][d++]=v;
        }
        if(d!=K) {free(nbr);return 0;}
    }
    for(int u=0;u<N;++u) {
        uint8_t seen[N];memset(seen,0,sizeof(seen));seen[u]=1;
        for(int i=0;i<K;++i) {
            int v=nbr[u][i];if(seen[v]++) {free(nbr);return 0;}
        }
        for(int i=0;i<K;++i) for(int j=0;j<K;++j) {
            int w=nbr[nbr[u][i]][j];if(w!=u && seen[w]++) {free(nbr);return 0;}
        }
        for(int v=0;v<N;++v) if(!seen[v]) {free(nbr);return 0;}
    }
    free(nbr); return 1;
}

void moore_ng_print_sage(void) {
    if (!serial_state) return;
    S = serial_state;
    printf("matrix([\n");
    for (int i = 0; i < N; ++i) {
        putchar('[');
        for (int j = 0; j < N; ++j) {
            if (j) putchar(',');
            printf("%d", adjacency_full(i, j));
        }
        printf(i + 1 == N ? "]\n" : "],\n");
    }
    printf("])\n");
}
