/* Independent randomized matching-kernel regression, not part of solver build.
   Compile with K=9 or K=10, CHECK=2; tests use actual production functions. */
#define PATH_COVERAGE 1
#define PATH_ROW_HALL 1
#define FAST_BLOCK_MATCH 1
#define MOORE_CHECK_LEVEL 2
#include "moore_matrix.c"

static uint64_t rng=UINT64_C(0x5ca50a9f3c7b1d81);
static unsigned rand_u(unsigned n) {
    rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;
    return (unsigned)(rng%n);
}
static uint64_t random_mask(uint64_t allowed) {
    uint64_t d=0;
    for(uint64_t m=allowed;m;m&=m-1) {
        uint64_t bit=m&-m;
        if(rand_u(6)<3) d|=bit;
    }
    return d;
}
/* Exhaustive subset DP independently determines matching support for a
   selected edge. r0/r1 are excluded assigned rows, selected via mask. */
static int residual_dp(const uint64_t masks[Q],uint64_t rows,int force,uint64_t bit) {
    uint8_t dp[1u<<Q]={0},next[1u<<Q];dp[0]=1;
    while(rows) {
        int r=(int)ctz64(rows);rows&=rows-1;
        memset(next,0,sizeof(next));
        unsigned m=(unsigned)(r==force?bit:masks[r]);
        for(unsigned x=0;x<(1u<<Q);++x) if(dp[x]) {
            uint64_t d=m&~x;
            while(d) {unsigned c=ctz64(d);d&=d-1;next[x|(1u<<c)]=1;}
        }
        memcpy(dp,next,sizeof(dp));
    }
    for(unsigned x=0;x<(1u<<Q);++x) if(dp[x]) return 1;
    return 0;
}
int main(void) {
    build_indices();
    SolverState *st=calloc(1,sizeof(*st));if(!st) abort();
    unsigned np=8000,nb=4000;
    for(unsigned t=0;t<np;++t) {
        uint64_t a[K]={0},m[K]={0};
        int skip=t<np/2?1+(int)rand_u(Q):0;
        uint64_t allowed=skip?(DOMAIN_ALL&~(UINT64_C(1)<<rand_u(Q))):DOMAIN_ALL;
        for(int g=1;g<K;++g) if(g!=skip) a[g]=m[g]=random_mask(allowed);
        int expected=path_dp_match(a,skip,-1,0);
        VCHECK(path_all_different(m,skip)==expected);
        if(expected) for(int g=1;g<K;++g) if(g!=skip) {
            uint64_t d=a[g],keep=0;
            while(d) {uint64_t bit=d&-d;d^=bit;if(path_dp_match(a,skip,g,bit))keep|=bit;}
            VCHECK(m[g]==keep);
        }
    }
    uint16_t b=bid(1,2);
    for(unsigned t=0;t<nb;++t) {
        init_empty(st);
        uint64_t rows=DOMAIN_ALL,assigned=0;
        for(int r=0;r<Q;++r) if(rand_u(4)==0) {
            VCHECK(assign_var(vid(b,r),r));
            assigned|=UINT64_C(1)<<r;rows&=~(UINT64_C(1)<<r);
        }
        uint64_t a[Q]={0};
        for(int r=0;r<Q;++r) if(rows&(UINT64_C(1)<<r)) {
            a[r]=random_mask(DOMAIN_ALL&~assigned);
            domain_replace(vid(b,r),a[r]);
        }
        int expected=residual_dp(a,rows,-1,0);
        VCHECK(block_filter_small(b)==expected);
        if(expected) for(int r=0;r<Q;++r) if(rows&(UINT64_C(1)<<r)) {
            uint64_t d=a[r],keep=0;
            while(d) {uint64_t bit=d&-d;d^=bit;if(residual_dp(a,rows,r,bit))keep|=bit;}
            VCHECK(S->domain[vid(b,r)]==keep);
        }
    }
    free(st->prune_trail);free(st);
    printf("PASS K=%d: %u path matching and %u block matching instances vs exhaustive subset DP.\n",K,np,nb);
    return 0;
}
