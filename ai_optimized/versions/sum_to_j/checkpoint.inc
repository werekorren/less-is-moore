/* Included after Job definitions. Linux/POSIX durable per-job completion
   records. The Python wrapper locks the run and pins binary+manifest SHA256. */
static void io_fatal(const char *what) {
    perror(what); abort();
}
static void write_job_path(FILE *f,size_t id,const Job *job) {
    fprintf(f,"%zu %u",id,job->len);
    for(uint32_t n=0;n<job->len;++n)
        fprintf(f," %u:%u",job->d[n].var,job->d[n].col);
    fputc('\n',f);
}
static void write_manifest(const char *path,const JobVec *jobs,int target,uint64_t pruned) {
    FILE *f=fopen(path,"w");if(!f) io_fatal("manifest");
    fprintf(f,"K=%d target=%d jobs=%zu symmetry_pruned=%" PRIu64 "\n",K,target,jobs->n,pruned);
    for(size_t j=0;j<jobs->n;++j) write_job_path(f,j,&jobs->a[j]);
    if(ferror(f) || fflush(f) || sync_fd_retry(fileno(f)) || fclose(f)) io_fatal("manifest write");
}
static void record_path(char *path,size_t cap,const char *dir,size_t id,int tmp) {
    int n=tmp?snprintf(path,cap,"%s/%08zu.tmp.%ld",dir,id,(long)getpid()):
              snprintf(path,cap,"%s/%08zu.done",dir,id);
    if(n<0 || (size_t)n>=cap) {fputs("checkpoint path too long\n",stderr);abort();}
}
static void checkpoint_done(const char *dir,size_t id,const Job *job,
                            uint64_t nodes,uint64_t assign,double seconds,
                            const uint64_t *hist) {
    if(!dir) return;
    char path[4096],tmp[4096];
    record_path(path,sizeof(path),dir,id,0); record_path(tmp,sizeof(tmp),dir,id,1);
    FILE *f=fopen(tmp,"w"); if(!f) io_fatal("checkpoint create");
    unsigned nb=hist?depth_bin_count:0;
    fprintf(f,"MOORE_DONE_V1 %" PRIu64 " %" PRIu64 " %.9f %u\n",nodes,assign,seconds,nb);
    write_job_path(f,id,job);
    for(unsigned b=0;b<nb;++b) if(hist[b]) fprintf(f,"%u %" PRIu64 "\n",b,hist[b]);
    fputs("END\n",f);
    if(ferror(f)||fflush(f)||sync_fd_retry(fileno(f))||fclose(f)) io_fatal("checkpoint write");
    if(rename(tmp,path)) io_fatal("checkpoint rename");
    int fd=open(dir,O_RDONLY);
    if(fd<0||sync_fd_retry(fd)||close(fd)) io_fatal("checkpoint directory sync");
}
/* No completion is silently ignored if a record exists but is malformed. */
static int checkpoint_read(const char *dir,size_t id,const Job *job,
                           uint64_t *nodes,uint64_t *assign,double *seconds) {
    if(!dir) return 0;
    char path[4096];record_path(path,sizeof(path),dir,id,0);
    FILE *f=fopen(path,"r");
    if(!f) {if(errno==ENOENT) return 0;io_fatal("checkpoint read");}
    char magic[32];unsigned nb;size_t rid;unsigned len;
    if(fscanf(f,"%31s %" SCNu64 " %" SCNu64 " %lf %u",magic,nodes,assign,seconds,&nb)!=5 ||
       strcmp(magic,"MOORE_DONE_V1") || !isfinite(*seconds) || *seconds<0 ||
       (nb && nb!=depth_bin_count) ||
       fscanf(f,"%zu %u",&rid,&len)!=2 || rid!=id || len!=job->len) goto invalid;
    for(uint32_t n=0;n<job->len;++n) {
        unsigned v,c;
        if(fscanf(f,"%u:%u",&v,&c)!=2 || v!=job->d[n].var || c!=job->d[n].col) goto invalid;
    }
    uint64_t sum=0;unsigned prev=0;int first=1;
    for(;;) {
        char word[32];if(fscanf(f,"%31s",word)!=1) goto invalid;
        if(!strcmp(word,"END")) break;
        char *end;unsigned long b=strtoul(word,&end,10);uint64_t count;
        if(*end || b>=nb || (!first && b<=prev) || fscanf(f,"%" SCNu64,&count)!=1 ||
           !count || count>*nodes-sum) goto invalid;
        first=0;prev=(unsigned)b;sum+=count;
        if(depth_profile_nodes_all) {
            depth_profile_nodes_all[b]+=count;
            depth_profile_time_all[b]+=*nodes?*seconds*(double)count/(double)*nodes:0;
        }
    }
    if((nb && sum!=*nodes) || fscanf(f,"%31s",magic)!=EOF || ferror(f)) goto invalid;
    fclose(f);return 1;
invalid:
    fprintf(stderr,"ERROR: invalid completion record %s\n",path);fclose(f);abort();
}
