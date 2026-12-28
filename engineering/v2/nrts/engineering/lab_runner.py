"""Separate process entry point. No shell, user paths or tool discovery from the browser."""
import sys,os,hashlib,json
from pathlib import Path
MANIFEST='4b13ef0fca70fb1876134fc531d69f06668c16040a214989803cb75ac448bd2c'
READER_MANIFEST='d0529621db8a5bbe73988be744a2a8e96fccaa99a5011762f2f83f78643e4062'

def activate(*,reader=False):
    source=Path(os.environ['NRTS_STUDIO_HOME']).resolve()/'lab'
    raw=(source/'manifest.json').read_bytes()
    fingerprint=hashlib.sha256(raw).hexdigest()
    if fingerprint!=MANIFEST and not (reader and fingerprint==READER_MANIFEST):
        raise ValueError('local component changed')
    index=json.loads(raw)
    if {p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file() and p!=source/'manifest.json'}!=set(index):raise ValueError('local inventory changed')
    for name,seal in index.items():
        p=source/name
        if not p.resolve().is_relative_to(source) or hashlib.sha256(p.read_bytes()).hexdigest()!=seal:raise ValueError('file changed')
    sys.path.insert(0,str(source/'src/v2'))
    if reader:return source
    os.environ['NRTS_CIRCUIT_SAMPLE']=str(source/'cases/M01')
    os.environ['NRTS_NGSPICE']=str(source/'Spice64/bin/ngspice_con.exe')
    return source

def main():
    activate()
    from nrts.circuit_design.integration import main as process
    return process()
if __name__=='__main__':
    raise SystemExit(main())

