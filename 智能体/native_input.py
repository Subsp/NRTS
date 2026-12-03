"""Byte-exact native helper input, independent of console text encodings."""
from pathlib import Path
import sys


def read_input():
    if "--input-file" not in sys.argv:
        return sys.stdin.buffer.read()
    index = sys.argv.index("--input-file")
    if index + 2 != len(sys.argv):
        raise ValueError("原件输入参数无效")
    # The desktop publishes its private byte snapshot before starting this helper.
    # No text decoder or standard-input writer touches the file contents.
    with Path(sys.argv[index + 1]).open("rb") as stream:
        data = stream.read(64 * 1024 * 1024 + 1)
    if len(data) > 64 * 1024 * 1024:
        raise ValueError("单份原件超过 64 MiB，请按章节或图页拆分后读取。")
    return data
