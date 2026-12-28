"""Keep legacy Agent output separate from formal project files."""

import os
import stat
from pathlib import Path


def _attributes(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def output_path(value, *, directory=False):
    original = Path(value)
    if any(":" in part or part.rstrip(" .") != part for part in original.parts if part != original.anchor):
        raise ValueError("输出路径不能包含上级跳转或替代数据流")
    path = Path(os.path.abspath(original))
    for entry in (path, *path.parents):
        info = _attributes(entry)
        if info is not None and (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("输出路径不能经过符号链接或重解析点")
        if entry != path or directory:
            if any(_attributes(entry / name) is not None for name in
                   ("对象.json", ".nrts-transaction.json", ".nrts/managed-project.json", ".nrts/project-coordination.json")):
                raise ValueError("输出目录必须位于所有正式工程之外")
    if not directory:
        if path.name.casefold() in {"对象.json", "关系.json", "维度.json", "视图.json"}:
            raise ValueError("旧版 Agent 不能创建或替换正式工程元数据")
        info = _attributes(path)
        if info is not None and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise ValueError("输出必须是没有别名的普通文件")
    return path


def scratch_directory():
    # Resolve configured scratch paths without tempfile probing them with a write.
    configured = [os.getenv(key) for key in ("TMPDIR", "TEMP", "TMP")]
    if os.name == "nt":
        configured.append(Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Temp")
    else:
        configured.append(Path("/tmp"))
    for candidate in configured:
        if candidate and Path(candidate).is_dir():
            return output_path(candidate, directory=True)
    raise ValueError("没有可用的工程外临时目录")
