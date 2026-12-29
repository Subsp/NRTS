"""Canonical serialization and stable occurrence identities."""
import hashlib
import json

def enc(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def uid(text):return hashlib.sha256(('nrts:circuit:04:'+text).encode()).hexdigest()[:32]
