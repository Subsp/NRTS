"""An optional exact witness for the contents of a native design container.

Nothing is extracted to disk. Unknown encodings or ambiguous names disable this
shortcut without changing normal ingestion and source-replacement policy.
"""
import hashlib
import io
from pathlib import PurePosixPath
import zipfile
import zlib

from .kernel import digest, packed


def contents(data):
    if len(data)>40*1024**2:
        return None
    seen=set()
    records=[]
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries=archive.infolist()
            if not 0<len(entries)<10000 or sum(i.file_size for i in entries)>240*1024**2:
                return None
            for entry in entries:
                name=entry.filename
                path=PurePosixPath(name)
                if (not name or len(name)>1024 or "\\" in name or ":" in name or path.is_absolute()
                        or not path.parts or ".." in path.parts or name.removesuffix("/")!=path.as_posix()
                        or name!=entry.orig_filename or name.rstrip("/").casefold() in seen
                        or (entry.external_attr>>16)&0o170000==0o120000 or entry.flag_bits&1):
                    return None
                seen.add(name.rstrip("/").casefold())
                # Preserve an independent full read, including end-of-stream checks.
                check=hashlib.sha256()
                size=0
                with archive.open(entry) as stream:
                    while block:=stream.read(1024*1024):
                        size+=len(block)
                        if size>entry.file_size:
                            return None
                        check.update(block)
                if size!=entry.file_size:
                    return None
                records.append((name,size,check.hexdigest()))
    except (OSError,ValueError,RuntimeError,zipfile.BadZipFile,UnicodeError,zlib.error,EOFError):
        return None
    return dict(version=1,count=len(records),membersHash=digest(packed(sorted(records)).encode()))


def same_payload(previous,data,proof):
    if not proof:
        return None
    if previous.get("designContents"):
        return "identical_members" if proof==previous["designContents"] else None
    # Legacy snapshots did not persist a member manifest. Accept only if the
    # exact prior file bytes can be reconstructed and its *full* hash reproduced.
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        comment=archive.comment
    if not comment or not data.endswith(comment):
        return None
    end=len(data)-len(comment)
    if (end<22 or data[end-22:end-18]!=b"PK\x05\x06" or
            int.from_bytes(data[end-2:end],"little")!=len(comment)):
        return None
    prior=data[:end-2]+b"\x00\x00"
    if digest(prior)==previous["sha256"] and contents(prior)==proof:
        return "reconstructed_original"
    return None
