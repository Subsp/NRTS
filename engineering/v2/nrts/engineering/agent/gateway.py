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
        if scoped:raise ValueError("Only direct engineering tools are available")
        self.toolbox=None
        if grouped:raise ValueError("Unregistered table")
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
                        result=describe(actions)
                    elif set(req)=={"key","name","arguments"}:
                        dispatch=self.toolbox.dispatch if self.toolbox else self.ledger.call
                        result=dispatch(req["name"],req["arguments"])
                    else:
                        continue
                    sock.sendall(json.dumps(result,ensure_ascii=False,separators=(",",":")).encode()+b"\n")
            except (OSError,ValueError,RecursionError,TypeError):
                continue
