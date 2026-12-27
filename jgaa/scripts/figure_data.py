#!/usr/bin/env python3
"""Regenerate the two empirical plots' numerical coordinates (CSV)."""
import argparse,csv
from pathlib import Path
root=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path,required=True)
a=ap.parse_args();d=a.output.resolve();d.mkdir(parents=True,exist_ok=False)
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
rows=read(root/'solver/benchmarks/k9_ablation.csv')[:12]
rows=[x for x in rows if 'rejected' not in x['stage']]
assert len(rows)==11
with (d/'path_ablation.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['stage','name','nodes_fraction','wall_fraction'])
    for i,x in enumerate(rows):
        w.writerow([i,x['stage'],int(x['nodes'])/int(rows[0]['nodes']),float(x['wall_seconds'])/float(rows[0]['wall_seconds'])])
profiles = {}
for label, directory in (("L6","k10_L6"),("L12","k10_completion")):
    profiles[label] = sorted(read(root/"data"/directory/"job_profile.csv"),key=lambda x:int(x["job_id"]))
    times=sorted((float(x["worker_seconds"]) for x in profiles[label]),reverse=True)
    total=sum(times);n=len(times);cumulative=0
    with (d/f"k10_work_distribution_{label}.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["jobs_percent","worker_time_percent"]);w.writerow([0,0])
        for i,t in enumerate(times,1):
            cumulative+=t
            w.writerow([100*i/n,100*cumulative/total])
with (d/"k10_matched_job_durations.csv").open("w",newline="") as f:
    w=csv.writer(f);w.writerow(["job_id","nodes","L6_seconds","L12_seconds"])
    for x,y in zip(profiles["L6"],profiles["L12"]):
        assert (x["job_id"],x["nodes"],x["assignments"],x["replay_path"])==(y["job_id"],y["nodes"],y["assignments"],y["replay_path"])
        if int(x["nodes"])>0: 
            w.writerow([x["job_id"],x["nodes"],x["worker_seconds"],y["worker_seconds"]])
(d/"k10_work_distribution.csv").write_bytes((d/"k10_work_distribution_L12.csv").read_bytes())
print("Coordinates generated:",len(rows),"ablation stages and",n,"ranked jobs for each worker count.")
