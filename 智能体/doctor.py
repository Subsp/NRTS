"""Offline diagnostics using the same interpreter as the workbench."""
import argparse
import importlib
import importlib.metadata as metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys


def report(cli=None):
    issues = []
    print("解释器", sys.executable, sys.version.split()[0])
    pins = Path(__file__).resolve().parents[1] / "requirements.txt"
    for line in pins.read_text(encoding="utf-8-sig").splitlines():
        package, expected = line.split("==")
        try:
            importlib.import_module("PIL.Image" if package == "Pillow" else package)
            actual = metadata.version(package)
            print(package, actual)
            if actual != expected:
                issues.append(f"{package} 已测版本为 {expected}，本机为 {actual}")
        except (ImportError, OSError, metadata.PackageNotFoundError) as error:
            issues.append(f"{package} 无法使用：{error}")
    executable = cli or os.environ.get("TOPOLOGY_CODEX") or os.environ.get("LAYERDESK_CODEX") or shutil.which("codex")
    if not executable:
        issues.append("未找到 Codex，请把 LAYERDESK_CODEX 设为 codex.exe 完整路径。")
    else:
        try:
            def output(args):
                return subprocess.run([executable, *args], check=True, timeout=10, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace").stdout
            print("模型工具", executable, output(["--version"]).strip())
            help_text = output(["exec", "--help"]) + output(["--help"])
            for flag in ("--output-schema", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--disable"):
                if flag not in help_text:
                    issues.append("模型工具未公布参数 "+flag)
        except (OSError, subprocess.SubprocessError) as error:
            issues.append("无法检查模型工具："+str(error))
    for problem in issues:
        print("待处理", problem)
    print("依赖安装命令：环境检查.ps1 -Install ；基础工程浏览和纯文本阅读可独立使用。")
    return int(bool(issues))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli")
    sys.exit(report(parser.parse_args().cli))
