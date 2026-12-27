#!/usr/bin/env python3
"""Replay the archived symmetry audit without rebuilding the C solver."""
import itertools, json, re
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'data/jgaa_cycle2/symmetry'
results=json.loads((p/'audit_results.json').read_text())
def normedge(a,b): return (min(a,b),max(a,b))
def decode(edges): return frozenset(tuple(map(int,x.split(':'))) for x in edges)
def maps(k):
    q=k-1
    for tail in itertools.permutations(range(1,q)):
        pi=(0,)+tail
        yield [(g if g<2 else pi[g-1]+1)*q+pi[r] for g in range(k) for r in range(q)]
def transform(es,m):
    return frozenset(normedge(m[u],m[v]) for u,v in es)
def check_prefix(k):
    q=k-1
    count=0
    for row in itertools.permutations([0]+list(range(2,q))):
        values=dict(zip(range(1,q),row))
        for g in range(1,q):
            hi=min(q-1,g+1)
            if values[g]>hi:
                r=values[g]
                old=values.copy()
                def swap(x): return r if x==hi else hi if x==r else x
                values={swap(h):swap(c) for h,c in old.items()}
                assert all(old[h]==values[h] for h in range(1,g))
            assert values[g]<=hi
        assert set(values)==set(range(1,q)) and set(values.values())==set(row)
        count+=1
    return count
total_o=total_d=total_caps=total_prefix=0
for r in results:
    k=r['k']
    if r['test']=='prefix':
        n=check_prefix(k)
        assert n==r['rows']; total_prefix+=n
        continue
    states={};o=d=co=cc=0;ss=list(maps(k))
    assert len(ss)==r['permutations']
    txt=(p/f"k{k}_{r['case']}.log").read_text()
    for line in txt.splitlines():
        if not line.startswith('WITNESS_'): continue
        tag,*data=line.split()
        if tag=='WITNESS_STATE':
            states[int(data[0])]=decode(data[1:])
        elif tag=='WITNESS_ORBIT':
            u,v,w=map(int,data[:3]);E=decode(data[3:])
            assert any(normedge(m[u],m[v])==normedge(u,w) and transform(E,m)==E for m in ss)
            o+=1
        elif tag=='WITNESS_DEDUP':
            i,j=map(int,data)
            assert len(states[i])==len(states[j]) and any(transform(states[i],m)==states[j] for m in ss)
            d+=1
        elif tag=='WITNESS_ORBIT_CAP': co+=1
        elif tag=='WITNESS_CANON_CAP': cc+=1
        else: raise ValueError(tag)
    assert (o,d,co,cc,len(states))==tuple(r[x] for x in ('orbit_discards','dedup_discards','orbit_caps','canon_caps','replayed_states'))
    if r['case']=='cap1': assert o==d==0 and co+cc>0
    if k==7: assert 'Found graph.' in txt
    else: assert re.search(r'EXHAUSTED frontier: (\d+)/\1 jobs',txt) and 'No graph found.' in txt
    assert 'Correctness mode: level 2' in txt
    total_o+=o;total_d+=d;total_caps+=co+cc
assert (total_prefix,total_o,total_d,total_caps)==(46200,30,274,932)
print(f'VERIFIED {total_prefix:,} prefix permutations, {total_o} orbit and {total_d} canonical witness deletions, {total_caps} capped tests.')
