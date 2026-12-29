"""Repeatable offline acceptance runner. The separate model runner requires --live."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from nrts.engineering import __version__
from nrts.engineering.agent.evaluation import run_suite

HERE = Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser(description='运行工具离线评测及隔离相机工程验收。')
    parser.add_argument('--repeat',type=int,default=1,help='相机样例独立建库次数')
    parser.add_argument('--output',type=Path,default=HERE.parent/'reports')
    parser.add_argument('--quick',action='store_true',help='只运行内置内存样例')
    parser.add_argument('--runtime',type=Path, default=Path(os.getenv('NRTS_RUNTIME',
        str(Path(__file__).resolve().parents[1]/'runtime'))))
    args=parser.parse_args()
    if not 1<=args.repeat<=100:
        parser.error('相机轮数应在 1 至 100 之间。')
    now=datetime.now(timezone.utc)
    out=args.output.resolve()/now.strftime('%Y%m%dT%H%M%S%fZ')
    out.mkdir(parents=True)
    fast=run_suite()
    report=dict(version=__version__,started=now.isoformat(),offline=True,quick=fast,
                passed=fast['total']>0 and fast['failed']==0)
    print(f"本机工具评测通过 {fast['passed']}/{fast['total']}",flush=True)
    for row in fast['cases']:
        if not row['ok']:
            print(row['id'],row['detail'],flush=True)
    if not args.quick:
        camera=out/'camera.json'
        args2=[sys.executable,'-B','-X','utf8',str(HERE/'tool_scenarios.py'),
               '--repeat',str(args.repeat),'--report',str(camera),'--runtime',str(args.runtime.resolve())]
        # Use short, writable paths on Windows. No regular project library is opened.
        with tempfile.TemporaryDirectory(dir=out,ignore_cleanup_errors=True) as tmp:
            env=dict(os.environ,TEMP=tmp,TMP=tmp,TMPDIR=tmp)
            proc=subprocess.run(args2,env=env,stdout=subprocess.DEVNULL,check=False)
        try:
            details=json.loads(camera.read_text('utf8'))
            totals=details['summary']
            complete=(details['mode']=='local' and details['passedRounds']==args.repeat
                      and all(row['allPassed'] for row in totals.values())
                      and {'wiring','difference','reader_no_export','port_inventory',
                           'revoked','stale_branch','boundaries'}<=set(totals))
            report['camera']=dict(passedRounds=details['passedRounds'],repeat=args.repeat,summary=totals)
            print(f"相机工程通过 {details['passedRounds']}/{args.repeat} 轮，共 {sum(x['calls'] for x in totals.values())} 次工具调用。")
        except (OSError,ValueError,KeyError,TypeError):
            complete=False
            report['camera']=dict(error='未收到完整相机评测报告')
        report['passed'] &= complete and proc.returncode==0
    target=out/'summary.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('报告文件',target)
    return 0 if report['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())

