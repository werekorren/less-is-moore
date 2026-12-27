#!/usr/bin/env python3
"""Optional paired overhead comparison with the previous source release.
Pass directories containing the previous and current source versions."""
import argparse,csv,statistics
from pathlib import Path
from checkpoint_tests import command,ENV,SRC
import re,sys,time
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--previous-source',type=Path,required=True)
ap.add_argument('--output',type=Path,required=True)
a=ap.parse_args();root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
previous=a.previous_source.resolve()
binaries={}
for label,source in [('previous',previous),('checkpointed',SRC)]:
    exe=root/f'{label}_k9';binaries[label]=exe
    command(['make','K=9','CHECK=1',f'OUT={exe}'],root/f'build_{label}.log',cwd=source)
rows=[]
for rep in range(5):
    for label in (['previous','checkpointed'] if rep%2==0 else ['checkpointed','previous']):
        source=previous if label=='previous' else SRC
        d=root/f'{label}_{rep}'
        args=[sys.executable,source/'run.py','--binary',binaries[label],'--directory',d,
              '--threads',4,'--target',128]
        start=time.monotonic()
        log=command(args,root/(d.name+'.log'))
        end_to_end=time.monotonic()-start
        n=re.search(r'nodes=(\d+) assignments=(\d+)',log)
        t=re.search(r'Wall time: ([0-9.]+)',log)
        assert n and t and tuple(map(int,n.groups()))==(170707,631790)
        rows.append((rep,label,float(t[1]),end_to_end,*map(int,n.groups())))
        print(rows[-1],flush=True)
with (root/'overhead_previous.csv').open('w') as f:
    w=csv.writer(f);w.writerow(['rep','version','wall_s','end_to_end_s','nodes','assignments']);w.writerows(rows)
for label in binaries:
    t=[r[2] for r in rows if r[1]==label]
    print(f'{label}: median={statistics.median(t):.6f} [{min(t):.6f},{max(t):.6f}], end-to-end median={statistics.median(r[3] for r in rows if r[1]==label):.6f}')

# Post-benchmark integration test: migrate a partial genuine old run, then
# exhaust the remaining paths with the checkpointed solver.
import shutil
from checkpoint_tests import records,runner
old=root/'migration_old';new=root/'migration_new'
shutil.copytree(root/'previous_0',old)
for i,p in enumerate(sorted((old/'done').glob('*.done'))):
    if i%3==0:p.unlink()
old_records=records(old)
command([sys.executable,SRC/'migrate_completed.py','--previous-binary',binaries['previous'],
         '--previous-directory',old,'--new-binary',binaries['checkpointed'],'--new-directory',new,
         '--target',128,'--confirm-equivalent-search'],root/'migration.log')
assert records(new)==old_records
assert 'INCOMPLETE:' in command(runner(binaries['checkpointed'],new)+['--audit'],root/'migration_audit.log',expected=1)
assert 'COMPLETE:' in command(runner(binaries['checkpointed'],new,threads=4,seconds=.005),root/'migration_resume.log')
assert records(old)==old_records
assert records(new)==records(root/'checkpointed_0')
print(f'PASS migration: {len(old_records)} genuine old completions, 39 newly searched, all 117 records exactly equal (except timing).')
