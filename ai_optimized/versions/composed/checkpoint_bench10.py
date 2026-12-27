#!/usr/bin/env python3
"""Fixed K10 frontier job 17: paired throughput, frequent durable writes,
and exact SIGKILL/restart comparison; NOT a full K10 search."""
import argparse,csv,hashlib,os,re,statistics
from pathlib import Path
from checkpoint_tests import SRC, ENV, command, crash
from run import sha,SNAP_HEADER

ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path,required=True)
ap.add_argument('--repeats',type=int,default=2)
a=ap.parse_args();root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
binary=root/'ckprobe10'
command(['gcc','-std=c11','-O3','-march=native','-mtune=native','-flto','-fopenmp',
         '-DNDEBUG','-DK=10','-DMOORE_CHECK_LEVEL=1','-DDEPTH_SAMPLE_STRIDE=1',
         'checkpoint_probe.c','-o',binary,'-lm'],root/'build.log')
manifest=SRC/'benchmarks/current_frontier_k10_768.txt'
base={**ENV,'MOORE_BINARY_SHA256':sha(binary),'MOORE_MANIFEST_SHA256':sha(manifest)}
args=[binary,768,17]
rows=[];reference=None
pattern=r'PROBE result=(\d+) nodes=(\d+) assignments=(\d+) hist=([0-9a-f]+) wall=([0-9.]+) writes=(\d+) bytes=(\d+) write_seconds=([0-9.]+) restores=(\d+) restored_nodes=(\d+)'
def get(log):
    m=re.search(pattern,log)
    assert m,log
    record=tuple(m.groups()[:4])
    histogram=tuple(re.findall(r'^\d+ \d+$',log,re.M))
    assert record[:3]==('0','1170317','5427622'),record
    return (record,histogram),m.groups()[4:]
def scenario(name,interval):
    d=root/name;d.mkdir()
    return d,{**base,'MOORE_SNAPSHOT_DIR':str(d),'MOORE_CHECKPOINT_SECONDS':str(interval)}
for rep in range(a.repeats):
    for interval in ([0,1] if rep%2==0 else [1,0]):
        name=f'bench_{rep}_{interval}';d,env=scenario(name,interval)
        log=command(args,root/(name+'.log'),env=env)
        exact,metrics=get(log)
        if reference is None:reference=exact
        assert exact==reference
        row=(rep,interval,*metrics);rows.append(row);print(row,flush=True)
d,env=scenario('crashes',.5)
prev=0
for i in range(2):
    crash(args,root/f'kill{i}.log',d,after_nodes=prev,env=env)
    with (d/'00000017.state').open('rb') as f:h=SNAP_HEADER.unpack(f.read(SNAP_HEADER.size))
    prev=h[13]-h[11]
    print(f'K10 interruption {i+1}: saved nodes={prev}',flush=True)
log=command(args,root/'resumed.log',env=env)
exact,metrics=get(log);assert exact==reference
print(f'K10 resumed job: {metrics}; exact histogram match.',flush=True)
with (root/'overhead_k10.csv').open('w') as f:
    w=csv.writer(f);w.writerow(['rep','interval_s','wall_s','writes','bytes','write_seconds','restores','restored_nodes']);w.writerows(rows)
for interval in (0,1):
    values=[float(r[2]) for r in rows if r[1]==interval]
    print(f'K10 interval={interval}: median={statistics.median(values):.6f} range=[{min(values):.6f},{max(values):.6f}]')
