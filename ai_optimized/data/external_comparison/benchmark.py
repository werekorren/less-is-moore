#!/usr/bin/env python3
"""Independent rooted Moore graph formulations. No spectral nonexistence shortcut."""
import argparse, itertools as it, json, time, pathlib
from itertools import combinations
def matrix(k, edge):
    q=k-1; n=k*k+1
    A=[[0]*n for _ in range(n)]
    def add(u,v): A[u][v]=A[v][u]=1
    def leaf(i,a): return k+1+(i-1)*q+a
    for i in range(1,k+1):
        add(0,i)
        for a in range(q): add(i,leaf(i,a))
    for j in range(2,k+1):
        for a in range(q): add(leaf(1,a),leaf(j,a))
    for i,j in combinations(range(2,k+1),2):
        for a,b in it.product(range(q),repeat=2):
            if a!=b and edge(i,j,a,b): add(leaf(i,a),leaf(j,b))
    # Verify independently by graph degrees and unique paths between every pair.
    assert all(sum(r)==k for r in A)
    for i,j in combinations(range(n),2):
        assert A[i][j]+sum(A[i][h]*A[h][j] for h in range(n))==1
    return A
class Boolean:
    def __init__(self,k):
        self.k=k; self.q=q=k-1; gs=list(range(2,k+1)); self.gs=gs
        self.nv=0; self.groups=[]; self.clauses=[]; self.e={}
        for i,j in combinations(gs,2):
            for a,b in it.product(range(q),repeat=2):
                if a!=b: self.e[i,j,a,b]=self.var()
        # Perfect matchings and Sum-to-J in both directions.
        for i,j in combinations(gs,2):
            for a in range(q):
                self.groups.append([self.edge(i,j,a,b) for b in range(q) if a!=b])
                self.groups.append([self.edge(i,j,b,a) for b in range(q) if a!=b])
        for i in gs:
            for a,b in it.product(range(q),repeat=2):
                if a!=b: self.groups.append([self.edge(i,j,a,b) for j in gs if j!=i])
        for j in gs[1:]: self.clauses.append([self.edge(2,j,0,j-2)])
        # Each slot is a direct or composed permutation row, with one endpoint.
        # Channel actual two-edge paths into their endpoint slot with implications.
        for i,j in combinations(gs,2):
            hs=[h for h in gs if h not in (i,j)]
            for a in range(q):
                bs=[b for b in range(q) if b!=a]
                Y={(h,b):self.var() for h in hs for b in bs}
                for h in hs:
                    self.groups.append([Y[h,b] for b in bs])
                    for c in bs:
                        for b in range(q):
                            if b==c: continue
                            p=self.edge(i,h,a,c); r=self.edge(h,j,c,b)
                            self.clauses.append([-p,-r] if a==b else [-p,-r,Y[h,b]])
                for b in bs:
                    self.groups.append([self.edge(i,j,a,b)]+[Y[h,b] for h in hs])
    def var(self): self.nv+=1; return self.nv
    def edge(self,i,j,a,b):
        return self.e[i,j,a,b] if i<j else self.e[j,i,b,a]
    def cnf(self):
        return self.clauses+[c for g in self.groups for c in [g]+[[-u,-v] for u,v in combinations(g,2)]]
def sat(k,name,limit,seed):
    from pysat.solvers import Solver
    import pysat
    t=time.perf_counter(); b=Boolean(k); clauses=b.cnf()
    # The wrapper enforces an external wall-clock timeout, including setup.
    with Solver(name=name,bootstrap_with=clauses,use_timer=True) as s:
        setup=time.perf_counter()-t
        print(json.dumps(dict(event='model',backend=name,version=pysat.__version__,k=k,vars=b.nv,clauses=len(clauses),setup=setup)),flush=True)
        ts=time.perf_counter()
        ans=s.solve()
        elapsed=time.perf_counter()-ts
        rec=dict(result='SAT' if ans else 'UNSAT',setup=setup,solve=elapsed,wall=setup+elapsed)
        try: rec['stats']=s.accum_stats()
        except NotImplementedError: pass
        if ans:
            model=set(x for x in s.get_model() if x>0)
            rec['A']=matrix(k,lambda i,j,a,b_:b.edge(i,j,a,b_) in model)
    return rec
def cp(k,encoding,limit,seed):
    import ortools
    from ortools.sat.python import cp_model
    t=time.perf_counter(); m=cp_model.CpModel(); q=k-1; gs=list(range(2,k+1))
    if encoding=='cp-bool':
        b=Boolean(k); x=[None]+[m.new_bool_var(f'x{i}') for i in range(1,b.nv+1)]
        def lit(v): return x[v] if v>0 else ~x[-v]
        for g in b.groups: m.add_exactly_one([lit(v) for v in g])
        for c in b.clauses: m.add_bool_or([lit(v) for v in c])
        def extract(s): return matrix(k,lambda i,j,a,b_:s.value(x[b.edge(i,j,a,b_)])==1)
    else:
        def row(name):
            return [m.new_int_var_from_domain(cp_model.Domain.from_values([b for b in range(q) if b!=a]),f'{name}_{a}') for a in range(q)]
        P={(i,j):row(f'p{i}_{j}') for i in gs for j in gs if i!=j}
        for i,j in combinations(gs,2):
            m.add_inverse(P[i,j],P[j,i])
        for i in gs:
            for a in range(q): m.add_all_different([P[i,j][a] for j in gs if j!=i])
        for j in gs[1:]: m.add(P[2,j][0]==j-2)
        for i,j in combinations(gs,2):
            for a in range(q):
                values=[P[i,j][a]]
                for h in gs:
                    if h in (i,j): continue
                    v=m.new_int_var_from_domain(cp_model.Domain.from_values([b for b in range(q) if b!=a]),f'e{i}_{h}_{j}_{a}')
                    m.add_element(P[i,h][a],P[h,j],v)
                    values.append(v)
                m.add_all_different(values)
        def extract(s): return matrix(k,lambda i,j,a,b_:s.value(P[i,j][a])==b_)
    s=cp_model.CpSolver(); s.parameters.num_search_workers=1; s.parameters.random_seed=seed; s.parameters.max_time_in_seconds=limit
    setup=time.perf_counter()-t
    print(json.dumps(dict(event='model',backend=encoding,version=ortools.__version__,k=k,vars=len(m.proto.variables),constraints=len(m.proto.constraints),setup=setup)),flush=True)
    ts=time.perf_counter(); ans=s.solve(m); elapsed=time.perf_counter()-ts
    rec=dict(result='SAT' if ans in (cp_model.OPTIMAL,cp_model.FEASIBLE) else 'UNSAT' if ans==cp_model.INFEASIBLE else s.status_name(ans),setup=setup,solve=elapsed,wall=setup+elapsed,branches=s.num_branches,conflicts=s.num_conflicts,solver_wall=s.wall_time)
    if rec['result']=='SAT': rec['A']=extract(s)
    return rec
def main():
    p=argparse.ArgumentParser(); p.add_argument('k',type=int); p.add_argument('backend'); p.add_argument('--seconds',type=float,default=60); p.add_argument('--seed',type=int,default=0); p.add_argument('--matrix',type=pathlib.Path); a=p.parse_args()
    rec=cp(a.k,a.backend,a.seconds,a.seed) if a.backend.startswith('cp-') else sat(a.k,a.backend,a.seconds,a.seed)
    if 'A' in rec:
        A=rec.pop('A'); rec['verified']=True
        if a.matrix: a.matrix.write_text('matrix([\n'+',\n'.join(str(r) for r in A)+'\n])\n')
    print(json.dumps(rec),flush=True)
if __name__=='__main__': main()
