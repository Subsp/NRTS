"""Regression cases using the live tool entry points with in-memory model and view fixtures."""
import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from mcp.server.fastmcp.exceptions import ToolError

from nrts.engineering.agent.contract import Ledger, MAX_RESULT
from nrts.engineering.agent.investigation import Project
from nrts.engineering.assistant import build
from nrts.engineering.drawing import Panel
from nrts.kernel import packed

KEY = 'Imaging::Camera'
FILE = 'Camera.sysml'


def fixture(n=4):
    items = [dict(key=KEY, kind='part', file=FILE)]
    nodes = [dict(id='c', fqn=KEY, origin=dict(file=FILE), kind='part')]
    edges = []
    for i in range(n):
        key = f'{KEY}::DATA{i}'
        items.append(dict(key=key, kind='port', owner=KEY, file=FILE, line=i+2))
        nodes.append(dict(id=i, parent='c', fqn=key, kind='port', origin=dict(file=FILE)))
        nodes.append(dict(id=f'r{i}', fqn=f'Receiver::RX{i}', origin=dict(file=FILE)))
        edges.append({'from':i, 'to':f'r{i}', 'fqn':f'Wire{i}', 'kind':'connection',
                      'origin':dict(file=FILE, range=dict(start=dict(line=100+i)))})
    doc = dict(file=FILE, view='#interconnection', graph=dict(nodes=nodes, edges=edges))
    d = SimpleNamespace(require=Mock())
    d.panel = Panel(d)
    d.panel.open = Mock(return_value=doc)
    p = Project.__new__(Project)
    p.d, p.actor, p.p, p.r, p.rev = d, 'tester', 'project', 'revision', 3
    p.index, p.objects = dict(objects=items), {x['key']:x for x in items}
    p.check = lambda: None
    return p, items, nodes, edges


def ask(p, **args):
    receipt = Ledger(p).call('topology', {'key':KEY, **args})
    assert receipt['ok'], receipt
    assert len(packed(receipt['data']).encode()) <= MAX_RESULT
    return receipt['data']


class TopologyTests(unittest.TestCase):
    def test_changed_target_on_page_two_and_stable_order(self):
        p, _, nodes, edges = fixture(25)
        first = ask(p)
        self.assertEqual((first['total'], first['next'], first['limitReason']), (25,24,'rows'))
        self.assertTrue(first['partial'])
        nodes[-1]['fqn'] = 'Receiver::RX99'
        edges.reverse()
        self.assertEqual(first, ask(p))
        tail = ask(p, offset=first['next'])
        self.assertEqual(tail['connections'][0]['target'], 'Receiver::RX99')
        self.assertEqual(tail['returned'], 1)
        self.assertIsNone(tail['next'])
        self.assertEqual(ask(p, section='ports', offset=24)['ports'][0]['key'], KEY+'::DATA24')

    def test_bytes_oversize_and_following_rows(self):
        p, _, _, edges = fixture(24)
        for e in edges:
            e['fqn'] += '宽' * 240
        first = ask(p)
        self.assertEqual(first['limitReason'], 'bytes')
        self.assertLess(first['next'], 24)
        data = []
        page = first
        while True:
            data.extend(page['connections'])
            if page['next'] is None:
                break
            page = ask(p, offset=page['next'])
        self.assertEqual([r['name'] for r in data], [e['fqn'] for e in edges])
        edges[0]['fqn'] = 'x' * 9100
        page = ask(p)
        self.assertTrue(page['partial'])
        self.assertEqual(page['omitted'], 1)
        self.assertEqual(page['connections'][0], {'omitted':True,'reason':'oversize'})
        self.assertEqual(page['connections'][1]['name'], edges[1]['fqn'])

    def test_fanout_and_open_port_not_inferred_from_counts(self):
        p, _, _, edges = fixture()
        edges[-1]['from'] = 2
        page = ask(p, section='ports')
        self.assertEqual(page['total'], page['members'])
        self.assertEqual(page['coverage']['connected'], 3)
        self.assertEqual(page['coverage']['noEdge'], 1)
        self.assertEqual([r['edgeCount'] for r in page['ports']], [1,1,2,0])
        self.assertEqual(page['ports'][-1]['status'], 'noEdge')
        self.assertIn(KEY+'::DATA3', [r['key'] for r in p.targets([page])])
        edges[-1]['from'], edges[-1]['to'] = 'r3', 3
        self.assertEqual(ask(p)['coverage']['connected'], 4)

    def test_visible_unconnected_name_and_unmapped_port(self):
        p, items, nodes, edges = fixture()
        edges.clear()
        items[-1]['key'] = nodes[-2]['fqn'] = KEY+'::SPARE'
        nodes[1]['origin']['file'] = 'Other.sysml'
        nodes[3]['parent'] = 'outside'
        nodes.append({**nodes[5], 'id':'duplicate'})
        page = ask(p, section='ports')
        self.assertEqual(page['total'], 0)
        self.assertEqual(page['sectionTotal'], 4)
        self.assertEqual(page['coverage']['unmapped'], 3)
        self.assertEqual(page['ports'][-1]['key'], KEY+'::SPARE')
        self.assertEqual([r['edgeCount'] for r in page['ports']], [None,None,None,0])
        self.assertFalse(page['partial'])

    def test_nested_and_non_port_and_incomplete(self):
        p, items, nodes, edges = fixture(2)
        items.append(dict(file=FILE, owner=KEY, key='Nested', kind='part'))
        nodes.append(dict(id='n', parent='c', fqn='Nested', origin=dict(file=FILE)))
        items[1]['owner'], nodes[1]['parent'] = 'Nested', 'n'
        items.append(dict(file=FILE, owner='unrelated', key=KEY+'::Foreign', kind='port'))
        del edges[1]['to']
        page = ask(p, section='ports')
        self.assertEqual(page['coverage']['declared'], 2)
        self.assertEqual(page['coverage']['incomplete'], 1)
        self.assertEqual(page['ports'][1]['status'], 'incomplete')
        self.assertEqual(ask(p, key=KEY+'::DATA0')['coverage']['connected'], 1)
        self.assertTrue(ask(p)['connections'][1]['incomplete'])

    def test_distinct_recovery_and_schema_errors(self):
        p, items, nodes, _ = fixture()
        ledger = Ledger(p)
        def code(**kw):
            return ledger.call('topology', {'key':KEY, **kw})['error']
        for kwargs in [dict(offset=-1), dict(offset=True), dict(section='invalid'), dict(p='other')]:
            self.assertEqual(code(**kwargs), 'agent.arguments')
        self.assertEqual(code(key='Unknown'), 'model.object_missing')
        items[0].update(ambiguous=True, qualified=KEY, key=KEY+'#1')
        self.assertEqual(code(), 'model.object_ambiguous')
        items[0].update(ambiguous=False, key=KEY)
        nodes.append({**nodes[0], 'id':'other'})
        self.assertEqual(code(), 'model.view_ambiguous')
        nodes.clear()
        self.assertEqual(code(), 'model.view_missing')

    def test_permission_recheck_and_no_view_token(self):
        p, _, _, _ = fixture()
        p.d.panel.open.return_value['stamp']='private'
        self.assertNotIn('stamp', ask(p))
        p.d.require.side_effect = [None, PermissionError('revoked')]
        with self.assertRaises(PermissionError):
            p.d.panel.neighborhood(p.actor, p.p, p.r, p.index, KEY, section='ports')

    def test_external_rejects_silent_legacy_fallback(self):
        server = build(12346, 'X'*42)
        with patch('nrts.engineering.assistant.http.client.HTTPConnection') as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps({'total':1, 'connections':[]}).encode()
            asyncio.run(server.call_tool('topology', {'key':KEY}))
            for options in [dict(section='ports'), dict(offset=1)]:
                with self.assertRaises(ToolError):
                    asyncio.run(server.call_tool('topology', {'key':KEY, **options}))
            response.read.return_value = b'{"section":"ports","offset":0,"ports":[]}'
            asyncio.run(server.call_tool('topology', {'key':KEY,'section':'ports'}))


if __name__ == '__main__':
    unittest.main()
