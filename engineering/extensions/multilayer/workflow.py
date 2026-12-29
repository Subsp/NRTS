"""Offline design review. Only a separate, qualified native workflow may grant approval."""
from hashlib import sha256
import json

from . import VERSION
from .drawing import board as board_svg, layer_index, schematic
from .engine import synthesis, facts
from .input import check, Halt, validate
from .knowledge import K
from .parts import networks, spec, descriptors
from .sheet_layout import plan
from .stackup import summary
from .system import emit, parse, validate_native


def digest(blob):
    return sha256(blob).hexdigest()


def save(folder, name, content):
    target = folder / name
    check(target.resolve().is_relative_to(folder.resolve()), 'path', '输出路径超出本次试验目录。')
    if not isinstance(content, (bytes, str)):
        content = json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as stream:
        stream.write(content.encode('utf-8') if isinstance(content, str) else content)


def model(source, stack=None, edits=()):
    design = parse(source)
    check('origin' not in design and 'attribute knowledgeRevision ' in source,
          'revision', '请输入带知识版本的独立试片模型。')
    rows = {p['ref']: p for p in design['parts']}
    touched = set()
    for change in edits:
        ref, sep, nominal = change.partition('=')
        check(sep and ref in rows and nominal and ref not in touched and
              descriptors(rows[ref]).get('quantityKey'), 'edit', '仅可一次指定一个已声明数值器件的标称值。')
        touched.add(ref)
        rows[ref]['value'] = nominal
    if stack:
        design['stack'] = stack
    validate(design)
    revised = emit(design)
    check(parse(revised) == design, 'roundtrip', '修改后的模型无法一致重读。')
    return design, revised


def context(design, source):
    return dict(design=design, revision=digest(source.encode()), schematic=plan(design),
                parts={p['ref']: spec(p) for p in design['parts']}, nets=networks(design['parts']))


def base_report(raw, design, view):
    return dict(format='nrts.multilayer.preview.v1', version=VERSION, status='started',
                inputHash=digest(raw), modelHash=view['revision'], knowledgeId=K.id,
                title=design['title'], facts=facts(design), stack=summary(design),
                preflight='not-run', geometry='not-run', nativeChecked=False, fillChecked=False,
                eligible=False, writeAllowed=False, releaseAllowed=False, projectId=None, branchId=None,
                commitId=None, mode='read-only')


def precheck(design, source, rt, report, files):
    from .bench import simulation
    from .rules import wiring_evidence, preflight
    K.confirm(rt)
    receiver = validate_native(source, design, rt)
    rows, replay, witnesses = wiring_evidence(design, source, rt)
    files.update(witnesses)
    files['receiver.json'] = receiver
    files['wiring.json'] = dict(rows=rows, batches=replay)
    sim, _ = simulation(design)
    files['simulation.json'] = sim
    gate, evidence, body = preflight(design, sim, source, rt, artifacts=files)
    if evidence:
        files['checks/preflight/CircuitEvidence.sysml'] = body
        files['checks/preflight/UnifiedRules.sysml'] = K.files['UnifiedRules.sysml']
        files['checks/preflight/result.json'] = evidence
    report.update(preflight='passed' if gate['routingAllowed'] else 'blocked', gate=gate,
                  bindings=len(receiver['bindings']), wiringChecks=len(rows), simulation=sim['status'],
                  measurements=len(sim['checks']), failedChecks=[q for q in sim['checks'] if not q['ok']],
                  tools=K.confirm(rt)['acceptedBy'])
    check(gate['routingAllowed'], 'preflight', '电气预检未放行，本轮未启动布线。')
    return sim, evidence


def recalculate(design, source, rt, report, files, board, geometry, sim, early, prefix=''):
    from .rules import rulebook, candidate_decision
    results, body, law = rulebook(design, board, geometry, sim, None, source, rt)
    if early:
        def readings(rows):
            return [(r['key'], r['ok'], r['measured']) for r in rows]
        check(readings(early['verdicts']) == readings(r for r in results['verdicts'] if r['stage'] == 'electrical'),
              'recheck', '布线前后电气测量不一致。')
    evidence = {}
    decision = candidate_decision(report['gate'], results, board, geometry, None, source, rt, artifacts=evidence)
    files.update({prefix + name: value for name, value in evidence.items()})
    files[prefix + 'checks/board/CircuitEvidence.sysml'] = body
    files[prefix + 'checks/board/UnifiedRules.sysml'] = law
    files[prefix + 'checks/board/result.json'] = results
    files[prefix + 'checks/decision.json'] = decision
    check(not decision['eligible'], 'native', '缺少原生回执时禁止授权送审。')
    check(results['agreed'] == results['checked'] and results['blockingFailed'] == 0,
          'recheck', '布线后的约束复算未通过。')
    return dict(checked=results['checked'], agreed=results['agreed'], eligible=decision['eligible'])


def render(view, board, geometry, files, prefix=''):
    data = dict(view, board=board, geometry=geometry)
    data['layerIndex'] = layer_index(data)
    picture = board_svg(data)
    files[prefix + 'Board.svg'] = picture
    files[prefix + 'board.json'] = dict(modelHash=view['revision'], knowledgeId=K.id, board=board)
    files[prefix + 'geometry.json'] = geometry
    files[prefix + 'layers.json'] = data['layerIndex']
    for layer in data['layerIndex']:
        files[prefix + layer['file']] = board_svg(data, layer['layer'])
    return picture, data['layerIndex']


def case(folder, raw, design, source, *, inspect=False, rt=None, fixed=None, via_study=False, stage=print):
    from .viewer import review
    view = context(design, source)
    report = base_report(raw, design, view)
    sheet = schematic(view)
    files = {'Circuit.sysml': source, 'Schematic.svg': sheet, 'nets.json': view['nets']}
    board_picture = trial_picture = ''
    layers = []
    study = None
    try:
        K.check_pinned()
        if rt:
            report['preflight'] = 'checking'
            stage('在两个内核中核对连接、测量与布线许可')
            sim, early = precheck(design, source, rt, report, files)
        if inspect:
            report['status'] = 'inspected'
        else:
            # Resolve the shared placement lazily so a blocked electrical check never starts layout.
            layout = fixed(design) if fixed else None
            if layout is not None:
                report['placementHash'] = digest(json.dumps(layout['placed'], sort_keys=True).encode())
            board, geometry = synthesis(design, stage, fixed=layout)
            check(geometry['ok'] and geometry['connected'] == geometry['totalNets'],
                  'geometry', '几何复核未通过。')
            if rt:
                report['proof'] = recalculate(design, source, rt, report, files, board, geometry, sim, early)
            board_picture, layers = render(view, board, geometry, files)
            report.update(status='preview', geometry='passed', connected=geometry['connected'],
                          planes=geometry['planes']['state'], vias=len(board['vias']), tracks=len(board['tracks']),
                          lengthMm=board['routing']['length'], solver=board['routing']['solver'],
                          attempts=board['attempts'], minimum=geometry['minimum'],
                          placementHash=digest(json.dumps(board['placed'], sort_keys=True).encode()))
            if via_study:
                from .via import scan, verify
                stage('在副本上试移单个过孔并逐项重算')
                study, changed, verified = scan(design, board)
                if rt:
                    verify(study, rt, report['modelHash'], files)
                if changed:
                    if rt:
                        study['proof'] = recalculate(design, source, rt, report, files, changed,
                                                       verified, sim, early, 'revision/')
                    trial_picture, _ = render(view, changed, verified, files, 'revision/')
                report['viaStudy'] = dict(trials=len(study['trials']), selectedIndex=study['selectedIndex'],
                                          valid=sum(t['valid'] for t in study['trials']))
                files['via-study.json'] = study
        K.check_pinned()
    except Halt as exc:
        report.update(status='blocked', error=exc.public())
        if exc.code == 'unrouted':
            report.update(geometry='failed', attempts=exc.details)
        if report['preflight'] == 'checking':
            report['preflight'] = 'error'
        if report.get('geometry') == 'passed':
            # A supplemental study may fail while the unchanged baseline remains reviewable.
            report['baselineOnly'] = True
    for name, content in files.items():
        save(folder, name, content)
    save(folder, 'index.html', review(report, sheet, board_picture, layers, study, trial_picture))
    report['files'] = {name: digest((folder / name).read_bytes()) for name in sorted([*files, 'index.html'])}
    save(folder, 'report.json', report)
    return report
