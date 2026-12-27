#!/usr/bin/env python3
"""Check manifest/CSV identity and totals without claiming a DFS proof."""
import csv
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
from statistics import median, quantiles

d = Path(__file__).parent
def read(name):
    with (d / name).open(newline="") as stream:
        return list(csv.DictReader(stream))

config = json.loads((d / "config.json").read_text())
raw = (d / "frontier.txt").read_bytes()
assert hashlib.sha256(raw).hexdigest() == config["frontier_sha256"]
lines = raw.decode("ascii").splitlines()
k, target, count, pruned = map(int, re.fullmatch(
    r"K=(\d+) target=(\d+) jobs=(\d+) symmetry_pruned=(\d+)", lines[0]).groups())
assert (k, target, count, pruned) == (10, 1536, 932, 695)
assert target == config["target"] and len(lines) == count + 1
paths = []
for i, line in enumerate(lines[1:]):
    job, length, *tokens = line.split()
    assert int(job) == i and int(length) == len(tokens)
    assert all(re.fullmatch(r"\d+:\d+", token) for token in tokens)
    decisions = tuple(tuple(map(int, token.split(":"))) for token in tokens)
    assert len({var for var, _ in decisions}) == len(decisions)
    assert all(0 <= v < 405 and 0 <= val < 9 for v, val in decisions)
    paths.append(decisions)
unique = set(paths)
assert len(unique) == count
assert all(path[:depth] not in unique
           for path in paths for depth in range(len(path)))
# This checks literal path prefixes, not all semantic equivalences.
profiles = read("job_profile.csv")
assert len(profiles) == count
assert {int(r["job_id"]) for r in profiles} == set(range(count))
for r in profiles:
    assert r["status"] == "exhausted"
    assert r["replay_path"] == lines[int(r["job_id"]) + 1]
    assert int(r["nodes"]) >= 0 and int(r["assignments"]) >= 0
    assert Decimal(r["worker_seconds"]) >= 0
nodes = sum(int(r["nodes"]) for r in profiles)
assign = sum(int(r["assignments"]) for r in profiles)
worker = sum(Decimal(r["worker_seconds"]) for r in profiles)
assert (nodes, assign) == (4064117862, 15549832006)
assert round(worker, 3) == Decimal("657198.986")
history = read("run_history.csv")
assert len(history) == 2 and [r["result"] for r in history] == ["paused", "complete"]
assert all(int(r["threads"]) == 12 and int(r["actual_jobs"]) == count
           and int(r["requested_jobs"]) == target for r in history)
assert int(history[0]["exhausted_before"]) == 0
assert int(history[0]["exhausted_after"]) == int(history[1]["exhausted_before"]) == 146
assert int(history[1]["exhausted_after"]) == count
assert int(history[0]["saved_jobs"]) == 12 and int(history[1]["saved_jobs"]) == 0
assert sum(int(r["new_durable_nodes"]) for r in history) == nodes
assert sum(int(r["new_durable_assignments"]) for r in history) == assign
wall = sum(Decimal(r["wall_seconds"]) for r in history)
assert wall == Decimal("55875.553225")
seconds = sorted([Decimal(r["worker_seconds"]) for r in profiles], reverse=True)
assert len(seconds) == count
print(f"Manifest SHA-256: {config['frontier_sha256']}")
print(f"Pinned laptop binary SHA-256 (recorded, not supplied): {config['binary_sha256']}")
print(f"K={k}, requested={target}, jobs={count}, symmetry-pruned={pruned}")
print(f"{count} unique, prefix-free manifest paths; {count} matched exhausted profile rows")
print(f"Nodes: {nodes:,}; assignments: {assign:,}; worker seconds: {worker}")
print(f"Recorded wall seconds: {wall}; aggregate busy-worker fraction: {worker/(12*wall):.4%}")
print(f"Median job seconds: {median(seconds):.3f}; 90th percentile: {quantiles(seconds,n=10)[-1]:.3f}; max: {seconds[0]:.3f}")
print(f"Top 10% of jobs (93) account for {sum(seconds[:93])/worker:.2%} of worker time")
regen = d / "regenerated_frontier.txt"
if regen.exists():
    assert regen.read_bytes() == raw
    print("Regenerated frontier is byte-for-byte identical.")
for job in (0, 345, 346):
    log = d / f"replay_job_{job}.log"
    if not log.exists():
        continue
    r = next(r for r in profiles if int(r["job_id"]) == job)
    s = log.read_text()
    m = re.search(r"^nodes=(\d+) assignments=(\d+)$", s, re.M)
    assert m and "Selected subtree exhausted; no global conclusion." in s
    assert "Correctness mode: level 2" in s
    assert (int(m[1]), int(m[2])) == (int(r["nodes"]), int(r["assignments"]))
    print(f"Level-2 replay job {job} matched nodes and assignments.")
print("Coverage/accounting checks passed (not a proof of every pruning decision).")
