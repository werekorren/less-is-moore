/* Endpoint-aware branching experiments. All scores only order legitimate
 * exact-one incidence branches; none changes which candidates are allowed. */
#if BRANCH_HEURISTIC==1
static inline unsigned edge_support_pressure(uint32_t v,int c) {
    unsigned b=v/Q;int i=block_i[b],j=block_j[b],r=(int)(v%Q);
    int u=i*Q+r,w=j*Q+c;
    unsigned n1=pop64(REACH(u,j)),n2=pop64(REACH(w,i));
    VCHECK(n1&&n2);
    unsigned p=32u/n1+32u/n2;
#if PATH_DUAL
    if(i>0 && r!=c) {
        unsigned n3=pop64(DUAL_REACH((r+1)*Q+i-1,c+1));
        unsigned n4=pop64(DUAL_REACH((c+1)*Q+j-1,r+1));
        VCHECK(n3&&n4);p+=32u/n3+32u/n4;
    }
#endif
    return p;
}
static inline unsigned branch_pressure(uint32_t key,uint64_t m) {
    unsigned s=0;while(m) {int c=(int)ctz64(m);m&=m-1;uint32_t v;int col;branch_edge(key,c,&v,&col);s+=edge_support_pressure(v,col);}return s;
}
#endif
#if BRANCH_HEURISTIC==2 || BRANCH_HEURISTIC==4
/* How differently do candidate intermediates constrain the possible endpoints
 * of composed rows? A narrow union with a large symmetric difference offers
 * a useful distinction between the alternatives. Limit the expensive score
 * to a small shortlist chosen by the established short-path impact score. */
#define SUPPORT_SHORTLIST 6u
typedef struct {uint32_t key;uint64_t mask;unsigned impact;} BranchCandidate;
static inline unsigned endpoint_discrimination(uint32_t key,uint64_t m) {
    int u,g,dual;
    if(key<NUM_VARS) {unsigned b=key/Q;u=block_i[b]*Q+(int)(key%Q);g=block_j[b];dual=0;}
    else {uint32_t z=key-NUM_VARS;g=(int)(z%K);z/=K;u=(int)(z%LEVEL2_VERTICES);dual=(int)(z/LEVEL2_VERTICES);}
    if(u<Q || g==0)return 0;
    unsigned score=0;
    for(int j=1;j<K;++j) if(j!=g && j!=u/Q) {
        uint64_t all=0,common=DOMAIN_ALL,base=UINT64_C(1)<<(u%Q);
        for(uint64_t a=m;a;a&=a-1) {
            uint64_t d=path_domain(g*Q+(int)ctz64(a),j,dual)&~base;
            all|=d;common&=d;
        }
        unsigned difference=pop64(all&~common),wide=pop64(all);
        score+=difference*(Q+1u-wide);
    }
    return score;
}
static inline void shortlist_insert(BranchCandidate a[SUPPORT_SHORTLIST],unsigned *n,uint32_t key,uint64_t m,unsigned impact) {
    for(unsigned i=0;i<*n;++i)if(a[i].key==key)return;
    unsigned at=0;while(at<*n && a[at].impact>=impact)++at;
    if(at==SUPPORT_SHORTLIST)return;
    if(*n<SUPPORT_SHORTLIST)++*n;
    for(unsigned z=*n-1;z>at;--z)a[z]=a[z-1];
    a[at]=(BranchCandidate){key,m,impact};
}
#endif
