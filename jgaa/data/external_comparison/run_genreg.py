#!/usr/bin/env python3
"""Measure public GenReg binary, extracting and independently checking any graph."""
import pathlib, subprocess, sys, os, time, re
d=pathlib.Path(__file__).resolve().parent
k,run=int(sys.argv[1]),sys.argv[2]; seconds=float(sys.argv[3]) if len(sys.argv)>3 else 60
out=d/'logs'/f'genreg_k{k}_{run}'; n=k*k+1
cmd=[str(d/'GenReg'),str(n),str(k),'5','-a','stdout']
t=time.perf_counter()
with open(str(out)+'.log','w') as f,open(str(out)+'.err','w') as e:
    proc=subprocess.Popen(cmd,cwd=d,stdout=f,stderr=e)
    try: rc=proc.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        proc.kill();proc.wait();rc=124
wall=time.perf_counter()-t
log=pathlib.Path(str(out)+'.log').read_text(); err=pathlib.Path(str(out)+'.err').read_text()
if 'Graph 1:' in log:
    sample=log.split('Graph 1:',1)[1].split('Taillenweite:',1)[0]
    A=[[0]*n for _ in range(n)]
    for line in sample.splitlines():
        if not line.strip(): continue
        i,nb=line.split(':'); i=int(i)-1
        for j in map(int,nb.split()): A[i][j-1]=1
    matrix=pathlib.Path(str(out)+'.matrix')
    matrix.write_text('matrix([\n'+',\n'.join(str(r) for r in A)+'\n])\n')
    result=subprocess.run([sys.executable,str(d/'verify_moore_output.py'),str(matrix)],capture_output=True,text=True,check=True)
    pathlib.Path(str(out)+'.verify').write_text(result.stdout)
pathlib.Path(str(out)+'.exit').write_text(str(rc)+'\n')
pathlib.Path(str(out)+'.time').write_text(f'real {wall:.6f}\n')
print(f'GenReg k={k} run={run} rc={rc} process={wall:.6f} graph={"Graph 1:" in log}',flush=True)
print(err,flush=True)
if rc==0: assert re.search(r'\d+ Graphen erzeugt\.',err)
