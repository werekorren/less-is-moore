/* Test-only fixed-subtree benchmark. Never writes exhaustion records.
   Uses the production DFS, replay, snapshot and depth histogram routines. */
#include "moore_matrix.c"
int main(int argc,char **argv) {
    if(getenv("MOORE_SNAPSHOT_DIR")) moore_install_pause_handlers();
    if(argc!=3) {fputs("usage: checkpoint_probe TARGET JOB_ID\n",stderr);return 1;}
    int target=atoi(argv[1]);size_t id=(size_t)strtoull(argv[2],NULL,10);
    moore_ng_initialize();
    JobVec jobs={0};uint64_t pruned=0;
    if(!build_frontier(&jobs,target,&pruned)||id>=jobs.n) abort();
    SolverState *local=calloc(1,sizeof(*local));
    if(!local||!replay_job(local,&jobs.a[id])) abort();
    depth_bin_width=choose_depth_bin_width();
    depth_bin_count=(unsigned)((NUM_VARS+depth_bin_width-1u)/depth_bin_width);
    depth_profile_nodes_local=calloc(depth_bin_count,sizeof(uint64_t));
    depth_profile_time_local=calloc(depth_bin_count,sizeof(double));
    depth_profile_job_nodes_local=calloc(depth_bin_count,sizeof(uint64_t));
    if(!depth_profile_nodes_local||!depth_profile_time_local||!depth_profile_job_nodes_local) abort();
    snapshot_configure(getenv("MOORE_SNAPSHOT_DIR")); /* no done records */
    uint64_t n0=S->nodes,a0=S->assignments;
    double start=status_wall_now();
    depth_profile_job_begin();
    snapshot_begin(id,n0,a0,start);
    atomic_int stop;atomic_init(&stop,0);
    int r=search_state(&stop);
    double seconds=status_wall_now()-start;
    depth_profile_job_end(seconds+snap.previous_seconds);
    /* Independent stable digest for comparisons even with writes disabled. */
    uint64_t hist_hash=UINT64_C(14695981039346656037);
    for(unsigned b=0;b<depth_bin_count;b++) {
        hist_hash^=depth_profile_job_nodes_local[b];hist_hash*=UINT64_C(1099511628211);
    }
    printf("PROBE result=%d nodes=%" PRIu64 " assignments=%" PRIu64
           " hist=%016" PRIx64 " wall=%.6f writes=%" PRIuFAST64
           " bytes=%" PRIuFAST64 " write_seconds=%.6f restores=%" PRIuFAST64
           " restored_nodes=%" PRIuFAST64 "\n",r,S->nodes-n0,S->assignments-a0,hist_hash,seconds,
           atomic_load(&snap_writes),atomic_load(&snap_bytes),(double)atomic_load(&snap_us)/1e6,
           atomic_load(&snap_restores),atomic_load(&snap_restored_nodes));
    for(unsigned b=0;b<depth_bin_count;b++) if(depth_profile_job_nodes_local[b])
        printf("%u %" PRIu64 "\n",b,depth_profile_job_nodes_local[b]);
    free(depth_profile_nodes_local);free(depth_profile_time_local);free(depth_profile_job_nodes_local);
    free(local->prune_trail);free(local);jobs_free(&jobs);
    return r==0?0:r==3?130:1;
}
