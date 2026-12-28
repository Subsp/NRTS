"""Canonical local delivery and bounded imports. Only the trusted caller provides pins."""
from __future__ import annotations
import base64
from datetime import datetime
from io import BytesIO
from pathlib import Path
import stat
import tempfile
import zipfile
from ..kernel import require, digest
from .evidence import decode
from .handoff import tree,Packet,pins,Receiver
from .snapshot import read
from .study import CANDIDATE,write

def packed_study(root):
    """Produce an identical archive for the file and browser versions."""
    stream=BytesIO()
    packet=Packet.model_validate(read(root/'interface'/'submission.json'))
    stamp=datetime.fromisoformat(packet.VerificationRun.finished).timetuple()[:6]
    with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED)as arc:
        for sub in ('interface','evidence'):
            base=root/sub
            members=tree(base)
            if sub=='evidence':
                require(members==packet.VerificationRun.artifacts,'eda.artifacts','drift during packing')
            else:
                require(set(members)=={'submission.json','pins.json','schema.json'},'eda.artifacts','unexpected interface')
            for name,expected in members.items():
                value=(base/name).read_bytes()
                require(digest(value)==expected,'eda.artifacts','changed during packing')
                info=zipfile.ZipInfo(sub+'/'+name,stamp)
                info.create_system=3
                info.external_attr=0o100644<<16
                arc.writestr(info,value,compress_type=zipfile.ZIP_DEFLATED,compresslevel=8)
    return stream.getvalue()


def bundle_study(root,path):
    write(path,packed_study(root))


def files(root):
    """Keep raw bytes. JS numbers in a parsed JSON object must not be re-encoded for signed fields."""
    z=packed_study(root)
    with zipfile.ZipFile(BytesIO(z))as archive:
        data=dict(packet=('submission.json',archive.read('interface/submission.json')),
                  schema=('schema.json',archive.read('interface/schema.json')),
                  crosswalk=('crosswalk.json',archive.read('evidence/crosswalk.json')),
                  delta=('delta.json',archive.read('evidence/delta.json')),
                  board=(CANDIDATE,archive.read('evidence/'+CANDIDATE)),
                  study=('OpenSysML-review.zip',z))
        if 'evidence/agent.json' in archive.namelist():
            data['agent']=('agent.json',archive.read('evidence/agent.json'))
    return {k:dict(name=n,sha256=digest(value),b64=base64.b64encode(value).decode('ascii'))
            for k,(n,value)in data.items()}


def inspect_archive(archive,basis,expected,*,runtime=None,parent=None):
    """Read only the exact pinned submission, into an empty process-owned temporary directory."""
    archive=Path(archive).resolve(strict=True)
    require(archive.is_file() and archive.stat().st_size<=32*1024**2,'eda.input','archive')
    with zipfile.ZipFile(archive)as z,tempfile.TemporaryDirectory(prefix='review-',dir=parent)as name:
        root=Path(name).resolve()
        entries=z.infolist()
        require(0<len(entries)<=240 and sum(i.file_size for i in entries)<=80*1024**2,
                'eda.input','review size')
        seen=set()
        for info in entries:
            k=info.filename
            parts=k.split('/')
            require(info.orig_filename==k and len(k)<=300 and k.casefold() not in seen and
                parts[0]in ('evidence','interface') and 2<=len(parts)<=5 and
                (parts[0]!='interface' or k in {'interface/submission.json','interface/pins.json','interface/schema.json'}) and
                all(v and v==v.strip() and not v.endswith('.') and not Path(v).is_reserved()
                    and all(c not in '\\:*?"<>|' and c.isprintable()for c in v)for v in parts)
                and not info.flag_bits&1 and not stat.S_ISLNK(info.external_attr>>16)
                and (root/k).resolve().is_relative_to(root) and info.file_size<=24*1024**2,
                'eda.unsafe_member','review member')
            seen.add(k.casefold())
        require('interface/submission.json'in z.namelist(),'eda.artifacts','missing submission')
        packet=Packet.model_validate(decode(z.read('interface/submission.json')))
        require(pins(packet)==expected,'eda.stale_submission','untrusted submission')
        expected_entries={'evidence/'+k for k in packet.VerificationRun.artifacts}
        expected_entries.update({'interface/'+k+'.json'for k in ('pins','submission','schema')})
        require(set(z.namelist())==expected_entries,'eda.artifacts','unexpected inventory')
        for name in sorted(expected_entries):
            write(root/name,z.read(name))
        return Receiver().inspect(root,basis,expected,runtime=runtime)
