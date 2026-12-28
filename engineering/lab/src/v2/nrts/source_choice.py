"""Conservative file qualification shared by the local assistant and the workbench."""
from pathlib import PurePosixPath
import re


def file_hits(names,q):
    """Match explicit approved titles only. Don't choose a suffix of a different file path."""
    prefix=r"(?:^|[\s，。：“‘「'\x22,：:《（(]|请|把|将|给|看|打开|选择|预览|换版|换成|替换|按|用|使用|根据|按照|核对|依照|资料|物料表|设计文件|文件|手册|更新|版图|读取|查询|查找|搜索|指定|附加|补读|重新读取)"
    def mentions(title):
        return bool(re.search(prefix+re.escape(title)+r"(?![a-zA-Z0-9_./])",q.replace("\\","/"),re.I))
    explicit=[key for key,name in names.items() if mentions(name)]
    if explicit:
        return explicit
    return [key for key,name in names.items() if mentions(PurePosixPath(name).name)]
