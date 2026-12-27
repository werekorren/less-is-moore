#!/usr/bin/env python3
"""Check all outcomes and compute medians of both timing boundaries.

K=9 screens are individually pinned on distinct logical cores. Censored
runs have no primary completion time. Only completed outcomes enter medians.
"""
import csv, json, pathlib, re, statistics
D=pathlib.Path(__file__).resolve().parent
SOLVERS=('specialized','cp-int','cp-bool','cadical195','kissat','genreg')
CPUS=dict(zip(('cp-int','cp-bool','cadical195','kissat','genreg'),range(1,6)))
COUNTS={8:(88,588,1557),9:(117,170707,631790)}
rows=[]
DEGREES=(7,8,9) if (D/'logs/specialized_k9_parallel1.log').exists() else (7,8)
for s in SOLVERS:
    for k in DEGREES:
        if k==9:
            # r1 for external screening; two five-run C batches.
            runs=list(range(1,6))+[f'parallel{i}' for i in range(1,6)] if s=='specialized' else range(1,6) if s in ('cp-int','cp-bool','cadical195') else range(1,6) if s=='kissat' else range(1,2)
        else: runs=[1, 'long600'] if s=='genreg' and k==8 and (D/'logs/genreg_k8_long600.time').exists() else range(1,2 if s=='genreg' and k==8 else 6)
        for r in runs:
            tag=f'r{r}' if isinstance(r,int) else r
            p=D/'logs'/f'{s}_k{k}_{tag}'
            read=lambda ext:pathlib.Path(str(p)+ext).read_text()
            process=float(read('.time').split()[1])
            verified=(k==7 and read('.verify').strip()=='OK: n=50, degree=7, girth=5')
            if k==7: assert verified
            setup=solve=''
            if s=='specialized':
                log=read('.log'); wall=float(re.search(r'Wall time: ([0-9.]+) seconds',log)[1])
                assert 'Correctness mode: level 1' in log and 'Sum-to-J: dirty=0' in log
                if k>=8:
                    jobs,nodes,assign=COUNTS[k]
                    assert f'EXHAUSTED frontier: {jobs}/{jobs} jobs' in log and f'nodes={nodes} assignments={assign}' in log and 'No graph found.' in log
                result='SAT' if k==7 else 'UNSAT'
            elif s=='genreg':
                rc=int(read('.exit')); wall=process
                if k==7: assert rc==0 and '1 Graphen erzeugt.' in read('.err');result='SAT+enumerated'
                elif rc==124:
                    assert 'Graph 1:' not in read('.log');result='TIMEOUT';wall=''
                else: assert rc==0 and '0 Graphen erzeugt.' in read('.err');result='UNSAT'
            else:
                rc=int(read('.exit')); records=[json.loads(line) for line in read('.jsonl').splitlines()]
                assert records and records[0]['event']=='model' and records[0]['k']==k
                if k==9 and s=='kissat':
                    assert records[0]['vars']==10976 and records[0]['clauses']==149639 and records[0]['version']=='1.9.dev27'
                setup=records[0]['setup']
                if rc==124:
                    assert k==9 and len(records)==1 and process>=599
                    result='TIMEOUT';wall=''
                else:
                    assert rc==0 and len(records)==2
                    rec=records[1]; result=rec['result']; wall=rec['wall']; setup=rec['setup'];solve=rec['solve']
                    if result=='UNKNOWN':
                        assert k==9 and s.startswith('cp-') and solve>=598
                        result='TIMEOUT';wall=''
                    else: assert result==('SAT' if k==7 else 'UNSAT'),rec
            protocol='parallel-screen' if k==9 and (s!='specialized' or isinstance(r,str)) else 'isolated'
            cpu=CPUS.get(s,0) if protocol=='parallel-screen' else 0
            if k==9 and s=='kissat' and r in (3,4,5): cpu={3:4,4:6,5:8}[r]
            limit=600 if (k==9 and s!='specialized') or (s=='genreg' and k==8 and r=='long600') else 60 if k<9 and s!='specialized' else ''
            rows.append((s,k,r,result,wall,process,setup,solve,verified,protocol,cpu,limit))
with (D/'results.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(('solver','k','run','result','model_search_wall','process_wall','setup','solve','verified_graph','protocol','cpu','limit_seconds'));w.writerows(rows)
for s in SOLVERS:
    for k in DEGREES:
        for protocol in ('isolated','parallel-screen'):
            rs=[r for r in rows if r[:2]==(s,k) and r[9]==protocol]
            if rs:
                w=[r[4] for r in rs if r[4]!=''];p=[r[5] for r in rs]
                core=f'{statistics.median(w):.6f} [{min(w):.6f},{max(w):.6f}]' if w else 'censored'
                if not w:
                    elapsed=', '.join(f'{r[5]:.6f} (cap {r[11]} s)' for r in rs)
                    print(f'{s:13} k={k} n={len(rs)} {protocol:15} TIMEOUT        core=censored elapsed={elapsed}')
                else:
                    print(f'{s:13} k={k} n={len(rs)} {protocol:15} {rs[0][3]:14} core={core} process={statistics.median(p):.6f} [{min(p):.6f},{max(p):.6f}]')
