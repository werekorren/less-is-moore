/* Test-only driver. Production source is unmodified. The generated copy
   adds exactly one root-branch observation; no pruning logic is changed. */
static int pinbench_root_branch;
#include "pinned_matrix.c"
#if K != 7 || ENABLE_STATIC_SYMMETRY_PREFIX || ENABLE_FRONTIER_SYMMETRY_CANON || ENABLE_FRONTIER_CANON_DEDUP || DEEP_FRONTIER_ISO || TRANSPOSE_CANON || USE_HOFFMAN_SINGLETON_FILTER
#error "Only pinned K=7, with non-pin-preserving normalization and symmetry disabled, is supported"
#endif
#if CONFLICT_MODE || COMPOSED_INCREMENTAL
#error "This benchmark compares the retained kernels, not experimental variants"
#endif

static int parse_permutation(char **words,int p[Q]) {
    uint64_t seen=0;
    for(int a=0;a<Q;a++) {
        char *end=NULL;
        long x=strtol(words[a],&end,10);
        if(!*words[a] || *end || x<0 || x>=Q || x==a ||
           (seen&(UINT64_C(1)<<x))) return 0;
        p[a]=(int)x;seen|=UINT64_C(1)<<x;
    }
    return 1;
}
static int pinned_assign(int i,int j,int a,int b) {
    return assign_var(vid(block_id[i][j],a),b) &&
           dirty_matchings_ok() && !contradiction();
}
static int pins_present(const int p[Q],const int r[Q]) {
    for(int a=0;a<Q;++a)
        if(S->perm[block_id[1][2]][a]!=p[a] ||
           S->perm[block_id[1][3]][a]!=r[a]) return 0;
    return 1;
}
int main(int argc,char **argv) {
    int p[Q],r[Q];
    if(argc!=1+2*Q || !parse_permutation(argv+1,p) ||
       !parse_permutation(argv+1+Q,r)) {
        fputs("usage: pinned_solver P23_0 ... P23_5 P24_0 ... P24_5\n",stderr);
        return 2;
    }
    for(int a=0;a<Q;++a) if(p[a]==r[a]) {fputs("incompatible pins\n",stderr);return 2;}
    const double t0=status_wall_now();
    build_indices();indices_built=1;
    serial_state=calloc(1,sizeof(*serial_state));
    if(!serial_state) abort();
    init_empty(serial_state);
    /* Only the reference-star identity blocks remain fixed. In particular
       DO NOT call moore_ng_initialize/install_fixed_normalization, because
       the latter unconditionally assigns P_1j(0)=j-1 (zero-based C indices). */
    for(int a=0;a<Q;++a) for(int j=1;j<K;++j)
        if(!pinned_assign(0,j,a,a)) abort();
    const uint64_t identity_assign=S->assignments;
    int consistent=1;
    for(int a=0;a<Q && consistent;++a) consistent=pinned_assign(1,2,a,p[a]);
    for(int a=0;a<Q && consistent;++a) consistent=pinned_assign(1,3,a,r[a]);
    const uint64_t pin_assign=S->assignments-identity_assign;
    S->base_trail=S->trail_size;
    clear_dirty();
    S->nodes=0;S->assignments=0;S->contradictions=0;S->audits=0;S->regin_samples=0;
#if MOORE_CHECK_LEVEL >= 2
    if(consistent) audit_full_state("after mandatory edges");
#endif
    const double t1=status_wall_now();
    int result=0;
    if(consistent) {
        if(!pins_present(p,r)) abort();
        atomic_int stop;atomic_init(&stop,0);
        result=search_state(&stop);
        if(result!=0 && result!=1) abort();
        if(!pins_present(p,r)) abort();
    }
    const double t2=status_wall_now();
    if(result==1) {
#if MOORE_CHECK_LEVEL >= 2
        audit_full_state("winning pinned state");
#endif
        if(!moore_ng_verify_solution() || !pins_present(p,r)) abort();
    }
    const char *phase=(!consistent)?"pins":(!pinbench_root_branch)?"root":"dfs";
    printf("PINBENCH result=%s phase=%s nodes=%" PRIu64 " assignments=%" PRIu64
           " pin_assignments=%" PRIu64 " setup=%.9f search=%.9f wall=%.9f check=%d\n",
           result?"SAT":"UNSAT",phase,S->nodes,S->assignments,pin_assign,t1-t0,t2-t1,t2-t0,
           MOORE_CHECK_LEVEL);
    if(result) moore_ng_print_sage();
    free(serial_state->prune_trail);free(serial_state);
    return 0;
}
