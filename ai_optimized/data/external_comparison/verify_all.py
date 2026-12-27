#!/usr/bin/env python3
"""Recheck every positive graph artifact and outcome summary from raw logs."""
import pathlib, subprocess, sys
d=pathlib.Path(__file__).resolve().parent
files=sorted((d/'logs').glob('*_k7_r[1-5].matrix'))+sorted((d/'logs').glob('specialized_k7_r[1-5].log'))
assert len(files)==30,len(files)
for p in files:
    result=subprocess.run([sys.executable,str(d/'verify_moore_output.py'),str(p)],capture_output=True,text=True,check=True)
    assert result.stdout.strip()=='OK: n=50, degree=7, girth=5'
print(f'Independently verified {len(files)} degree-7 graphs.')
check=d/'logs/check2_k9_verification.log'
if check.exists():
    log=check.read_text()
    assert 'Correctness mode: level 2' in log and 'EXHAUSTED frontier: 117/117 jobs' in log
    assert 'nodes=170707 assignments=631790' in log and 'No graph found.' in log
    print('K=9 level-2 functional regression: passed (117 jobs; identical node and assignment counts).',flush=True)
subprocess.run([sys.executable,str(d/'summarize.py')],check=True)
