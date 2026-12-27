#!/usr/bin/env python3
"""Repeat the 20-pair, nine-configuration laptop dirty-check experiment."""
import argparse,csv,hashlib,os,re,statistics,subprocess as sp,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path,required=True)
ap.add_argument('--source',type=Path,default=root/'versions/next_round_dirty2')
ap.add_argument('--repeats',type=int,default=20,help='even count; use 20 for the archived-analysis protocol')
a=ap.parse_args()
if a.repeats<2 or a.repeats%2:ap.error('repetitions must be positive and even')
src=a.source.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
bin_dir=out/'bin';bin_dir.mkdir();scratch=out/'scratch';scratch.mkdir()
env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
env['OMP_DYNAMIC']='false';env['OMP_PLACES']='cores';env['OMP_PROC_BIND']='close'
def run(cmd,log,cwd):
    p=sp.run(cmd,cwd=cwd,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,check=True)
    (out/log).write_text(p.stdout)
    return p.stdout
try:
    run(['lscpu'],'hardware.txt',src)
except (OSError,sp.CalledProcessError) as e:
    import platform
    (out/'hardware.txt').write_text(f'lscpu unavailable: {e}\n{platform.platform()}\nLogical CPUs: {os.cpu_count()}\n')
run(['gcc','--version'],'compiler.txt',src)
(out/'source_sha256.txt').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in sorted(src.iterdir()) if p.is_file() and (p.suffix in ('.c','.h','.inc') or p.name=='Makefile')))
bins={}
for k in (7,8,9):
    for mode in (0,2):
        tag=f'k{k}_dirty{mode}'
        b=bin_dir/f'moore_{tag}';bins[k,mode]=b
        run(['make','CC=gcc',f'K={k}','CHECK=1','ALGO=optimized','STATUS_PRINTOUT=30sec','DEPTH_SAMPLE_STRIDE=1',f'OUT={b}',f'EXTRA=-DSUMJ_DIRTY={mode}'],f'build_{tag}.log',src)
        (out/f'{tag}.build-flags').write_bytes(Path(str(b)+'.build-flags').read_bytes())
fields=['k','threads','requested_jobs','repeat','dirty','wall_seconds','actual_jobs','nodes','assignments']
summary=[]
with (out/'results.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(fields)
    for k in (7,8,9):
        for t in (1,6,12):
            times={0:[],2:[]};changes=[]
            for rep in range(1,a.repeats+1):
                vals={}
                for m in ((0,2) if rep%2 else (2,0)):
                    name=f'k{k}_t{t}_r{rep:02d}_dirty{m}.log'
                    s=run([str(bins[k,m]),str(t),str(128*t)],name,scratch)
                    assert f'Sum-to-J: dirty={m} ' in s and 'Correctness mode: level 1' in s
                    if k==7:
                        assert 'Found graph.' in s
                        sp.run(['python3',str(root/'solver/verify_moore_output.py'),str(out/name)],check=True,stdout=sp.DEVNULL)
                    else:assert 'EXHAUSTED frontier:' in s and 'No graph found.' in s
                    n,ass=map(int,re.search(r'^nodes=(\d+) assignments=(\d+)$',s,re.M).groups())
                    jobs=int(re.search(r'(\d+) adaptive MRV jobs',s)[1])
                    elapsed=float(re.search(r'Wall time: ([\d.]+)',s)[1])
                    vals[m]=(elapsed,jobs,n,ass);times[m].append(elapsed)
                    w.writerow([k,t,128*t,rep,m,elapsed,jobs,n,ass]);f.flush()
                if k!=7:assert vals[0][1:]==vals[2][1:],(k,t,rep,vals)
                changes.append(100*(vals[2][0]/vals[0][0]-1))
                print(k,t,rep,vals[0][0],vals[2][0],f'{changes[-1]:+.2f}%',flush=True)
            row=dict(k=k,threads=t,requested_jobs=128*t,pairs=a.repeats,
                median_off_s=statistics.median(times[0]),median_on_s=statistics.median(times[2]),
                paired_change_pct=statistics.median(changes),dirty_wins=sum(d<0 for d in changes))
            summary.append(row);print(row,flush=True)
with (out/'summary.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=summary[0]);w.writeheader();w.writerows(summary)
archive=out.with_suffix('.zip')
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(out.iterdir()):
        if p.is_file():z.write(p,f'{out.name}/{p.name}')
print('Results archive:',archive)
