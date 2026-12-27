#!/usr/bin/env python3
"""Independent exhaustive residual-permutation witness check for actual frontier discards.
The solver is instrumented only to expose states/candidate pairs and deduplication
indices. A Python oracle enumerates every residual permutation independently of
C signatures, active-label compression, DFS limits, and canonical encodings.
Only the default rooted pruning is audited; optional experimental symmetry is off.
Also exhaustively check the first-use prefix normalization on small row permutations.
"""
import argparse, itertools, json, os, re, subprocess, hashlib, csv
from pathlib import Path
ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--solver',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--cpu',type=int,default=min(os.sched_getaffinity(0)));a=ap.parse_args();root=a.solver.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
orig=(root/'moore_matrix.c').read_text();s=orig
# Expose original assigned physical edge sets, not canonical keys/signatures.
helper=r'''
static void witness_state(void) {
    for (int gb=0;gb<NUM_BLOCKS;++gb) for (int rr=0;rr<Q;++rr) {
        int cc=S->perm[gb][rr];
        if(cc>=0) fprintf(stderr," %d:%d",block_i[gb]*Q+rr,block_j[gb]*Q+cc);
    }
    fputc('\n',stderr);
}
'''
needle='static uint64_t frontier_symmetry_reduce(uint32_t v, uint64_t mask,'
assert s.count(needle)==1;s=s.replace(needle,helper+'\n'+needle)
needle='if (sym_candidates_equivalent(v, c, rep)) {';assert s.count(needle)==1
s=s.replace(needle,needle+r'''
                int bb=(int)(v/Q), rr=(int)(v%Q);
                fprintf(stderr,"WITNESS_ORBIT %d %d %d",block_i[bb]*Q+rr,block_j[bb]*Q+c,block_j[bb]*Q+rep);
                witness_state();
''')
needle='if (!canonical_key_orientation(&keys[i],0)) continue;';assert s.count(needle)==1
s=s.replace(needle,r'''fprintf(stderr,"WITNESS_STATE %zu",i); witness_state();
        '''+needle)
needle='if (!drop[j] && canonical_keys_equal(&keys[i], &keys[j])) {';assert s.count(needle)==1
s=s.replace(needle,needle+'\n                fprintf(stderr,"WITNESS_DEDUP %zu %zu\\n",i,j);')
needle='int r = sym_auto_dfs(&ctx, 0);';assert s.count(needle)==1
s=s.replace(needle,needle+'\n    if(r < 0) fputs("WITNESS_ORBIT_CAP\\n",stderr);')
needle='if (c.nodes > c.limit) { free(c.best); free(c.tmp); return 0; }';assert s.count(needle)==1
s=s.replace(needle,'if (c.nodes > c.limit) { fputs("WITNESS_CANON_CAP\\n",stderr); free(c.best); free(c.tmp); return 0; }')
patched=out/'witness_solver.c';patched.write_text(s)

def edge(u,v):return (u,v) if u<v else (v,u)
def maps(k):
 q=k-1
 for tail in itertools.permutations(range(1,q)):
  p=(0,)+tail
  yield tuple((g if g<2 else p[g-1]+1)*q+p[r] for g in range(k) for r in range(q))
def state(txt):return frozenset(tuple(map(int,z.split(':'))) for z in txt)
def image(es,p):return frozenset(edge(p[u],p[v]) for u,v in es)

def check_trace(k,log):
 es_by_id={};oc=dc=capo=capc=0;pms=list(maps(k))
 for ln in log.read_text().splitlines():
  if not ln.startswith('WITNESS_'):continue
  tag,*tok=ln.split()
  if tag=='WITNESS_STATE':es_by_id[int(tok[0])]=state(tok[1:]);continue
  if tag=='WITNESS_ORBIT_CAP':capo+=1;continue
  if tag=='WITNESS_CANON_CAP':capc+=1;continue
  if tag=='WITNESS_ORBIT':
   u,v,w=map(int,tok[:3]);es=state(tok[3:]);assert any(edge(p[u],p[v])==edge(u,w) and image(es,p)==es for p in pms),('orbit',k,ln);oc+=1
  elif tag=='WITNESS_DEDUP':
   i,j=map(int,tok);s,t=es_by_id[i],es_by_id[j];assert len(s)==len(t) and any(image(s,p)==t for p in pms),('dedup',k,i,j);dc+=1
  else:raise ValueError(tag)
 return dict(orbit_discards=oc,dedup_discards=dc,orbit_caps=capo,canon_caps=capc,replayed_states=len(es_by_id),permutations=len(pms))

def prefix_check(k):
 # C groups 0,1 fixed; row index 1 of group 1 used for first-use normalization.
 # Target group with label g uses one of q-1 leaf coordinates (all except 1).
 q=k-1; count=0
 for row in itertools.permutations([0]+list(range(2,q))):
  v={g:r for g,r in zip(range(1,q),row)}
  for g in range(1,q):
   hi=min(q-1,g+1);r=v[g]
   if r>hi:
    def swap(x):return hi if x==r else r if x==hi else x
    # Simultaneous coordinate and group-label permutation; earlier positions and values fixed.
    old={h:v[h] for h in range(1,g+1)}
    v={swap(h):swap(c) for h,c in v.items()}
    assert all(v[h]==old[h] for h in range(1,g))
    assert v[g]==hi
   assert v[g]<=hi
  assert set(v)==set(range(1,q)) and set(v.values())==set(row)
  count+=1
 return count
res=[]
for k in (7,8,9,10):
 n=prefix_check(k);print(f'K={k}: {n} complete first-use rows normalized',flush=True);res.append(dict(test='prefix',k=k,case='all row permutations',rows=n))
# Full and capped runs, both production search and witness trace. The cap=1 tests
# exercise conservative failure behavior, not a different mathematical problem.
for k in (7,8,9):
 for style in (('default','cap1') if k<9 else ('default',)):
  exe=out/f'k{k}_{style}'; cap=[] if style=='default' else ['-DSYM_AUTOMORPHISM_NODE_LIMIT=1','-DSYM_CANON_NODE_LIMIT=1']
  flags=['gcc','-std=c11','-O2','-fopenmp','-DNDEBUG',f'-DK={k}','-DMOORE_CHECK_LEVEL=2','-DMOORE_AUDIT_INTERVAL=256','-DMOORE_REGIN_SAMPLE_MASK=127','-DDEPTH_SAMPLE_STRIDE=1','-I',str(root),*cap,str(root/'main.c'),str(patched),'-lm','-o',str(exe)]
  (out/f'k{k}_{style}_build.json').write_text(json.dumps(flags,indent=2));subprocess.run(flags,check=True)
  env={**os.environ,'OMP_DYNAMIC':'false','OMP_PLACES':'{'+str(a.cpu)+'}','OMP_PROC_BIND':'close'}
  log=out/f'k{k}_{style}.log'
  with log.open('w') as f:subprocess.run(['taskset','-c',str(a.cpu),str(exe),'1',str(768 if k==9 else 512)],cwd=out,env=env,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=120)
  data=check_trace(k,log);txt=log.read_text()
  if k==7:
   assert 'Found graph.' in txt;subprocess.run(['python3',str(root/'verify_moore_output.py'),str(log)],check=True);result='independently verified graph'
  else:
   assert 'EXHAUSTED frontier:' in txt and 'No graph found.' in txt;result='exhausted'
   if k==9:assert 'nodes=125935 assignments=465299' in txt
  if style=='cap1':assert data['orbit_caps']+data['canon_caps']>0
  if style=='default':assert data['orbit_discards']+data['dedup_discards']>0
  res.append(dict(test='frontier',k=k,case=style,**data,result=result));print(k,style,data,result,flush=True)
(out/'audit_results.json').write_text(json.dumps(res,indent=2)+'\n');print('ALL independent witness and first-use tests passed.',flush=True)
