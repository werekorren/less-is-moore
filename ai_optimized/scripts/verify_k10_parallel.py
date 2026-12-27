#!/usr/bin/env python3
"""Audit the archived degree-10 L6 and L12 computations without running them."""
import argparse
import csv
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

def check(ok, message):
    if not ok:
        raise ValueError(message)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))

def audit(l6, l12, binary=None):
    config = json.loads((l6/"config.json").read_text())
    check(config == json.loads((l12/"config.json").read_text()), "config differs")
    hash_value = config["binary_sha256"]
    if binary:
        check(sha(binary) == hash_value, "binary hash mismatch")
    if (l6/"binary_sha256.txt").exists():
        check((l6/"binary_sha256.txt").read_text().split()[0] == hash_value, "binary hash receipt mismatch")
    m = (l6/"frontier.txt").read_bytes()
    check(m == (l12/"frontier.txt").read_bytes() == (l12/"regenerated_frontier.txt").read_bytes(), "manifest differs")
    check(hashlib.sha256(m).hexdigest() == config["frontier_sha256"], "manifest hash mismatch")
    header, *paths = m.decode().splitlines()
    check(header == "K=10 target=1536 jobs=932 symmetry_pruned=695" and len(paths)==932, "manifest dimensions")
    decisions = set()
    for i, p in enumerate(paths):
        job, length, *pairs = p.split()
        check(int(job)==i and len(pairs)==int(length), "invalid manifest path")
        check(all(re.fullmatch(r"\d+:\d+", pair) for pair in pairs), "malformed decision")
        decisions.add(tuple(pairs))
    check(len(decisions)==len(paths), "duplicate paths")
    check(not any(p[:n] in decisions for p in decisions for n in range(len(p))), "prefix overlap")
    files = sorted((l6/"done").iterdir())
    check([f.name for f in files] == [f"{i:08d}.done" for i in range(len(paths))], "incomplete/extra ledger")
    check(not list((l6/"active").glob("*")), "active snapshots remain")
    profiles = [rows(d/"job_profile.csv") for d in (l6,l12)]
    hist = Counter()
    for prof in profiles:
        check(len(prof)==len(paths), "profile length")
        check(sorted(int(r["job_id"]) for r in prof)==list(range(len(paths))), "duplicate or missing profile ID")
        prof.sort(key=lambda r:int(r["job_id"]))
    for i, (f,p,x,y) in enumerate(zip(files,paths,*profiles)):
        for r in (x,y):
            check(r["status"]=="exhausted" and r["replay_path"]==p, f"profile path/status {i}")
        ln = f.read_text().splitlines()
        magic,n,a,sec,nb=ln[0].split()
        n,a,nb,sec=int(n),int(a),int(nb),float(sec)
        check(magic=="MOORE_DONE_V1" and ln[1]==p and ln[-1]=="END",f"ledger path/status {i}")
        check(min(n,a,sec,nb)>=0 and math.isfinite(sec) and nb in (0,405),f"invalid ledger values {i}")
        check(all((int(r["nodes"]),int(r["assignments"]))==(n,a) for r in (x,y)),f"per-job work differs {i}")
        check(sec==float(x["worker_seconds"]),f"ledger/profile time differs {i}")
        check(math.isfinite(float(y["worker_seconds"])) and float(y["worker_seconds"])>=0,f"invalid L12 duration {i}")
        bins={}
        for line in ln[2:-1]:
            b,c = map(int,line.split())
            check(0<=b<nb and b not in bins and c>0,f"invalid histogram {i}")
            bins[b]=c
        check(sum(bins.values())==n,f"histogram mismatch {i}")
        hist.update(bins)
    depth=rows(l6/"moore_k10_depth.csv")
    check([int(r["bin"]) for r in depth]==list(range(405)), "depth bins")
    check(all(int(r["attributed_nodes"])==hist[int(r["bin"])] for r in depth),"aggregate depth mismatch")
    N=sum(int(r["nodes"]) for r in profiles[0]); A=sum(int(r["assignments"]) for r in profiles[0])
    check((N,A)==(4064117862,15549832006),"unexpected work totals")
    stats=[]
    for d,prof,t in zip((l6,l12),profiles,(6,12)):
        h=rows(d/"run_history.csv")
        check(all(int(x["threads"])==t and int(x["requested_jobs"])==1536 and int(x["actual_jobs"])==932 for x in h),"history setup")
        check(h[0]["exhausted_before"]=="0" and h[-1]["result"]=="complete" and h[-1]["exhausted_after"]=="932" and h[-1]["saved_jobs"]=="0","history completion")
        check(all(a["exhausted_after"]==b["exhausted_before"] for a,b in zip(h,h[1:])),"history chain")
        check(sum(int(x["new_durable_nodes"]) for x in h)==N and sum(int(x["new_durable_assignments"]) for x in h)==A,"history counts")
        wall=sum(float(x["wall_seconds"]) for x in h)
        durations=sorted(float(r["worker_seconds"]) for r in prof)
        worker=sum(durations)
        stats.append(dict(threads=t,wall_seconds=wall,worker_seconds=worker,worker_hours=worker/3600,
                          busy_fraction=worker/(t*wall),nodes_per_wall_second=N/wall,nodes_per_worker_second=N/worker,
                          median_job_seconds=statistics.median(durations),p90_job_seconds=statistics.quantiles(durations,n=10,method="inclusive")[-1],
                          max_job_seconds=max(durations),top93_fraction=sum(durations[-93:])/worker))
    log=(l6/"run.log").read_text()
    check("EXHAUSTED frontier: 932/932 jobs" in log and "Correctness mode: level 1" in log and "No graph found." in log and "=== solver exited 0 ===" in log,"L6 log completion")
    check(f"nodes={N} assignments={A}" in log,"L6 log counters")
    workers=re.findall(r"^  T(\d+) jobs=\s*(\d+) nodes=\s*(\d+) assignments=\s*(\d+) busy=([\d.]+)s$",log,re.M)
    check(len(workers)==6 and [int(w[0]) for w in workers]==list(range(6)) and tuple(sum(int(w[i]) for w in workers) for i in (1,2,3))==(932,N,A),"L6 worker counts")
    check(abs(sum(float(w[4]) for w in workers)-stats[0]["worker_seconds"])<0.01,"L6 worker durations")
    print(f"PASS: byte-identical regenerated manifests; {len(paths)} unique prefix-free paths.")
    print(f"PASS: all L6 durable records, L6 and L12 profiles agree job-by-job: {N:,} nodes, {A:,} assignments.")
    print(f"PASS: per-job depth counts sum to archived L6 histogram; no active snapshots; final log and history reconcile.")
    print(f"Binary identity: recorded hash {hash_value}" + (" (supplied L6 binary checked)" if binary else " (recorded hash receipt; binaries not distributed)"))
    for s in stats: print(json.dumps(s))
    print("This audits the recorded coverage and work; it is not an independent proof certificate for all pruning.")
    return stats,profiles

if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--l6",type=Path,default=root/"data/k10_L6")
    p.add_argument("--l12",type=Path,default=root/"data/k10_completion")
    p.add_argument("--binary",type=Path)
    p.add_argument("--summary",type=Path)
    args=p.parse_args()
    stats,profiles=audit(args.l6,args.l12,args.binary)
    if args.summary:
        with args.summary.open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=stats[0].keys());w.writeheader();w.writerows(stats)
