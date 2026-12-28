"""Ownership follows the parser's occurrence key, never pad number or net label."""
from .kernel import require


def independent(pad, layout):
    # Only the native PAD reader emits [member uid, "", record key].
    # PAD_NET without a placement is rejected by the reader, not promoted.
    k = pad.get("nativeKey")
    m = layout.get("nativeKey")
    return bool(isinstance(m, list) and len(m) == 2 and m[0] == "PCB"
                and isinstance(k, list) and len(k) == 3 and k[:2] == [m[1], ""]
                and isinstance(k[2], str) and k[2])


def classify(entities, member, pads, owners):
    free = {p for p in pads if independent(entities[p], entities[member])}
    require(free.isdisjoint(owners), "layout.conflict", member)
    return free, set(pads) - owners.keys() - free
