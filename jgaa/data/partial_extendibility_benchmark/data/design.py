#!/usr/bin/env python3
"""Construct a k=7 partial-block completion benchmark independently of Less-is-Moore.

The oracle uses uniqueness of the Hoffman--Singleton graph only to label test
instances. It does NOT run the completion solver or measure its performance.
"""
import argparse
import ast
import csv
from itertools import permutations
from pathlib import Path

Q = 6
S = list(permutations(range(Q)))

def check(condition, message):
    if not condition:
        raise ValueError(message)

def relabel(p, r, s):
    """Simultaneously conjugate by s (old coordinate -> new coordinate)."""
    a, b = [0]*Q, [0]*Q
    for i in range(Q):
        a[s[i]], b[s[i]] = s[p[i]], s[r[i]]
    return tuple(a), tuple(b)

def partial_short_cycle_free(p, r):
    A = [set() for _ in range(50)]
    def leaf(i, a): return 8 + (i-1)*Q + a
    def add(u,v):
        A[u].add(v); A[v].add(u)
    for i in range(1,8):
        add(0,i)
        for a in range(Q):
            add(i,leaf(i,a))
    for j in range(2,8):
        for a in range(Q):
            add(leaf(1,a),leaf(j,a))
    for a in range(Q):
        add(leaf(2,a),leaf(3,p[a]))
        add(leaf(2,a),leaf(4,r[a]))
    return all((v in A[u])+len(A[u]&A[v])<=1
               for u in range(50) for v in range(u+1,50))

def candidate_orbits():
    D=[p for p in S if all(p[i]!=i for i in range(Q))]
    domain={(p,r) for p in D for r in D if all(p[i]!=r[i] for i in range(Q))}
    remaining=set(domain)
    reps=[]
    lookup={}
    for pair in sorted(domain):
        if pair not in remaining:
            continue
        p,r=pair
        orbit={relabel(p,r,s) for s in S}
        check(orbit<=remaining,"overlapping or incomplete orbit")
        check(partial_short_cycle_free(p,r),"candidate has triangle or quadrangle")
        idx=len(reps)
        reps.append((p,r,len(orbit)))
        lookup.update({x:idx for x in orbit})
        remaining-=orbit
    check(not remaining and len(lookup)==len(domain),"incomplete orbit cover")
    print(f"Derangements: {len(D)}; ordered pairs: {len(domain)}; "
          f"coordinate-conjugacy orbits: {len(reps)}")
    return reps,lookup

def load_hs(path):
    t=path.read_text().strip()
    check(t.startswith("matrix(") and t.endswith(")"),"expected matrix([...])")
    A=ast.literal_eval(t[7:-1])
    check(len(A)==50 and all(len(r)==50 and set(r)<={0,1} for r in A),"matrix shape")
    adj=[{v for v,x in enumerate(r) if x} for r in A]
    check(all(u not in adj[u] and len(adj[u])==7 for u in range(50)), "degree/loops")
    check(all((v in adj[u])==(u in adj[v]) and
              (v in adj[u])+len(adj[u]&adj[v])==1
              for u in range(50) for v in range(u+1,50)),"Moore identity")
    return adj

def classify(adj, lookup, reps):
    counts=[0]*len(reps)
    witnesses=[None]*len(reps)
    for root in range(50):
        groups=sorted(adj[root])
        for reference in groups:
            ref_leaves=sorted(adj[reference]-{root})
            others=[g for g in groups if g!=reference]
            coords={}
            for g in others:
                leaves=adj[g]-{root}
                options=[adj[x]&leaves for x in ref_leaves]
                check(all(len(x)==1 for x in options),"nonunique group-1 matching")
                coords[g]=[next(iter(x)) for x in options]
                check(len(set(coords[g]))==Q,"not a coordinate bijection")
            pairmap={}
            for i,j in permutations(others,2):
                ij=[adj[x]&set(coords[j]) for x in coords[i]]
                check(all(len(x)==1 for x in ij),"nonunique group matching")
                pairmap[i,j]=tuple(coords[j].index(next(iter(x))) for x in ij)
            for i,j,h in permutations(others,3):
                p,r=pairmap[i,j],pairmap[i,h]
                idx=lookup[p,r]
                counts[idx]+=1
                if witnesses[idx] is None:
                    # Explicit coordinate relabeling from this rooted copy
                    # to the representative stored in the candidate CSV.
                    rep=tuple(reps[idx][:2])
                    s=next(s for s in S if relabel(p,r,s)==rep)
                    witnesses[idx]=(root,reference,i,j,h,s)
    check(sum(counts)==50*7*6*5*4,"root/role coverage")
    print(f"Independent oracle: {sum(counts)} ordered root/role choices; "
          f"{sum(x>0 for x in counts)} extendible classes; "
          f"{sum(x==0 for x in counts)} nonextendible classes")
    return counts,witnesses

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph",type=Path,required=True,help="independently verified HS adjacency matrix")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    reps,lookup=candidate_orbits()
    counts,witnesses=classify(load_hs(args.graph),lookup,reps)
    with args.output.open("w",newline="") as f:
        w=csv.writer(f)
        w.writerow(["case_id","P23","P24","orbit_size","short_cycle_free",
                    "hs_root_role_occurrences","expected_extendible",
                    "witness_root_ref_2_3_4","witness_coordinate_relabeling"])
        for i,((p,r,n),count,witness) in enumerate(zip(reps,counts,witnesses)):
            w.writerow([i," ".join(map(str,p))," ".join(map(str,r)),n,True,
                        count,bool(count),"" if witness is None else " ".join(map(str,witness[:5])),
                        "" if witness is None else " ".join(map(str,witness[5]))])
if __name__=="__main__":
    main()
