"""Loopback-only inspector. No filesystem or shell endpoints. Editing is opt-in."""

import json
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .native import check_state
from . import model_board
from .kernel import Problem, digest, packed, render, require
from .store import native_workspace, row_count
from .topology import index

STATIC = Path(__file__).parent / "ui"


def _display_materials(state, elements):
    # Only annotate view copies, never the compiler index. A stale attachment
    # or edited generated file cannot supply current quantities or model names.
    by_id = None
    for b in state["bindings"].values():
        generated = b.get("generated")
        if not generated or b["sha256"] != generated["sourceHash"]:
            continue
        file = generated["file"]
        source = state.get("native", {}).get(file)
        if source is None or digest(source.encode()) != generated["fileHash"]:
            continue
        if by_id is None:
            by_id = {e["id"]: e for e in elements}
        for link in b["links"]:
            if link.get("origin") != "materials":
                continue
            item = by_id.get(link["id"])
            if not item or item["file"] != file:
                continue
            fields = link["fields"]
            if item["kind"] == "part" and item.get("definition") and item["name"] == fields["ref"]:
                item["displayModel"] = fields["model"]
                item["displayMaker"] = fields.get("manufacturer", "")
            elif item["kind"] == "attribute" and item["name"] == fields.get("property"):
                item["displayValue"] = fields["value"] + " " + fields["unit"]


def snapshot(w):
    with w.db() as db:
        db.execute("BEGIN")
        rev, s = w.at(db)
        activity = [
            dict(revision=r, actor=a, reason=q, changed=json.loads(x))
            for r, a, q, x in db.execute(
                "SELECT rev,actor,reason,changes FROM history ORDER BY rev DESC LIMIT 12"
            )
        ]
    native = native_workspace(s)
    if native:
        from .native_graph import canvas
        from .assembly import outdated
        stale = outdated(s)
        elements, views = canvas({k:v for k,v in s["items"].items() if k not in stale} if stale else s["items"])
        _display_materials(s, elements)
        by_id = {e["id"]: e for e in elements}
        for binding in s["bindings"].values():
            for link in binding["links"]:
                if link.get("origin")=="schedule":
                    target=by_id.get(link["id"])
                    if target:
                        target.update(origin="schedule",externalId=link["externalId"])
                        if link.get("model"):
                            target["displayModel"]=link["model"]
                        if link.get("value"):
                            target["displayValue"]=link["value"]
                    continue
                if link.get("origin") == "project":
                    target = by_id.get(link["id"])
                    if target:
                        target.update(note=link["label"], externalId=link["externalId"],
                                      dimension=link["dimension"], origin="project")
                    continue
                if link.get("origin") == "layout_schedule":
                    design = s["bindings"].get(link["designSource"], {})
                    target = by_id.get(link["id"])
                    if design.get("sha256") != link["designHash"] or not target:
                        continue
                    fields = link["fields"]
                    if target["kind"] == "part" and target.get("definition"):
                        target["displayModel"] = fields["model"]
                        target["displayMaker"] = fields.get("manufacturer", "")
                    elif target["kind"] == "attribute" and target["name"] == fields.get("property"):
                        target["displayValue"] = fields["value"] + " " + fields["unit"]
                    continue
                if link.get("origin") != "layout" or not link.get("label"):
                    continue
                target = by_id.get(link["id"])
                if target and target["kind"] == "part" and link["role"] in ("Board", "NativeDesignMember",
                                                                           "Component", "Net", "Pad"):
                    target["note"] = link["label"]
                    target["layoutRole"] = link["role"]
                elif target and target["kind"] == "connection" and link["role"] == "Net":
                    target["note"] = link["label"]
                    target["layoutRole"] = "padOnNet"
        text = "\n".join("// " + k + "\n" + v for k, v in s.get("native", {}).items())
    else:
        elements, views, text = list(s["items"].values()), index(s["items"]), render(s["items"])
    return dict(
        revision=rev, native=native, elements=elements, projections=views,
        conversation=native and w.roots is None and not w.frozen,
        history=activity,
        issues=list(s["issues"].values()),
        editable=not (native or w.read_only),
        sources=[dict(id=k, count=row_count(v), ext=s["bindings"][k]["ext"],
                      sha=s["bindings"][k]["sha256"],schedules=s["bindings"][k].get("schedules",[])) for k, v in s["sources"].items()],
        modelBoards=model_board.catalog(s) if native and w.roots is None and not w.frozen else [],
        boardSources=[dict(doc=k, sha=b["sha256"]) for k, b in s["bindings"].items()
                      if w.roots is None and not w.frozen and b.get("snapshot") and b["ext"] in (".epro", ".epro2")],
        project=w.path.name,
        sysml=text,
    )


def start(w, *, library=None, exercise=None, assistant=None, trial=None, dialogue=False, entry=None, panels=False, agent=None):
    require(not agent or (dialogue and library and assistant),"agent.scope","hosted workbench required")
    default_workspace = w
    if library is not None:
        require(w is library.workspace(library.default) and w.read_only, "library.scope", "catalog workspace required")
    token = secrets.token_urlsafe(32)
    assets = {
        "/": ("text/html", "index.html"),
        "/procedure.js": ("text/javascript", "procedure.js"),
        "/assembly.js": ("text/javascript", "assembly.js"),
        "/trial.js": ("text/javascript", "trial.js"),
        "/assistant.js": ("text/javascript", "assistant.js"),
        "/authoring.js": ("text/javascript", "authoring.js"),
        "/overview.js": ("text/javascript", "overview.js"),
        "/navigation.js": ("text/javascript", "navigation.js"),
        "/app.js": ("text/javascript", "app.js"),
        "/issues.js": ("text/javascript", "issues.js"),
        "/wiring.js": ("text/javascript", "wiring.js"),
        "/alternatives.js": ("text/javascript", "alternatives.js"),
        "/versions.js": ("text/javascript", "versions.js"),
        "/library.js": ("text/javascript", "library.js"),
        "/board.js": ("text/javascript", "board.js"),
        "/style.css": ("text/css", "style.css"),
    }

    if dialogue:
        from .dialog.host import Hub
        if panels:
            entry = dict(entry or (trial.entry if trial else {}) or {}, atlas=True, generic=True)
        hub=Hub(w,library,assistant,trial,entry,agent=agent)
        assets={"/":("text/html","dialogue.html"),
                "/dialogue.js":("text/javascript","dialogue.js"),
                "/grids.js":("text/javascript","grids.js"),
                "/dialogue.css":("text/css","dialogue.css")}
        if panels:
            assets = {"/":("text/html","workbench.html"),"/workbench.css":("text/css","workbench.css")}
            assets["/load_cases.css"]=("text/css","load_cases.css")
            assets["/brand.svg"]=("image/svg+xml","brand.svg")
            for name in ("workbench","drawing","copper","panels","review","board_review","changes","flow","interfaces","load","load_cases","grids","viewport","coverage","layout_marks","layout_atlas","project_index"):
                assets["/"+name+".js"] = ("text/javascript",name+".js")

        assets["/handbook.js"]=("text/javascript","handbook.js")
        assets["/handbook.css"]=("text/css","handbook.css")
        assets["/placements.css"]=("text/css","placements.css")
        assets["/placements.js"]=("text/javascript","placements.js")
        assets["/net_chart.css"]=("text/css","net_chart.css")
        assets["/version_review.js"]=("text/javascript","version_review.js")
        assets["/version_review.css"]=("text/css","version_review.css")
        assets["/net_chart.js"]=("text/javascript","net_chart.js")
        assets["/segments.css"]=("text/css","segments.css")
        assets["/facet_view.js"]=("text/javascript","facet_view.js")
        assets["/rule_view.js"]=("text/javascript","rule_view.js")
        assets["/segments.js"]=("text/javascript","segments.js")
        assets["/renewal.css"]=("text/css","renewal.css")
        assets["/task_control.js"]=("text/javascript","task_control.js")

    assets["/system.css"]=("text/css","system.css")
    assets["/brand.svg"]=("image/svg+xml","brand.svg")
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, status, data, kind="application/json"):
            if not isinstance(data, bytes):
                data = packed(data).encode()
            self.send_response(status)
            for h, v in {
                "Content-Type": kind + "; charset=utf-8",
                "Content-Length": str(len(data)),
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; style-src 'self' 'unsafe-inline'",
            }.items():
                self.send_header(h, v)
            self.end_headers()
            try:
                self.wfile.write(data)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                # The browser can navigate away while a trace is in flight.
                return

        def do_GET(self):
            if self.headers.get("Host") != address or self.path not in assets:
                return self.reply(404, {})
            kind, file = assets[self.path]
            return self.reply(200, (STATIC / file).read_bytes(), kind)

        def do_POST(self):
            if (
                self.path != "/api"
                or self.headers.get("Host") != address
                or self.headers.get("Origin") != "http://" + address
                or not secrets.compare_digest(
                    self.headers.get("Authorization", "").encode(), ("Bearer " + token).encode()
                )
            ):
                self.close_connection = True
                self.reply(403, dict(error="denied"))
                # Closing with unread payload can reset a Windows loopback connection
                # before the client receives the denial. Never parse or dispatch it.
                try:
                    n = int(self.headers.get("Content-Length", 0))
                    if 0 < n <= 8192 and not self.headers.get("Transfer-Encoding"):
                        self.connection.settimeout(0.25)
                        self.rfile.read(n)
                except (ValueError, OSError):
                    pass
                return
            try:
                n = int(self.headers.get("Content-Length", 0))
                require(0 < n <= 8192, "body.size", n)
                args = json.loads(self.rfile.read(n))
                require(isinstance(args, dict), "body.invalid", "object expected")
                op = args["op"]
                if dialogue:
                    return self.reply(200,hub.request(args))
                w, key = default_workspace, None
                if library is not None:
                    key = self.headers.get("X-NRTS-Project")
                    if not key and op == "snapshot":
                        key = library.default
                    w = library.workspace(key)
                if library is not None and op in ("library_preview", "library_confirm", "library_search", "library_versions",
                                                      "library_progress", "library_cancel", "library_procedure","library_assemblies"):
                    data = library.request(key, op, {k: v for k, v in args.items() if k != "op"})
                elif op == "revision":
                    with w.db() as db:
                        data = dict(revision=db.execute("SELECT max(rev) FROM history").fetchone()[0])
                elif op == "snapshot":
                    data = snapshot(w)
                    if library is not None:
                        data['library'] = library.describe(key, w, data['revision'])
                    if trial and library:
                        data["trial"] = trial.describe(library, key)
                    if assistant and data["conversation"]:
                        from .model_planner import fixture
                        available=assistant.provider is not None and fixture(w.read(data["revision"])[1])
                        data["assistant"] = dict(local=True, model=bool(available), team=available=="edit")
                    if exercise is not None:
                        data["exercise"] = exercise.describe(w, data["revision"])
                elif op == "trial_record" and trial and library:
                    data = trial.record(w, library, key, {k: v for k, v in args.items() if k != "op"})
                elif op == "port_exercise" and exercise is not None:
                    data = exercise.ask(w, args)
                elif assistant and op in ("local_ask","control_work"):
                    data = assistant.dispatch(w,library,key,args,control_action=op=="control_work")
                elif op == "citation_record" and library:
                    from .agent_sources import citation
                    data = citation(library,key,w,args["base"],args["doc"],args["sha256"],args["index"])
                elif op in ("ask", "conversation", "cancel_question"):
                    from .investigations import browser
                    data = browser(w, op, args, reader=library.issue_reader(key) if library else None)
                elif op == "port_options" and library is not None:
                    from .wiring import options
                    base, state = w.read()
                    require(base == args["base"], "edit.conflict", base)
                    allowed = library.describe(key, w, base)
                    anchor = args["id"]
                    require(allowed["draft"] and isinstance(anchor, str) and
                            state["items"].get(anchor, {}).get("file") in allowed["wiring"],
                            "wire.file", "enabled draft required")
                    data = dict(revision=base, **options(state, anchor, args["name"], args["offset"]))
                elif op == "issue_groups" and library is not None:
                    from .issue_groups import Comparisons
                    require(set(args) == {"op", "base", "doc", "offset", "focus"}, "library.request", "groups")
                    groups = Comparisons(library.issue_reader(key), w, args["base"], args["doc"])
                    data = groups.page(args["offset"], args["focus"])
                elif op == "issue_page" and library is not None:
                    require(set(args) == {"op", "base", "doc", "offset"}, "library.request", "issue page")
                    data = library.issue_reader(key).page(w, args["base"], args["doc"], args["offset"])
                elif op == "issue_record" and library is not None:
                    require(set(args) == {"op", "base", "id", "issue"}, "library.request", "issue")
                    data = library.issue_reader(key).read(w, args["base"], args["id"], args["issue"])
                elif op == "dependency_page":
                    from .refresh import affected, page, pending
                    rev, current = w.read()
                    require(w.roots is None and not w.frozen and type(args["base"]) is int and args["base"] == rev,
                            "edit.conflict", rev)
                    doc = args.get("doc")
                    require(doc is None or (isinstance(doc, str) and doc in current["bindings"]), "library.source", doc)
                    affected_items = pending(current) if doc is None else affected(current, doc)
                    data = dict(revision=rev, **page(current, affected_items, args["offset"]))
                elif op == "model_facets":
                    from .views import view
                    data = view(w, args["base"])
                elif op == "study_interfaces":
                    from .feasibility import interfaces
                    data = interfaces(w, args["base"], args.get("offset", 0), library=library, key=key,
                                      connection=args.get("connection"),domain=args.get("domain"),
                                      endpoint=args.get("endpoint"))
                elif op == "study_interface_case":
                    from .feasibility import interface_case
                    require(set(args)=={"op","base","connection","domain","left","right","changes"},
                            "library.request","interface case")
                    data = interface_case(w,args["base"],args["connection"],args["domain"],args["left"],
                                          args["right"],args["changes"],library=library,key=key)
                elif op == "study_load_case":
                    from .feasibility import input_case
                    require(set(args)=={"op","base","changes"},"library.request","load case")
                    data = input_case(w,args["base"],args["changes"])
                elif op == "study_series_case":
                    from .feasibility import series_case
                    require(set(args)=={"op","base","start","end","phase","changes"},
                            "library.request","series case")
                    data = series_case(w,args["base"],args["start"],args["end"],args["phase"],args["changes"],
                                       library=library,key=key)
                elif op == "study_series":
                    from .feasibility import series
                    data = series(w, args["base"], args["start"], args["end"], args["phase"], library=library, key=key)
                elif op == "model_route":
                    from .routes import search, check_sources
                    data = search(w, args["base"], args["start"], args["end"], args["mode"],
                                  require_quotes=args.get("requireQuotes", False))
                    data = check_sources(w,library,key,data)
                elif op == "project_references" and library is not None:
                    from .correspondence import inspect
                    data = inspect(w, args["base"], args["id"], library=library, key=key,
                                   offset=args["offset"], limit=12)
                elif op == "model_memberships":
                    data = model_board.trace(w, args["base"], args["id"], args["offset"], 12)
                elif op == "model_board":
                    data = model_board.view(w, args["base"], args["doc"], args["sha"], args["member"])
                elif op == "board_record":
                    from .board_evidence import inspect
                    data = inspect(w, args["base"], args["design"], args["id"])
                elif op == "board_locate":
                    from .board_evidence import locate
                    data = locate(w, args["base"], args["id"])
                elif op in ("board_list", "board_view"):
                    from .board_view import boards, view
                    params = (w, args["base"], args["doc"], args["sha"])
                    data = boards(*params) if op == "board_list" else view(*params, args["member"])
                elif op == "trace":
                    data = w.trace(args["id"])
                elif op == "simulate":
                    from .state_machine import simulate
                    data = simulate(w, args["base"], args["machine"], args["events"],
                                    requirement=args.get("requirement"), bindings=args.get("bindings"),
                                    path_budget=args.get("path_budget", 0))
                elif op == "validate":
                    rev, s = w.read()
                    data = dict(revision=rev, summary=check_state(s))
                elif op == "connect":
                    left, right = args["left"], args["right"]
                    require(isinstance(left, str) and isinstance(right, str), "end.invalid", "IDs")
                    key = "wire_" + digest(packed(sorted([left, right])).encode())[:18]
                    fields = dict(kind="connection", name=args["name"], left=left, right=right)
                    data = w.patch(
                        args["base"],
                        [dict(op="create", id=key, fields=fields)],
                        "工作台连接端口",
                        preview=args.get("preview") is not False,
                        strict_base=True,
                    )
                    data["id"] = key
                elif op == "rename":
                    rev, s = w.read()
                    require(args["base"] == rev, "edit.conflict", rev)
                    data = w.patch(
                        rev,
                        [dict(op="update", id=args["id"], fields=dict(name=args["name"]))],
                        "工作台重命名",
                        preview=args.get("preview") is not False,
                        strict_base=True,
                    )
                elif op == "select":
                    with w.db(True) as db:
                        rev, s = w.at(db)
                        require(args["base"] == rev and args["id"] in s["items"], "selection.stale", rev)
                        db.execute(
                            "CREATE TABLE IF NOT EXISTS selection (id INTEGER PRIMARY KEY, rev INTEGER, target TEXT)"
                        )
                        db.execute("INSERT OR REPLACE INTO selection VALUES(1,?,?)", (rev, args["id"]))
                    data = dict(revision=rev)
                else:
                    raise Problem("unknown", op)
                return self.reply(200, data)
            except Problem as e:
                self.reply(409, dict(error=e.code, detail=e.details))
            except OSError:
                self.reply(409, dict(error="library.io" if library else "workspace.io"))
            except (ValueError, KeyError, TypeError):
                self.reply(400, dict(error="invalid request"))

    class WorkbenchServer(ThreadingHTTPServer):
        # A page switch can request the stylesheet and six scripts while the previous
        # view still has outstanding reads. Windows rejects bursts above the default five.
        request_queue_size = 64

        def server_close(self):
            super().server_close()
            if dialogue:
                hub.close()
            if assistant:
                assistant.close()

    server = WorkbenchServer(("127.0.0.1", 0), Handler)
    address = f"127.0.0.1:{server.server_port}"
    return server, f"http://{address}/#{token}"


def serve(w, open_window=False, *, library=None, agent=None, local=False):
    from . import agent_mode
    from .agent_jobs import Runner
    require(not (local and agent is not None), "agent.mode", "cannot combine local and online agents")
    if library is not None and agent is None and not local:
        agent = agent_mode.create()
    # The legacy editor has no project catalogue or hosted model tools.
    # Without an explicit local request it remains a viewer/editor only.
    runner = Runner() if library is not None or local else None
    server, url = start(w, library=library, assistant=runner, dialogue=library is not None,agent=agent,
                        panels=bool(library and getattr(library, "project_workbench", False)))
    print(url, flush=True)
    if open_window:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
