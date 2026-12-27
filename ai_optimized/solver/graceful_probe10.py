#!/usr/bin/env python3
"""Stop/resume the complete known K10 job 17, using production DFS/snapshot code."""
import argparse,os,re,signal,subprocess as sp,time
from pathlib import Path
from checkpoint_tests import SRC,ENV,command
from run import sha,SNAP_HEADER

ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path,required=True)
a=ap.parse_args();root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
binary=root/'probe';active=root/'active';active.mkdir()
command(['gcc','-std=c11','-O3','-march=native','-mtune=native','-flto','-fopenmp',
         '-DNDEBUG','-DK=10','-DMOORE_CHECK_LEVEL=1','-DDEPTH_SAMPLE_STRIDE=1',
         'checkpoint_probe.c','-o',binary,'-lm'],root/'build.log')
env={**ENV,'MOORE_BINARY_SHA256':sha(binary),'MOORE_MANIFEST_SHA256':sha(SRC/'benchmarks/current_frontier_k10_768.txt'),
     'MOORE_SNAPSHOT_DIR':str(active),'MOORE_CHECKPOINT_SECONDS':'0'}
args=[str(binary),'768','17'];log=root/'paused.log'
with log.open('w') as f:
    p=sp.Popen(args,stdout=f,stderr=sp.STDOUT,env=env,start_new_session=True,cwd=SRC)
    try:
        until=time.monotonic()+120
        while p.poll() is None and time.monotonic()<until:
            if 'Intra-job checkpointing:' in log.read_text():break
            time.sleep(.005)
        else:raise RuntimeError('probe did not start')
        time.sleep(2);t=time.monotonic();os.killpg(p.pid,signal.SIGINT)
        assert p.wait(timeout=30)==130
        print(f'K10 fixed job pause acknowledgement: {time.monotonic()-t:.4f}s')
    finally:
        if p.poll() is None:os.killpg(p.pid,signal.SIGKILL);p.wait()
with (active/'00000017.state').open('rb') as f:h=SNAP_HEADER.unpack(f.read(SNAP_HEADER.size))
m=re.search(r'Paused job 17: nodes=(\d+) assignments=(\d+)',log.read_text())
assert m and tuple(map(int,m.groups()))==(h[13]-h[11],h[14]-h[12])
print(f'K10 precise pause cut: {h[13]-h[11]:,} nodes and {h[14]-h[12]:,} assignments.')
text=command(args,root/'resumed.log',env=env)
reference=(SRC/'benchmarks/checkpoints/job10/bench_0_0.log').read_text()
pattern=r'PROBE result=0 nodes=(\d+) assignments=(\d+) hist=([0-9a-f]+)'
assert re.search(pattern,text).groups()==re.search(pattern,reference).groups()
assert re.findall(r'^\d+ \d+$',text,re.M)==re.findall(r'^\d+ \d+$',reference,re.M)
print(re.search(r'^PROBE.*$',text,re.M)[0])
print('PASS: identical complete K10 subtree, exact raw depth bins, no skipped or duplicated nodes.')
