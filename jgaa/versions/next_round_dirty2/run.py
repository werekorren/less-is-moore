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
import signal
import time
import csv
import io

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


def write_job_profile(directory,paths,completed):
    """Independent profiling export, never used to decide exhaustion."""
    rows=[]; total_nodes=total_assignments=0
    for i,path in enumerate(paths):
        done=directory/'done'/f'{i:08d}.done'
        saved=directory/'active'/f'{i:08d}.state'
        if i in completed:
            _,n,a,seconds,_=done.read_text().splitlines()[0].split()
            status='exhausted';n=int(n);a=int(a);seconds=float(seconds)
        elif saved.is_file():
            with saved.open('rb') as f:h=SNAP_HEADER.unpack(f.read(SNAP_HEADER.size))
            status='saved_partial';n=h[13]-h[11];a=h[14]-h[12];seconds=h[16]/1e9
        else:
            status='queued';n=a=0;seconds=0.0
        total_nodes+=n;total_assignments+=a
        rows.append((i,status,n,a,f'{seconds:.9f}',f'{n/seconds:.3f}' if seconds>0 else '',path))
    out=io.StringIO();w=csv.writer(out)
    w.writerow(['job_id','status','nodes','assignments','worker_seconds','nodes_per_worker_second','replay_path'])
    w.writerows(rows);atomic_write(directory/'job_profile.csv',out.getvalue().encode())
    return total_nodes,total_assignments

def pin_binary(binary,directory,digest):
    """Keep the original executable independently of later user rebuilds."""
    pinned=directory/'solver'
    if pinned.exists():
        if sha(pinned)!=digest or not os.access(pinned,os.X_OK):
            raise ValueError('pinned executable changed or is not executable')
    else:
        with tempfile.NamedTemporaryFile(dir=directory,delete=False) as f:
            tmp=Path(f.name)
            with binary.open('rb') as src:
                for chunk in iter(lambda:src.read(1<<20),b''):f.write(chunk)
            f.flush();os.fchmod(f.fileno(),0o700);os.fsync(f.fileno())
        if sha(tmp)!=digest:
            tmp.unlink();raise ValueError('binary changed while making pinned copy')
        os.replace(tmp,pinned);sync_dir(directory)
    return pinned

def supervised_search(binary,threads,target,directory,env,lock):
    """Forward terminal or targeted INT/TERM, never kill the solver during
    a deliberate pause, and wait until it has committed all active jobs.
    Keep the child's process group: an actual group SIGKILL still kills both."""
    child=None;requested=0;forwarded=False
    signals={signal.SIGINT,signal.SIGTERM}
    def request(signum,frame):
        nonlocal requested,forwarded
        if not requested:
            requested=signum
            try:os.write(2,b'Pause requested: waiting for durable checkpoints from all active workers.\n')
            except OSError:pass
        if child is not None and not forwarded:
            forwarded=True
            try:os.kill(child.pid,requested)
            except ProcessLookupError:pass
    old={sig:signal.signal(sig,request) for sig in signals}
    try:
        # Child inherits the blocked signals; its C main installs handlers
        # and unblocks them before initialization or OpenMP worker creation.
        mask=signal.pthread_sigmask(signal.SIG_BLOCK,signals)
        try:
            child=subprocess.Popen([str(binary),str(threads),str(target)],cwd=directory,env=env,
                pass_fds=(lock.fileno(),),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                text=True,bufsize=1)
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK,mask)
        if requested and not forwarded:request(requested,None)
        assert child.stdout is not None
        with (directory/'run.log').open('a',buffering=1) as log:
            log.write(f'\n=== invocation {time.strftime("%Y-%m-%d %H:%M:%S %z")} threads={threads} target={target} checkpoint_seconds={env["MOORE_CHECKPOINT_SECONDS"]} shuffle={env["MOORE_SHUFFLE_SEED"]} ===\n')
            for line in child.stdout:
                log.write(line)
                print(line,end='',flush=True)
            child.stdout.close()
            rc=child.wait()
            log.write(f'=== solver exited {rc} ===\n')
        return rc,requested
    finally:
        # Never release the run lock while an otherwise live child is saving.
        # The inherited descriptor also protects the directory on parent death.
        if child is not None and child.poll() is None:
            try:os.kill(child.pid,signal.SIGINT)
            except ProcessLookupError:pass
            if child.stdout is not None and not child.stdout.closed:child.communicate()
            else:child.wait()
        for sig,handler in old.items():signal.signal(sig,handler)

def append_history(directory,row):
    path=directory/'run_history.csv'
    new=not path.exists() or path.stat().st_size==0
    with path.open('a',newline='') as f:
        w=csv.writer(f)
        if new:w.writerow(['timestamp','threads','requested_jobs','actual_jobs','wall_seconds',
            'exhausted_before','exhausted_after','saved_jobs','new_durable_nodes','new_durable_assignments','result'])
        w.writerow(row);f.flush();os.fsync(f.fileno())

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--binary', help='default: existing pinned solver, otherwise ./moore_k10')
    ap.add_argument('--directory', default='moore_run')
    ap.add_argument('--threads', type=int, default=len(os.sched_getaffinity(0)))
    ap.add_argument('--target', type=int, help='default: existing run target, otherwise threads × 128')
    ap.add_argument('--audit', action='store_true')
    ap.add_argument('--checkpoint-seconds',type=float,default=120.0,help='periodic DFS snapshot interval; 0 disables periodic writes, not Ctrl+C saves')
    ap.add_argument('--shuffle', type=int, default=0, help='deterministic job order only; preserves manifest IDs')
    a=ap.parse_args()
    if not math.isfinite(a.checkpoint_seconds) or not 0<=a.checkpoint_seconds<=86400: ap.error('checkpoint seconds must be in [0,86400]')
    if a.shuffle < 0 or a.shuffle >= 2**64: ap.error('shuffle must be an unsigned 64-bit integer')
    if a.threads<1:ap.error('threads must be positive')
    directory=Path(a.directory).expanduser().resolve()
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
        if a.target is None:
            a.target=int(json.loads(config.read_text())['target']) if config.exists() else a.threads*128
        if a.target<1 or (not a.audit and a.threads>a.target):ap.error('require 1 <= threads <= target')
        binary=Path(a.binary or (directory/'solver' if (directory/'solver').is_file() else './moore_k10')).expanduser().resolve(strict=True)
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
        env.setdefault('OMP_PLACES','cores')
        env.setdefault('OMP_PROC_BIND','close')
        # User may choose OMP_PLACES/OMP_PROC_BIND for their hardware.
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            probe=Path(tmp)/'frontier.txt'
            pr=subprocess.run([str(binary),'1',str(a.target)],cwd=directory,
                              env={**env,'MOORE_FRONTIER_MANIFEST':str(probe)},
                              capture_output=True,text=True)
            if pr.returncode or not probe.exists():
                sys.exit('ERROR: frontier generation failed.\n'+pr.stderr)
            if 'MOORE_PAUSE_PROTOCOL=1' not in pr.stderr.splitlines():
                sys.exit('ERROR: this binary predates coordinated shutdown. Use its original runner or migrate genuine completed records.')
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
        pinned=pin_binary(binary,directory,digest)
        completed=audit_records(directory,paths)
        audit_snapshots(directory,paths,completed,meta,int(match[1]))
        before=write_job_profile(directory,paths,completed)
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
        started=time.monotonic();n_before=len(completed)
        rc,requested=supervised_search(pinned,a.threads,a.target,directory,env,lock)
        wall=time.monotonic()-started
        if sha(pinned)!=digest:
            sys.exit('ERROR: pinned executable changed during run; do not rely on records.')
        completed=audit_records(directory,paths)
        active=audit_snapshots(directory,paths,completed,meta,int(match[1]))
        after=write_job_profile(directory,paths,completed)
        state='complete' if len(completed)==len(paths) and rc==0 else 'paused' if rc==130 else 'incomplete'
        append_history(directory,[time.strftime('%Y-%m-%d %H:%M:%S %z'),a.threads,a.target,len(paths),
            f'{wall:.6f}',n_before,len(completed),active,after[0]-before[0],after[1]-before[1],state])
        print(f'Profiles: {directory/"job_profile.csv"}, {directory/"run_history.csv"}; log: {directory/"run.log"}',flush=True)
        if rc==130:
            print('PAUSED: active DFS continuations committed and audited; rerun the same command to continue.',flush=True)
            return 130
        if rc:
            print(f'INCOMPLETE: solver exited with code {rc}; rerun to recover.',file=sys.stderr)
            return 1
        if len(completed)==len(paths):
            print('COMPLETE: all generated frontier paths have durable exhaustion records.')
            return 0
        print('NOT EXHAUSTED (possibly a graph was found; inspect solver output).')
        return 2

if __name__=='__main__':
    try: sys.exit(main())
    except KeyboardInterrupt:sys.exit(130)
    except (OSError,ValueError,KeyError) as e:
        sys.exit(f'ERROR: {e}')
