#!/usr/bin/env python3
"""Five paired complete K=9 runs at 3072 requested jobs using archived binaries."""
from pathlib import Path
import os,subprocess,re,csv,statistics,sys
out=Path(__file__).resolve().parent
if len(sys.argv)!=3: raise SystemExit('usage: run_3072.py REF_K9 NEW_K9')
bins=dict(zip(('ref','new'),map(lambda p:Path(p).resolve(),sys.argv[1:])))
env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
env.update(OMP_DYNAMIC='false',OMP_PLACES='cores',OMP_PROC_BIND='close')
rows=[]
for rep in range(5):
 for tag in (('ref','new') if rep%2==0 else ('new','ref')):
  log=out/f'k9_{tag}_{rep}.log'
  assert not log.exists(), f'Will not overwrite {log.name}'
  print(f'Beginning pair {rep+1}/5, {tag}',flush=True)
  with log.open('w') as f:
   proc=subprocess.run([str(bins[tag]),'4','3072'],cwd=out,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=300)
  proc.check_returncode()
  s=log.read_text()
  assert 'Correctness mode: level 1' in s and 'No graph found.' in s and 'Requested balanced frontier: 3072 jobs' in s
  n,m=map(int,re.search(r'EXHAUSTED frontier: (\d+)/(\d+) jobs',s).groups())
  assert n==m
  nodes,assign=map(int,re.search(r'^nodes=(\d+) assignments=(\d+)',s,re.M).groups())
  wall=float(re.search(r'Wall time: ([0-9.]+) seconds',s)[1])
  frontier=float(re.search(r'frontier-build=([0-9.]+)s',s)[1])
  removed=int(re.search(r'DEEP_SYM .*?removed=(\d+)',s)[1]) if tag=='new' else 0
  row={'repeat':rep,'side':tag,'k':9,'threads':4,'requested_jobs':3072,'actual_jobs':m,'removed':removed,'nodes':nodes,'assignments':assign,'frontier_build_s':frontier,'wall_s':wall}
  rows.append(row)
  with (out/'results.csv').open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=row.keys());w.writeheader();w.writerows(rows)
  print(row,flush=True)
for tag in bins:
 rs=[r for r in rows if r['side']==tag]
 assert len(rs)==5 and len({(r['actual_jobs'],r['nodes'],r['assignments']) for r in rs})==1
 print(tag,'median wall',statistics.median(r['wall_s'] for r in rs),flush=True)
