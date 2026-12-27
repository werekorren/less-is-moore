import sys
p=sys.argv[1]
s=open(p).read()
# Only for experiment; final uses verified job manifest & checkpoint.
marker='    const double frontier_seconds = status_wall_now() - frontier_t0;'
insert='''    const char *job_text=getenv("MOORE_JOB_INDEX");
    if(job_text) {
        size_t id=(size_t)strtoul(job_text,NULL,10);
        if(id>=jobs.n) abort();
        Job chosen=jobs.a[id];
        jobs.a[id].d=NULL;
        jobs_free(&jobs);
        if(!jobs_push(&jobs,chosen.d,chosen.len)) abort();
        free(chosen.d);
        int steps=getenv("MOORE_PROBE_STEPS")?atoi(getenv("MOORE_PROBE_STEPS")):0;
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
        fputc('\\n',stderr);
        free(tmp->prune_trail);free(tmp);
    }
'''
assert marker in s
s=s.replace(marker,insert+marker)
open(p,'w').write(s)
