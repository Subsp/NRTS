"""Reproducible cross-project compilation and verification. Run only when explicitly requested."""
from __future__ import annotations
from pathlib import Path
import argparse, time, sys, traceback
from ..electronics.evidence import fingerprint
from ..electronics.inventory import project_list
from ..electronics.runtime import Runtime
from ..electronics.study import utc
from ..kernel import digest, require
from .model import LAW,write,read,run_file
from .exchange import project

def init(folder,rt):
    write(folder/'models'/LAW.name,LAW.read_text('utf8'))
    write(folder/'runtime.json',rt.identity)

def check_all(folder,refs,rt,*,resume=False):
    results=[]
    for r in refs:
        rel=Path(r['file'])
        path=folder/'results'/rel.with_suffix('.json')
        if resume and path.exists():
            obj=read(path)
            require(obj['model']==r['sha256']==digest((folder/'models'/rel).read_bytes()) and
                 obj['plan']==fingerprint(read(folder/'plans'/rel.with_suffix('.json'))) and
                 obj['runtime']==fingerprint(rt.identity) and obj['library']==digest(LAW.read_bytes()) and
                 obj['checked']==obj['agreed']==r['assertions'],'exchange.resume',r['file'])
        else:
            obj=run_file(folder,r,rt)
        results.append(obj)
    return dict(files=len(refs),**{k:sum(x[k] for x in results) for k in ['checked','passed','agreed']},
       parts=sum(ref['parts']for ref in refs),seconds=round(sum(o['seconds']for o in results),3))

def run(package,captures,out,requested):
    inventory=read(package/'supplement/inventory/samples.json')
    paths=project_list()
    runtime=Runtime()
    init(out,runtime)
    failed=[]
    for n in requested:
        try:
            entry=inventory[n-1]
            path=paths[n-1]
            require(entry['sample']==n and path.name==entry['name'] and digest(path.read_bytes())==entry['sha256'],
                   'exchange.source',n)
            record=project(captures/f'case-{n:02d}',entry,out)
            print(utc(),n,'begin',len(record['models']),sum(d['count'] for d in record['documents']),flush=True)
            vals=check_all(out,record['models'],runtime,resume=True)
            write(out/'verified'/f'case-{n:02d}.json',vals)
            print(utc(),n,'confirmed',vals,flush=True)
        except Exception as exc:
            failed.append(n)
            traceback.print_exc(limit=4)
            print('failed',n,str(exc)[:330],flush=True)
    return int(bool(failed))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('package','captures','out'):p.add_argument(key,type=Path)
    p.add_argument('samples',nargs='+',type=int)
    a=p.parse_args()
    sys.exit(run(a.package,a.captures,a.out,a.samples))
