#!/usr/bin/env python3
"""Build a copy of the original baseline and time complete process invocations."""
import argparse, csv, re, shutil, statistics, subprocess, time
from pathlib import Path
src = Path(__file__).resolve().parent
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output', type=Path, required=True)
ap.add_argument('--k', type=int, choices=(7,8,9,10), default=7)
ap.add_argument('--repeats', type=int, default=10)
ap.add_argument('--profile', choices=('L','V'), default='L')
ap.add_argument('--allow-long', action='store_true')
a = ap.parse_args()
if a.k != 7 and not a.allow_long:
    ap.error('K>=8 may take hours or longer: explicitly use --allow-long')
if a.repeats < 1:
    ap.error('repeats must be positive')
out = a.output.resolve()
out.mkdir(parents=True, exist_ok=False)
for f in src.iterdir():
    if f.suffix in ('.c','.h'):
        shutil.copyfile(f,out/f.name)
h = out/'moore_matrix.h'
header = h.read_bytes()
new_header,n = re.subn(rb'(?m)^#define K 7\b',f'#define K {a.k}'.encode(),header)
assert n == 1
if a.k != 7:
    h.write_bytes(new_header)
flags = ['gcc','-O3','-march=native','-I.']
if a.profile == 'V':
    flags += ['-mtune=native','-flto','-std=c11']
flags += ['main.c','moore_matrix.c','-o',f'human_k{a.k}']
(out/'build-flags.txt').write_text(' '.join(flags)+'\n')
subprocess.run(flags,cwd=out,check=True)
rows=[]
for i in range(1,a.repeats+1):
    log=out/f'run_{i:02d}.log'
    with log.open('w') as f:
        start=time.perf_counter()
        subprocess.run([str(out/f'human_k{a.k}')],cwd=out,stdout=f,stderr=subprocess.STDOUT,check=True)
        elapsed=time.perf_counter()-start
    s=log.read_text()
    if 'Found graph of degree' in s:
        subprocess.run(['python3',str(src.parent/'solver/verify_moore_output.py'),str(log)],check=True)
        result='verified_graph'
    else:
        assert f'No graph of degree {a.k} with girth at least 5 exists' in s
        result='exhausted'
    rows.append((i,a.k,elapsed,result))
    with (out/'times.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(('run','k','wall_seconds','result'));w.writerows(rows)
    print(f'Run {i:2d}: {elapsed:.6f} seconds; {result}',flush=True)
times=[r[2] for r in rows]
print(f'Minimum: {min(times):.6f} s; median: {statistics.median(times):.6f} s; max: {max(times):.6f} s')
