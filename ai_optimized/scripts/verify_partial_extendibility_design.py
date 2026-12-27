#!/usr/bin/env python3
"""Regenerate the proposed degree-7 benchmark from two archived graph matrices."""
import csv
from pathlib import Path
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parents[1]
design=root/"data/partial_extendibility_design"
logs=root/"data/external_comparison/logs"
with tempfile.TemporaryDirectory() as tmp:
    files=[]
    for graph, archived in [
        ("cadical195_k7_r1.matrix", "candidates.csv"),
        ("cp-bool_k7_r1.matrix", "candidates_cp.csv")]:
        out=Path(tmp)/archived
        subprocess.run([sys.executable,str(design/"design.py"),"--graph",str(logs/graph),"--output",str(out)],check=True)
        if out.read_bytes()!=(design/archived).read_bytes():
            raise ValueError(f"Regenerated reference file differs: {archived}")
        with out.open(newline="") as f: files.append(list(csv.DictReader(f)))
    if len(files[0])!=49 or len(files[1])!=49:
        raise ValueError("Unexpected orbit count")
    for a,b in zip(*files):
        if any(a[k]!=b[k] for k in a if not k.startswith("witness_")):
            raise ValueError("The independent reference classifications differ")
    if sum(a["expected_extendible"]=="True" for a in files[0])!=1:
        raise ValueError("Unexpected positive-class count")
print("PASS: both independently verified graphs reproduce all 49 reference labels.")
