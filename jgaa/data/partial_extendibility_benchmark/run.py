#!/usr/bin/env python3
"""Compile and execute all pinned tests with independent label/witness checking."""
import argparse, ast, csv, hashlib, json, os, platform, random, re, statistics, subprocess, sys, time
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parent
VARIANTS={
 "short_cycle": ["-DPATH_COVERAGE=0","-DFAST_BLOCK_MATCH=0","-DFAST_DIRTY=0"],
 "composed": ["-DPATH_COVERAGE=1","-DPATH_DUAL=0","-DPATH_BRANCHING=0","-DFAST_BLOCK_MATCH=0","-DFAST_DIRTY=0"],
 "final": [],
}
COMMON=["-std=c11","-O3","-march=native","-mtune=native","-flto","-fopenmp","-DNDEBUG","-DK=7",
 "-DENABLE_STATIC_SYMMETRY_PREFIX=0","-DENABLE_FRONTIER_SYMMETRY_CANON=0","-DENABLE_FRONTIER_CANON_DEDUP=0",
 "-DENABLE_FULL_ORBIT_SYMMETRY=0","-DTRANSPOSE_CANON=0","-DDEEP_FRONTIER_ISO=0","-DUSE_HOFFMAN_SINGLETON_FILTER=0"]
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def verify_matrix(text,p,r):
    m=re.search(r"matrix\((\[.*\])\)",text,re.S)
    require(m is not None,"missing SAT graph")
    A=ast.literal_eval(m.group(1))
    require(len(A)==50 and all(len(row)==50 and set(row)<={0,1} for row in A),"matrix shape")
    adj=[{v for v,x in enumerate(row) if x} for row in A]
    require(all(u not in adj[u] and len(adj[u])==7 for u in range(50)),"degree/loops")
    require(all((v in adj[u])==(u in adj[v]) and (v in adj[u])+len(adj[u]&adj[v])==1
                for u in range(50) for v in range(u+1,50)),"invalid Moore graph")
    for a in range(6):
        require((20+p[a])in adj[14+a] and (26+r[a])in adj[14+a],"pinned edge missing")
    # Verify normalized original labels as well.
    require(adj[0]==set(range(1,8)),"root labels")
    for i in range(1,8):
        require(adj[i]=={0,*range(8+(i-1)*6,8+i*6)},"tree labels")
    for j in range(2,8):
        for a in range(6): require(8+(j-1)*6+a in adj[8+a],"identity edge missing")
def build(out, check, cc):
    out.mkdir()
    raw=(ROOT/"solver/moore_matrix.c").read_text()
    key="            frames[fd++] = (DecisionFrame){v, S->trail_size, cands};"
    require(raw.count(key)==1,"source root branch instrumentation marker mismatch")
    (out/"pinned_matrix.c").write_text(raw.replace(key,"            if (fd == 0 && S->nodes == 1) pinbench_root_branch = 1;\n"+key))
    for variant,flags in VARIANTS.items():
        cmd=[cc,*COMMON,f"-DMOORE_CHECK_LEVEL={check}"]
        if check==2: cmd += ["-DMOORE_AUDIT_INTERVAL=16","-DMOORE_REGIN_SAMPLE_MASK=0","-DPATH_AUDIT_MASK=0"]
        cmd += [*flags,"-I",str(out.resolve()),"-I",str(ROOT/"solver"),str(ROOT/"pinned_driver.c"),"-o",str((out/variant).resolve()),"-lm"]
        (out/f"{variant}.build.json").write_text(json.dumps(cmd,indent=2)+"\n")
        r=subprocess.run(cmd,capture_output=True,text=True)
        (out/f"{variant}.build.log").write_text(r.stdout+r.stderr)
        require(r.returncode==0,f"build failed: {variant}: {r.stderr}")
    return {v:str((out/v).resolve()) for v in VARIANTS}
def summarize(rows, path):
    groups=defaultdict(list)
    for r in rows: groups[r["variant"],r["expected"]].append(r)
    out=[]
    for (v,expected),g in sorted(groups.items()):
        ok=[r for r in g if r["result"]==expected]
        bycase=defaultdict(list)
        for r in ok: bycase[r["case"]].append(r)
        med=[statistics.median(float(x["wall"]) for x in xs) for xs in bycase.values()]
        nodes=[int(xs[0]["nodes"]) for xs in bycase.values() if xs[0]["nodes"]!="NA"]
        assign=[int(xs[0]["assignments"]) for xs in bycase.values() if xs[0]["assignments"]!="NA"]
        first=[xs[0] for xs in bycase.values()]
        out.append(dict(variant=v,expected=expected,cases=len({r["case"] for r in g}),trials=len(g),
           verified_cases=len(bycase),unknown_trials=sum(r["result"]=="UNKNOWN" for r in g),
           pin_reject_cases=sum(r["phase"]=="pins" for r in first),root_resolved_cases=sum(r["phase"]=="root" for r in first),
           nodes_sum=sum(nodes) if nodes else "NA",assignments_sum=sum(assign) if assign else "NA",
           median_case_wall_s=statistics.median(med) if med else "",sum_case_medians_s=sum(med),
           sum_case_median_process_s=sum(statistics.median(float(x["process_wall"]) for x in xs) for xs in bycase.values())))
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
    for r in out:print(json.dumps(r),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True);p.add_argument("--check",type=int,choices=[1,2],default=1)
    p.add_argument("--repeats",type=int,default=5);p.add_argument("--timeout",type=float,default=10)
    p.add_argument("--cpu",type=int);p.add_argument("--sat",action="store_true");p.add_argument("--cases",type=int,nargs="+")
    p.add_argument("--cc",default="gcc")
    a=p.parse_args();require(a.repeats>0 and a.timeout>0,"invalid timing parameters")
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    avail=sorted(os.sched_getaffinity(0));cpu=avail[0] if a.cpu is None else a.cpu
    require(cpu in avail,f"CPU {cpu} unavailable: {avail}")
    os.sched_setaffinity(0,{cpu})
    if a.sat:
        try: from pysat.solvers import Solver
        except ImportError: raise SystemExit("SAT requires python-sat; install it or omit --sat")
    os.environ.update(OMP_DYNAMIC="false",OMP_PLACES="cores",OMP_PROC_BIND="close",OMP_NUM_THREADS="1")
    source_hash=hashlib.sha256((ROOT/"solver/moore_matrix.c").read_bytes()).hexdigest()
    meta=dict(platform=platform.platform(),cpu=cpu,allowed_before=avail,check=a.check,repeats=a.repeats,
        timeout_seconds=a.timeout,cc=subprocess.check_output([a.cc,"--version"],text=True).splitlines()[0],
        cpu_model=next((x.split(":",1)[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines() if x.startswith("model name")),"unknown"),
        solver_sha256=source_hash,random_seed=57,sat=a.sat)
    if a.sat:
        import pysat
        meta["pysat_version"]=pysat.__version__
    (out/"environment.json").write_text(json.dumps(meta,indent=2)+"\n")
    bins=build(out/"build",a.check,a.cc)
    if a.sat:bins["cadical195"]=[sys.executable,str(ROOT/"sat_driver.py")]
    cases=list(csv.DictReader((ROOT/"data/candidates.csv").open()))
    if a.cases is not None:cases=[x for x in cases if int(x["case_id"]) in a.cases]
    require(cases,"no cases selected")
    logdir=out/"logs";logdir.mkdir()
    data=[]
    fields=["variant","case","repeat","expected","result","phase","nodes","assignments","pin_assignments","setup","search","wall","check","decisions","conflicts","process_wall"]
    rng=random.Random(57)
    for rep in range(1,a.repeats+1):
        tasks=[(v,c) for v in bins for c in cases];rng.shuffle(tasks)
        for v,c in tasks:
            i=int(c["case_id"]);p0=list(map(int,c["P23"].split()));r0=list(map(int,c["P24"].split()))
            expected="SAT" if c["expected_extendible"]=="True" else "UNSAT"
            cmd=(bins[v] if isinstance(bins[v],list) else [bins[v]])+list(map(str,p0+r0))
            pref=logdir/f"{v}_case{i:02d}_r{rep}"
            t=time.perf_counter()
            try:
                proc=subprocess.run(cmd,capture_output=True,text=True,timeout=a.timeout)
                elapsed=time.perf_counter()-t
                pref.with_suffix(".log").write_text(proc.stdout+proc.stderr)
                require(proc.returncode==0,f"failed: {pref}: {proc.stderr[-500:]}")
                m=re.search(r"^PINBENCH (.*)$",proc.stdout,re.M)
                require(m is not None,f"missing benchmark output: {pref}")
                d=dict(pair.split("=",1) for pair in m[1].split())
                require(d["result"]==expected,f"incorrect result: {v} case {i}: {d}")
                if d["result"]=="SAT": verify_matrix(proc.stdout,p0,r0)
            except subprocess.TimeoutExpired as e:
                elapsed=time.perf_counter()-t
                def as_bytes(x):
                    return x.encode("utf-8") if isinstance(x,str) else x or b""
                pref.with_suffix(".log").write_bytes(as_bytes(e.stdout)+as_bytes(e.stderr)+b"\nTIMEOUT UNKNOWN\n")
                d=dict(result="UNKNOWN",phase="timeout",nodes="NA",assignments="NA")
            d.update(variant=v,case=i,repeat=rep,expected=expected,process_wall=f"{elapsed:.9f}")
            data.append(d)
            with (out/"raw.csv").open("a",newline="") as f:
                w=csv.DictWriter(f,fieldnames=fields)
                if f.tell()==0:w.writeheader()
                w.writerow(d)
        print(f"Repeat {rep}/{a.repeats}: {len(data)} trials",flush=True)
    summarize(data,out/"summary.csv")
    require(not any(r["result"]=="UNKNOWN" for r in data),"one or more timeouts: UNKNOWN, not exhaustion")
    # Ensure work determinism over complete repeats of each case/variant.
    grouped=defaultdict(set)
    for r in data:grouped[r["variant"],r["case"]].add((r["result"],r["phase"],r["nodes"],r["assignments"]))
    require(all(len(s)==1 for s in grouped.values()),"case work differed across repeats")
    print("PASS: expected labels, every SAT witness including pins, and deterministic work verified.",flush=True)
if __name__=="__main__":main()
