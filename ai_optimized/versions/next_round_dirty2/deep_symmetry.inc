/* Unrooted partial-graph equivalence, applied only after the static symmetry
 * prefix is complete. The colour hash is merely an invariant prefilter;
 * deletion requires an explicit bijection preserving every adjacency.
 * Time/node limits, allocation failure and incomplete prefixes retain jobs. */
#if DEEP_FRONTIER_ISO
#define ISO_WORDS ((N+63)/64)
typedef struct {
    uint64_t bits[N][ISO_WORDS],color[N],sorted[N],sig;
    uint8_t adj[N][K],degree[N],valid;
} IsoGraph;
static inline void iso_edge(IsoGraph *g,unsigned u,unsigned v) {
    VCHECK(u<N && v<N && u!=v && g->degree[u]<K && g->degree[v]<K);
    g->bits[u][v/64]|=UINT64_C(1)<<(v%64);g->bits[v][u/64]|=UINT64_C(1)<<(u%64);
    g->adj[u][g->degree[u]++]=(uint8_t)v;g->adj[v][g->degree[v]++]=(uint8_t)u;
}
static inline int iso_adj(const IsoGraph *g,unsigned u,unsigned v) {return (int)((g->bits[u][v/64]>>(v%64))&1u);}
static int iso_cmp64(const void *a,const void *b) {uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;return (x>y)-(x<y);}
static inline uint64_t iso_mix(uint64_t a,uint64_t b) {return (a^b)*UINT64_C(1099511628211);}
static void iso_form(IsoGraph *g) {
    memset(g,0,sizeof(*g));
    /* Include the original Moore tree, but don't colour by the root or
       level: another root may give an isomorphic completion problem. */
    for(int i=0;i<K;++i) {
        iso_edge(g,0,(unsigned)(1+i));
        for(int r=0;r<Q;++r)iso_edge(g,(unsigned)(1+i),(unsigned)(1+K+i*Q+r));
    }
    for(unsigned t=0;t<S->trail_size;++t) {
        TrailEntry e=S->trail[t];iso_edge(g,1u+K+block_i[e.block]*Q+e.row,1u+K+block_j[e.block]*Q+e.col);
    }
    for(unsigned u=0;u<N;++u)g->color[u]=g->degree[u];
    for(unsigned round=0;round<4;++round) {
        uint64_t next[N];
        for(unsigned u=0;u<N;++u) {
            uint64_t m[K];unsigned d=g->degree[u];
            for(unsigned x=0;x<d;++x)m[x]=g->color[g->adj[u][x]];
            qsort(m,d,sizeof(*m),iso_cmp64);uint64_t h=iso_mix(UINT64_C(14695981039346656037),g->color[u]);
            for(unsigned x=0;x<d;++x)h=iso_mix(h,m[x]);
            next[u]=h;
        }
        memcpy(g->color,next,sizeof(next));
    }
    memcpy(g->sorted,g->color,sizeof(g->color));qsort(g->sorted,N,sizeof(uint64_t),iso_cmp64);
    g->sig=UINT64_C(14695981039346656037);for(unsigned n=0;n<N;++n)g->sig=iso_mix(g->sig,g->sorted[n]);
    g->valid=1;
}
typedef struct {const IsoGraph *a,*b;uint8_t order[N],map[N],used[N];uint32_t visits;} IsoTrial;
static int iso_dfs(IsoTrial *t,unsigned depth) {
    if(++t->visits>ISO_SEARCH_LIMIT)return 0;
    if(depth==N)return 1;
    unsigned u=t->order[depth];
    for(unsigned w=0;w<N;++w) {
        if(t->used[w] || t->a->color[u]!=t->b->color[w] || t->a->degree[u]!=t->b->degree[w])continue;
        unsigned z=0;for(;z<depth;++z) {unsigned v=t->order[z];if(iso_adj(t->a,u,v)!=iso_adj(t->b,w,t->map[v]))break;}
        if(z<depth)continue;
        t->map[u]=(uint8_t)w;t->used[w]=1;
        if(iso_dfs(t,depth+1))return 1;
        t->used[w]=0;if(t->visits>ISO_SEARCH_LIMIT)break;
    }
    return 0;
}
static int iso_equivalent(const IsoGraph *a,const IsoGraph *b) {
    IsoTrial t={.a=a,.b=b};unsigned classsize[N];
    for(unsigned u=0;u<N;++u) {t.order[u]=(uint8_t)u;classsize[u]=0;for(unsigned w=0;w<N;++w)classsize[u]+=(a->color[u]==a->color[w]);}
    for(unsigned i=1;i<N;++i) {
        uint8_t u=t.order[i];unsigned j=i;
        while(j && (classsize[t.order[j-1]]>classsize[u] || (classsize[t.order[j-1]]==classsize[u] && a->degree[t.order[j-1]]<a->degree[u]))) {t.order[j]=t.order[j-1];--j;}
        t.order[j]=u;
    }
    if(!iso_dfs(&t,0))return 0;
#if MOORE_CHECK_LEVEL>=2
    for(unsigned i=0;i<N;++i)for(unsigned j=0;j<N;++j)VCHECK(iso_adj(a,i,j)==iso_adj(b,t.map[i],t.map[j]));
#endif
    return 1;
}
static uint64_t frontier_unrooted_dedup(JobVec *jobs,SolverState *tmp) {
    if(jobs->n<2)return 0;
    IsoGraph *g=calloc(jobs->n,sizeof(*g));uint8_t *drop=calloc(jobs->n,1);
    if(!g||!drop){free(g);free(drop);return 0;}
    uint64_t removed=0,eligible=0,checks=0;
    for(size_t i=0;i<jobs->n;++i) {
        if(!replay_job(tmp,&jobs->a[i]) || S->symmetry_done!=SYM_COUNT)continue;
        ++eligible;iso_form(&g[i]);
        for(size_t j=0;j<i;++j) if(!drop[j] && g[j].valid && g[i].sig==g[j].sig && !memcmp(g[i].sorted,g[j].sorted,sizeof(g[i].sorted))) {
            ++checks;if(iso_equivalent(&g[i],&g[j])){drop[i]=1;++removed;break;}
        }
    }
    size_t w=0;for(size_t i=0;i<jobs->n;++i) {if(drop[i])free(jobs->a[i].d);else {if(w!=i)jobs->a[w]=jobs->a[i];++w;}}
    jobs->n=w;free(g);free(drop);
    fprintf(stderr,"DEEP_SYM eligible=%" PRIu64 " exact_checks=%" PRIu64 " removed=%" PRIu64 "\n",eligible,checks,removed);
    return removed;
}
#endif
