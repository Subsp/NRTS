"""Discovery-only checks for the separate servers. Never dispatch edits or run a model."""
import secrets
import unittest

from nrts.engineering import assistant
from nrts.engineering.agent.catalog import CATALOG


class OtherCatalogs(unittest.IsolatedAsyncioTestCase):
    async def test_external_scope(self):
        services=await assistant.build(18888,secrets.token_urlsafe(32)).list_tools()
        names={t.name for t in services}
        self.assertEqual(names,{'overview','locate','parameters','impact','topology','preview'})
        self.assertTrue(names<=CATALOG.keys())
        graph=next(t for t in services if t.name=='topology')
        self.assertEqual(graph.inputSchema['required'],['key'])
        self.assertEqual(set(graph.inputSchema['properties']),{'key','section','offset'})
