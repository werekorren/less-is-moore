#!/usr/bin/env python3
"""Check archived repeat data independently against full logs and manifests."""
import csv, json, hashlib, re, statistics, math
from pathlib import Path
base=Path(__file__).resolve().parents[1]
p=base/'data/jgaa_cycle2/repeated'
m=json.loads((p/'metadata.json').read_text())
trials=list(csv.DictReader((p/'trials.csv').open()))
summary=list(csv.DictReader((p/'summary.csv').open()))
stages=m['sources']
assert m['check']==1 and m['repeats']==5 and m['workers']==4 and m['target']==768
assert len(trials)==60 and len(summary)==12 and len(stages)==12
manifests=[(p/'manifest'/f'{s}.txt').read_bytes() for s in stages]
assert all(x==manifests[0] for x in manifests)
assert hashlib.sha256(manifests[0]).hexdigest()==m['manifest_sha256']
assert manifests[0].splitlines()[0]==b'555 236'
assert len(manifests[0].splitlines())==556
for stage,desc in stages.items():
    raw=(base/'versions/path_kernel/experiments/stages'/f"{desc['snapshot']}.c").read_bytes()
    assert hashlib.sha256(raw).hexdigest()==desc['sha256']
for r in trials:
    txt=(p/r['log']).read_text()
    n,a=map(int,re.search(r'^nodes=(\d+) assignments=(\d+)$',txt,re.M).groups())
    wall=float(re.search(r'^Wall time: ([0-9.]+) seconds',txt,re.M)[1])
    assert (n,a,wall)==(int(r['nodes']),int(r['assignments']),float(r['wall_s']))
    assert 'No graph found.' in txt and 'Correctness mode: level 1' in txt
    assert '4 thread(s), 555 adaptive MRV jobs, frontier symmetry-pruned=236' in txt
    assert 'jobs(done/run/queued)=555/0/0' in txt or re.search(r'jobs=555/555',txt)
    worker=re.findall(r'^\s*T\d+ jobs=\s*\d+ nodes=\s*(\d+) assignments=\s*(\d+)',txt,re.M)
    assert len(worker)==4 and tuple(map(sum,zip(*(tuple(map(int,x)) for x in worker))))==(n,a)
for s in summary:
    rr=[r for r in trials if r['stage']==s['stage']]
    assert len(rr)==5 and {r['round'] for r in rr}==set('12345')
    assert all(r['nodes']==s['nodes'] and r['assignments']==s['assignments'] for r in rr)
    v=[float(r['wall_s']) for r in rr]
    for key,val in [('median_wall_s',statistics.median(v)),('sample_sd_s',statistics.stdev(v)),('minimum_s',min(v)),('maximum_s',max(v))]:
        assert math.isclose(float(s[key]),val,abs_tol=1e-12)
assert len({r['log'] for r in trials})==60
print('VERIFIED: 60 raw logs, 12 identical ordered manifests, source hashes and reported statistics.')
