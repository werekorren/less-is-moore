#!/usr/bin/env python3
"""Verify the original 90 laptop logs and reproduce the manuscript table."""
import ast
import csv
import re
import statistics
import zipfile
from collections import defaultdict
from pathlib import Path

directory = Path(__file__).resolve().parent
archive = directory / "laptop_benchmarks.zip"
rows = []
groups = defaultdict(list)

def match(pattern, s):
    m = re.search(pattern, s, re.M)
    assert m, pattern
    return m.groups()

def verify_graph(s, k):
    start = s.index("matrix([\n") + len("matrix(")
    end = s.index("])", start)
    A = ast.literal_eval(s[start:end+1])
    n = len(A)
    assert n == k*k+1 and all(len(r) == n for r in A)
    for i in range(n):
        assert A[i][i] == 0 and sum(A[i]) == k
        assert all(x in [0,1] for x in A[i])
        for j in range(i+1, n):
            assert A[i][j] == A[j][i]
            assert A[i][j]+sum(a*b for a,b in zip(A[i],A[j])) == 1
    return n

with zipfile.ZipFile(archive) as z:
    for name in sorted(z.namelist()):
        m = re.fullmatch(r"laptop_benchmarks/k(\d+)_t(\d+)_r(\d+)\.log",name)
        if not m:
            continue
        k,t,rep = map(int,m.groups())
        s = z.read(name).decode()
        (target,) = match(r"^Requested balanced frontier: (\d+) jobs$",s)
        assert int(target) == 128*t
        (actual_k,) = match(r"^Searching degree (\d+) Moore graph",s)
        assert int(actual_k)==k
        threads,actual,pruned,build = match(
            r"^Balanced search: (\d+) thread\(s\), (\d+) adaptive MRV jobs, frontier symmetry-pruned=(\d+) equivalent branches, frontier-build=([\d.]+)s$",s)
        assert int(threads)==t
        actual,pruned=int(actual),int(pruned)
        (wall,)=match(r"^Wall time: ([\d.]+) seconds$",s)
        nodes,assign = map(int,match(r"^nodes=(\d+) assignments=(\d+)$",s))
        worker = re.findall(r"^\s*T(\d+) jobs=\s*(\d+) nodes=\s*(\d+) assignments=\s*(\d+) busy=\s*[\d.]+s",s,re.M)
        assert len(worker)==t and sum(int(x[2]) for x in worker)==nodes and sum(int(x[3]) for x in worker)==assign
        assert "Correctness mode: level 1" in s
        assert "Sum-to-J: dirty=2 min-degree=4 dual-block=0 transpose-canon=0" in s
        assert "Algorithm: path=1 dual=1 incidence-MRV=1 path-min-degree=4 block-bitmatch=1" in s
        if k==7:
            assert "Found graph." in s and verify_graph(s,k)==50
            outcome="verified solution"
        else:
            assert f"EXHAUSTED frontier: {actual}/{actual} jobs" in s and "No graph found." in s
            outcome="exhausted"
        row=dict(degree=k,threads=t,requested_jobs=int(target),repetition=rep,
                 actual_jobs=actual,symmetry_pruned=pruned,frontier_build_seconds=float(build),
                 wall_seconds=float(wall),nodes=nodes,assignments=assign,outcome=outcome)
        rows.append(row)
        groups[k,t].append(row)
    for fn in ("hardware.txt","compiler.txt"):
        (directory/fn).write_bytes(z.read("laptop_benchmarks/"+fn))

assert len(rows)==90 and set(groups)=={(k,t) for k in (7,8,9) for t in (1,6,12)}
with (directory/"laptop_runs.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader()
    w.writerows(sorted(rows,key=lambda r:(r["degree"],r["threads"],r["repetition"])))

summary=[]
for (k,t),r in sorted(groups.items()):
    assert len(r)==10 and {x["repetition"] for x in r}==set(range(1,11))
    def constant(key):
        v={x[key] for x in r}
        assert len(v)==1,(k,t,key,v)
        return v.pop()
    times=[x["wall_seconds"] for x in r]
    summary.append(dict(degree=k,threads=t,requested_jobs=constant("requested_jobs"),
      actual_jobs=constant("actual_jobs"),symmetry_pruned=constant("symmetry_pruned"),
      nodes=constant("nodes"),assignments=constant("assignments"),
      median_wall_s=f'{statistics.median(times):.7f}',min_wall_s=f'{min(times):.6f}',
      max_wall_s=f'{max(times):.6f}',
      median_frontier_s=f'{statistics.median(x["frontier_build_seconds"] for x in r):.4f}'))
with (directory/"laptop_summary.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=summary[0]);w.writeheader();w.writerows(summary)
print("All 90 runs checked: 30 independently verified Moore graph adjacency matrices at degree 7; 60 completed exhaustive searches at degrees 8 and 9.")
print("Worker counters sum exactly; all repetitions agree on actual frontier size and worker counts.")
for r in summary: print(r)
