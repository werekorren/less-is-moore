#!/usr/bin/env python3
"""Offline verification of all archived pinned-trial records and graph witnesses."""
import argparse,csv,json,re,subprocess,sys,tempfile,math,hashlib
from pathlib import Path
from collections import defaultdict
from run import ROOT,verify_matrix,require,summarize,COMMON,VARIANTS

def audit(path):
    env=json.loads((path/"environment.json").read_text())
    raw=(ROOT/"solver/moore_matrix.c").read_bytes()
    require(env["solver_sha256"]==hashlib.sha256(raw).hexdigest(),"production source hash mismatch")
    key=b"            frames[fd++] = (DecisionFrame){v, S->trail_size, cands};"
    require(raw.count(key)==1,"instrumentation marker mismatch")
    instrumented=raw.replace(key,b"            if (fd == 0 && S->nodes == 1) pinbench_root_branch = 1;\n"+key)
    require((path/"build/pinned_matrix.c").read_bytes()==instrumented,"instrumented source mismatch")
    for v,flags in VARIANTS.items():
        cmd=json.loads((path/"build"/f"{v}.build.json").read_text())
        expected=COMMON+[f"-DMOORE_CHECK_LEVEL={env['check']}"]
        if env["check"]==2: expected += ["-DMOORE_AUDIT_INTERVAL=16","-DMOORE_REGIN_SAMPLE_MASK=0","-DPATH_AUDIT_MASK=0"]
        require(cmd[1:cmd.index("-I")]==expected+flags,f"compile flags differ: {v}")
    rows=list(csv.DictReader((path/"raw.csv").open()))
    case_rows={int(x["case_id"]):x for x in csv.DictReader((ROOT/"data/candidates.csv").open())}
    variants=["short_cycle","composed","final"]+["cadical195"]*int(env["sat"])
    expected_keys={(v,i,r) for v in variants for i in case_rows for r in range(1,env["repeats"]+1)}
    seen=set();work=defaultdict(set)
    for row in rows:
        v,i,rep=row["variant"],int(row["case"]),int(row["repeat"])
        key=(v,i,rep)
        require(key in expected_keys and key not in seen,f"invalid/duplicate trial {key}")
        seen.add(key)
        c=case_rows[i];exp="SAT" if c["expected_extendible"]=="True" else "UNSAT"
        log=(path/"logs"/f"{v}_case{i:02d}_r{rep}.log").read_text()
        m=re.search(r"^PINBENCH (.*)$",log,re.M)
        require(m is not None,f"missing solver result {key}")
        values=dict(x.split("=",1) for x in m[1].split())
        for k,x in values.items(): require(row[k]==x,f"raw/log mismatch {key} {k}")
        require(row["result"]==row["expected"]==exp,f"wrong outcome {key}")
        if exp=="SAT":
            verify_matrix(log,list(map(int,c["P23"].split())),list(map(int,c["P24"].split())))
        work[v,i].add((row["result"],row["phase"],row["nodes"],row["assignments"]))
    require(seen==expected_keys,"incomplete suite")
    require(all(len(s)==1 for s in work.values()),"inconsistent repeated work")
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/"summary.csv";summarize(rows,f)
        # Python 3.12 changed float summation; compare numeric time summaries
        # at rounding-error tolerance, not their serialized decimal spellings.
        # All count and label fields remain exact.
        actual=list(csv.DictReader(f.open()))
        saved=list(csv.DictReader((path/"summary.csv").open()))
        require(len(actual)==len(saved),"summary row count mismatch")
        times={"median_case_wall_s","sum_case_medians_s","sum_case_median_process_s"}
        for a,b in zip(actual,saved):
            require(a.keys()==b.keys(),"summary columns mismatch")
            for k in a:
                if k in times and a[k] and b[k]:
                    require(math.isclose(float(a[k]),float(b[k]),rel_tol=1e-14,abs_tol=1e-16),f"summary mismatch: {k}")
                else:
                    require(a[k]==b[k],f"summary mismatch: {k}")
    print(f"PASS {path.name}: {len(rows)} results, all labels and SAT witnesses checked.")
    return {k:next(iter(v)) for k,v in work.items() if k[0]!="cadical195"}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("directories",type=Path,nargs="+");a=p.parse_args()
    # Independently regenerate the reference labels from both graph matrices.
    with tempfile.TemporaryDirectory() as tmp:
        for graph,expected in [("cadical195_k7_r1.matrix","candidates.csv"),("cp-bool_k7_r1.matrix","candidates_cp.csv")]:
            output=Path(tmp)/expected
            subprocess.run([sys.executable,str(ROOT/"data/design.py"),"--graph",str(ROOT/"data"/graph),"--output",str(output)],check=True)
            require(output.read_bytes()==(ROOT/"data"/expected).read_bytes(),"reference oracle mismatch")
    results=[audit(x) for x in a.directories]
    require(all(x==results[0] for x in results),"C search work differs between correctness/timing runs")
    print("PASS: all full C suites have identical per-case outcomes, node and assignment counts.")
if __name__=="__main__":main()
