"""Read an old NRTS project and exercise the new loader on a separate copy."""
import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
from project_output import output_path, scratch_directory


def verify(src, parent, dest):
    dest=output_path(dest,directory=True)
    if not (src/"对象.json").is_file():
        raise ValueError("请选择含有 对象.json 的原工程。")
    if dest==src or dest.is_relative_to(src) or dest.exists():
        raise ValueError("工作副本须使用原工程以外全新的目录。")
    def check_links(folder, names):
        for name in names:
            path=Path(folder)/name
            if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("请先核实工程中的文件系统链接："+str(path))
        return []
    shutil.copytree(src,dest,ignore=check_links)
    old=[json.loads(p.read_text(encoding="utf-8-sig"))["id"] for p in dest.rglob("对象.json")]
    result=parent/"loader.json"
    info=subprocess.run([str(Path(__file__).resolve().parents[1]/"NRTS.exe"),"--check-project-copy",str(dest),str(result)],timeout=180)
    data=json.loads(result.read_text(encoding="utf-8-sig"))
    data["objectIdsPreserved"]=sorted(data.pop("objectIds",[]))==sorted(old)
    data["legacySketchEndpoints"]=0
    if (dest/"关系.json").is_file() and not data.get("diagnostic"):
        for row in json.loads((dest/"关系.json").read_text(encoding="utf-8-sig")).get("layerSketches") or []:
            data["legacySketchEndpoints"]+=sum(not row.get(k+"Mention") for k in ("left","right"))
    data["ruleFilePresent"]=(src/"维度.json").is_file()
    data["sourceProject"]=str(src)
    return data,info.returncode


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="在副本上检查工程与当前版本的兼容性。")
    parser.add_argument("project",type=Path)
    parser.add_argument("--copy-to",type=Path,help="保留指定工作副本，原工程可继续用旧版打开。")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="nrts-migration-",dir=scratch_directory()) as d:
        base=Path(d);src=args.project.resolve();dest=args.copy_to if args.copy_to else base/"copy"
        result,code=verify(src,base,dest)
        if args.copy_to: result["workingCopy"]=str(dest)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        raise SystemExit(code or int(not result["objectIdsPreserved"]))
