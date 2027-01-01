"""Short-lived OpenSysML buffers for the split editor. Never publish a draft to Panel or Vault."""
from __future__ import annotations

import re
import threading
from collections import OrderedDict

from .access import _digest
from .drawing import SUPPORTED, clean_locations
from .language import LanguageService
from .model import board_pair
from .vault import demand, fresh, is_model, project, revision

# A client can request these read operations only, never an arbitrary LSP method or URI.
QUERIES = {'completion', 'signatureHelp', 'hover', 'definition', 'references', 'documentSymbol'}


class _Buffer:
    def __init__(self):
        self.lock = threading.Lock()
        self.service = None
        self.expiry = None
        self.users = 0
        self.closed = False
        self.sequence = -1
        self.version = 1
        self.base = self.text = ''

    def close(self):
        with self.lock:
            self.closed = True
            if self.expiry:
                self.expiry.cancel()
            if self.service:
                self.service.close()
                self.service = None

    def evaluate(self, desk, rev, name, x):
        seq = x.get('seq')
        demand(type(seq) is int and 0 <= seq <= 2**53, '编辑序号无效。')
        if seq < self.sequence:
            return {'stale': True}
        if not self.service:
            service = LanguageService(desk.tools, desk.root/'editor-temp', desk.v.raw(rev, True))
            self.service = service.__enter__()
            self.base = self.text = service.texts[name]
        else:
            self.service.arm_timeout()
        s = self.service
        try:
            text = x.get('text', self.base)
            demand(seq != self.sequence or text == self.text, '同一编辑序号不可使用不同草稿。')
            self.sequence = seq
            uri = s.uris[name]
            if text != self.text:
                self.version += 1
                s.send(dict(method='textDocument/didChange', params=dict(
                    textDocument=dict(uri=uri, version=self.version), contentChanges=[dict(text=text)])))
                self.text = text
            action = x['action']
            if action == 'sync':
                views = s.request(name, 'views')
                result = dict(views=views, diagnostics=s.diagnostics.get(uri, []))
                if text != self.base and not any(d.get('severity') == 1 for d in result['diagnostics']):
                    view = x.get('view') or '#interconnection'
                    declared = {v['name'] for v in views.get('views', []) if v.get('supported')}
                    if view not in SUPPORTED and view not in declared:
                        view = '#interconnection'
                    graph = s.request(name, 'render', view=view)
                    graph.update(artifact='', stated='', nodes=graph.get('nodes') or [],
                                 edges=graph.get('edges') or [], notices=graph.get('notices') or [])
                    result.update(graph=graph, view=view)
            else:
                params = dict(textDocument=dict(uri=uri))
                if action != 'documentSymbol':
                    line, col = x.get('line'), x.get('column')
                    demand(all(type(k) is int and 0 <= k < 2**31 for k in (line, col)), '光标位置无效。')
                    params['position'] = dict(line=line, character=col)
                if action == 'references':
                    params['context'] = dict(includeDeclaration=True)
                result = dict(value=s.ask('textDocument/'+action, params))
            clean_locations(result, s)
            return result
        finally:
            s.timer.cancel()


class EditorSessions:
    """Isolate each tab, identity, version and file. Recreate evicted buffers from the next request."""
    def __init__(self, desk, maximum=4, idle=150):
        self.desk = desk
        self.maximum = maximum
        self.idle = idle
        self.lock = threading.Lock()
        self.buffers = OrderedDict()
        self.closed = False

    def _expire(self, key, buffer):
        with self.lock:
            if self.buffers.get(key) is not buffer or buffer.users or buffer.expiry is not threading.current_thread():
                return
            self.buffers.pop(key)
        buffer.close()

    def retire(self, session=None, tab=None):
        with self.lock:
            if session is None:
                self.closed = True
            targets = [self.buffers.pop(key) for key in list(self.buffers)
                       if session is None or (key[0] == _digest(session) and (tab is None or tab == key[1]))]
        for entry in targets:
            entry.close()

    def request(self, actor, session, x):
        d = self.desk
        p, b, r, name, tab = (x.get(k) for k in ('p', 'b', 'r', 'file', 'tab'))
        demand(isinstance(tab, str) and re.fullmatch(r'[a-zA-Z0-9-]{16,64}', tab), '编辑窗口无效。')
        demand(_digest(session) is not None, '编辑会话已经失效。')
        if x.get('action') == 'close':
            self.retire(session, tab)
            return {}
        demand(x.get('action') in QUERIES | {'sync'}, '不支持的编辑操作。')
        demand(all(isinstance(k, str) for k in (p, b, r, name)), '模型位置无效。')
        d.require(actor, 'read', p)
        if 'text' in x:
            d.require(actor, 'edit', p, ['*'])
            text = x['text']
            demand(isinstance(text, str) and '\0' not in text and len(text.encode()) <= 96*1024**2,
                   '草稿应为有效的模型文本。')
        with d.v.db() as db:
            rev = revision(db, p, r)
            demand(is_model(name) and name in rev['files'], '请选择当前工程版本中的模型。')
            if 'text' in x:
                fresh(db, p, b, r)
                demand(b != project(db, p)['main'], '主线只读，请先新建方案。')
                pair = board_pair(rev['files'])
                demand(not pair or name != pair[1], '配对模型须通过电路原件修改。')
                demand(x.get('sha') == rev['files'][name]['sha'], '原文版本已发生变化。')

        key = (_digest(session), tab, p, b, r, name)
        evicted = None
        with self.lock:
            demand(not self.closed, '编辑服务已关闭。')
            if key not in self.buffers and len(self.buffers) >= self.maximum:
                old = next((k for k, v in self.buffers.items() if not v.users), None)
                demand(old is not None, '编辑会话正在忙，请稍后重试。')
                evicted = self.buffers.pop(old)
            entry = self.buffers.setdefault(key, _Buffer())
            self.buffers.move_to_end(key)
            entry.users += 1
            if entry.expiry:
                entry.expiry.cancel()
                entry.expiry = None
        try:
            if evicted:
                evicted.close()
            with entry.lock:
                demand(not entry.closed, '编辑窗口已经关闭。')
                result = entry.evaluate(d, rev, name, x)
            d.require(actor, 'read', p)
            return result
        except Exception:
            with self.lock:
                if self.buffers.get(key) is entry:
                    self.buffers.pop(key)
            entry.close()
            raise
        finally:
            with self.lock:
                entry.users -= 1
                if not entry.users and self.buffers.get(key) is entry:
                    entry.expiry = threading.Timer(self.idle, self._expire, (key, entry))
                    entry.expiry.daemon = True
                    entry.expiry.start()
