#!/usr/bin/env python3
"""Crash-safe OpenMP run: immutable frontier + one durable record per exhausted job."""
import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()

def sync_dir(p):
    fd = os.open(p, os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)

def atomic_write(p, data):
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, p)
    sync_dir(p.parent)

def audit_records(directory, paths):
    records = directory / 'done'
    completed = set()
    nodes = assignments = 0
    elapsed = 0.0
    for p in records.iterdir():
        if re.fullmatch(r'\d{8}\.tmp\.\d+', p.name):
            # Incomplete temporary records are not completions.
            continue
        if not re.fullmatch(r'\d{8}\.done', p.name):
            raise ValueError(f'unexpected checkpoint file: {p}')
        i = int(p.stem)
        if i >= len(paths) or i in completed:
            raise ValueError(f'invalid job ID: {p}')
        lines = p.read_text().splitlines()
        if len(lines) < 3 or lines[1] != paths[i] or lines[-1] != 'END':
            raise ValueError(f'path mismatch/truncated record: {p}')
        magic, n, a, seconds, nb = lines[0].split()
        n, a, nb, seconds = int(n), int(a), int(nb), float(seconds)
        if magic != 'MOORE_DONE_V1' or min(n, a, nb, seconds) < 0 or not math.isfinite(seconds):
            raise ValueError(f'invalid record: {p}')
        bins = {}
        for line in lines[2:-1]:
            b, count = map(int,line.split())
            if not 0 <= b < nb or b in bins or count <= 0:
                raise ValueError(f'invalid histogram: {p}')
            bins[b] = count
        if nb and sum(bins.values()) != n:
            raise ValueError(f'node/histogram mismatch: {p}')
        nodes += n
        assignments += a
        elapsed += seconds
        completed.add(i)
    print(f'AUDIT: {len(completed)}/{len(paths)} exact frontier paths have durable UNSAT records; '
          f'nodes={nodes:,}, assignments={assignments:,}, worker_seconds={elapsed:.3f}', flush=True)
    return completed

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--binary', default='./moore_k10')
    ap.add_argument('--directory', default='moore_run')
    ap.add_argument('--threads', type=int, default=os.cpu_count() or 1)
    ap.add_argument('--target', type=int, default=1152)
    ap.add_argument('--audit', action='store_true')
    ap.add_argument('--shuffle', type=int, default=0, help='deterministic job order only; preserves manifest IDs')
    a=ap.parse_args()
    if a.shuffle < 0 or a.shuffle >= 2**64: ap.error('shuffle must be an unsigned 64-bit integer')
    if not 1 <= a.threads <= a.target:
        ap.error('require 1 <= threads <= target')
    binary=Path(a.binary).resolve(strict=True)
    directory=Path(a.directory).resolve()
    directory.mkdir(parents=True,exist_ok=True)
    (directory/'done').mkdir(exist_ok=True)
    with (directory/'run.lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: sys.exit('Run directory locked by another process.')
        config=directory/'config.json'
        manifest=directory/'frontier.txt'
        digest=sha(binary)
        meta={'format':1,'binary_sha256':digest,'target':a.target}
        if config.exists():
            old=json.loads(config.read_text())
            if any(old.get(k)!=v for k,v in meta.items()):
                sys.exit('ERROR: binary or target differs from checkpoint. Use the original binary/target or a new directory.')
            if not manifest.is_file() or sha(manifest)!=old.get('frontier_sha256'):
                sys.exit('ERROR: missing/modified frontier manifest.')
        elif manifest.exists() or any((directory/'done').iterdir()):
            sys.exit('ERROR: existing manifest/records without pinned config. Refusing to guess.')
        env=os.environ.copy()
        for key in ('MOORE_FRONTIER_MANIFEST','MOORE_JOB_INDEX','MOORE_PROBE_STEPS','MOORE_PROBE_SEED','MOORE_COMPLETION_DIR','MOORE_SHUFFLE_SEED'):
            env.pop(key,None)
        env.setdefault('OMP_DYNAMIC','FALSE')
        # User may choose OMP_PLACES/OMP_PROC_BIND for their hardware.
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            probe=Path(tmp)/'frontier.txt'
            pr=subprocess.run([str(binary),'1',str(a.target)],cwd=directory,
                              env={**env,'MOORE_FRONTIER_MANIFEST':str(probe)},
                              capture_output=True,text=True)
            if pr.returncode or not probe.exists():
                sys.exit('ERROR: frontier generation failed.\n'+pr.stderr)
            fresh=probe.read_bytes()
        meta['frontier_sha256']=hashlib.sha256(fresh).hexdigest()
        lines=fresh.decode().splitlines()
        match=re.fullmatch(r'K=(\d+) target=(\d+) jobs=(\d+) symmetry_pruned=(\d+)',lines[0])
        if not match or int(match[2])!=a.target or int(match[3])!=len(lines)-1:
            sys.exit('ERROR: malformed frontier manifest')
        paths=lines[1:]
        for i,line in enumerate(paths):
            idx,length,*decisions=line.split()
            if int(idx)!=i or int(length)!=len(decisions) or any(not re.fullmatch(r'\d+:\d+',x) for x in decisions):
                sys.exit('ERROR: malformed replay path')
        if config.exists():
            if old!=meta or manifest.read_bytes()!=fresh:
                sys.exit('ERROR: regenerated frontier differs; no records can safely be reused.')
        else:
            atomic_write(manifest,fresh)
            atomic_write(config,(json.dumps(meta,sort_keys=True,indent=2)+'\n').encode())
        completed=audit_records(directory,paths)
        if len(completed)==len(paths):
            print('COMPLETE: all generated frontier paths have durable exhaustion records.')
            return 0
        if a.audit:
            print(f'INCOMPLETE: {len(paths)-len(completed)} jobs still require search.')
            return 1
        print(f'Running K={match[1]} with {a.threads} threads; manifest SHA256={meta["frontier_sha256"]}',flush=True)
        env['MOORE_COMPLETION_DIR']=str(directory/'done')
        env['MOORE_SHUFFLE_SEED']=str(a.shuffle)
        try:
            pr=subprocess.run([str(binary),str(a.threads),str(a.target)],cwd=directory,env=env,
                              pass_fds=(lock.fileno(),))
        except KeyboardInterrupt:
            print('\nInterrupted; completed records are retained. Rerun the same command.',flush=True)
            return 130
        if sha(binary)!=digest:
            sys.exit('ERROR: binary changed during run; do not rely on records.')
        completed=audit_records(directory,paths)
        if pr.returncode:
            print(f'INCOMPLETE: solver exited with code {pr.returncode}; rerun to recover.',file=sys.stderr)
            return 1
        if len(completed)==len(paths):
            print('COMPLETE: all generated frontier paths have durable exhaustion records.')
            return 0
        print('NOT EXHAUSTED (possibly a graph was found; inspect solver output).')
        return 2

if __name__=='__main__':
    try: sys.exit(main())
    except (OSError,ValueError,KeyError) as e:
        sys.exit(f'ERROR: {e}')
