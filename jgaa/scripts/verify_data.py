#!/usr/bin/env python3
"""Verify archived data and recompute the primary manuscript numbers."""
import ast,csv,re,statistics,subprocess as sp,tempfile,shutil
from collections import defaultdict
from pathlib import Path
r=Path(__file__).resolve().parents[1]
def read(p):
    with p.open(newline='') as f:return list(csv.DictReader(f))
def verifier(p):
    sp.run(['python3',str(r/'solver/verify_moore_output.py'),str(p)],check=True,stdout=sp.DEVNULL)
def output(p):
    s=p.read_text()
    n,a=map(int,re.search(r'^nodes=(\d+) assignments=(\d+)$',s,re.M).groups())
    w=float(re.search(r'Wall time: ([\d.]+)',s)[1])
    return s,n,a,w
lap=r/'data/laptop'
# Regenerate in scratch to avoid modifying the stored measurements.
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'laptop';shutil.copytree(lap,p)
    sp.run(['python3',str(p/'analyze_laptop.py')],check=True)
    for f in ('laptop_runs.csv','laptop_summary.csv'):
        assert read(p/f)==read(lap/f),f
for s in ('verify_frontier.py','verify_summary.py'):
    sp.run(['python3',str(r/'data/k10_completion'/s)],check=True)
sp.run(['python3',str(r/'scripts/verify_k10_parallel.py')],check=True)
sp.run(['python3',str(r/'scripts/verify_partial_extendibility_design.py')],check=True)
bench=r/'data/partial_extendibility_benchmark'
sp.run(['python3',str(bench/'verify_results.py'),*[str(bench/'results'/name) for name in ('V_check2','V_timing','extendibility_L1_check2','extendibility_L1_timing')]],check=True)
human=r/'human_baseline'
graphs=sorted(human.glob('human_k7_*.log'))
assert len(graphs)==5
for p in graphs:verifier(p)
vt=ast.literal_eval((human/'times.txt').read_text().splitlines()[0])
assert len(vt)==5
lt=read(lap/'human_baseline_k7_L1.csv')
assert len(lt)==10 and all((x['reported_verification'],x['n'],x['k'],x['girth'])==('OK','50','7','5') for x in lt)
print('Human K=7 V median:',statistics.median(vt),'(five graph logs independently verified)')
print('Human K=7 L1 median:',statistics.median(float(x['wall_seconds']) for x in lt),'(ten author-reported verification outcomes)')
historic=(human/'simulation_runs.txt').read_text()
assert '12 h 37 min 26 sec: No graph of degree 8 with girth at least 5 exists' in historic
base=12*3600+37*60+26
times={(int(x['k']),int(x['threads'])):float(x['median_off_s']) for x in read(r/'data/dirty_ablation/paired_summary.csv')}
assert times[8,1]==0.0653375
print('Human K=8 historical wall seconds:',base)
print('Final K=8 L1 median wall seconds:',times[8,1])
e=r/'data/human_k8_reproduced'
sp.run(['python3',str(e/'verify_results.py')],check=True)
l1=float(read(e/'L1/times.csv')[0]['wall_seconds'])
assert l1==738.7960327000001
print('Reproduced K=8 L1 solver-wall ratio:',l1/times[8,1])
# Compare the evidence subset to the original V single-CPU CSV.
assert read(e/'final_solver_v_single_cpu.csv')==[x for x in read(r/'data/external_comparison/results.csv') if x['solver']=='specialized' and x['k']=='8']
# Exact source correspondence to human baseline, degree macro aside.
for src in (e/'source').iterdir():
    old=(human/src.name).read_bytes()
    if src.name=='moore_matrix.h':
        old=old.replace(b'#define K 7\r\n',b'#define K 8\r\n')
    assert old==src.read_bytes(),src.name
print('Reproduced human degree-8 source and V final-solver data checked.')
# Table 4.1: V common-driver timing data, including pooled identical defaults.
v=r/'solver/evidence/composed/timing_new'
group=defaultdict(list)
for row in read(v/'timing_table.csv'):
    k=int(row['k'])
    p=v/f"{row['variant']}_k{k}_{row['repeat']}.log"
    s,n,ass,w=output(p)
    assert (n,ass,w)==(int(row['nodes']),int(row['assignments']),float(row['seconds']))
    if k==7:verifier(p)
    else:assert 'EXHAUSTED frontier:' in s and 'No graph found.' in s
    group[row['variant'],k].append(w)
print('V timing-table medians:')
for (variant,k),w in sorted(group.items()):
    print(variant,k,len(w),statistics.median(w))
for k in (7,8,9):
    w=group['sum_to_j',k]+group['final',k]
    print('pooled identical defaults',k,len(w),statistics.median(w))
v=r/'data/v_previous_kernel'
group=defaultdict(list)
for row in read(v/'small_ab.csv'):
    k=int(row['k']);p=v/f"{row['algorithm']}_k{k}_{row['repeat']}.log"
    s,n,ass,w=output(p)
    assert (n,ass,w)==(int(row['nodes']),int(row['assignments']),float(row['wall_s']))
    if k==7:verifier(p)
    else:assert 'EXHAUSTED frontier:' in s and 'No graph found.' in s
    group[row['algorithm'],k].append(w)
for key,w in sorted(group.items()):print('prior V kernel',key,statistics.median(w))
bench=r/'solver/benchmarks'
g=defaultdict(list)
for row in read(bench/'k9_controlled.csv'):
    p=bench/'raw'/row['log'];s,n,ass,w=output(p)
    assert (n,ass,w)==(int(row['nodes']),int(row['assignments']),float(row['wall_seconds']))
    assert 'EXHAUSTED frontier:' in s and 'No graph found.' in s
    g[row['algorithm']].append(w)
ratio=statistics.median(g['legacy'])/statistics.median(g['final'])
print('Controlled K=9 earlier-vs-path-kernel ratio:',ratio)
for row in read(bench/'k9_ablation.csv'):
    s,n,ass,w=output(bench/'raw'/row['log'])
    assert (n,ass,w)==(int(row['nodes']),int(row['assignments']),float(row['wall_seconds']))
    check=re.search(r'Correctness mode: level (\d+)',s)
    if check:assert check[1]==row['check']
    else:assert row['log']=='baseline9.log'  # historical log did not print CHECK
print('All 16 exploratory K=9 ablation rows agree numerically with their raw logs; 15 also report the expected validation level.')
dirty=r/'data/dirty_ablation'
with tempfile.TemporaryDirectory() as d:
    p=Path(d)
    sp.run(['python3',str(dirty/'analyze_dirty_ablation.py'),'--output',str(p)],check=True)
    for f in ('pairs.csv','paired_summary.csv'):
        assert read(p/f)==read(dirty/f),f
print('Primary archived data checks passed.')
