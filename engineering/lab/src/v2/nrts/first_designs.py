"""Match explicit board references in a new register package to verified design files.

The register remains the authority for the model. A design validates its local
end only. No extra connection, permanent pin mapping or physical claim is made.
"""
from threading import Lock
from zipfile import BadZipFile

from . import board_pair, placement, refresh, schedule
from .kernel import Problem,require

# Bound repeated parser work in a synchronous preview. Larger packages can
# still be attached separately, then traced on demand in the workbench.
MAX_PAIRS=12


class _PendingReader:
    """One-source replay cache over the current, still unattached input blocks."""
    def __init__(self,lib,key,bundle):
        self.lib,self.key,self.bundle=lib,key,bundle
        self.lock=Lock()
        self._pin=self._terminals=self._segments=None

    def _open(self,w,base,doc,sha):
        require(w is self.bundle and base==0 and self.bundle.transient is None,
                "first.manifest","expected unstaged reader")
        state=w.state
        binding=state["bindings"][doc]
        require(binding["ext"]==".epro2" and binding["sha256"]==sha and binding["snapshot"],
                "first.manifest","design must match a snapshot")
        if self._pin!=(doc,sha):
            _,data=refresh.read(self.lib,self.key,state,doc)
            try:
                index=placement._parse(data,doc,w,state["sources"][doc])
            except (BadZipFile,ValueError,TypeError,AttributeError,KeyError,IndexError,RuntimeError) as exc:
                raise Problem("placement.snapshot","design replay failed") from exc
            self._pin,self.data,self.index=(doc,sha),data,index
            self._terminals=self._segments=None
        return state,self.data,self.index


def companions(lib,key,bundle,rows,plan,progress,total):
    """Accept the entire set or leave it intact for a separate import."""
    state=bundle.state
    docs={d:b["sha256"] for d,b in state["bindings"].items() if d not in plan.inputs}
    claims={row["fields"]["connection_id"] for _,_,row in rows if row["table"]=="connection"
            and any(v for side in board_pair.SIDES.values()
                    for v in board_pair._ref(row["fields"],side).values())}
    if not (docs or claims):
        return {},0
    require(0<len(claims)<=MAX_PAIRS and 2<=len(docs)<=2*len(claims)
            and plan.scope["basis"].casefold() in ("设计","design")
            and len(set(docs.values()))==len(docs),
            "first.incomplete","expected a single design scope and its unique companion files")
    reader=_PendingReader(lib,key,bundle)
    used={}
    # In the same scope, one register device must map to a single board
    # occurrence, and two devices cannot acquire the same occurrence.
    by_device={}
    by_board={}
    by_layout={}
    admitted={a["external"] for a in plan.anchors if a.get("ends") and a["meta"]=="InterfaceUsage"}
    require(claims<=admitted,"first.incomplete","uncompiled or non-interface design reference")
    for code in sorted(claims):
        fields,_=board_pair._claim(rows,plan.inputs,dict(key=code))
        ends={}
        for side,source in board_pair.SIDES.items():
            if progress:
                progress(total,total,"")
            ref=board_pair._ref(fields,source)
            end=board_pair._verify_reference(reader,bundle,0,state,rows,fields,plan.scope,source,
                                            docs,used,dict(reference=ref,status="unresolved",localTrace=False))
            require(end["status"]=="corroborated" and end["localTrace"],
                    "first.incomplete","design endpoint has no unambiguous local trace")
            device=fields[source+"_id"]
            board=(ref["design_sha256"],ref["board_key"],ref["pcb_key"])
            require(by_device.setdefault(device,board)==board and by_board.setdefault(ref["board_key"],device)==device
                    and by_layout.setdefault(ref["pcb_key"],device)==device,
                    "first.incomplete","conflicting board identity")
            ends[side]=end
        require(board_pair._reason(ends) is None,"first.incomplete","not two distinct design ends")
    require(used==docs,"first.incomplete","unreferenced companion file")
    return used,len(claims)
