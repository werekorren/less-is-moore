#!/usr/bin/env python3
"""Crash-safe OpenMP run: immutable frontier, exact DFS snapshots, and durable exhaustion records."""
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
import struct
import zlib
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

# Independent framing and checksum audit. Native payload belongs to the pinned
# executable; C checks its layout and DFS invariants before restoring it.
SNAP_HEADER = struct.Struct("=8s64s64s14Q")
def audit_snapshots(directory, paths, completed, meta, k):
    saved_nodes = active = stale = 0
    for p in (directory/'active').iterdir():
        if re.fullmatch(r'\d{8}\.tmp', p.name):
            continue  # never a committed continuation
        if not re.fullmatch(r'\d{8}\.state', p.name):
            raise ValueError(f'unexpected snapshot file: {p}')
        i = int(p.stem)
        if i >= len(paths): raise ValueError(f'invalid snapshot job ID: {p}')
        if i in completed:
            stale += 1
            continue  # durable exhaustion always wins
        with p.open('rb') as f:
            raw=f.read(SNAP_HEADER.size)
            if len(raw)!=SNAP_HEADER.size:
                raise ValueError(f'truncated snapshot: {p}')
            (magic,binary,manifest,degree,j,state_size,frame_size,frames,prunes,bins,
             root_trail,base_nodes,base_assign,nodes,assignments,last_profile,elapsed_ns)=SNAP_HEADER.unpack(raw)
            maxvars=k*(k-1)*(k-1)//2
            if (magic!=b'MOORES1\0' or binary.decode()!=meta['binary_sha256'] or
                manifest.decode()!=meta['frontier_sha256'] or degree!=k or j!=i or
                not state_size or frame_size!=16 or frames>maxvars or prunes>maxvars*(k-1) or
                bins>maxvars or root_trail>maxvars or nodes<base_nodes or assignments<base_assign or
                not base_nodes<=last_profile<=nodes):
                raise ValueError(f'invalid snapshot header/identity: {p}')
            remaining=state_size+frame_size*frames+4*prunes+8*bins
            if p.stat().st_size!=SNAP_HEADER.size+remaining+4:
                raise ValueError(f'invalid snapshot length: {p}')
            crc=zlib.crc32(raw)
            while remaining:
                chunk=f.read(min(remaining,1<<20))
                if not chunk: raise ValueError(f'truncated snapshot: {p}')
                crc=zlib.crc32(chunk,crc)
                remaining-=len(chunk)
            if f.read(4)!=struct.pack('=I',crc) or f.read(1):
                raise ValueError(f'snapshot checksum mismatch: {p}')
        saved_nodes+=nodes-base_nodes;active+=1
    print(f'SNAPSHOT AUDIT: {active} unfinished job checkpoints; saved nodes={saved_nodes:,}; '
          f'{stale} stale snapshots for completed jobs ignored.',flush=True)
    return active


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--binary', default='./moore_k10')
    ap.add_argument('--directory', default='moore_run')
    ap.add_argument('--threads', type=int, default=os.cpu_count() or 1)
    ap.add_argument('--target', type=int, default=1152)
    ap.add_argument('--audit', action='store_true')
    ap.add_argument('--checkpoint-seconds',type=float,default=120.0,help='durable DFS snapshot interval; 0 disables writes but restores saved snapshots')
    ap.add_argument('--shuffle', type=int, default=0, help='deterministic job order only; preserves manifest IDs')
    a=ap.parse_args()
    if not math.isfinite(a.checkpoint_seconds) or not 0<=a.checkpoint_seconds<=86400: ap.error('checkpoint seconds must be in [0,86400]')
    if a.shuffle < 0 or a.shuffle >= 2**64: ap.error('shuffle must be an unsigned 64-bit integer')
    if not 1 <= a.threads <= a.target:
        ap.error('require 1 <= threads <= target')
    binary=Path(a.binary).resolve(strict=True)
    directory=Path(a.directory).resolve()
    directory.mkdir(parents=True,exist_ok=True)
    (directory/'done').mkdir(exist_ok=True)
    (directory/'active').mkdir(exist_ok=True)
    sync_dir(directory)
    sync_dir(directory.parent)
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
        elif manifest.exists() or any((directory/'done').iterdir()) or any((directory/'active').iterdir()):
            sys.exit('ERROR: existing manifest/records without pinned config. Refusing to guess.')
        env=os.environ.copy()
        for key in ('MOORE_FRONTIER_MANIFEST','MOORE_JOB_INDEX','MOORE_PROBE_STEPS','MOORE_PROBE_SEED','MOORE_COMPLETION_DIR','MOORE_SHUFFLE_SEED','MOORE_SNAPSHOT_DIR','MOORE_CHECKPOINT_SECONDS','MOORE_BINARY_SHA256','MOORE_MANIFEST_SHA256'):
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
        audit_snapshots(directory,paths,completed,meta,int(match[1]))
        if len(completed)==len(paths):
            print('COMPLETE: all generated frontier paths have durable exhaustion records.')
            return 0
        if a.audit:
            print(f'INCOMPLETE: {len(paths)-len(completed)} jobs still require search.')
            return 1
        print(f'Running K={match[1]} with {a.threads} threads; manifest SHA256={meta["frontier_sha256"]}',flush=True)
        env['MOORE_COMPLETION_DIR']=str(directory/'done')
        env['MOORE_SHUFFLE_SEED']=str(a.shuffle)
        env['MOORE_SNAPSHOT_DIR']=str(directory/'active')
        env['MOORE_CHECKPOINT_SECONDS']=str(a.checkpoint_seconds)
        env['MOORE_BINARY_SHA256']=digest
        env['MOORE_MANIFEST_SHA256']=meta['frontier_sha256']
        try:
            pr=subprocess.run([str(binary),str(a.threads),str(a.target)],cwd=directory,env=env,
                              pass_fds=(lock.fileno(),))
        except KeyboardInterrupt:
            print('\nInterrupted; completed records and committed DFS snapshots are retained. Rerun the same command.',flush=True)
            return 130
        if sha(binary)!=digest:
            sys.exit('ERROR: binary changed during run; do not rely on records.')
        completed=audit_records(directory,paths)
        audit_snapshots(directory,paths,completed,meta,int(match[1]))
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
