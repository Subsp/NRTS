"""Explicit local publications. No network remotes, no git add of the workspace."""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from .constraints import assess
from .kernel import closure, digest, packed, render, require
from .store import changed, element, native_workspace


def windows_git(path, home, program_files, local):
    """Explorer normally cannot see a developer shell's private Git installation."""
    dirs = [Path(item.strip('"')) for item in path.split(os.pathsep)]
    dirs.extend((Path(program_files)/"Git"/"cmd", Path(local)/"Programs"/"Git"/"cmd",
                 home/".cache"/"codex-runtimes"/"codex-primary-runtime"/"dependencies"/"native"/"git"/"cmd"))
    for folder in dirs:
        if folder.is_absolute() and (exe := folder/"git.exe").is_file():
            return str(exe)


def git_executable():
    if os.name != "nt":
        return shutil.which("git")
    return windows_git(os.environ.get("PATH", ""), Path.home(),
                       os.environ.get("ProgramFiles", ""), os.environ.get("LOCALAPPDATA", ""))


class LocalRepository:
    ref = "refs/heads/model"
    directory = "published.git"

    def _program(self):
        # The read-only inspector never calls the writable constructor.
        if not hasattr(self,"_git"):
            executable = git_executable()
            require(executable, "release.git_unavailable", "Git required for local versions")
            self._git = executable
        return self._git

    def __init__(self, w):
        self.w = w
        require(not w.read_only and w.roots is None and not w.frozen, "access.release", "host only")
        self._program()
        self.repo = w.path / self.directory
        # The first two approved publications can arrive in different processes.
        # Hold the workspace writer lock while Git creates its initial metadata.
        with w.db(True):
            self.repo.mkdir(exist_ok=True)
            require(self.repo.resolve() == self.repo, "release.path", "invalid repository")
            if not (self.repo / "HEAD").is_file():
                self.git("init", "--bare", "--initial-branch=" + self.ref.split("/")[-1], ".")
        require(self.git("rev-parse", "--is-bare-repository").strip() == b"true", "release.path", "not bare")

    def git(self, *args, data=None, allow=()):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_TERMINAL_PROMPT="0",
            GIT_NO_REPLACE_OBJECTS="1",
            GIT_ALLOW_PROTOCOL="",
            GIT_AUTHOR_NAME="NRTS",
            GIT_AUTHOR_EMAIL="workspace@localhost",
            GIT_COMMITTER_NAME="NRTS",
            GIT_COMMITTER_EMAIL="workspace@localhost",
        )
        # A nested alternative can have a short repository path and still
        # exceed MAX_PATH inside objects/xx/<digest>. Only this child opts in.
        options = ["-c", "core.longpaths=true"] if os.name=="nt" else []
        p = subprocess.run(
            [self._program(), "-c", "core.hooksPath=" + os.devnull, *options, *args],
            cwd=self.repo,
            env=env,
            capture_output=True,
            input=data,
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        require(p.returncode in (0, *allow), "release.git", p.stderr.decode("utf8", "replace")[:250])
        return p.stdout

    def head(self):
        return self.git("rev-parse", "--verify", "--quiet", self.ref, allow=(1,)).decode().strip()


class Versions(LocalRepository):
    def read(self, commit):
        require(re.fullmatch("[0-9a-f]{40}", commit), "commit.invalid", commit)
        self.git("merge-base", "--is-ancestor", commit, self.ref)
        manifest = json.loads(self.git("show", commit + ":index.json"))
        m = {k: element(v) for k, v in manifest["items"].items()}
        src, _ = assess(m, mode="publish")
        require(src.encode() == self.git("show", commit + ":model.sysml"), "release.mismatch", commit)
        return manifest

    def plan(self, base, ids):
        rev, s = self.w.read()
        require(rev == base, "release.stale", rev)
        require(not native_workspace(s), "native.draft_only", "Use native-export for a local draft")
        head = self.head()
        prev = self.read(head) if head else dict(items={}, sources={})
        current = s["items"]
        if ids is not None:
            require(ids and set(ids) <= current.keys() | prev["items"].keys(), "release.selection", ids)
            # Explicit IDs only. Include required references; a parent does not imply every sibling.
            selected = closure(current, ids)
        else:
            selected = current.keys() | prev["items"].keys()
        result = dict(items=dict(prev["items"]), sources=dict(prev["sources"]))
        # A definition is only meaningful together with its owned features.
        # Expand definitions reached through typing, never unrelated sibling usages.
        selected = set(selected)
        children = {}
        for k, e in current.items():
            children.setdefault(e.get("owner"), []).append(k)
        pending = [k for k in selected if current.get(k, {}).get("kind") in ("part_def", "port_def")]
        seen = set()
        while pending:
            key = pending.pop()
            if key in seen:
                continue
            seen.add(key)
            selected.add(key)
            pending.extend(children.get(key, []))
            if current[key].get("definition"):
                pending.append(current[key]["definition"])
        sources = {}
        for doc, b in s["bindings"].items():
            for link in b["links"]:
                if link["id"] in selected:
                    sources.setdefault(link["id"], []).append(
                        dict(
                            document=digest(doc.encode()),
                            snapshot=b["sha256"],
                            location=digest(packed(link["locator"]).encode()),
                            status=link.get("status", "extracted"),
                        )
                    )
        for k in sorted(selected):
            result["sources"].pop(k, None)
            if k in current:
                result["items"][k] = {**current[k], "note": ""}
                refs = sources.get(k)
                if refs:
                    result["sources"][k] = refs
            else:
                result["items"].pop(k, None)
        affected = closure(result["items"], selected, True)
        blocked = [
            i["id"]
            for i in s["issues"].values()
            if not i["targets"] or affected.intersection(i["targets"])
        ]
        require(not blocked, "release.unresolved", blocked)
        src, checks = assess(result["items"], mode="publish")
        delta = sorted(
            set(changed(prev["items"], result["items"]))
            | set(changed(prev["sources"], result["sources"]))
        )
        descriptor = dict(
            base=rev,
            head=head,
            explicit=ids,
            included=sorted(selected),
            changed=delta,
            affected=sorted(affected),
            tree=digest(packed(result).encode()),
        )
        return {
            **descriptor,
            "token": digest(packed(descriptor).encode()),
            "checks": checks,
            "manifest": result,
            "sysml": src,
        }

    def publish(self, base, ids, token):
        # Hold the model writer lock from the final validation through the compare-and-swap.
        with self.w.db(True):
            plan = self.plan(base, ids)
            require(token == plan["token"], "release.review_required", plan["head"])
            require(plan["changed"], "release.no_changes", base)
            parent = plan["head"]
            entries = []
            for name, data in [("index.json", packed(plan["manifest"])), ("model.sysml", plan["sysml"])]:
                oid = self.git("hash-object", "-w", "--stdin", data=data.encode()).decode().strip()
                entries.append(f"100644 blob {oid}\t{name}\n")
            tree = self.git("mktree", data="".join(entries).encode()).decode().strip()
            oid = (
                self.git(
                    "commit-tree",
                    tree,
                    *(["-p", parent] if parent else []),
                    "-m",
                    f"Workspace revision {base}",
                )
                .decode()
                .strip()
            )
            self.git("update-ref", self.ref, oid, parent or "0" * 40)
            return oid

    def export(self, commit, empty_destination):
        """Recover into a new directory. No in-place replacement or untracked source overwrite."""
        model = self.read(commit)
        out = Path(empty_destination)
        out.mkdir(parents=True, exist_ok=False)
        (out / "model.sysml").write_bytes(render(model["items"]).encode())
        (out / "index.json").write_bytes(packed(model).encode())
        return out
