"""Bounded source surgery at native 'describe' coordinates. The compiler remains authoritative."""
from dataclasses import dataclass
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from . import native
from .kernel import require

NAME = re.compile(r"[\w .+()/#@%Ωµ=,·|\-]{1,96}")
MASK = re.compile(r"""//[^\r\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*" """.rstrip(), re.S)
NUMBER = r"-?(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,9})?"
LITERAL = re.compile(r"(?<![:<>=!])=\s*(?P<num>" + NUMBER +
                     r")(?P<suffix>\s*(?:\[\s*SI::(?P<unit>\w+)\s*\])?\s*)\Z")


def quote(name):
    require(isinstance(name, str) and name.strip() == name and NAME.fullmatch(name), "author.name", name)
    return "'" + name + "'"


def qualified(path):
    return "::".join(quote(x) for x in path.split("::"))


def _start(files, item):
    require(not item.get("projectionOnly") and not item.get("anonymous"), "author.declaration", item["path"])
    name = item["file"]
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        native.materialize(folder, files)
        result = native.run(folder, files, "describe", names=[qualified(item["path"])])
        require(not result.returncode and not result.stderr.strip(), "author.location", item["path"])
        location = re.search(r"(?m)^\s*location\s+(.+):(\d+):(\d+)\s*$", result.stdout)
        meta = re.search(r"(?m)^\s*metaclass\s+(\w+)\s*$", result.stdout)
        require(location and meta and meta[1] == item["metaclass"] and Path(location[1]) == folder / name,
                "author.location", item["path"])
    # The pinned toolkit reports one-based UTF-8 byte columns, including quoted names.
    line, col = int(location[2]), int(location[3])
    text = files[name]
    lines = text.splitlines(keepends=True)
    require(1 <= line <= len(lines) and col > 0, "author.location", item["path"])
    prefix = lines[line-1].encode()[:col-1]
    try:
        return sum(map(len, lines[:line-1])) + len(prefix.decode())
    except UnicodeDecodeError:
        require(False, "author.location", item["path"])


@dataclass(frozen=True)
class Declaration:
    text: str
    start: int
    end: int
    token: int
    after: int
    brace: int | None

    def replace(self, fragment):
        return self.text[:self.start] + fragment + self.text[self.end:]

    def insert(self, statement):
        nl = "\r\n" if "\r\n" in self.text else "\n"
        pad = re.match(r"[ \t]*", self.text[self.text.rfind("\n",0,self.start)+1:self.start])[0]
        block = nl + nl.join(pad + "    " + s for s in statement.splitlines()) + nl + pad
        body = self.text[:self.end-1].rstrip(" \t\r\n")
        return body + (" {" if self.brace is None else "") + block + "}" + self.text[self.end:]

    def literal(self):
        require(self.brace is None, "author.literal", "expected a literal attribute")
        source = self.text[self.after:self.end-1]
        matches = list(LITERAL.finditer(source))
        require(len(matches) == 1 and not any(x in source for x in ("//","/*","*/",":=","default")),
                "author.literal", "computed values and defaults require an explicit design change")
        m, = matches
        return self.after+m.start("num"), self.after+m.end("num"), m["unit"] or ""


def locate(files, item, keyword):
    source = files[item["file"]]
    token = _start(files, item)
    name = item["name"]
    last = token + (len(name)+2 if source[token:token+1]=="'" else len(name))
    require(source[token:last] in (name, quote(name)), "author.location", item["path"])
    masked = MASK.sub(lambda m: " " * len(m[0]), source)
    left = re.search(r"(?<![\w])" + re.escape(keyword) + r"\s+\Z", masked[:token])
    require(left, "author.syntax", item["path"])
    start = left.start()
    brace = None
    level = 0
    for match in re.finditer(r"[{};]", masked[last:]):
        ch, idx = match[0], last+match.start()
        if ch == ";" and not level:
            return Declaration(source, start, idx+1, token, last, None)
        if ch == "{":
            if not level:
                brace = idx
            level += 1
        elif ch == "}":
            require(level > 0, "author.syntax", item["path"])
            level -= 1
            if not level:
                return Declaration(source, start, idx+1, token, last, brace)
    require(False, "author.syntax", item["path"])


def standalone(d):
    # A move or deletion must include the whole declaration and no modifiers from adjacent code.
    prefix = MASK.sub(" ", d.text[:d.start]).rstrip()
    require(not prefix or prefix[-1] in "{};", "author.modifier", "declaration has a modifier")
    return d.text[d.start:d.end]
