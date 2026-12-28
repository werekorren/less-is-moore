#!/usr/bin/env python3
"""Single-core Moore-structure decision benchmark. No arithmetic degree shortcut."""
import argparse, csv, json, os, pathlib, re, resource, signal, subprocess, sys, time
from itertools import combinations
BASE=pathlib.Path(__file__).resolve().parent
def read_g6(path):
    out=[]
    for line in path.read_bytes().splitlines():
        if line.startswith(b'>>graph6<<'): line=line[10:]
        if not line: continue
        v=[x-63 for x in line]
        if not all(0<=x<64 for x in v): raise ValueError('invalid graph6 characters')
        if v[0]<63: n=v[0]; start=1
        elif v[1]<63: n=(v[1]<<12)|(v[2]<<6)|v[3];start=4
        else: raise ValueError('unsupported graph6 long header')
        m=n*(n-1)//2
        if len(v)-start!=(m+5)//6: raise ValueError('wrong graph6 size')
        bits=[(b>>i)&1 for b in v[start:] for i in range(5,-1,-1)]
        if any(bits[m:]): raise ValueError('nonzero padding bits')
        adj=[0]*n
        h=0
        for j in range(1,n):
            for i in range(j):
                if bits[h]:
                    adj[i]|=1<<j;adj[j]|=1<<i
                h+=1
        out.append(adj)
    return out
def popcount(value):
    # Python 3.9 compatibility (int.bit_count was added in 3.10).
    return value.bit_count() if hasattr(value, "bit_count") else bin(value).count("1")
def verify_moore(adj,k):
    n=k*k+1
    assert len(adj)==n
    for i,a in enumerate(adj):
        assert popcount(a)==k and not (a>>i)&1
        for j in range(n):
            assert (a>>j)&1==(adj[j]>>i)&1
    for i,j in combinations(range(n),2):
        assert (((adj[i]>>j)&1)+popcount(adj[i]&adj[j]))==1,(i,j)
    # independent all-pairs BFS check of graph diameter and degree
    for root in range(n):
        reach=adj[root]|(1<<root)
        for j in range(n):
            if (adj[root]>>j)&1: reach|=adj[j]
        assert reach==(1<<n)-1
    return n*k//2
def write_matrix(adj,p):
    p.write_text('matrix([\n'+',\n'.join(str([(a>>i)&1 for i in range(len(adj))]) for a in adj)+'\n])\n')
def main():
    a=argparse.ArgumentParser()
    a.add_argument('solver',choices=['girthDiamGen','MooreSearch'])
    a.add_argument('k',type=int)
    a.add_argument('run')
    a.add_argument('--seconds',type=float,default=600)
    a.add_argument('--cpu',type=int,required=True)
    a.add_argument('--protocol',required=True)
    a.add_argument('--level1',type=int,default=7)
    a.add_argument('--level2',type=int,default=3)
    a.add_argument('--partial',type=int,default=999999)
    a.add_argument('--memory-mib',type=int,default=2304)
    args=a.parse_args()
    k=args.k;n=k*k+1
    os.sched_setaffinity(0,{args.cpu})
    assert os.sched_getaffinity(0)=={args.cpu}
    name=f'{args.solver}_k{k}_{args.run}'
    out=BASE/'logs'/name
    if out.with_suffix('.json').exists(): raise FileExistsError(out)
    env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_') and not k.startswith('OMP_')}
    env.update(OMP_NUM_THREADS='1',OMP_DYNAMIC='false',OMP_PROC_BIND='false')
    if args.solver=='girthDiamGen':
        bits=64 if n<=62 else 128
        cmd=[str(BASE/'upstream'/f'girthDiamGen{bits}'),f'-n{n}',f'-k{k}','-g5','-d2','-s','-v',f'-l{args.level1}',f'-L{args.level2}',f'-P{args.partial}']
        cwd=BASE/'upstream'; stdout=out.with_suffix('.g6')
    else:
        cmd=[str(BASE/'specialized'/f'moore_k{k}'),'1','128']
        cwd=BASE/'specialized';stdout=out.with_suffix('.log')
    stderr=out.with_suffix('.err')
    if args.memory_mib:
        b=args.memory_mib*1024**2
        resource.setrlimit(resource.RLIMIT_AS,(b,b))
    # Block on waitpid, not Python's timeout polling (which quantizes short trials).
    # SIGALRM enforces precisely the same whole-process deadline for both solvers.
    # Timing includes program setup, search and output. Verification is separate.
    with stdout.open('wb') as f, stderr.open('wb') as e:
        t=time.perf_counter()
        proc=subprocess.Popen(cmd,cwd=cwd,env=env,stdout=f,stderr=e)
        timeout=False
        def stop_at_deadline(signum,frame):
            nonlocal timeout
            if proc.poll() is None:
                timeout=True
                proc.kill()
        signal.signal(signal.SIGALRM,stop_at_deadline)
        signal.setitimer(signal.ITIMER_REAL,max(1e-6,args.seconds-(time.perf_counter()-t)))
        try:
            rc=proc.wait()
        finally:
            signal.setitimer(signal.ITIMER_REAL,0)
        elapsed=time.perf_counter()-t
    child=resource.getrusage(resource.RUSAGE_CHILDREN)
    rec=dict(solver=args.solver,k=k,n=n,run=args.run,protocol=args.protocol,cpu=args.cpu,
             limit_seconds=args.seconds,command=[str(pathlib.Path(cmd[0]).relative_to(BASE))]+cmd[1:],
             memory_limit_mib=args.memory_mib,timer='blocking_wait_with_SIGALRM',process_wall=elapsed,cpu_user=child.ru_utime,
             cpu_system=child.ru_stime,peak_rss_kib=child.ru_maxrss,
             exit_code=124 if timeout else rc,completed=False,result='TIMEOUT' if timeout else 'ERROR')
    e=stderr.read_text(errors='replace')
    if args.solver=='girthDiamGen':
        graphs=read_g6(stdout)
        for j,adj in enumerate(graphs):
            edges=verify_moore(adj,k)
            write_matrix(adj,out.with_suffix(f'.{j+1}.matrix'))
        rec['graphs']=len(graphs);rec['verified']=bool(graphs)
        match=re.search(r'Number of \d+-regular graphs found with \d+ vertices, girth at least \d+, diameter at least \d+: (\d+)',e)
        visited=re.search(r'Number of graphs visited with \d+ vertices: (\d+)',e)
        rec['visited']=int(visited[1]) if visited else None
        if timeout and graphs: rec['result']='WITNESS_BEFORE_TIMEOUT'
        if not timeout and rc==0 and match and 'Search ended successfully' in e:
            assert int(match[1])==len(graphs)
            assert len(graphs)<=1
            rec['result']='SAT' if graphs else 'EXHAUSTED'
            rec['completed']=True
            c=re.search(r'Time spent: ([0-9.]+) s',e)
            rec['program_cpu_seconds']=float(c[1]) if c else None
        if graphs: out.with_suffix('.verify').write_text(f'PASS {len(graphs)} graph(s), n={n}, k={k}, edges={edges}, unique paths and diameter two\n')
    else:
        log=stdout.read_text(errors='replace')+'\n'+e
        rec['verified']=False
        internal=re.search(r'Wall time: ([0-9.]+) seconds',log)
        rec['model_search_wall']=float(internal[1]) if internal else None
        if not timeout and rc==0:
            assert 'Correctness mode: level 1' in log
            assert ('Sum-to-J: dirty=0' if k<10 else 'Sum-to-J: dirty=') in log
            if 'Found graph.' in log:
                # The archived independent verifier reads the matrix printed by MooreSearch.
                ver=subprocess.run([sys.executable,str(BASE/'specialized'/'verify_moore_output.py'),str(stdout)],capture_output=True,text=True,check=True)
                out.with_suffix('.verify').write_text(ver.stdout)
                rec.update(completed=True,result='SAT',verified=True,graphs=1)
            elif 'No graph found.' in log:
                f=re.search(r'EXHAUSTED frontier: (\d+)/(\d+) jobs',log)
                assert f and f[1]==f[2]
                counts=re.search(r'^nodes=(\d+) assignments=(\d+)$',log,re.M)
                assert counts
                rec.update(completed=True,result='EXHAUSTED',graphs=0,jobs=int(f[1]),nodes=int(counts[1]),assignments=int(counts[2]))
                if k==8: assert (rec['jobs'],rec['nodes'],rec['assignments'])==(88,588,1557)
                if k==9: assert (rec['jobs'],rec['nodes'],rec['assignments'])==(117,170707,631790)
        if timeout and 'Found graph.' in log:
            rec['result']='WITNESS_BEFORE_TIMEOUT'
    rec['completion_wall']=elapsed if rec['completed'] else None
    out.with_suffix('.json').write_text(json.dumps(rec,indent=2)+'\n')
    print(json.dumps(rec),flush=True)
if __name__=='__main__':main()
