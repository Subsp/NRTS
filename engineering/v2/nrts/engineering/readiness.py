"""Interactive, account-scoped local preflight. Does not contact any model provider."""
from __future__ import annotations
import os, shutil
from pathlib import Path
from . import workflows
from .runtime import RepoError, verify_runtime, java_executable
from .electronics import SCOPE
from .design import SCOPE as DESIGN
from .lab_runner import MANIFEST
from .vault import digest
from .agent.executable import discover
from ..kernel import Problem


def inspect(gate, a, pid=None):
    d=gate.d
    parts=[]
    def add(key, name, status, detail):
        parts.append(dict(key=key,name=name,status=status,detail=detail))
    def unavailable(key,name):
        add(key,name,'locked','当前账号未获该范围的访问权限。')
    def check(key,scope,name,read):
        if not d.access.allowed(a,'read',scope):
            unavailable(key,name);return
        try:detail=read()
        except (OSError,ValueError,KeyError,TypeError,RepoError):
            add(key,name,'unavailable','本机未部署该组件或与登记摘要不同。请核对本机安装。')
        else:
            d.require(a,'read',scope)
            add(key,name,'ready',detail)
    if pid:d.require(a,'read',pid)
    try:
        n=verify_runtime(d.tools)
        add('runtime','模型与拓扑','ready',f'{n} 项运行文件与清单一致。OpenSysML 0.14.1 用于解析、定位和差异。')
    except (RepoError,OSError,ValueError):
        add('runtime','模型与拓扑','unavailable','运行文件未通过核对，请重新部署组件。')
    native=Path(os.environ.get('NRTS_SYSML','')).is_file() and Path(os.environ.get('NRTS_LIB','')).is_dir()
    add('kernel','独立模型复验','ready' if native else 'unavailable',
        '已找到原工作台校验器和标准库。实际覆盖以每版复验为准。' if native else '未找到原工作台校验器或标准库。')
    git=bool(shutil.which('git'))
    add('git','本机版本历史','ready' if git else 'unavailable','已找到 Git。每次保存建立新的版本。' if git else '请检查 Git 安装。')
    state=d.sync.status()
    try:java=bool(java_executable())
    except RepoError:java=False
    add('repository','共享模型仓库','ready' if state['online'] else 'check',
        'Flexo MMS（Model Management System，模型管理系统）已在线。每个版本仍需核对回读。'
        if state['online'] else '尚未在线。'+('可先保存本机版本，在共享仓库页重试。' if java else '未找到 Java 21。'))
    if d.access.allowed(a,'create'):
        cat=workflows.catalog(d,a)
        present=sum(c['available'] for c in cat)
        add('catalog','演练工程','ready' if present==len(cat) else 'check',
            f'{present} / {len(cat)} 个入口具有本机清单。实际建立副本时逐件核对原件。')
    else:unavailable('catalog','演练工程')
    check('archive',SCOPE,'电子设计 · 规则检查',lambda:
          str(gate.electronics.info(a)['count'])+' 份工程归档。已核对目录与查看器。不能代替本版重跑。')
    check('design',DESIGN,'器件设计',lambda:
          str(gate.design.info(a)['common'])+' 个设计样例。实际试改需有操作权限并通过验证。')
    def lab():
        home=workflows.local_home()
        if not home or digest((home/'lab/manifest.json').read_bytes())!=MANIFEST:raise ValueError()
        return '试验组件清单一致。四路采集板和台架试验均需版本匹配，编辑器在正式试跑时核对。'
    check('lab',SCOPE,'电路试验',lab)
    try:client=bool(discover())
    except (Problem,OSError):client=False
    add('assistant','工程助手','check' if client else 'unavailable',
        ('找到 Codex 客户端。账号、模型可用性及服务回报需逐轮确认。' if client
         else '未找到 Codex 客户端。仍可核对本机工具。')+'本次检查没有发送工程资料。')
    add('accounts','账号与授权','ready',
        '本机账号及外部身份令牌验证已配置。' if d.oidc else '本机账号已启用。未配置外部身份服务。')
    permissions={key:d.access.allowed(a,key,pid,['*']) for key in
                 ('edit','attach','submit','review','export')} if pid else {}
    if pid:d.require(a,'read',pid)
    return dict(parts=parts,permissions=permissions,create=d.access.allowed(a,'create'),
                external=False,versioned=True)

