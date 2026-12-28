"""Private one-turn, bounded line protocol. The listener exposes only the closed tool registry."""
import hmac
import json
import secrets
import socket
import threading

from .contract import LIMIT, describe, MAX_REQUEST

ENV_KEY="NRTS_TURN_LINK"


class Gateway:
    def __init__(self,ledger,*,scoped=False,grouped=False):
        self.ledger=ledger
        self.scoped=scoped
        self.toolbox=None
        if grouped:
            from .toolbox import Toolbox
            self.toolbox=Toolbox(ledger)
        self.token=secrets.token_urlsafe(32)
        self.listener=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        self.listener.bind(("127.0.0.1",0))
        self.listener.settimeout(.2)
        self.listener.listen(LIMIT)
        self.port=self.listener.getsockname()[1]
        self.closed=threading.Event()
        self.thread=threading.Thread(target=self.serve,name="nrts-tool-channel",daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self,*exc):
        self.closed.set()
        self.listener.close()
        self.thread.join(.5)

    @property
    def address(self):
        return f"{self.port}.{self.token}"

    def serve(self):
        while not self.closed.is_set() and not self.ledger.stop.is_set():
            try:
                sock,_=self.listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            try:
                with sock:
                    sock.settimeout(2)
                    with sock.makefile("rb") as f:
                        raw=f.readline(MAX_REQUEST+1024)
                    if not raw.endswith(b"\n"):
                        continue
                    req=json.loads(raw)
                    if (not isinstance(req,dict) or type(req.get("key")) is not str or
                            not hmac.compare_digest(req["key"],self.token) or self.closed.is_set()):
                        continue
                    if self.toolbox and set(req)=={"key","discover"} and req["discover"] is True:
                        result=self.toolbox.specs
                    elif set(req)=={"key","discover"} and req["discover"] is True:
                        actions=self.ledger.actions
                        project=getattr(self.ledger,"project",None)
                        if self.scoped:
                            from .catalog import relevant
                            actions=relevant(project,actions)
                        elif getattr(project,"pending_info",None):
                            from .pending import permitted
                            names=permitted(project)
                            actions={k:v for k,v in actions.items() if k in names}
                        result=describe(actions)
                    elif set(req)=={"key","name","oversize"} and req["oversize"] is True:
                        entry=req["name"]
                        available=self.toolbox.names if self.toolbox else self.ledger.actions
                        if type(entry) is not str or entry not in available:
                            entry="unknown"
                        result=self.ledger.call(None,{},entry=entry,oversize=True)
                    elif set(req)=={"key","name","arguments"}:
                        dispatch=self.toolbox.dispatch if self.toolbox else self.ledger.call
                        result=dispatch(req["name"],req["arguments"])
                    else:
                        continue
                    sock.sendall(json.dumps(result,ensure_ascii=False,separators=(",",":")).encode()+b"\n")
            except (OSError,ValueError,RecursionError,TypeError):
                continue
