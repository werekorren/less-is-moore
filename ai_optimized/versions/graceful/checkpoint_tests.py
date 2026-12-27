#!/usr/bin/env python3
"""Real SIGKILL/restart integration tests and paired fixed-work benchmarks.
Use a scratch filesystem; never point this at an existing production run."""
import argparse, csv, hashlib, json, os, re, shutil, signal, statistics
import struct
import subprocess as sp
import sys, time
from pathlib import Path
from run import SNAP_HEADER, sha

SRC=Path(__file__).resolve().parent
ENV={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
ENV.update(OMP_DYNAMIC='FALSE', OMP_PLACES='cores', OMP_PROC_BIND='close')
R=Path

def command(args,log,expected=0,env=ENV,cwd=SRC):
    with log.open('w') as f:
        p=sp.run([str(x) for x in args],stdout=f,stderr=sp.STDOUT,env=env,cwd=cwd)
    if p.returncode!=expected:
        raise RuntimeError(f'{log}: return {p.returncode}, expected {expected}\n{log.read_text()[-4000:]}')
    return log.read_text()

def runner(binary,directory,threads=1,target=128,seconds=0,shuffle=0):
    return [sys.executable,SRC/'run.py','--binary',binary,'--directory',directory,
            '--threads',threads,'--target',target,'--checkpoint-seconds',seconds,'--shuffle',shuffle]

def crash(args,log,active,after_nodes=0,env=ENV):
    """Stop the complete process group after a committed snapshot appears.
    The previous committed generation remains valid even if a write is in flight."""
    previous={q.name:q.stat().st_mtime_ns for q in active.glob("*.state")}
    with log.open('w') as f:
        p=sp.Popen([str(x) for x in args],stdout=f,stderr=sp.STDOUT,
                   env=env,start_new_session=True,cwd=SRC)
        try:
            deadline=time.monotonic()+120
            while p.poll() is None and time.monotonic()<deadline:
                for q in active.glob('*.state'):
                    try:
                        if previous.get(q.name)==q.stat().st_mtime_ns: continue
                        with q.open('rb') as sf: h=SNAP_HEADER.unpack(sf.read(SNAP_HEADER.size))
                    except (OSError,ValueError,TypeError,struct.error):
                        continue
                    if h[13]-h[11]>after_nodes:
                        os.killpg(p.pid,signal.SIGKILL)
                        p.wait(timeout=10)
                        return
                time.sleep(.002)
            raise RuntimeError(f'No suitable active snapshot: {log}')
        finally:
            if p.poll() is None:
                os.killpg(p.pid,signal.SIGKILL);p.wait()

def records(directory):
    out={}
    for q in (directory/'done').glob('*.done'):
        lines=q.read_text().splitlines();header=lines[0].split()
        # Wall times vary; compare all search counts, exact replay path, all bins.
        out[q.name]=(header[0],header[1],header[2],header[4],*lines[1:])
    return out

def snapshot_nodes(directory):
    return sum(h[13]-h[11] for h in 
               (SNAP_HEADER.unpack(p.open('rb').read(SNAP_HEADER.size))
                for p in (directory/'active').glob('*.state')))

def build(k,check,out,log,extra='',stride=1):
    command(['make',f'K={k}',f'CHECK={check}',f'OUT={out}',f'EXTRA={extra}',
             f'DEPTH_SAMPLE_STRIDE={stride}'],log)

def correctness(root,binary):
    ref=root/'reference';dest=root/'restarted'
    baseline=command(runner(binary,ref),root/'reference.log')
    assert 'COMPLETE:' in baseline
    for i in range(3):
        before=snapshot_nodes(dest) if dest.exists() else 0
        # First two single-worker kills, then resume with more workers/other order.
        crash(runner(binary,dest,threads=1 if i<2 else 4,seconds=.005,shuffle=i*57),
              root/f'kill{i}.log',dest/'active',after_nodes=0)
        audit=command(runner(binary,dest)+['--audit'],root/f'audit{i}.log',expected=1)
        assert 'INCOMPLETE:' in audit
        print(f'KILL {i+1}: saved nodes before={before} after={snapshot_nodes(dest)}',flush=True)
        if i==0:
            saved=next((dest/'active').glob('*.state'))
            raw=saved.read_bytes()
            shutil.copytree(dest,root/'restore_no_writes')
            # Preserve a good checkpoint in the real run; actively poison clones.
            for label,data in [('corrupt',raw[:len(raw)//2]+bytes([raw[len(raw)//2]^1])+raw[len(raw)//2+1:]),
                               ('truncate',raw[:-7])]:
                bad=root/label;shutil.copytree(dest,bad)
                (bad/'active'/saved.name).write_bytes(data)
                log=root/f'{label}.log'
                command(runner(binary,bad)+['--audit'],log,expected=1)
                assert 'snapshot checksum mismatch' in log.read_text() or 'snapshot length' in log.read_text()
                # Bypass Python's preflight to exercise the C fail-closed check, too.
                meta=json.loads((bad/'config.json').read_text())
                import resource
                with (root/f'{label}_c.log').open('w') as f:
                    p=sp.run([str(binary),'1','128'],cwd=bad,env={**ENV,
                        'MOORE_COMPLETION_DIR':str(bad/'done'),'MOORE_SNAPSHOT_DIR':str(bad/'active'),
                        'MOORE_BINARY_SHA256':meta['binary_sha256'],'MOORE_MANIFEST_SHA256':meta['frontier_sha256'],
                        'MOORE_CHECKPOINT_SECONDS':'0'},stdout=f,stderr=sp.STDOUT,
                        preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE,(0,0)))
                assert p.returncode!=0 and 'invalid intra-job checkpoint' in (root/f'{label}_c.log').read_text()
            # A half-written temporary file must never count as completed work.
            (dest/'active'/'00000000.tmp').write_bytes(b'incomplete')
    final=command(runner(binary,dest,threads=4,seconds=.005,shuffle=1729),root/'resumed.log')
    assert 'COMPLETE:' in final and 'Resumed job ' in final
    assert (ref/'frontier.txt').read_bytes()==(dest/'frontier.txt').read_bytes()
    assert records(ref)==records(dest)
    # CSV's timing columns vary, but every node bin must agree.
    def bins(d):
        with (d/'moore_k9_depth.csv').open() as f:
            rows=list(csv.reader(f))
        return [r[:4] for r in rows]
    assert bins(ref)==bins(dest)
    # Restore with writes disabled, and a different worker count.
    log=command(runner(binary,root/'restore_no_writes',threads=2,seconds=0,shuffle=23),root/'no_writes.log')
    assert 'Resumed job ' in log and 'checkpoint summary: writes=0 ' in log
    assert records(ref)==records(root/'restore_no_writes')
    assert bins(ref)==bins(root/'restore_no_writes')
    log=command(runner(binary,ref,target=129)+['--audit'],root/'wrong_target.log',expected=1)
    assert 'binary or target differs' in log
    (dest/'active'/saved.name).write_bytes(raw)
    audit=command(runner(binary,dest)+['--audit'],root/'stale.log')
    assert '1 stale snapshots' in audit and 'COMPLETE:' in audit
    print(f'PASS: {len(records(ref))} paths; exact node/assignment counts + every depth bin; '
          'three SIGKILLs, 1→4 workers, corruption/truncation rejected independently, temp ignored, stale precedence, zero-write restore, wrong target rejected.',flush=True)

def overhead(root,binary,threads=4,target=128,repeats=5):
    rows=[]
    for rep in range(repeats):
        for interval in ([0,120,.05] if rep%2==0 else [.05,120,0]):
            d=root/f'bench_{rep}_{interval}'
            log=command(runner(binary,d,threads=threads,target=target,seconds=interval),
                        root/f'bench_{rep}_{interval}.log')
            m=re.search(r'Wall time: ([0-9.]+)',log)
            n=re.search(r'nodes=(\d+) assignments=(\d+)',log)
            s=re.search(r'checkpoint summary: writes=(\d+) bytes=(\d+) worker_write_seconds=([0-9.]+)',log)
            assert m and n and s
            rows.append((rep,interval,float(m[1]),*map(int,n.groups()),int(s[1]),int(s[2]),float(s[3])))
            print(rows[-1],flush=True)
    with (root/'overhead_k9.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['rep','interval_s','wall_s','nodes','assignments','writes','bytes','worker_write_seconds']);w.writerows(rows)
    assert len({r[3:5] for r in rows})==1
    for interval in [0,120,.05]:
        t=[r[2] for r in rows if r[1]==interval]
        print(f'interval {interval}: median={statistics.median(t):.6f} range=[{min(t):.6f},{max(t):.6f}]',flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--binary',type=Path)
    ap.add_argument('--benchmark',action='store_true')
    ap.add_argument('--threads',type=int,default=4,help='benchmark worker count (correctness test uses a fixed 1→4 sequence)')
    ap.add_argument('--target',type=int,default=128,help='benchmark requested frontier size')
    ap.add_argument('--repeats',type=int,default=5,help='benchmark repeats per configuration')
    ap.add_argument('--stride',type=int,default=1,help='depth sample stride when building the test executable')
    a=ap.parse_args()
    if not 1<=a.threads<=a.target or a.repeats<1 or a.stride<=0 or a.stride&(a.stride-1):
        ap.error('invalid threads, target, repeats or stride')
    root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
    binary=a.binary.resolve() if a.binary else root/'moore_ck9'
    if a.binary is None:build(9,1 if a.benchmark else 2,binary,root/'build.log',
       extra='' if a.benchmark else '-DMOORE_AUDIT_INTERVAL=256 -DPATH_AUDIT_MASK=127 -DMOORE_REGIN_SAMPLE_MASK=127',stride=a.stride)
    if a.benchmark:overhead(root,binary,a.threads,a.target,a.repeats)
    else:correctness(root,binary)
