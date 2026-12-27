/* Exact, lazy structural explanations. No reason is recorded for an absent
 * domain bit unless assigned edges prove its absence. Logical-only deletions
 * that cannot be explained here cause conservative chronological fallback.
 * This file is included after path_domain/compose_endpoint are available. */
#if CONFLICT_MODE

typedef struct { uint8_t used[NUM_VARS]; } EdgeProof;

static inline void proof_edge(EdgeProof *p,int u,int w) {
    int i=u/Q,j=w/Q,r=u%Q,c=w%Q;
    if(i>j) {int t=i;i=j;j=t;t=r;r=c;c=t;}
    VCHECK(i!=j && S->perm[bid(i,j)][r]==c);
    p->used[vid(bid(i,j),r)]=1;
}

/* A conflicting row or column assignment, or a witnessed simple 2/3 path.
 * Prefer row/column exclusion first, then shortest path. No abstract logical
 * deletion is used as a premise. The proof is modified only on success. */
static int proof_absent(EdgeProof *p,int u,int w) {
    int i=u/Q,j=w/Q,r=u%Q,c=w%Q;
    if(i==j) return 1;
    if(i>j) {int t=i;i=j;j=t;t=r;r=c;c=t;t=u;u=w;w=t;}
    uint16_t b=bid(i,j);int a=S->perm[b][r],z=S->pinv[b][c];
    if(a==c) return 0;
    if(a>=0) {proof_edge(p,u,j*Q+a);return 1;}
    if(z>=0) {proof_edge(p,i*Q+z,w);return 1;}
    for(int x=0;x<S->degree[u];++x) {
        int v=S->adj[u][x];
        for(int y=0;y<S->degree[v];++y) {
            int t=S->adj[v][y];
            if(t==w) {proof_edge(p,u,v);proof_edge(p,v,w);return 1;}
        }
    }
    for(int x=0;x<S->degree[u];++x) {
        int v=S->adj[u][x];
        for(int y=0;y<S->degree[v];++y) {
            int t=S->adj[v][y];if(t==u || t==w) continue;
            for(int z2=0;z2<S->degree[t];++z2) if(S->adj[t][z2]==w) {
                proof_edge(p,u,v);proof_edge(p,v,t);proof_edge(p,t,w);return 1;
            }
        }
    }
    return 0;
}
static inline int proof_physical(int u,int dual) {return dual?(u%Q+1)*Q+u/Q-1:u;}
static inline int proof_absent_grid(EdgeProof *p,int u,int w,int dual) {
    return proof_absent(p,proof_physical(u,dual),proof_physical(w,dual));
}
/* An absent composed endpoint has no intermediate c for which both edges
 * remain possible. Prove a blocked edge for every c, not merely absent
 * union bits in the logically filtered representation. */
static int proof_no_endpoint(EdgeProof *p,int u,int j,int g,int b,int dual) {
    if(j==0 || g==j) return proof_absent_grid(p,u,g*Q+b,dual);
    uint64_t first=path_domain(u,g,dual);
    for(int c=0;c<Q;++c) {
        int mid=g*Q+c;
        if(!(first&(UINT64_C(1)<<c)) && proof_absent_grid(p,u,mid,dual)) continue;
        if(!(path_domain(mid,j,dual)&(UINT64_C(1)<<b)) && proof_absent_grid(p,mid,j*Q+b,dual)) continue;
        return 0;
    }
    return 1;
}
/* Failed augmenting search: reachable slots and their reachable columns
 * constitute a Hall witness |slots|>|cols|. Slots are 0..K-1, masks Q bits. */
static int proof_augment(unsigned g,const uint64_t m[K],int owner[Q],uint64_t *slots,uint64_t *cols) {
    if(*slots&(UINT64_C(1)<<g)) return 0;
    *slots|=UINT64_C(1)<<g;
    for(uint64_t a=m[g]&~*cols;a;a&=a-1) {
        unsigned b=ctz64(a);uint64_t bit=UINT64_C(1)<<b;
        if(*cols&bit) continue;
        *cols|=bit;
        if(owner[b]<0 || proof_augment((unsigned)owner[b],m,owner,slots,cols)) {owner[b]=(int)g;return 1;}
    }
    return 0;
}
static int proof_hall(const uint64_t m[K],uint64_t todo,uint64_t *slots,uint64_t *cols) {
    int owner[Q];for(int c=0;c<Q;++c)owner[c]=-1;
    for(;todo;todo&=todo-1) {
        *slots=*cols=0;
        if(!proof_augment(ctz64(todo),m,owner,slots,cols)) {
            VCHECK(pop64(*slots)>pop64(*cols));return 1;
        }
    }
    return 0;
}
static int proof_path(EdgeProof *p,int u,int j,int dual) {
    int i=u/Q;uint64_t base=UINT64_C(1)<<(u%Q),m[K]={0},slots,cols;
    uint64_t todo=((UINT64_C(1)<<K)-2)&~(UINT64_C(1)<<i);
    for(uint64_t x=todo;x;x&=x-1) {
        int g=(int)ctz64(x);uint64_t d=path_domain(u,g,dual);
        m[g]=((j==0||g==j)?d:compose_endpoint(d,g,j,dual))&~base;
    }
    if(!proof_hall(m,todo,&slots,&cols)) return 0;
    for(uint64_t a=slots;a;a&=a-1) {
        int g=(int)ctz64(a);
        for(uint64_t d=DOMAIN_ALL&~(cols|base);d;d&=d-1)
            if(!proof_no_endpoint(p,u,j,g,(int)ctz64(d),dual)) return 0;
    }
    return 1;
}
static int proof_block(EdgeProof *p,unsigned b) {
    uint64_t m[K]={0},slots,cols;
    /* Include assigned rows as singleton domains, so a Hall witness does
       not silently assume any used value is unavailable. */
    for(int r=0;r<Q;++r) m[r]=S->perm[b][r]>=0?UINT64_C(1)<<S->perm[b][r]:S->domain[vid((uint16_t)b,r)];
    if(!proof_hall(m,DOMAIN_ALL,&slots,&cols)) return 0;
    int i=block_i[b],j=block_j[b];
    for(uint64_t a=slots;a;a&=a-1) for(uint64_t d=DOMAIN_ALL&~cols;d;d&=d-1)
        if(!proof_absent(p,i*Q+(int)ctz64(a),j*Q+(int)ctz64(d))) return 0;
    return 1;
}

#if MOORE_CHECK_LEVEL >= 2
/* Independently rebuild a graph using only the root and proof edges. No
 * solver domains or prohibition counters enter this verifier. It checks
 * the complete Hall problem by subset DP, not the proof's augmenting search. */
static int proof_audit(const EdgeProof *p) {
    uint8_t a[LEVEL2_VERTICES][LEVEL2_VERTICES]={0};
    for(unsigned t=0;t<S->trail_size;++t) {
        TrailEntry e=S->trail[t];
        if(t>=S->conf_root && !p->used[vid(e.block,e.row)])continue;
        int u=block_i[e.block]*Q+e.row,w=block_j[e.block]*Q+e.col;a[u][w]=a[w][u]=1;
    }
    uint8_t allowed[LEVEL2_VERTICES][LEVEL2_VERTICES]={0};
    for(int u=0;u<LEVEL2_VERTICES;++u) for(int w=u+1;w<LEVEL2_VERTICES;++w) {
        if(u/Q==w/Q)continue;
        if(a[u][w]) {allowed[u][w]=allowed[w][u]=1;continue;}
        int ok=1;
        for(int x=0;x<LEVEL2_VERTICES && ok;++x) {
            if((x/Q==w/Q && a[u][x]) || (x/Q==u/Q && a[w][x])) {ok=0;break;}
            if(!a[u][x])continue;
            if(a[x][w]) {ok=0;break;}
            for(int y=0;y<LEVEL2_VERTICES;++y) if(a[x][y]&&a[y][w]) {ok=0;break;}
        }
        allowed[u][w]=allowed[w][u]=(uint8_t)ok;
    }
    uint64_t m[K]={0},todo;
    if(S->conf_fault==1) {
        int u=S->conf_u,j=S->conf_j,dual=S->conf_dual,i=u/Q;
        int v=proof_physical(u,dual);todo=((UINT64_C(1)<<K)-2)&~(UINT64_C(1)<<i);
        for(uint64_t x=todo;x;x&=x-1) {
            int g=(int)ctz64(x);
            for(int b=0;b<Q;++b)if(b!=u%Q) {
                if(j==0||g==j) {if(allowed[v][proof_physical(g*Q+b,dual)])m[g]|=UINT64_C(1)<<b;}
                else for(int c=0;c<Q;++c) {
                    int mid=proof_physical(g*Q+c,dual),w=proof_physical(j*Q+b,dual);
                    if(allowed[v][mid]&&allowed[mid][w]){m[g]|=UINT64_C(1)<<b;break;}
                }
            }
        }
    } else {
        unsigned b=S->conf_u;todo=DOMAIN_ALL;
        for(int r=0;r<Q;++r)for(int c=0;c<Q;++c)
            if(allowed[block_i[b]*Q+r][block_j[b]*Q+c])m[r]|=UINT64_C(1)<<c;
    }
    uint8_t dp[1u<<Q]={1};
    for(uint64_t x=todo;x;x&=x-1) {
        unsigned g=ctz64(x);uint8_t next[1u<<Q]={0};
        for(unsigned used=0;used<(1u<<Q);++used) if(dp[used])
            for(uint64_t d=m[g]&~(uint64_t)used;d;d&=d-1)next[used|(1u<<ctz64(d))]=1;
        memcpy(dp,next,sizeof(dp));
    }
    for(unsigned z=0;z<(1u<<Q);++z)if(dp[z])return 0;
    return 1;
}
#endif

/* Return the one-past trail index of the latest sufficient witness edge.
 * Frames whose starting trail already contains every witness may be discarded.
 * The root is fixed per job (including every replayed edge). */
static int conflict_explain(uint32_t *cut) {
    if(!S->conf_fault)return 0;
    ++S->conf_attempt;
    EdgeProof p={0};
    int ok=S->conf_fault==1?proof_path(&p,S->conf_u,S->conf_j,S->conf_dual):proof_block(&p,S->conf_u);
    if(!ok)return 0;
#if MOORE_CHECK_LEVEL >= 2
    if((S->conf_proved&31u)==0) VCHECK(proof_audit(&p));
#endif
    ++S->conf_proved;
    *cut=S->conf_root;
#if CONFLICT_MODE>=2
    uint16_t lits[CONF_MAX_LITS];unsigned count=0;
#endif
    for(unsigned t=S->conf_root;t<S->trail_size;++t) {
        TrailEntry e=S->trail[t];uint32_t v=vid(e.block,e.row);
        if(!p.used[v])continue;
        *cut=t+1;
#if CONFLICT_MODE>=2
        if(count<CONF_MAX_LITS)lits[count]=(uint16_t)(v*Q+e.col);
        ++count;
#endif
    }
#if CONFLICT_MODE>=2
    if(count && count<=CONF_MAX_LITS) {
        /* Anchor at the most recently assigned literal. Older entries may
           be replaced; eviction can only weaken propagation. */
        unsigned pos=S->conf_next++ % CONF_CACHE_SIZE;
        S->conf_cache[pos].len=(uint8_t)count;
        for(unsigned i=0;i<count;++i)S->conf_cache[pos].lit[i]=lits[count-1-i];
        if(S->conf_count<CONF_CACHE_SIZE)++S->conf_count;
        ++S->conf_learned;
    }
#endif
    return 1;
}
#if CONFLICT_MODE>=2
static int conflict_lookup(uint32_t *cut) {
    for(unsigned z=0;z<S->conf_count;++z) {
        unsigned n=S->conf_cache[z].len, i=0;
#if CONFLICT_MODE>=3
        unsigned unit=UINT32_MAX;
#endif
        for(;i<n;++i) {
            unsigned lit=S->conf_cache[z].lit[i],v=lit/Q,c=lit%Q;
            if(S->perm[v/Q][v%Q]==(int)c)continue;
#if CONFLICT_MODE>=3
            if(unit==UINT32_MAX && S->perm[v/Q][v%Q]<0 && (S->domain[v]&(UINT64_C(1)<<c))) {unit=lit;continue;}
#endif
            break;
        }
        if(i!=n)continue;
#if CONFLICT_MODE>=3
        if(unit!=UINT32_MAX) {
            unsigned v=unit/Q,c=unit%Q;
            trail_prune_cell((uint16_t)(v/Q),(int)(v%Q),(int)c);
            ++S->conf_units;continue;
        }
#endif
        ++S->conf_hits;
        *cut=S->conf_root;
        /* All literals matched; find the newest actual assignment in this
           branch, which need not have the same ordering as at learning. */
        for(unsigned t=S->trail_size;t>S->conf_root;--t) {
            TrailEntry e=S->trail[t-1];unsigned lit=vid(e.block,e.row)*Q+e.col;
            for(i=0;i<n;++i)if(S->conf_cache[z].lit[i]==lit){*cut=t;return 1;}
        }
        VCHECK(0);return 1;
    }
    return 0;
}
#endif
#endif
