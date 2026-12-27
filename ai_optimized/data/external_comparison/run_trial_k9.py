#!/usr/bin/env python3
"""Measure total process elapsed time, preserving output on timeout."""
import sys, subprocess, pathlib, os, time, json
d=pathlib.Path(__file__).resolve().parent
k,backend,run=sys.argv[1:4]; limit=int(sys.argv[4]) if len(sys.argv)>4 else 60
out=d/'logs'/f'{backend}_k{k}_{run}'; out.parent.mkdir(exist_ok=True)
env=dict(os.environ,PYTHONPATH=str(d/'deps')+os.pathsep+os.environ.get('PYTHONPATH',''),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
cmd=[sys.executable,str(d/'benchmark.py'),k,backend,'--seconds',str(max(1,limit-1)),'--matrix',str(out)+'.matrix']
t=time.perf_counter()
with open(str(out)+'.jsonl','w') as f,open(str(out)+'.err','w') as e:
    proc=subprocess.Popen(cmd,stdout=f,stderr=e,env=env,cwd=d)
    try: rc=proc.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        proc.kill();proc.wait();rc=124
wall=time.perf_counter()-t
pathlib.Path(str(out)+'.exit').write_text(str(rc)+'\n')
pathlib.Path(str(out)+'.time').write_text(f'real {wall:.6f}\n')
if pathlib.Path(str(out)+'.matrix').exists():
    result=subprocess.run([sys.executable,str(d/'verify_moore_output.py'),str(out)+'.matrix'],capture_output=True,text=True,check=True)
    pathlib.Path(str(out)+'.verify').write_text(result.stdout)
print(backend,'k='+k,'run='+run,'rc='+str(rc),flush=True)
print(pathlib.Path(str(out)+'.jsonl').read_text(),end='',flush=True)
print(f'process elapsed {wall:.6f}',flush=True)
