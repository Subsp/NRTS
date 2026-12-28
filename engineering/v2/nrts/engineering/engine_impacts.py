"""Bounded graph traversal. Related declarations are candidates, never asserted changes."""
from __future__ import annotations
from collections import defaultdict, deque


REASONS={
    'selected':'所选声明',
    'expression':'值表达式引用该声明，需重新求值',
    'typing':'使用此类型，核对实例取值及覆盖',
    'specialization':'特化该类型，核对继承范围',
    'subsetting':'存在显式子集关系',
    'redefinition':'重定义该属性，核对局部覆盖',
    'reference':'关系端点或特征显式引用',
    'owner':'所属范围，供定位',
    'typed_owner':'使用所属类型，核对实例是否继承此值',
    'connection':'已声明的连接，需核对其适用性',
    'owner_connection':'同一部件参与的连接，仅作核查线索',
    'endpoint':'关系对端或端点，未确认数值或实物影响',
    'declared_dependency':'上游模型中的显式依赖',
}


def trace(index:dict, keys:list[str]) -> list[dict]:
    if not isinstance(index,dict) or not index.get('valid') or not index.get('indexed'):
        raise ValueError('需要同一已校验修订的原生索引')
    if not isinstance(keys,list) or not keys or not all(isinstance(k,str) and k for k in keys):
        raise ValueError('请选择本版模型的限定名')
    try:
        objects={x['key']:x for x in index['objects']}
        if len(objects)!=len(index['objects']) or any(k not in objects for k in keys):
            raise ValueError('对象不存在或限定名不唯一')
        if any(objects[k].get('ambiguous') for k in keys):
            raise ValueError('声明限定名有歧义，请按来源消歧后重试')
        outgoing=defaultdict(list)
        for edge in index['dependencies']:
            outgoing[edge['source']].append((edge['target'],edge['basis']))
        network=defaultdict(list)
        for link in index['links']:
            endpoints=[*link['sourcePath'],*link['targetPath']]
            for node in set([link['key'],*endpoints]):
                network[node].append(link)
        return _walk(objects,outgoing,network,keys)
    except (KeyError,TypeError,AttributeError) as exc:
        raise ValueError('索引结构不完整，请重新解析') from exc


def _walk(objects,outgoing,network,keys):
    found={}
    queue=deque()
    def add(k,basis,via='',propagate=False):
        if k not in objects or k in found:
            return
        row=objects[k]
        parent=found[via] if via else {}
        category='selected' if not via else 'context' if basis=='owner' else 'candidate'
        found[k]=dict(row,basis=basis,via=via,distance=parent.get('distance',-1)+1,
                      origin=parent.get('origin',k),reason=REASONS[basis],status=category)
        if propagate:
            queue.append(k)
    for key in keys:
        add(key,'selected',propagate=True)
    # Semantic dependency closure only. Never fan back out through a package or
    # indiscriminately traverse every link in a shared board net.
    while queue:
        node=queue.popleft()
        for target,basis in outgoing.get(node,()):
            add(target,basis,node,True)
        for link in network.get(node,()):
            if link['metaclass']=='Dependency' and link['target']==node:
                add(link['source'],'declared_dependency',node,True)
    semantic=list(found)
    for node in semantic:
        owner=objects[node]['owner']
        if owner in objects and objects[owner]['metaclass'].endswith('Definition'):
            for target,basis in outgoing.get(owner,()):
                if basis in ('typing','specialization'):
                    add(target,'typed_owner',node)
    considered=list(found)
    for node in considered:
        owner=objects[node]['owner']
        if owner in objects and objects[owner]['kind'] in ('part','part_def','port','port_def'):
            add(owner,'owner',node)
    for node in list(found):
        for link in network.get(node,()):
            via=link['key']
            add(via,'owner_connection' if found[node]['basis']=='owner' else 'connection',node)
            if via not in found:
                continue
            for other in (link['source'],link['target']):
                add(other,'endpoint',via)
    # Include ancestor scopes for navigation only. Their other children are not impacts.
    for node in list(found):
        owner=objects[node]['owner']
        seen={node}
        while owner and owner in objects and owner not in seen:
            add(owner,'owner',node)
            seen.add(owner)
            node,owner=owner,objects[owner]['owner']
    return sorted(found.values(),key=lambda r:(r['distance'],r['file'],r['line'],r['key']))

