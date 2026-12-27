#!/usr/bin/env python3
"""Carry forward genuine completed-job records from the immediately previous
Less is Moore CPU release into a NEW run directory. Never migrates native DFS
snapshots. Requires user confirmation of equivalent exhaustive search rules."""
import argparse,fcntl,json,os,re,subprocess,sys,tempfile
from pathlib import Path
from run import audit_records,atomic_write,sha,sync_dir

def regenerate(binary,target,directory,env):
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        manifest=Path(tmp)/'frontier.txt'
        p=subprocess.run([str(binary),'1',str(target)],cwd=directory,
                         env={**env,'MOORE_FRONTIER_MANIFEST':str(manifest)},
                         capture_output=True,text=True)
        if p.returncode or not manifest.is_file():
            raise ValueError(f'frontier generation failed: {binary}\n{p.stderr}')
        return manifest.read_bytes()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--previous-binary',type=Path,required=True)
    ap.add_argument('--previous-directory',type=Path,required=True)
    ap.add_argument('--new-binary',type=Path,required=True)
    ap.add_argument('--new-directory',type=Path,required=True)
    ap.add_argument('--target',type=int,required=True)
    ap.add_argument('--confirm-equivalent-search',action='store_true',
        help='confirm both binaries are the previous/current exact Less is Moore solver, with compatible search/profiling flags')
    a=ap.parse_args()
    if not a.confirm_equivalent_search:
        ap.error('read CHECKPOINTS.md: explicitly confirm the two binaries exhaust identical subproblems')
    if a.target<1: ap.error('invalid target')
    old=a.previous_directory.resolve(strict=True)
    new=a.new_directory.resolve()
    prev=a.previous_binary.resolve(strict=True)
    binary=a.new_binary.resolve(strict=True)
    if new.exists(): raise ValueError('destination must be a NEW run directory')
    if old==new or old in new.parents: raise ValueError('destination must be outside old run')
    env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
    env['OMP_DYNAMIC']='FALSE'
    with (old/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        meta=json.loads((old/'config.json').read_text())
        if meta!={'format':1,'binary_sha256':sha(prev),'target':a.target,
                 'frontier_sha256':sha(old/'frontier.txt')}:
            raise ValueError('previous binary, manifest or target identity differs')
        if any((old/'active').glob('*.state')):
            raise ValueError('old run contains native snapshots; do not migrate them across binaries')
        manifest=(old/'frontier.txt').read_bytes()
        if regenerate(prev,a.target,old,env)!=manifest or regenerate(binary,a.target,old,env)!=manifest:
            raise ValueError('regenerated manifests differ byte-for-byte; no records can be migrated')
        lines=manifest.decode().splitlines()
        m=re.fullmatch(r'K=(\d+) target=(\d+) jobs=(\d+) symmetry_pruned=(\d+)',lines[0])
        if not m or int(m[2])!=a.target or int(m[3])!=len(lines)-1:
            raise ValueError('invalid frontier')
        paths=lines[1:]
        completed=audit_records(old,paths)
        record_digests={f'{i:08d}.done':sha(old/'done'/f'{i:08d}.done') for i in sorted(completed)}
        new.mkdir(parents=True,exist_ok=False)
        (new/'done').mkdir();(new/'active').mkdir();sync_dir(new);sync_dir(new.parent)
        with (new/'run.lock').open('a') as newlock:
            fcntl.flock(newlock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            atomic_write(new/'frontier.txt',manifest)
            new_meta={**meta,'binary_sha256':sha(binary)}
            atomic_write(new/'config.json',(json.dumps(new_meta,indent=2,sort_keys=True)+'\n').encode())
            provenance={'previous_config':meta,'new_config':new_meta,'copied_record_sha256':record_digests,
                        'assumption':'equivalent exact solver; user explicitly confirmed compatible search/profiling flags'}
            atomic_write(new/'migration.json',(json.dumps(provenance,indent=2,sort_keys=True)+'\n').encode())
            for name,digest in record_digests.items():
                data=(old/'done'/name).read_bytes()
                import hashlib
                if hashlib.sha256(data).hexdigest()!=digest: raise ValueError(f'old record changed: {name}')
                atomic_write(new/'done'/name,data)
            copied=audit_records(new,paths)
            if copied!=completed: raise ValueError('migrated ID set mismatch')
        print(f'MIGRATED {len(copied)}/{len(paths)} completed paths. Source untouched; audit and resume the NEW run.')
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError) as e:sys.exit(f'ERROR: {e}')
