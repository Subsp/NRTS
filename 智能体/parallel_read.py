"""Isolated model readers followed by a single cross-document synthesis."""
import json
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed

from reader import board_event, read_json, save


def groups_for(documents, workers):
    docs = [d for d in documents if d["readable"]]
    if workers == 1 or len(docs) < 4:
        return []
    return [docs[i:i+3] for i in range(0, len(docs), 3)]


def journal(folder):
    path = folder / "阅读记录.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def collect(run_dir, catalog, task, instructions, groups, workers, schema, invoke, check):
    base = run_dir / "分组取证"
    base.mkdir()
    workers = min(workers, len(groups))
    board_event(run_dir, "parallel", {"workers": workers, "groups": len(groups)})
    minimal_task = {k: v for k, v in task.items() if k != "documents"}

    def read_group(index, docs):
        folder = base / f"{index:03}"
        folder.mkdir()
        subset = {**catalog, "documents": docs, "boardProgress": False}
        save(folder / "来源清单.json", subset)
        allowed = {d["id"]: d for d in docs}
        assignment = {**minimal_task, "documents": [d for d in task["documents"] if d["id"] in allowed]}
        prompt = (instructions + "\n当前是分组取证阶段。只阅读本组清单，每份都尝试打开原文。"
                  "按当前维度找能够核对对象名、端点、关系、构型或限制的证据，保留原文和 read_id。"
                  "只输出 evidence 和 gaps。gaps 简述待跨组核对之处。每份优先保留与任务最相关的短引文。\n"
                  + json.dumps(assignment, ensure_ascii=False))
        invoke(folder, prompt, schema)
        report = read_json(folder / "proposal.json")
        events = journal(folder)
        reads = {e["read_id"]: e for e in events if "read_id" in e and e.get("doc") in allowed}
        if not reads:
            raise ValueError("未取得本组原文阅读记录")
        facts, gaps, rejected, seen = [], list(report["gaps"]), [], set()
        for item in report["evidence"]:
            key = item["id"]
            if not key.strip() or key in seen:
                raise ValueError("组内证据编号为空或重复")
            seen.add(key)
            try:
                proof = check(item, reads, allowed)
            except (KeyError, TypeError, ValueError) as exc:
                rejected.append({"evidence": item, "reason": str(exc)})
                continue
            scoped = {**item, "id": f"G{index}-{key}"}
            if item.get("versionScope"):
                scope = item["versionScope"]
                scoped["versionScope"] = {**scope, "anchor": f"G{index}-{scope['anchor']}"}
            facts.append((scoped, proof["sourceId"], proof["location"]))
        if rejected:
            save(folder / "未通过的引文.json", rejected)
            gaps.append(f"{len(rejected)} 条组内引文未通过核对，请按需补读。")
        return facts, gaps, sorted({e["doc"] for e in reads.values()})

    results, errors = {}, []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(read_group, i, docs): (i, docs) for i, docs in enumerate(groups, 1)}
        completed = 0
        for future in as_completed(jobs):
            index, docs = jobs[future]
            try:
                results[index] = future.result()
            except Exception as exc:
                errors.append({"group": index, "documents": [d["id"] for d in docs], "error": str(exc)})
            completed += 1
            read_docs = results[index][2] if index in results else []
            for doc in read_docs:
                board_event(run_dir, "read", doc)
            board_event(run_dir, "batch", completed)
    errors.sort(key=lambda e: e["group"])
    save(base / "分组状态.json", {"total": len(groups), "completed": len(results), "failed": errors})
    if not results:
        raise ValueError("所有分组取证均未完成，详见 " + str(base / "分组状态.json"))

    facts, handoff = [], []
    # The coordinator is the only writer of the shared evidence journal.
    with (run_dir / "阅读记录.jsonl").open("wb") as combined:
        for index, docs in enumerate(groups, 1):
            rows, gaps, read_docs = results.get(index, ([], [], []))
            if index in results:
                with (base / f"{index:03}" / "阅读记录.jsonl").open("rb") as source:
                    shutil.copyfileobj(source, combined)
            facts.extend(row for row, _, _ in rows)
            handoff.append({"documents": [d["id"] for d in docs], "gaps": gaps,
                            "read": read_docs,
                            "evidence": [{**row, "sourceId": doc, "location": loc} for row, doc, loc in rows]})
    summary = {"groups": handoff, "failures": errors}
    save(base / "汇总输入.json", summary)
    return facts, summary
