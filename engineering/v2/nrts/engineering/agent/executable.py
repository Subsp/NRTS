"""Find a native Codex binary even when Explorer has no Codex on PATH."""
import os
from pathlib import Path
import shutil

from ...kernel import Problem

FAMILY = "OpenAI.Codex_2p2nqsd0c76g0"


def registered_packages():
    """Read the current Windows user's package registration. No shell or recursive search."""
    import ctypes as c

    api = c.WinDLL("kernel32", use_last_error=True)
    names = api.GetPackagesByPackageFamily
    locate = api.GetPackagePathByFullName
    word = c.c_uint32
    pointer = c.POINTER(word)
    names.argtypes = (c.c_wchar_p, pointer, c.POINTER(c.c_wchar_p), pointer, c.c_wchar_p)
    locate.argtypes = (c.c_wchar_p, pointer, c.c_wchar_p)
    # The installed set can change during a Store upgrade. Retry a size change once.
    for _ in range(2):
        count, length = word(), word()
        if names(FAMILY, c.byref(count), None, c.byref(length), None) != 122:
            return
        if not (0 < count.value <= 128 and 0 < length.value <= 65536):
            return
        values = (c.c_wchar_p * count.value)()
        buffer = c.create_unicode_buffer(length.value)
        status = names(FAMILY, c.byref(count), values, c.byref(length), buffer)
        if status == 122:
            continue
        if status:
            return
        for name in values[:count.value]:
            parts = (name or "").split("_")
            if len(parts) != 5 or parts[0] + "_" + parts[-1] != FAMILY or parts[3]:
                continue
            numbers = parts[1].split(".")
            if len(numbers) != 4 or not all(x.isdecimal() for x in numbers):
                continue
            path = c.create_unicode_buffer(32768)
            size = word(len(path))
            if locate(name, c.byref(size), path) == 0 and Path(path.value).is_absolute():
                yield tuple(map(int, numbers)), Path(path.value)
        return


def native_windows_executable(path):
    try:
        packages = sorted(registered_packages(), key=lambda p:p[0], reverse=True)
    except (OSError, AttributeError):
        packages = ()
    for _, root in packages:
        exe = root / "app" / "resources" / "codex.exe"
        if exe.is_file():
            return str(exe)
    # Never run a .cmd shim, a relative entry, or an executable from an implicit cwd.
    for raw in path.split(os.pathsep):
        directory = Path(raw.strip('"'))
        if directory.is_absolute() and (exe := directory / "codex.exe").is_file():
            return str(exe)
    return None


def discover():
    if os.name == "nt":
        exe = native_windows_executable(os.environ.get("PATH", ""))
    else:
        exe = shutil.which("codex")
    if not exe:
        raise Problem("agent.executable", "未找到 Codex。请确认当前用户已安装 Codex 桌面版，或系统搜索路径中有 codex.exe。")
    return exe
