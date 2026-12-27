#!/usr/bin/env python3
"""Fresh Boolean SAT model with the same pins, without incompatible prefix units."""
import sys
import time
from reference_boolean import Boolean, matrix
from pysat.solvers import Solver
def main():
    if len(sys.argv)!=13:
        raise SystemExit("12 mandatory values required")
    p=list(map(int,sys.argv[1:7]));r=list(map(int,sys.argv[7:]))
    start=time.perf_counter()
    b=Boolean(7)
    prefix=[[b.edge(2,j,0,j-2)] for j in range(3,8)]
    for unit in prefix:
        if b.clauses.count(unit)!=1:
            raise RuntimeError("normalization clause mismatch")
        b.clauses.remove(unit)
    clauses=b.cnf()+[[b.edge(2,3,a,x)] for a,x in enumerate(p)]+[[b.edge(2,4,a,x)] for a,x in enumerate(r)]
    with Solver(name='cadical195',bootstrap_with=clauses) as solver:
        ready=time.perf_counter()
        sat=solver.solve()
        end=time.perf_counter()
        stats=solver.accum_stats()
        if sat:
            model=set(x for x in solver.get_model() if x>0)
            for a,x in enumerate(p): assert b.edge(2,3,a,x) in model
            for a,x in enumerate(r): assert b.edge(2,4,a,x) in model
            A=matrix(7,lambda i,j,a,b_:b.edge(i,j,a,b_) in model)
    print(f"PINBENCH result={'SAT' if sat else 'UNSAT'} phase=sat nodes=NA assignments=NA pin_assignments=12 setup={ready-start:.9f} search={end-ready:.9f} wall={end-start:.9f} check=SAT decisions={stats.get('decisions',0)} conflicts={stats.get('conflicts',0)}")
    if sat:
        print("matrix(" + repr(A)+")")
if __name__=="__main__":main()
