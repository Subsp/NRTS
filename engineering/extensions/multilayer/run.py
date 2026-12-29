"""Build or independently recheck an offline preview from an explicit system model."""
import argparse
from pathlib import Path
import json
import os
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from multilayer import VERSION
from multilayer.input import Halt, check
from multilayer.knowledge import K
from multilayer.place import place
from multilayer.stackup import choices
from multilayer.workflow import case, model, save


def arguments(argv):
    parser = argparse.ArgumentParser(description='多层电路试片 · 本机只读预览')
    parser.add_argument('--model', type=Path, required=True, help='绑定知识版本的电路模型')
    parser.add_argument('--out', type=Path, required=True, help='新的试验目录，已有路径一律拒绝')
    parser.add_argument('--router', type=Path, help='自行编译的可信布线程序')
    parser.add_argument('--set', dest='edits', action='append', default=[], metavar='REF=VALUE',
                        help='修改一个标称值，可多次指定不同器件')
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--stack', choices=choices(), help='替换层叠并重新生成模型')
    selection.add_argument('--matrix', nargs='+', choices=choices(), help='同一布局逐一试验所列层叠')
    parser.add_argument('--inspect', action='store_true', help='生成原理图和网表，跳过布局布线')
    parser.add_argument('--preflight', action='store_true', help='调用本机双内核和电气仿真，未放行时禁止布线')
    parser.add_argument('--via-study', action='store_true', help='在副本上逐步试移一个过孔并单独验证')
    parser.add_argument('--recheck', type=Path, help='独立重读 board.json，仅复算几何与网络')
    parser.add_argument('--version', action='version', version=VERSION)
    args = parser.parse_args(argv)
    if args.matrix and (len(set(args.matrix)) != len(args.matrix) or args.inspect):
        parser.error('对比层叠不能重复，且必须进行布线。')
    if args.via_study and args.inspect:
        parser.error('过孔试移需要完成布线。')
    if args.recheck and any((args.matrix, args.stack, args.edits, args.preflight, args.inspect, args.via_study)):
        parser.error('独立复核只接受模型、板图和新目录。')
    return args


def runtime():
    names = ['NRTS_SYSML', 'NRTS_OPENSYSML', 'NRTS_LIB']
    missing = [name for name in names if not os.environ.get(name)]
    check(not missing, 'runtime', '双内核检查缺少环境变量 ' + ', '.join(missing))
    sys.path.insert(0, str(HERE.parents[1] / 'lab' / 'src' / 'v2'))
    from nrts.electronics.runtime import Runtime
    return Runtime()


def study(args):
    check(args.model.is_file() and args.model.stat().st_size <= 2_000_000, 'size', '模型缺失或文件过大。')
    raw = args.model.read_bytes()
    source = raw.decode('utf-8-sig')
    if args.router:
        os.environ['NRTS_ROUTER'] = str(args.router.expanduser().resolve())
    if args.recheck:
        from multilayer.recheck import recheck
        design, text = model(source)
        return recheck(args.out, raw, design, text, args.recheck)
    rt = runtime() if args.preflight else None
    locked = None

    def placement(design):
        nonlocal locked
        if locked is None:
            locked = place(design, seed=0)
        return locked

    records = []
    for stack in args.matrix or [args.stack]:
        target = args.out / stack if args.matrix else args.out
        design, text = model(source, stack, args.edits)
        record = case(target, raw, design, text, inspect=args.inspect, rt=rt, via_study=args.via_study,
                      fixed=placement if args.matrix else None,
                      stage=lambda message: print(message, file=sys.stderr, flush=True))
        if not args.matrix:
            return record
        records.append(record)
    from multilayer.viewer import comparison
    hashes = {r['placementHash'] for r in records if r.get('placementHash')}
    check(len(hashes) <= 1, 'placement', '对比试验出现不同布局。')
    report = dict(format='nrts.multilayer.comparison.v1', version=VERSION,
                  status='compared' if all(r['status'] == 'preview' for r in records) else 'partial',
                  placementHash=next(iter(hashes), None), knowledgeId=K.id,
                  eligible=False, nativeChecked=False, fillChecked=False, writeAllowed=False, releaseAllowed=False,
                  results=records)
    save(args.out, 'index.html', comparison(records))
    save(args.out, 'report.json', report)
    return report


def main(argv=None):
    args = arguments(argv)
    try:
        args.out.mkdir(parents=True, exist_ok=False)
    except OSError:
        print('请使用尚不存在且可写的新目录。', file=sys.stderr)
        return 2
    try:
        report = study(args)
    except Exception as exc:
        # Deny incomplete runs, including missing optional runtimes, without silently
        # falling back to a preview or disclosing a runtime's full diagnostic paths.
        if isinstance(exc, Halt):
            issue = exc.public()
        else:
            issue = dict(code=getattr(exc, 'code', type(exc).__name__),
                         message='输入或执行环境异常，本次未完成。请检查模型、程序与依赖。')
        report = dict(format='nrts.multilayer.preview.v1', status='error', version=VERSION,
                      error=issue, knowledgeId=K.id, nativeChecked=False, eligible=False,
                      writeAllowed=False, releaseAllowed=False)
        if not (args.out / 'report.json').exists():
            save(args.out, 'report.json', report)
    result = {key: report[key] for key in ('status', 'preflight', 'geometry', 'connected', 'vias',
                                           'lengthMm', 'eligible', 'error') if key in report}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    if report['status'] == 'error':
        return 2
    return 3 if report['status'] in ('blocked', 'partial') else 0


if __name__ == '__main__':
    raise SystemExit(main())
