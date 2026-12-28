#!/usr/bin/env python3
"""Verify archived run records and raw outputs, then regenerate the summary.
Does not trust a cached .verify file. It does not rerun or certify exhaustion.
"""
import argparse, csv, json, math, pathlib, re, statistics, subprocess, sys
from collections import defaultdict
from run_trial import read_g6, verify_moore, write_matrix

BASE=pathlib.Path(__file__).resolve().parent
def require(cond, msg):
    if not cond:
        raise ValueError(msg)
def verify(r,path):
    k,solver,run=r['k'],r['solver'],r['run']
    require(path.name==f'{solver}_k{k}_{run}.json',f'{path.name}: identity')
    require(r['n']==k*k+1,f'{path.name}: order')
    require(r['timer']=='blocking_wait_with_SIGALRM',f'{path.name}: timing method')
    status=r['result']
    require(r['completed']==(status in ('SAT','EXHAUSTED')),f'{path.name}: completion')
    elapsed=r['process_wall']
    require(elapsed>0 and r['limit_seconds']>0,f'{path.name}: timing')
    require(r['completion_wall']==(elapsed if r['completed'] else None),f'{path.name}: censored timing')
    if status=='TIMEOUT':
        require(r['exit_code']==124 and elapsed>=r['limit_seconds']-.05,f'{path.name}: timeout')
    elif r['completed']:
        require(r['exit_code']==0 and elapsed<=r['limit_seconds']+.05,f'{path.name}: completed, exit/time')
    else:
        require(status=='ERROR' and r['exit_code']!=0,f'{path.name}: unexpected result')
    err=path.with_suffix('.err').read_text(errors='replace')
    if solver=='girthDiamGen':
        bits=64 if k*k+1<=62 else 128
        cmd=r['command']
        partial=20 if 'boundedP20' in run else 999999
        require(cmd==[f'upstream/girthDiamGen{bits}',f'-n{k*k+1}',f'-k{k}','-g5','-d2','-s','-v','-l7','-L3',f'-P{partial}'],f'{path.name}: arguments')
        require(f'n,k,g,d={k*k+1},{k},5,2' in err and 'stopFound=true' in err,f'{path.name}: echoed options')
        require(f'P,l0,l1,l2={partial},-1,7,3' in err,f'{path.name}: cache settings')
        graphs=read_g6(path.with_suffix('.g6'))
        require(len(graphs)==r['graphs'],f'{path.name}: graph6 count')
        for adj in graphs:
            verify_moore(adj,k)
        if r['completed']:
            m=re.search(r'Number of \d+-regular graphs found with \d+ vertices, girth at least \d+, diameter at least \d+: (\d+)',err)
            require(m is not None and int(m[1])==len(graphs) and 'Search ended successfully' in err,f'{path.name}: termination')
            v=re.search(r'Number of graphs visited with \d+ vertices: (\d+)',err)
            require(v is not None and int(v[1])==r['visited'],f'{path.name}: visit count')
            require(len(graphs)==(1 if status=='SAT' else 0),f'{path.name}: decision')
        if graphs:
            mfile=path.with_suffix('.1.matrix')
            # Cross-check the archived graph6 against its separately checked Sage matrix.
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                decoded=pathlib.Path(tmp)/'decoded.matrix'; write_matrix(graphs[0],decoded)
                require(decoded.read_bytes()==mfile.read_bytes(),f'{path.name}: matrix mismatch')
            p=subprocess.run([sys.executable,str(BASE/'verify_moore_output.py'),str(mfile)],capture_output=True,text=True,check=True)
            require(f'n={k*k+1}, degree={k}, girth=5' in p.stdout,f'{path.name}: witness verification')
        require(r['verified']==bool(graphs),f'{path.name}: verification flag')
    else:
        require(r['command']==[f'specialized/moore_k{k}','1','128'],f'{path.name}: arguments')
        out=path.with_suffix('.log')
        msg=out.read_text(errors='replace')+'\n'+err
        # On forced termination stdout/final diagnostics need not be flushed.
        if r['completed']:
            require('Correctness mode: level 1' in msg,f'{path.name}: validation level')
        else:
            flags=(BASE/'build_flags'/f'moore_k{k}.build-flags').read_text()
            require('-DMOORE_CHECK_LEVEL=1' in flags and f'-DK={k}' in flags,f'{path.name}: validation build flags')
            require('Balanced search: 1 thread(s)' in msg,f'{path.name}: single worker')
        require(f'Sum-to-J: dirty={0 if k<10 else 2}' in msg,f'{path.name}: solver config')
        if status=='SAT':
            require('Found graph.' in msg and r['verified'],f'{path.name}: SAT')
            p=subprocess.run([sys.executable,str(BASE/'verify_moore_output.py'),str(out)],capture_output=True,text=True,check=True)
            require(f'n={k*k+1}, degree={k}, girth=5' in p.stdout,f'{path.name}: witness verification')
        elif status=='EXHAUSTED':
            require('No graph found.' in msg and not r['verified'],f'{path.name}: exhaustion')
            f=re.search(r'EXHAUSTED frontier: (\d+)/(\d+) jobs',msg)
            c=re.search(r'^nodes=(\d+) assignments=(\d+)$',msg,re.M)
            require(f is not None and c is not None and int(f[1])==int(f[2])==r['jobs'],f'{path.name}: full frontier')
            require((int(c[1]),int(c[2]))==(r['nodes'],r['assignments']),f'{path.name}: counters')
            targets={8:(88,588,1557),9:(117,170707,631790)}
            if k in targets:
                require((r['jobs'],r['nodes'],r['assignments'])==targets[k],f'{path.name}: reference counts')
        else:
            require('No graph found.' not in msg and 'Found graph.' not in msg,f'{path.name}: incomplete result')
    return status

def main():
    require(__debug__, 'Run without Python optimization: witness assertions must be enabled')
    parser=argparse.ArgumentParser()
    parser.add_argument('--logs',type=pathlib.Path,default=BASE/'logs')
    parser.add_argument('--summary',type=pathlib.Path,default=BASE/'results.csv')
    parser.add_argument('--allow-incomplete',action='store_true',help='allow an interim/partial set of trials')
    parser.add_argument('--compare-archive',action='store_true',help='compare regenerated statistics and exact outcomes to archived results.csv')
    args=parser.parse_args()
    if args.compare_archive:
        require(args.summary.resolve()!=(BASE/'results.csv').resolve(), 'Use a separate summary output with --compare-archive')
        require(not args.allow_incomplete, 'Archive comparison requires the full trial set')
    groups=defaultdict(list); seen=set()
    for path in sorted(args.logs.glob('*.json')):
        r=json.loads(path.read_text())
        if r['run'].startswith('isolated60_r'): # preliminary polling-timer trial, archived but excluded
            continue
        key=(r['solver'],r['k'],r['run'])
        require(key not in seen,f'duplicate {key}'); seen.add(key)
        k=r['k']; run=r['run']
        limit=60 if k in (7,8) else 600
        require(r['limit_seconds']==limit,f'{path.name}: specified time cap')
        expected_memory=6144 if 'highmem' in run else 2304
        require(r['memory_limit_mib']==expected_memory,f'{path.name}: specified memory cap')
        verify(r,path)
        config='full' if r['solver']=='girthDiamGen' else 'default'
        if 'boundedP20' in run: config='bounded-P20'
        elif 'highmem' in run: config='full-highmem'
        groups[(k,r['protocol'],r['solver'],config)].append(r)
    if not args.allow_incomplete:
        expected={(s,k,f'matched60_r{i}') for s in ('MooreSearch','girthDiamGen') for k in (7,8) for i in range(1,6)}
        expected|={(s,9,f'screen600_r{i}') for s in ('MooreSearch','girthDiamGen') for i in range(1,6)}
        expected|={(s,9,f'matched600_r{i}') for s in ('MooreSearch','girthDiamGen') for i in range(1,6)}
        expected|={('MooreSearch',10,'screen600_r1'),('girthDiamGen',10,'screen600_r1'),('girthDiamGen',10,'boundedP20_screen600_r1'),('girthDiamGen',10,'fullP_highmem600_r1')}
        require(expected==seen,f'trial set mismatch: missing {sorted(expected-seen)}, extra {sorted(seen-expected)}')
    fields=['degree','protocol','solver','configuration','n_trials','n_completed','n_timeout','n_error','result','median_completed_wall_s','sd_completed_wall_s','min_completed_wall_s','max_completed_wall_s','observed_elapsed_s','limit_seconds','memory_limit_mib','max_observed_rss_kib']
    with args.summary.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(fields)
        for (k,protocol,solver,config),rs in sorted(groups.items()):
            completed=[r['process_wall'] for r in rs if r['completed']]
            statuses={r['result'] for r in rs}
            if k in (7,8,9):
                require(statuses==({'SAT'} if k==7 else {'EXHAUSTED'}),f'{k} {solver}: decision mismatch')
            stats=[statistics.median(completed), statistics.stdev(completed) if len(completed)>1 else '', min(completed),max(completed)] if completed else ['']*4
            w.writerow([k,protocol,solver,config,len(rs),len(completed),sum(r['result']=='TIMEOUT' for r in rs),sum(r['result']=='ERROR' for r in rs),';'.join(sorted(statuses)),*stats,';'.join(f"{r['process_wall']:.9f}" for r in rs),rs[0]['limit_seconds'],rs[0]['memory_limit_mib'],max(r['peak_rss_kib'] for r in rs)])
            print(f'PASS k={k:2}  {solver:13} {config:13} {protocol:18} {len(rs)} trial(s)  {",".join(sorted(statuses))}  '+(f'completed median {stats[0]:.6f} s' if completed else 'no completed timing'))
            for r in rs:
                if not r['completed']:
                    print(f"  {r['run']}: elapsed {r['process_wall']:.3f} s (cap {r['limit_seconds']:.0f} s), exit {r['exit_code']}, address-space cap {r['memory_limit_mib']} MiB, observed peak RSS {r['peak_rss_kib']/1024:.1f} MiB")
                    if r['result']=='ERROR':
                        e=args.logs/f"{r['solver']}_k{k}_{r['run']}.err"
                        if 'nauty: canong=NULL but options.getcanon=TRUE' in e.read_text(errors='replace'):
                            print('  nauty reports a null canonical-graph buffer; consistent with allocation failure near the cap, not a proof of nonexistence.')
    witnesses=sum(r['verified'] for rs in groups.values() for r in rs)
    print(f'PASS {len(seen)} trial records; {witnesses} independently checked positive witnesses.')
    if args.compare_archive:
        with (BASE/'results.csv').open(newline='') as f:
            original=list(csv.DictReader(f))
        with args.summary.open(newline='') as f:
            actual=list(csv.DictReader(f))
        require(len(original)==len(actual), 'archive group count mismatch')
        # Exact identity for group labels, counts, flags, raw elapsed strings and
        # resource limits. Allow only sub-picosecond/relative floating-point
        # rounding differences in four statistics across Python versions.
        numeric={'median_completed_wall_s','sd_completed_wall_s','min_completed_wall_s','max_completed_wall_s'}
        for i,(a,b) in enumerate(zip(original,actual)):
            require(a.keys()==b.keys(), f'archive columns {i}')
            for field in a:
                if field in numeric and a[field] and b[field]:
                    require(math.isclose(float(a[field]),float(b[field]),rel_tol=1e-12,abs_tol=1e-12),f'archive statistic {i} {field}')
                else:
                    require(a[field]==b[field],f'archive field {i} {field}')
        require(int(sum(int(r['n_completed']) for r in actual))==40 and witnesses==10,'archive decision count')
        require(sum(int(r['n_timeout']) for r in actual)==2 and sum(int(r['n_error']) for r in actual)==2,'archive resource outcomes')
        print('PASS archived results.csv agrees with fresh reconstruction (exact discrete fields and raw elapsed strings; numeric tolerance 1e-12).')
    print('EXHAUSTED means the executable reports normal exhaustion (not a separately checkable UNSAT certificate). TIMEOUT/ERROR are incomplete runs and are excluded from completed-time statistics.')
if __name__=='__main__': main()
