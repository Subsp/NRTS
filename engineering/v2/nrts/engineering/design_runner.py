"""Load only the installed, hash-checked circuit module in a separate Python process."""
import json,os,runpy,sys
from pathlib import Path

def main():
    root=Path.cwd()
    exe=Path(__file__).with_name('lab_runner.py')
    runpy.run_path(str(exe))['activate']()
    os.environ.update(NRTS_STORAGE=str(root/'store'),SYSMLV2_CACHE_DIR=str(root/'cache'))
    from nrts.circuit_design.workflow import generate,describe_error
    from nrts.circuit_design.export import portable
    from nrts.circuit_design.language import MODEL
    from nrts.electronics.runtime import Runtime
    def stage(t):
        with (root/'progress.jsonl').open('a',encoding='utf8') as f:
            print(json.dumps({'stage':str(t)[:150]},ensure_ascii=False),file=f,flush=True)
    args=json.loads((root/'job.json').read_bytes())
    mode=args.pop('mode')
    if mode not in ('repair','model','online') or not set(args)<=set(('prompt','source','base','online_consent')):
        raise ValueError('unsupported mode')
    if mode=='online' and (MODEL!='gpt-6.2-sol' or set(args)!={'prompt','online_consent'} or args['online_consent'] is not True):
        raise ValueError('provider or consent mismatch')
    try:
        stage('正在检查本地设计依赖')
        project=root/'project'
        model=generate(dest=project,mode=mode,stage=stage,rt=Runtime(),**args)
        if mode=='online':
            calls=(model.get('receipt') or {}).get('attempts',[])
            if not calls or any(v.get('requested')!=MODEL or v.get('reported') not in (None,MODEL) for v in calls):
                raise ValueError('provider receipt mismatch')
        (root/'project.zip').write_bytes(portable(project))
        (root/'view.json').write_text(json.dumps(model,ensure_ascii=False,allow_nan=False,separators=(',',':')),'utf8')
        stage('设计已生成，核对文件与交接记录')
        return 0
    except Exception as e:
        (root/'failure.txt').write_text(describe_error(e)[:500],'utf8')
        return 2
if __name__=='__main__':
    raise SystemExit(main())

