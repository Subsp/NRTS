"""Portable studio boundaries. No private samples, editor, model service or repository."""
from copy import deepcopy
from pathlib import Path
import secrets
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nrts.kernel import Problem
from nrts.engineering import bench, design, hierarchical, model
from nrts.engineering.desk import Desk
from nrts.engineering.electronics import SCOPE as RULE_SCOPE
from nrts.engineering.vault import digest, guid, stamp


def quantities():
    values = [('supply', '0.1'), ('reserve', '0.2'), ('loss', '0.05'), ('limit', '0.30')]
    return dict(parameters=[dict(key=k, name=k, unit='W', editable=True, value=v) for k,v in values])


class SignedTerms(unittest.TestCase):
    def setUp(self):
        self.index = quantities()
        self.rule = dict(key='supply', op='=', other='limit', shift='-0.05',
                         terms=[dict(key='reserve', sign='+'), dict(key='loss', sign='-')])

    def test_exact_decimal_sum_and_independent_right_shift(self):
        rules = model.policies([self.rule], self.index)
        result, = model.evaluate(rules, self.index)
        self.assertEqual((result['status'], result['left'], result['rhsRaw'], result['right']),
                         ('holds','0.25','0.30','0.25'))
        self.assertEqual([(p['sign'], p['value']) for p in result['parts']],
                         [('+','0.1'), ('+','0.2'), ('-','0.05')])
        self.index['parameters'][2]['value'] = '-0.05'
        revised, = model.evaluate(rules, self.index)
        self.assertEqual((revised['status'], revised['left']), ('fails','0.35'))
        self.assertEqual(result['parts'][2]['value'], '0.05')

    def test_invalid_terms_rejected_and_changed_input_becomes_unknown(self):
        rules = model.policies([self.rule], self.index)
        for key,sign in [('supply','+'), ('limit','-'), ('reserve','+'), ('missing','+'), ('loss','*')]:
            with self.subTest(key=key, sign=sign), self.assertRaises(ValueError):
                rule = deepcopy(self.rule)
                rule['terms'][1] = dict(key=key, sign=sign)
                model.policies([rule], self.index)
        for changes in (dict(editable=False), dict(unit='kW'), dict(key='renamed')):
            new = deepcopy(self.index)
            new['parameters'][1].update(changes)
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    model.policies([self.rule], new)
                self.assertEqual(model.evaluate(rules,new)[0]['status'], 'unknown')

    def test_limit_counts_leading_quantity_and_rejects_oversized_result(self):
        params = [dict(key=str(i),name='p'+str(i),unit='W',editable=True,value='1') for i in range(13)]
        index = dict(parameters=params)
        rule = dict(key='0',op='=',value='12',terms=[dict(key=str(i),sign='+') for i in range(1,12)])
        valid = model.policies([rule], index)
        self.assertEqual(model.evaluate(valid,index)[0]['status'], 'holds')
        rule['terms'].append(dict(key='12',sign='+'))
        with self.assertRaises(ValueError):
            model.policies([rule],index)
        params[1]['value'] = '1e121'
        self.assertEqual(model.evaluate(valid,index)[0]['status'], 'unknown')


def process(stdout, rc=0):
    return SimpleNamespace(stdout=stdout, stderr='', returncode=rc)


class HierarchicalReceipts(unittest.TestCase):
    files = {'A/Control.sysml':'package A {}\n', 'B/Control.sysml':'package B {\n}\n'}

    def test_sibling_names_and_detail_locations_survive_alias_translation(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            result = process(f"{folder/'A/Control.sysml'}:1:1 checks (SatisfyRequirementUsage): VIOLATED\n"
                             f"  {folder/'B/Control.sysml'}:2:1 detail (ConstraintUsage): VIOLATED\n"
                             "0 satisfied, 1 violated, 0 undecided", 1)
            row, = hierarchical._locations(folder,self.files,result)['rules']
            self.assertEqual(row['file'], 'A/Control.sysml')
            self.assertEqual((row['details'][0]['file'], row['details'][0]['line']), ('B/Control.sysml',2))

    def test_foreign_or_ambiguous_diagnostics_cannot_reuse_same_basename(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            for other in (folder.parent/'A/Control.sysml', folder/'other/Control.sysml',
                          folder/'check-0.sysml', folder/'A/../B/Control.sysml', Path('A/Control.sysml')):
                response = process(f'{other}:1:1 q (ConstraintUsage): satisfied\n1 satisfied, 0 violated, 0 undecided')
                with self.subTest(other=other), self.assertRaises(ValueError):
                    hierarchical._locations(folder,self.files,response)
            invalid = process(f"{folder/'A/Control.sysml'}:2:1 q (ConstraintUsage): satisfied\n"
                              "1 satisfied, 0 violated, 0 undecided")
            with self.assertRaises((Problem, ValueError)):
                hierarchical._locations(folder,self.files,invalid)

    def test_conflicting_file_names_stop_before_tool_invocation(self):
        with patch.object(hierarchical.native, 'run') as invoke:
            for name in ('a/control.sysml','A/../Control.sysml','A','A/Control.sysml/extra.sysml'):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    hierarchical.check({'A/Control.sysml':b'package A {}', name:b'package B {}'},False)
            invoke.assert_not_called()

    def test_staged_input_is_preserved_and_mutation_invalidates_receipt(self):
        view = {k:v.encode() for k,v in self.files.items()}
        def run(root, files, command, *args):
            self.assertEqual({k:(root/k).read_bytes() for k in files}, view)
            if command == 'check':
                return process('{"findings":[],"summary":{"errors":0}}')
            self.assertEqual(command,'verify')
            if mutate:
                (root/'A/Control.sysml').write_bytes(b'package Changed {}')
            return process(f"{root/'B/Control.sysml'}:2:1 q (ConstraintUsage): VIOLATED\n"
                           "0 satisfied, 1 violated, 0 undecided",1)
        with patch.object(hierarchical.native, 'run', side_effect=run):
            mutate = False
            check = hierarchical.check(view,False)
            self.assertEqual((check['status'],check['checkedFiles'],check['invalid'][0]['file']),
                             ('hold',2,'B/Control.sysml'))
            mutate = True
            with self.assertRaises(ValueError):
                hierarchical.check(view,False)


class TrialParameters(unittest.TestCase):
    source = digest(b'local test revision')

    def test_unknown_operation_cannot_fall_through_to_routing(self):
        for op in ('rainlily.unknown', 'adc.verify ', None, ['rainlily.route']):
            with self.subTest(operation=op), self.assertRaises(ValueError):
                bench._request(op,dict(extraUm=25),self.source)
        with self.assertRaises(ValueError):
            bench._request('rainlily.route', ['extraUm',25], self.source)

    def test_total_load_and_adjustment_flag_have_distinct_types(self):
        for pf in (1, 65.5, 1000):
            out = bench._request('adc.verify',dict(loadPf=pf),self.source)
            self.assertEqual((out['loadPf'],out['expectedSource']), (pf,self.source))
            self.assertIs(out['adjustPullups'],False)
        for pf in (True, False, '70', None, 0.99, 1000.01, float('nan'), float('inf')):
            with self.subTest(pf=pf), self.assertRaises(ValueError):
                bench._request('adc.verify',dict(loadPf=pf),self.source)
        for flag in (1,0,None,'false'):
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                bench._request('adc.verify',dict(loadPf=70,adjustPullups=flag),self.source)

    def test_clearance_requires_integer_micrometres(self):
        for value in (0,100):
            out = bench._request('rainlily.route',dict(extraUm=value),self.source)
            self.assertEqual(out['extraUm'],value)
        for value in (-1,101,True,False,12.0,'20',None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                bench._request('rainlily.route',dict(extraUm=value),self.source)


class DesignGrants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.d = d = Desk(root, root/'unused', flexo=False, validate_runtime=False)
        cls.addClassCleanup(d.close)
        trials = bench.Bench(d)
        cls.addClassCleanup(trials.close)
        cls.lib = design.DesignLibrary(d,trials)
        cls.addClassCleanup(cls.lib.close)
        secret = secrets.token_urlsafe(26)
        d.access.setup('Admin',secret)
        cls.admin = d.access.lookup(d.access.login('Admin',secret))
        for user,role,scope,areas in [('Rules','engineer',RULE_SCOPE,['*']),
                                      ('Maker','engineer',design.SCOPE,['*']),
                                      ('Viewer','reader',design.SCOPE,[]),
                                      ('Scoped','engineer',design.SCOPE,['Board'])]:
            key = secrets.token_urlsafe(26)
            d.access.set_user(cls.admin,user,role,[scope],areas,key)
            setattr(cls,user,d.access.lookup(d.access.login(user,key)))

    def test_design_read_edit_and_project_creation_are_independent(self):
        self.assertEqual((design.SCOPE,RULE_SCOPE), ('device-design','rainlily-drc'))
        with patch.object(design,'_archive',return_value={'A01':{}}) as library:
            with self.assertRaises(PermissionError):
                self.lib.info(self.Rules)
            library.assert_not_called()
            for actor, edit, create, export in [(self.admin,True,True,True),(self.Maker,True,False,True),
                                                 (self.Viewer,False,False,False),(self.Scoped,False,False,True)]:
                state = self.lib.info(actor)
                self.assertEqual((state['edit'],state['create'],state['export']), (edit,create,export))
        for user in (self.Viewer,self.Scoped,self.Rules):
            with self.assertRaises(PermissionError):
                self.lib.start(user,{})
        with self.assertRaises(PermissionError):
            self.d.require(self.Maker,'read',RULE_SCOPE)
        with self.assertRaises(PermissionError):
            self.lib.create(self.Maker,dict(confirm=True))
        with self.assertRaises(ValueError):
            self.lib.create(self.admin,dict(confirm=False))

    def test_owner_only_history_and_no_export_via_old_grant(self):
        with self.d.v.db(True) as db:
            db.execute("""INSERT INTO device_designs(code,folder,owner,mode,parent,source,status,started,reason)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       ('V500',guid(),self.Maker['user'],'model','A01',digest(b'example'),'error',stamp(),'mine'))
        self.assertEqual(self.lib.status(self.Maker,'V500')['message'],'mine')
        with self.assertRaises(ValueError):
            self.lib.status(self.Scoped,'V500')
        with patch.object(design,'_archive',return_value={}):
            self.assertEqual(self.lib.info(self.Viewer)['history'], [])
            self.assertEqual([x['code'] for x in self.lib.info(self.Maker)['history']], ['V500'])
        with patch.object(design,'_ready') as material:
            for actor in (self.Rules, self.Viewer):
                with self.assertRaises(PermissionError):
                    self.lib.download(actor,'V500','Circuit.sysml')
            material.assert_not_called()


if __name__ == '__main__':
    unittest.main()

