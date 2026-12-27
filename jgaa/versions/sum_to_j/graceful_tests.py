#!/usr/bin/env python3
"""Real SIGINT/SIGTERM pauses; verify exact durable coverage/counts, then resume.
Can also perform a longer K=10 production pilot with a deliberate pause."""
import argparse,csv,os,re,signal,subprocess as sp,sys,time
from pathlib import Path
from checkpoint_tests import SRC,ENV,command,runner,records,build
from run import SNAP_HEADER,sha

def read_profile(directory):
    with (directory/'job_profile.csv').open() as f:
        return {int(r['job_id']):r for r in csv.DictReader(f)}

def pause(args,directory,log,delay=.2,sig=signal.SIGINT,group=True,repeat=False,require_active=True):
    """Wait for the actual worker search to start, send a real signal, and
    measure end-to-end acknowledged stop time (commits + wrapper audit)."""
    with log.open('w') as f:
        p=sp.Popen([str(x) for x in args],stdout=f,stderr=sp.STDOUT,
                   env=ENV,start_new_session=True,cwd=SRC)
        try:
            until=time.monotonic()+120
            while p.poll() is None and time.monotonic()<until:
                if 'Checkpoint: verified ' in log.read_text():break
                time.sleep(.005)
            else:raise RuntimeError('solver did not reach running phase: '+str(log))
            time.sleep(delay)
            assert p.poll() is None,'search exhausted before test signal'
            t=time.monotonic()
            send=lambda:os.killpg(p.pid,sig) if group else os.kill(p.pid,sig)
            send()
            if repeat:
                time.sleep(.002)
                if p.poll() is None:send()
            rc=p.wait(timeout=60);latency=time.monotonic()-t
            assert rc==130,(rc,log.read_text()[-4000:])
        finally:
            if p.poll() is None:
                os.killpg(p.pid,signal.SIGKILL);p.wait()
    text=log.read_text()
    assert 'PAUSED frontier:' in text and 'PAUSED: active DFS continuations committed and audited' in text
    assert 'No graph found.' not in text and 'EXHAUSTED frontier:' not in text
    saved={int(j):(int(n),int(a)) for j,n,a in re.findall(r'Paused job (\d+): nodes=(\d+) assignments=(\d+)',text)}
    if require_active:assert saved and any(n>0 for n,a in saved.values()),text
    # With short jobs a signal can arrive between jobs: zero forced
    # snapshots is then correct, as the finished jobs are durable.
    prof=read_profile(directory)
    for j,(n,a) in saved.items():
        p=directory/'active'/f'{j:08d}.state'
        with p.open('rb') as f:h=SNAP_HEADER.unpack(f.read(SNAP_HEADER.size))
        assert (h[13]-h[11],h[14]-h[12])==(n,a)
        assert prof[j]['status']=='saved_partial'
        assert (int(prof[j]['nodes']),int(prof[j]['assignments']))==(n,a)
    summary=re.search(r'graceful_saves=(\d+)',text)
    assert summary and int(summary[1])==len(saved)
    # C total includes all completed paths plus active continuations processed
    # in this invocation (not older saved paths still waiting in queue).
    total=re.search(r'^nodes=(\d+) assignments=(\d+)$',text,re.M)
    assert total
    done=[r for r in prof.values() if r['status']=='exhausted']
    assert (sum(int(r['nodes']) for r in done)+sum(n for n,a in saved.values()),
            sum(int(r['assignments']) for r in done)+sum(a for n,a in saved.values()))==tuple(map(int,total.groups()))
    print(f'PASS graceful {sig.name}: {len(saved)} active jobs, {sum(n for n,a in saved.values()):,} saved nodes, '
          f'wall-to-ack={latency:.4f}s, exact in-memory/disk count match',flush=True)
    return latency,len(saved)

def compare(ref,dest):
    assert (ref/'frontier.txt').read_bytes()==(dest/'frontier.txt').read_bytes()
    assert records(ref)==records(dest)
    def bins(d):
        with (d/'moore_k9_depth.csv').open() as f:return [r[:4] for r in csv.reader(f)]
    assert bins(ref)==bins(dest)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--binary',type=Path)
    ap.add_argument('--pilot',type=float,help='run full K10 frontier for this many seconds then pause; no full-exhaustion claim')
    ap.add_argument('--threads',type=int,default=6)
    ap.add_argument('--target',type=int,default=768)
    ap.add_argument('--stride',type=int,default=1)
    a=ap.parse_args();root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
    binary=a.binary.resolve() if a.binary else root/'solver_build'
    if not a.binary:
        build(10 if a.pilot else 9,1 if a.pilot else 2,binary,root/'build.log',
              extra='' if a.pilot else '-DMOORE_AUDIT_INTERVAL=256 -DPATH_AUDIT_MASK=127 -DMOORE_REGIN_SAMPLE_MASK=127',
              stride=a.stride)
    if a.pilot:
        dest=root/'pilot';args=runner(binary,dest,a.threads,a.target,120,57)
        pause(args,dest,root/'pilot.log',delay=a.pilot,sig=signal.SIGINT,group=True)
        command(runner(binary,dest,a.threads,a.target)+['--audit'],root/'audit.log',expected=1)
        return
    ref=root/'ref';dest=root/'paused'
    command(runner(binary,ref,4,128,0),root/'reference.log')
    rows=[]
    for i,(threads,interval,sig,group) in enumerate([(4,0,signal.SIGINT,True),(2,0,signal.SIGTERM,False),(1,.005,signal.SIGINT,True)]):
        args=runner(binary,dest,threads,128,interval,i*57)
        dt,count=pause(args,dest,root/f'pause{i}.log',delay=.16,sig=sig,group=group,repeat=i==0,require_active=i==0)
        rows.append((i,threads,interval,sig.name,dt,count))
        command(runner(binary,dest,threads,128)+['--audit'],root/f'audit{i}.log',expected=1)
    # The copied, pinned executable is enough even if the build path moves.
    args=runner(binary,dest,4,128,0,97);del args[2:4]
    # args[0] python, args[1] run.py, args[2:4] --binary BINARY
    command(args,root/'resumed.log')
    compare(ref,dest)
    assert sha(dest/'solver')==sha(binary)
    with (root/'shutdown_latency.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['trial','threads','interval_s','signal','wall_to_ack_s','forced_saves']);w.writerows(rows)
    print(f'PASS: all {len(records(ref))} job paths, node counts, assignment counts and depth bins equal reference.',flush=True)

if __name__=='__main__':main()
