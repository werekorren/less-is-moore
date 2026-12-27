#!/usr/bin/env python3
"""Verify the degree-8 baseline timing records and milestone correspondence."""
from pathlib import Path
import csv,re,statistics,hashlib
p=Path(__file__).resolve().parent
pattern=r'iteration\s+(\d+), state depth max =\s+[\d.]+% = (\d+) \(of 196\)'
def parse(log):
    s=log.read_text()
    assert s.count('No graph of degree 8 with girth at least 5 exists')==2
    assert 'Searching for a graph of degree 8 with girth at least 5' in s
    return [tuple(map(int,m.groups())) for m in re.finditer(pattern,s)]
def timing(path):
    d=list(csv.DictReader(path.open()))
    assert len(d)==1 and d[0]['k']=='8' and d[0]['result']=='exhausted'
    return float(d[0]['wall_seconds'])
v=parse(p/'V/run_01.log'); l=parse(p/'L1/run_01.log')
assert len(v)==len(l)==74 and v==l
assert v[-1]==(15317859,129)
hist=[tuple(map(int,m.groups())) for m in re.finditer(pattern,(p/'historical_k8.log').read_text())]
assert hist==v
t_v=timing(p/'V/times.csv'); t_l=timing(p/'L1/times.csv')
rows=list(csv.DictReader((p/'final_solver_v_single_cpu.csv').open()))
assert len(rows)==5 and all(x['k']=='8' and x['result']=='UNSAT' for x in rows)
med=statistics.median(float(x['process_wall']) for x in rows)
solver=statistics.median(float(x['model_search_wall']) for x in rows)
print(f'V baseline: {t_v:.9f} s (one complete process run)')
print(f'L1 baseline: {t_l:.9f} s')
print(f'All {len(v)} maximum-depth milestones coincide with L1 and historical logs; last {v[-1]}')
print(f'V single-CPU solver process median: {med:.6f} s; internal wall median {solver:.6f} s')
print(f'V process-to-process speedup: {t_v/med:.4f}x')
print(f'V/L1 baseline times: {t_l/t_v:.4f}x L1/V')
