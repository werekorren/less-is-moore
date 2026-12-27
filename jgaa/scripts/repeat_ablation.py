#!/usr/bin/env python3
"""Rebuild preserved K=9 stage snapshots; verify exact frontier paths and repeat in randomized blocks.
Runs are sequential (never competing with another benchmark). Each build has the
same compiler flags, depth sampling and validation level. The only patch exposes
ordered frontier paths on an untimed preflight; timed runs omit that environment flag.
Historical executables are not used; these snapshots are for benchmarking only.
"""
import argparse,csv,hashlib,json,os, pathlib,random,re,statistics,subprocess,time
from pathlib import Path
ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--snapshots',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--repeats',type=int,default=5);ap.add_argument('--cpus',default='0,1,2,3');ap.add_argument('--cc',default='gcc');a=ap.parse_args()
src=a.snapshots.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);(out/'build').mkdir();(out/'raw').mkdir();(out/'manifest').mkdir();(out/'generated').mkdir();(out/'work').mkdir()
base=['-std=c11','-O3','-march=native','-mtune=native','-flto','-fopenmp','-DNDEBUG','-DK=9','-DMOORE_CHECK_LEVEL=1','-DSTATUS_PRINTOUT="1d"','-DDEPTH_BIN_SIZE=0','-DDEPTH_SAMPLE_STRIDE=1','-DSTATUS_DETAIL=0']
p=['-DPATH_COVERAGE=1','-DPATH_MIN_DEGREE=4']; h=p+['-DPATH_PAIRS=1','-DPATH_FULL_HALL=0','-DPATH_ROW_HALL=1'];d=h+['-DPATH_DUAL=1'];b=d+['-DPATH_BRANCHING=1'];f=b+['-DFAST_BLOCK_MATCH=1'];g=f+['-DFAST_DIRTY=1']
stages=[('legacy','00_legacy',[],2920685,11252982),('coverage','01_coverage',p,1282669,4941797),('unique','02_unique',p,383171,1665072),('singleton','03_hall_pairs',p+['-DPATH_PAIRS=0'],365144,1551643),('hall_pairs','03_hall_pairs',p+['-DPATH_PAIRS=1'],355196,1514429),('full_hall','04_fullhall',p+['-DPATH_PAIRS=0','-DPATH_FULL_HALL=1'],349077,1489220),('reference','05_rowhall',h,332507,1376762),('dual','06_dual',d,300316,1061893),('incidence','07_incidence',b,242750,856886),('impact','08_impact',b,125935,464432),('bitset','09_fastmatch',f,125935,464432),('dirty','10_dirty',g,125935,465299)]
needle='const double frontier_seconds = status_wall_now() - frontier_t0;'
patch=r'''
    /* Untimed exact-path preflight: same builder and compile flags as search. */
    const char *check_manifest_path = getenv("ABLATION_MANIFEST");
    if (check_manifest_path) {
        FILE *mf=fopen(check_manifest_path,"w"); if (!mf) abort();
        fprintf(mf,"%zu %llu\n",jobs.n,(unsigned long long)frontier_symmetry_pruned);
        for (size_t mj=0; mj<jobs.n; ++mj) {
            fprintf(mf,"%zu %u",mj,jobs.a[mj].len);
            for (uint32_t md=0;md<jobs.a[mj].len;++md)
                fprintf(mf," %u:%u",jobs.a[mj].d[md].var,(unsigned)jobs.a[mj].d[md].col);
            fputc('\n',mf);
        }
        if (fclose(mf)) abort();
        exit(0);
    }
'''
# Explicit taskset against four available virtual logical CPUs; no parallel trials.
env=os.environ.copy();env.update(OMP_DYNAMIC='false',OMP_PLACES=','.join('{'+cpu+'}' for cpu in a.cpus.split(',')),OMP_PROC_BIND='close',OMP_NUM_THREADS='4',LC_ALL='C');env.pop('ABLATION_MANIFEST',None)
cmd_prefix=['taskset','-c',a.cpus];
metadata={'compiler':subprocess.check_output([a.cc,'--version'],text=True).splitlines()[0],'cpu':next(x for x in Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name')),'affinity':a.cpus,'check':1,'repeats':a.repeats,'seed':20261226,'flags':base,'env':{k:env[k] for k in ['OMP_DYNAMIC','OMP_PLACES','OMP_PROC_BIND','OMP_NUM_THREADS','LC_ALL']},'target':768,'workers':4,'sources':{}}
ref=None
for name,snapshot,flags,n,ass in stages:
 orig=(src/'stages'/f'{snapshot}.c').read_text();assert orig.count(needle)==1,snapshot
 pfile=out/'generated'/f'{name}.c';pfile.write_text(orig.replace(needle,needle+patch))
 binfile=out/'build'/name;cmd=[a.cc,*base,*flags,'-I',str(src),str(src/'main.c'),str(pfile),'-lm','-o',str(binfile)]
 with (out/'build'/f'{name}.log').open('w') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
 metadata['sources'][name]={'snapshot':snapshot,'sha256':hashlib.sha256(orig.encode()).hexdigest(),'flags':flags}
 mf=out/'manifest'/f'{name}.txt'; menv={**env,'ABLATION_MANIFEST':str(mf)}
 with (out/'manifest'/f'{name}.log').open('w') as log:subprocess.run([*cmd_prefix,str(binfile),'4','768'],env=menv,cwd=out/'work',stdout=log,stderr=subprocess.STDOUT,check=True)
 raw=mf.read_bytes();assert raw.splitlines()[0]==b'555 236',(name,raw[:100]);ref=raw if ref is None else ref;assert raw==ref,f'{name}: frontier differs'
 print('built/manifest verified',name,flush=True)
metadata['manifest_sha256']=hashlib.sha256(ref).hexdigest();(out/'metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
fields=['round','order','stage','nodes','assignments','wall_s','process_s','jobs','pruned','check','log']
rows=[];rng=random.Random(20261226)
for i in range(1,a.repeats+1):
 ordered=stages.copy();rng.shuffle(ordered)
 for o,(name,snapshot,flags,n,ass) in enumerate(ordered,1):
  log=out/'raw'/f'{i:02d}_{name}.log';start=time.perf_counter()
  with log.open('w') as dest:subprocess.run([*cmd_prefix,str(out/'build'/name),'4','768'],cwd=out/'work',env=env,stdout=dest,stderr=subprocess.STDOUT,check=True,timeout=200)
  elapsed=time.perf_counter()-start;s=log.read_text();m=re.search(r'^nodes=(\d+) assignments=(\d+)$',s,re.M);assert m and tuple(map(int,m.groups()))==(n,ass),(name,m.groups() if m else None,n,ass);w=float(re.search(r'^Wall time: ([0-9.]+) seconds',s,re.M)[1]);assert 'No graph found.' in s and 'Correctness mode: level 1' in s,(name,s[-500:]); assert re.search(r'4 thread\(s\), 555 adaptive MRV jobs, frontier symmetry-pruned=236',s),name
  # Historical per-thread job counts omit replay contradictions; final status counts them.
  assert 'jobs(done/run/queued)=555/0/0' in s or re.search(r'jobs=555/555',s),name
  work=re.findall(r'^\s*T\d+ jobs=\s*\d+ nodes=\s*(\d+) assignments=\s*(\d+)',s,re.M);assert len(work)==4 and tuple(map(sum,zip(*(tuple(map(int,x)) for x in work))))==(n,ass),(name,work)
  rows.append(dict(zip(fields,[i,o,name,n,ass,w,elapsed,555,236,1,str(log.relative_to(out))])))
  with (out/'trials.csv').open('w',newline='') as dest:wr=csv.DictWriter(dest,fieldnames=fields);wr.writeheader();wr.writerows(rows)
  print(f'round {i}/{a.repeats} {name:12s} {w:9.6f}s, {n:,} nodes',flush=True)
with (out/'summary.csv').open('w',newline='') as dest:
 wr=csv.writer(dest);wr.writerow(['stage','repeats','nodes','assignments','median_wall_s','sample_sd_s','minimum_s','maximum_s'])
 for name,_,_,n,ass in stages:
  vals=[r['wall_s'] for r in rows if r['stage']==name]; assert len(vals)==a.repeats;wr.writerow([name,len(vals),n,ass,statistics.median(vals),statistics.stdev(vals) if len(vals)>1 else 0,min(vals),max(vals)])
print('All trials reproduced exact counts and canonical ordered manifest.',flush=True)
