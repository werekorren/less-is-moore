"""Recompute manuscript's derived metrics from transcribed user output.
This is a numerical consistency check, not an independent rerun or audit
of the original frontier ledger."""
import csv
from pathlib import Path
d=Path(__file__).resolve().parent
def read(n):
    with (d/n).open(newline='') as f:return list(csv.DictReader(f))
m={r['metric']:r['value'] for r in read('k10_completion_summary.csv')}
w=read('k10_final_invocation_workers.csv'); t=read('k10_final_tail.csv')
assert len(w)==int(m['workers'])
assert int(m['completed_frontier_jobs'])==int(m['actual_frontier_jobs'])
assert int(t[-1]['active'])==int(t[-1]['queued'])==0
assert all(int(r['done'])+int(r['active'])+int(r['queued'])==int(m['actual_frontier_jobs']) for r in t)
assert all(t[-1][k]==m[k] for k in ['nodes','assignments'])
for k in ['done','nodes','assignments','checkpoint_writes']:
    assert all(int(x[k])<=int(y[k]) for x,y in zip(t,t[1:]))
busy=sum(float(r['busy_seconds']) for r in w)
nodes=sum(int(r['nodes']) for r in w)
print('Final invocation busy worker seconds:',busy)
print('Worker-table nodes (including restored continuations):',nodes)
print('Previous completed-job nodes:',int(m['nodes'])-nodes)
print('Previous completed-job count:',int(m['completed_frontier_jobs'])-sum(int(r['jobs']) for r in w))
print('Audited cumulative worker-hours:',float(m['cumulative_job_worker_seconds'])/3600)
print('Mean checkpoint-write ms:',1000*float(m['checkpoint_worker_write_seconds'])/int(m['checkpoint_writes']))
print('Recorded write time / invocation busy time (%):',100*float(m['checkpoint_worker_write_seconds'])/busy)
print('All transcribed totals consistent.')
