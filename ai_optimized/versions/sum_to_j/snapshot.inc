/* Included immediately before search_state(), after branch decoding.
   A snapshot is an exact continuation at the top of the DFS loop, BEFORE
   the next node increment. Native layout is intentional: run.py pins the
   SHA256 of the entire executable and exact frontier. No pointer is stored.
   CRC32 protects against accidental truncation/corruption, not forgery. */
typedef struct {
    char magic[8], binary[64], manifest[64];
    uint64_t k, id, state_bytes, frame_bytes, frames, prunes, bins,
             root_trail, base_nodes, base_assign, nodes, assignments,
             last_profile_node, elapsed_ns;
} SnapshotHeader;
_Static_assert(sizeof(SnapshotHeader)==8+64+64+14*8,"snapshot header layout");

typedef struct {
    size_t id;
    uint32_t root_trail;
    uint64_t base_nodes,base_assign;
    double start,previous_seconds,last_commit;
    int active;
} SnapshotContext;
static THREAD_LOCAL SnapshotContext snap;
static const char *snap_dir,*snap_binary,*snap_manifest;
static double snap_interval;
static uint32_t snap_crc_table[256];
static atomic_uint_fast64_t snap_writes,snap_bytes,snap_us,snap_restores,snap_restored_nodes,snap_graceful;
static void io_fatal(const char *what); /* checkpoint.inc */

static void snapshot_path(char *buf,size_t cap,size_t id,int tmp) {
    int n=snprintf(buf,cap,"%s/%08zu.%s",snap_dir,id,tmp?"tmp":"state");
    if(n<0||(size_t)n>=cap) {fputs("snapshot path too long\n",stderr);abort();}
}
static int hex_digest(const char *s) {
    if(!s||strlen(s)!=64) return 0;
    for(unsigned i=0;i<64;i++) if(!isxdigit((unsigned char)s[i])) return 0;
    return 1;
}
static void snapshot_configure(const char *done_dir) {
    snap_dir=getenv("MOORE_SNAPSHOT_DIR");
    snap_interval=0;
    atomic_init(&snap_writes,0);atomic_init(&snap_bytes,0);atomic_init(&snap_us,0);
    atomic_init(&snap_restores,0);atomic_init(&snap_restored_nodes,0);atomic_init(&snap_graceful,0);
    if(!snap_dir) return;
    snap_binary=getenv("MOORE_BINARY_SHA256");snap_manifest=getenv("MOORE_MANIFEST_SHA256");
    const char *s=getenv("MOORE_CHECKPOINT_SECONDS");
    char *end=NULL;
    snap_interval=s?strtod(s,&end):120.0;
    if(!done_dir||!hex_digest(snap_binary)||!hex_digest(snap_manifest)||
       (s&&(!*s||*end))||!isfinite(snap_interval)||snap_interval<0||snap_interval>86400) {
        fputs("invalid intra-job checkpoint configuration (use run.py)\n",stderr);abort();
    }
    for(unsigned i=0;i<256;i++) {
        uint32_t crc=i;
        for(int j=0;j<8;j++) crc=(crc>>1)^(UINT32_C(0xedb88320)&(uint32_t)-(int32_t)(crc&1));
        snap_crc_table[i]=crc;
    }
    fprintf(stderr,"Intra-job checkpointing: %s",snap_interval>0?"enabled":"writes disabled; existing snapshots restored");
    if(snap_interval>0) fprintf(stderr," every %.3g seconds",snap_interval);
    fputc('\n',stderr);
}
static uint32_t snapshot_crc(uint32_t crc,const void *data,size_t bytes) {
    const unsigned char *p=data;
    crc=~crc;
    for(size_t i=0;i<bytes;i++) crc=(crc>>8)^snap_crc_table[(crc^p[i])&255u];
    return ~crc;
}
static void snapshot_write_part(FILE *f,const void *p,size_t n,uint32_t *crc) {
    if(n && fwrite(p,1,n,f)!=n) io_fatal("snapshot write");
    *crc=snapshot_crc(*crc,p,n);
}
static int snapshot_read_part(FILE *f,void *p,size_t n,uint32_t *crc) {
    if(n && fread(p,1,n,f)!=n) return 0;
    *crc=snapshot_crc(*crc,p,n);return 1;
}
static void snapshot_begin(size_t id,uint64_t n0,uint64_t a0,double start) {
    snap=(SnapshotContext){.id=id,.root_trail=S->trail_size,
        .base_nodes=n0,.base_assign=a0,.start=start,.last_commit=start,.active=snap_dir!=NULL};
}
static int snapshot_exists(size_t id) {
    if(!snap_dir) return 0;
    char path[4096]; snapshot_path(path,sizeof(path),id,0);
    if(access(path,F_OK)==0) return 1;
    if(errno==ENOENT) return 0;
    io_fatal("snapshot existence");return 0;
}
static void snapshot_remove(size_t id) {
    if(!snap_dir) return;
    char path[4096];snapshot_path(path,sizeof(path),id,0);
    /* Completion is already durable. A stale snapshot after a crash is
       harmless: the completion record always takes precedence. */
    if(unlink(path)&&errno!=ENOENT) io_fatal("snapshot remove");
}
static void snapshot_save(const DecisionFrame *frames,uint32_t fd,double now) {
    SnapshotHeader h={0};
    memcpy(h.magic,"MOORES1",8);
    memcpy(h.binary,snap_binary,64);memcpy(h.manifest,snap_manifest,64);
    h.k=K;h.id=snap.id;h.state_bytes=sizeof(*S);h.frame_bytes=sizeof(*frames);
    h.frames=fd;h.prunes=S->prune_size;h.bins=depth_profile_job_nodes_local?depth_bin_count:0;
    h.root_trail=snap.root_trail;h.base_nodes=snap.base_nodes;h.base_assign=snap.base_assign;
    h.nodes=S->nodes;h.assignments=S->assignments;
    h.last_profile_node=h.bins?depth_profile_last_node:h.nodes;
    h.elapsed_ns=(uint64_t)((snap.previous_seconds+now-snap.start)*1e9);
    char path[4096],tmp[4096];
    snapshot_path(path,sizeof(path),snap.id,0);snapshot_path(tmp,sizeof(tmp),snap.id,1);
    FILE *f=fopen(tmp,"wb");if(!f) io_fatal("snapshot create");
    uint32_t crc=0;
    snapshot_write_part(f,&h,sizeof(h),&crc);
    /* Only worker touches S; while serializing, remove the only address
       and allocation capacity. Restore before any further solver work. */
    uint32_t *prune=S->prune_trail;uint32_t cap=S->prune_cap;
    S->prune_trail=NULL;S->prune_cap=S->prune_size;
    snapshot_write_part(f,S,sizeof(*S),&crc);
    S->prune_trail=prune;S->prune_cap=cap;
    snapshot_write_part(f,frames,(size_t)fd*sizeof(*frames),&crc);
    snapshot_write_part(f,prune,(size_t)h.prunes*sizeof(*prune),&crc);
    snapshot_write_part(f,depth_profile_job_nodes_local,(size_t)h.bins*sizeof(uint64_t),&crc);
    if(fwrite(&crc,sizeof(crc),1,f)!=1||fflush(f)||sync_fd_retry(fileno(f))||fclose(f))
        io_fatal("snapshot flush");
    if(rename(tmp,path)) io_fatal("snapshot rename");
    int dirfd=open(snap_dir,O_RDONLY);
    if(dirfd<0||sync_fd_retry(dirfd)||close(dirfd)) io_fatal("snapshot directory sync");
    double end=status_wall_now();
    snap.last_commit=end;
    if(progress_tid>=0) {
        /* Refresh live counters at a commit, otherwise the much coarser
           normal status-publication stride can lag behind durable nodes. */
        progress_publish_current(progress_tid);
        ProgressSlot *ps=&progress_slots[progress_tid];
        atomic_store_explicit(&ps->checkpoint_nodes,h.nodes-h.base_nodes,memory_order_relaxed);
        atomic_store_explicit(&ps->checkpoint_ms,(uint64_t)((end-progress_start_time)*1000.0),memory_order_relaxed);
        atomic_fetch_add_explicit(&ps->checkpoint_writes,1,memory_order_relaxed);
    }
    atomic_fetch_add_explicit(&snap_writes,1,memory_order_relaxed);
    atomic_fetch_add_explicit(&snap_bytes,sizeof(h)+sizeof(*S)+h.frames*sizeof(*frames)+h.prunes*sizeof(*prune)+h.bins*sizeof(uint64_t)+sizeof(crc),memory_order_relaxed);
    atomic_fetch_add_explicit(&snap_us,(uint64_t)fmax(0,(end-now)*1e6),memory_order_relaxed);
}
static void snapshot_poll(const DecisionFrame *frames,uint32_t fd) {
    if(!snap.active||snap_interval<=0) return;
    double now=status_wall_now();
    if(now-snap.last_commit>=snap_interval) snapshot_save(frames,fd,now);
}
static int snapshot_frame_valid(const DecisionFrame *f) {
    if(f->var<NUM_VARS) return 1;
#if PATH_COVERAGE && PATH_BRANCHING
    uint32_t z=f->var-NUM_VARS;
    unsigned j=z%K;z/=K;
    unsigned u=z%LEVEL2_VERTICES,dual=z/LEVEL2_VERTICES;
    return dual<=PATH_DUAL && u>=Q && j>=1 && j!=(u/Q);
#else
    return 0;
#endif
}
static uint32_t snapshot_restore(DecisionFrame *frames) {
    if(!snap.active) return 0;
    char path[4096];snapshot_path(path,sizeof(path),snap.id,0);
    FILE *f=fopen(path,"rb");if(!f) {if(errno==ENOENT) return 0;io_fatal("snapshot read");}
    SnapshotHeader h;uint32_t crc=0,stored_crc;
    SolverState *saved=NULL;uint32_t *prune=NULL;uint64_t *hist=NULL;
    if(!snapshot_read_part(f,&h,sizeof(h),&crc)||memcmp(h.magic,"MOORES1",8)||
       memcmp(h.binary,snap_binary,64)||memcmp(h.manifest,snap_manifest,64)||
       h.k!=K||h.id!=snap.id||h.state_bytes!=sizeof(*S)||h.frame_bytes!=sizeof(*frames)||
       h.frames>NUM_VARS||h.prunes>(uint64_t)NUM_VARS*Q||
       h.bins!=(depth_profile_job_nodes_local?depth_bin_count:0)||
       h.root_trail!=snap.root_trail||h.base_nodes!=snap.base_nodes||h.base_assign!=snap.base_assign||
       h.nodes<h.base_nodes||h.assignments<h.base_assign||h.last_profile_node<h.base_nodes||
       h.last_profile_node>h.nodes) goto invalid;
    saved=malloc(sizeof(*saved));prune=malloc((size_t)(h.prunes?h.prunes:1)*sizeof(*prune));
    hist=calloc((size_t)(h.bins?h.bins:1),sizeof(*hist));
    if(!saved||!prune||!hist) io_fatal("snapshot restore allocation");
    if(!snapshot_read_part(f,saved,sizeof(*saved),&crc)||
       !snapshot_read_part(f,frames,(size_t)h.frames*sizeof(*frames),&crc)||
       !snapshot_read_part(f,prune,(size_t)h.prunes*sizeof(*prune),&crc)||
       !snapshot_read_part(f,hist,(size_t)h.bins*sizeof(*hist),&crc)||
       fread(&stored_crc,sizeof(stored_crc),1,f)!=1||stored_crc!=crc||fgetc(f)!=EOF||ferror(f)) goto invalid;
    if(saved->prune_trail!=NULL||saved->prune_size!=h.prunes||saved->prune_cap!=h.prunes||
       saved->nodes!=h.nodes||saved->assignments!=h.assignments||
       saved->base_trail!=S->base_trail||saved->trail_size<h.root_trail||saved->trail_size>NUM_VARS||
       saved->dirty_count>NUM_BLOCKS||saved->symmetry_done>SYM_COUNT||saved->max_trail_seen>NUM_VARS) goto invalid;
    /* Check permanent root prefix against deterministic replay, and frame
       marks against the preserved trail. No decision ordering is rebuilt. */
    for(uint32_t i=0;i<snap.root_trail;i++) {
        TrailEntry a=S->trail[i],b=saved->trail[i];
        if(a.block!=b.block||a.row!=b.row||a.col!=b.col||a.prune_mark!=b.prune_mark) goto invalid;
    }
    for(uint32_t i=0;i<saved->trail_size;i++) {
        TrailEntry t=saved->trail[i];
        if(t.block>=NUM_BLOCKS||t.row>=Q||t.col>=Q||t.prune_mark>h.prunes||
           (i&&t.prune_mark<saved->trail[i-1].prune_mark)) goto invalid;
    }
    for(uint32_t i=0;i<h.frames;i++) {
        DecisionFrame *r=&frames[i];
        if(!snapshot_frame_valid(r)||r->remaining&~DOMAIN_ALL||
           r->trail_mark<h.root_trail||r->trail_mark>=saved->trail_size||
           (i&&r->trail_mark<=frames[i-1].trail_mark)) goto invalid;
    }
    for(uint32_t i=0;i<h.prunes;i++) if(prune[i]>=(uint64_t)NUM_VARS*Q) goto invalid;
    uint64_t sum=0;
    for(unsigned i=0;i<h.bins;i++) {
        if(hist[i]>h.last_profile_node-h.base_nodes-sum) goto invalid;
        sum+=hist[i];
    }
    if(h.bins&&sum!=h.last_profile_node-h.base_nodes) goto invalid;
    fclose(f);
    free(S->prune_trail);*S=*saved;free(saved);
    S->prune_trail=prune;S->prune_cap=(uint32_t)(h.prunes?h.prunes:1);
    for(unsigned i=0;i<h.bins;i++) {
        depth_profile_job_nodes_local[i]=hist[i];
        depth_profile_nodes_local[i]+=hist[i];
    }
    free(hist);
    depth_profile_last_node=h.last_profile_node;
    snap.previous_seconds=(double)h.elapsed_ns/1e9;
    snap.last_commit=status_wall_now();
#if MOORE_CHECK_LEVEL >= 2
    /* Audit a restored state without shifting periodic audit counters. */
    uint64_t audits=S->audits;audit_full_state("restored snapshot");S->audits=audits;
#endif
    atomic_fetch_add_explicit(&snap_restores,1,memory_order_relaxed);
    atomic_fetch_add_explicit(&snap_restored_nodes,h.nodes-h.base_nodes,memory_order_relaxed);
    if(progress_tid>=0) {
        ProgressSlot *ps=&progress_slots[progress_tid];
        atomic_fetch_add_explicit(&ps->restored_nodes,h.nodes-h.base_nodes,memory_order_relaxed);
        atomic_store_explicit(&ps->restored_age_ms,h.elapsed_ns/1000000,memory_order_relaxed);
        atomic_store_explicit(&ps->checkpoint_nodes,h.nodes-h.base_nodes,memory_order_relaxed);
        atomic_store_explicit(&ps->checkpoint_ms,(uint64_t)((snap.last_commit-progress_start_time)*1000.0),memory_order_relaxed);
        progress_publish_current(progress_tid);
    }
    fprintf(stderr,"Resumed job %zu: nodes=%" PRIu64 " frames=%" PRIu64 " saved_worker_seconds=%.3f\n",
            snap.id,h.nodes-h.base_nodes,h.frames,snap.previous_seconds);
    return (uint32_t)h.frames;
invalid:
    fprintf(stderr,"ERROR: invalid intra-job checkpoint %s; refusing to skip search.\n",path);
    fclose(f);free(saved);free(prune);free(hist);abort();
}
