/* Test-only fixed-subtree benchmark. Never writes exhaustion records.
   Uses the production DFS, replay, snapshot and depth histogram routines. */
#include "moore_matrix.c"
int main(int argc,char **argv) {
    if(getenv("MOORE_SNAPSHOT_DIR")) moore_install_pause_handlers();
    if(argc!=4) {fputs("usage: checkpoint_probe TARGET JOB_ID STEPS\n",stderr);return 1;}
    int target=atoi(argv[1]);size_t id=(size_t)strtoull(argv[2],NULL,10);
    moore_ng_initialize();
    JobVec jobs={0};uint64_t pruned=0;
    if(!build_frontier(&jobs,target,&pruned)||id>=jobs.n) abort();
    SolverState *local=calloc(1,sizeof(*local));
    if(!local||!replay_job(local,&jobs.a[id])) abort();
    Job *job=&jobs.a[id];
    uint64_t seed=id+1;
    for(int z=0;z<atoi(argv[3]);++z) {
        if(!replay_job(local,job)||S->trail_size==NUM_VARS) break;
        uint32_t v=select_variable();uint64_t mask=candidate_mask(v);
        JobDecision *d=realloc(job->d,(job->len+1)*sizeof(*d));if(!d)abort();
        job->d=d;int success=0;
        while(mask) {
            seed^=seed<<13;seed^=seed>>7;seed^=seed<<17;
            unsigned n=(unsigned)(seed%pop64(mask));
            uint64_t m=mask;while(n--)m&=m-1;
            unsigned col=ctz64(m);mask&=~(UINT64_C(1)<<col);
            job->d[job->len++]=(JobDecision){v,(uint8_t)col};
            if(replay_job(local,job)){success=1;break;}
            --job->len;
        }
        if(!success)break;
    }
    if(!replay_job(local,job))abort();
    printf("PREFIX id=%zu path=",id);
    for(unsigned n=0;n<job->len;++n)printf("%u:%u,",job->d[n].var,job->d[n].col);
    puts("");fflush(stdout);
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
#if CONFLICT_MODE
    printf("CONFLICT attempted=%" PRIu64 " proved=%" PRIu64 " jumps=%" PRIu64 " frames=%" PRIu64 " learned=%" PRIu64 " hits=%" PRIu64 " units=%" PRIu64 "\n",S->conf_attempt,S->conf_proved,S->conf_jump,S->conf_skipped,S->conf_learned,S->conf_hits,S->conf_units);
#endif
    #if PATH_COVERAGE && COMPOSED_STATS
    printf("COMPOSED eligible=%" PRIu64 " filtered=%" PRIu64 " slots=%" PRIu64 " flushes=%" PRIu64 " noop_hits=%" PRIu64 " slot_hits=%" PRIu64 " cert_hits=%" PRIu64 " cert_made=%" PRIu64 "\n",
           S->comp_pairs,S->comp_filtered,S->comp_slots,S->comp_flushes,S->comp_raw_hits,S->comp_slot_hits,S->comp_cert_hits,S->comp_cert_made);
#endif
    for(unsigned b=0;b<depth_bin_count;b++) if(depth_profile_job_nodes_local[b])
        printf("%u %" PRIu64 "\n",b,depth_profile_job_nodes_local[b]);
    free(depth_profile_nodes_local);free(depth_profile_time_local);free(depth_profile_job_nodes_local);
    free(local->prune_trail);free(local);jobs_free(&jobs);
    return r==0?0:r==3?130:1;
}
