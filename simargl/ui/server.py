"""simargl web UI — Flask API + static pages (simargl/ui/webui, no build step).

Start:  simargl ui [--port 8099] [--store-dir .simargl] [--root FOLDER] [--bind 127.0.0.1]

A store is a .simargl folder with one sub-folder per index ("project": meta.json + vectors). The
dataset the indexes are built from — project.yaml, the ingest — is mokosh's (`mokosh ui`). Stores
are found under the folder the UI was started in, remembered in ~/.simargl/stores.json once
opened, and every request names its store (and index).

  GET  /api/stores                                     known stores with their indexes
  POST /api/stores/open    {path}                      open a store (a .simargl folder or its parent)
  POST /api/models         {}                          default model, local models, torch?, Ollama models
  POST /api/search         {store, project, query, mode, sort, top_n, top_k, top_m, ...}
  POST /api/rrf            {store, query, sources, top_n, top_k, k, sort, score_blend, coverage_penalty}
  POST /api/retrieve       {store, project, query, mode, top_n, ...}  text for an LLM's context
  POST /api/blackhole      {store, project, method, threshold, n_queries, top_k, list_only}
  POST /api/status         {store, project}            index stats
  POST /api/admin          {store, project, action: vacuum|units|files, ...}  -> {job}
  POST /api/pull           {model}                     pull an ollama:// model into Ollama -> {job}
  GET  /api/jobs/<id>                                  {status, log, error}
  GET  /api/tri/sources                                gamayun projects and svitovyd maps on this machine
  POST /api/triangulate    {store, project, gamayun, map, query, k}  the three tools on one task, fused
  GET  /api/download?store=&project=                   the index as a zip
  GET  /api/transfer, POST /api/transfer/import        the Export tab (transfer.py): indexes to download,
                                                       a zip of one into a store
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import threading
import traceback
import uuid
import zipfile
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

from flask import Flask, jsonify, request, send_file, send_from_directory

from . import transfer
from .netguard import Guard
from ..config import DEFAULT_MODEL, LEGACY_MODEL, MODELS, OLLAMA_BATCH, STORE_DIR

UI_DIR = Path(__file__).parent / "webui"
HOME = Path.home() / ".simargl"
REGISTRY = HOME / "stores.json"
SKIP = {".git", "node_modules", "venv", ".venv", "__pycache__", "build", "dist", "target", ".idea"}

_start = None
_jobs = {}


# ── stores ───────────────────────────────────────────────────────────────────

def _reachable(host: str) -> bool:
    """Ollama answers at host (its /api/tags), within 3 s."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"{host.rstrip('/')}/api/tags", timeout=3):
            return True
    except Exception:
        return False


def _registry() -> list:
    try:
        return [p for p in json.loads(REGISTRY.read_text(encoding="utf-8")) if isinstance(p, str)]
    except (OSError, ValueError):
        return []


def _remember(store: str):
    p = os.path.abspath(store)
    same = lambda x: os.path.normcase(os.path.abspath(x)) == os.path.normcase(p)   # c:\ = C:\ on Windows
    rest = [x for x in _registry() if not same(x)]
    HOME.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps([p] + rest[:49], indent=1), encoding="utf-8")


def _is_store(path) -> bool:
    p = Path(path)
    if not p.is_dir():
        return False
    return (p / "project.yaml").is_file() or any((d / "meta.json").is_file() for d in p.iterdir() if d.is_dir())


def _discover(start, max_depth=4) -> list:
    out = []
    if not start or not os.path.isdir(start):
        return out
    base = len(Path(start).parts)
    for dirpath, dirnames, _ in os.walk(start):
        if len(Path(dirpath).parts) - base >= max_depth:
            dirnames[:] = []
        if os.path.basename(dirpath) == STORE_DIR:
            if _is_store(dirpath):
                out.append(dirpath)
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d == STORE_DIR or (d not in SKIP and not d.startswith("."))]
    return out


def _indexes(store) -> list:
    out = []
    for d in sorted(Path(store).iterdir()):
        meta = d / "meta.json"
        if d.is_dir() and meta.is_file():
            try:
                m = json.loads(meta.read_text(encoding="utf-8"))
            except ValueError:
                m = {}
            out.append({"project": d.name, "model_key": m.get("model_key", LEGACY_MODEL), "dim": m.get("dim"),
                        "indexed_at": m.get("indexed_at", ""), "unit_mode": m.get("unit_mode", ""),
                        "files": (d / "files.int8").is_file(), "units": (d / "units.int8").is_file()})
    return out


def _describe(store):
    p = os.path.abspath(store)
    return {"store": p, "root": os.path.dirname(p), "name": os.path.basename(os.path.dirname(p)),
            "has_yaml": os.path.isfile(os.path.join(p, "project.yaml")), "indexes": _indexes(p)}


def _store_arg(b) -> str:
    s = (b.get("store") or "").strip()
    if not s:
        raise ValueError("choose a store first")
    if not _is_store(s):
        raise FileNotFoundError(f"not a simargl store: {s}")
    return os.path.abspath(s)


def _project_arg(store, b) -> str:
    pid = (b.get("project") or "").strip()
    if not pid or "/" in pid or "\\" in pid or pid.startswith("."):
        raise ValueError("choose an index first")
    if not (Path(store) / pid / "meta.json").is_file():
        raise FileNotFoundError(f"no index '{pid}' in {store}")
    return pid


def _num(b, key, default, cast=int, lo=None, hi=None):
    try:
        v = cast(b.get(key, default))
    except (TypeError, ValueError):
        v = default
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


# ── jobs ─────────────────────────────────────────────────────────────────────

def _start_job(fn):
    jid = uuid.uuid4().hex[:12]
    job = {"status": "running", "log": [], "error": ""}
    _jobs[jid] = job

    def run():
        try:
            fn(job)
            if job["status"] == "running":
                job["status"] = "done"
        except Exception as e:
            job["status"] = "error"
            job["error"] = f"{type(e).__name__}: {e}"
            job["log"].append(traceback.format_exc())

    threading.Thread(target=run, daemon=True).start()
    return jid


def _cli_job(args, cwd):
    """Run the simargl CLI as a child process and stream its output into the job's log."""
    cmd = [sys.executable, "-c", "from simargl.ui.cli import main; main()", *args]

    def run(job):
        job["log"].append("$ simargl " + " ".join(args))
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", env=env)
        for line in proc.stdout:
            # tqdm redraws with \r: keep the last state of a line only
            line = line.rstrip("\n").split("\r")[-1]
            if line.strip():
                job["log"].append(line)
                del job["log"][:-400]
        proc.wait()
        if proc.returncode != 0:
            job["status"] = "error"
            job["error"] = f"exit code {proc.returncode}"
    return _start_job(run)


# ── triangulation: simargl (meaning), gamayun (statistics), svitovyd (structure) ──
# The fusion lives in magura; simargl/triangulate.py is the adapter this page calls.

from ..triangulate import triangulate as _triangulate


def _gamayun_projects():
    try:
        from gamayun import store as gstore
    except ImportError:
        return []
    out = []
    for p in gstore.list_projects(start=_start):
        src = p.get("source") or {}
        if (Path(p["dir"]) / "triples.txt").is_file():
            out.append({"project": p["project"], "dir": p["dir"], "repo": src.get("repo") or src.get("files") or p.get("root") or "",
                        "kind": "files" if src.get("files") else "tasks"})
    return out


def _svitovyd_maps():
    try:
        from svitovyd import server as sserver
    except ImportError:
        return []
    seen, out = set(), []
    for m in sserver._read_registry() + sserver._discover(_start):
        a = os.path.abspath(m)
        if a not in seen and os.path.isfile(a):
            seen.add(a)
            d = sserver._describe(a)
            out.append({"map": d["map"], "root": d["root"], "name": d["name"]})
    return out


# ── app ──────────────────────────────────────────────────────────────────────

def create_app():
    app = Flask(__name__, static_folder=None)
    Guard("simargl", lambda: HOME).install(app)     # password + network warning

    @app.errorhandler(ValueError)
    @app.errorhandler(FileNotFoundError)
    @app.errorhandler(RuntimeError)
    def _bad(e):
        return jsonify({"error": str(e)}), 400

    @app.get("/")
    def index():
        return send_from_directory(UI_DIR, "index.html")

    @app.get("/ui/<path:name>")
    def ui(name):
        return send_from_directory(UI_DIR, name)

    @app.get("/api/stores")
    def stores():
        seen, out = set(), []
        for p in _registry() + _discover(_start):
            a = os.path.abspath(p)
            if a not in seen and _is_store(a):
                seen.add(a)
                out.append(_describe(a))
        return jsonify({"stores": out, "start": str(_start or "")})

    @app.post("/api/stores/open")
    def open_store():
        b = request.get_json(silent=True) or {}
        p = (b.get("path") or "").strip().strip('"')
        if os.path.isdir(os.path.join(p, STORE_DIR)):
            p = os.path.join(p, STORE_DIR)
        if not _is_store(p):
            raise ValueError(f"not a simargl store (a {STORE_DIR} folder with project.yaml or an index): {p}")
        _remember(p)
        return jsonify(_describe(p))

    @app.post("/api/models")
    def models():
        from ..embedder import (default_model, normalize_host, ollama_models, resolve_host, split_ollama_key,
                                torch_available)
        b = request.get_json(silent=True) or {}
        configured = resolve_host()                   # Settings, else this machine (127.0.0.1)
        hosts = {configured}
        for s in _registry() + _discover(_start):
            if _is_store(s):
                for ix in _indexes(s):
                    if str(ix["model_key"]).startswith("ollama://"):
                        h = split_ollama_key(ix["model_key"])[1]
                        if h:
                            hosts.add(h)
        extra = normalize_host(b.get("host") or "")
        if extra:
            hosts.add(extra)
        ollama = [{"host": h, "models": ollama_models(h)} for h in sorted(hosts)]
        return jsonify({"default": default_model(), "legacy": LEGACY_MODEL, "local": list(MODELS),
                        "torch": torch_available(), "ollama": ollama, "ollama_batch": OLLAMA_BATCH,
                        "configured": configured})

    @app.route("/api/settings", methods=["GET", "POST"])
    def settings():
        """simargl's own settings (~/.simargl/config.json): the Ollama address ("ollama_host"; empty =
        this machine) and the model of new indexes ("model"; empty = the built-in default)."""
        from ..embedder import (DEFAULT_HOST, default_model, ollama_models, resolve_host, save_settings,
                                settings_host, settings_model)
        if request.method == "POST":
            b = request.get_json(silent=True) or {}
            save_settings(ollama_host=str(b.get("ollama_host") or ""), model=str(b.get("model") or ""))
        h = resolve_host()
        found = ollama_models(h)
        m = default_model()
        name = m[len("ollama://"):].rsplit("@", 1)[0] if m.startswith("ollama://") else ""
        return jsonify({"ollama_host": settings_host(), "host_used": h, "default_host": DEFAULT_HOST,
                        "model": settings_model(), "model_used": m, "default_model": DEFAULT_MODEL,
                        "models": found, "reachable": bool(found) or _reachable(h),
                        "model_found": (not name) or any(x == name or x == name + ":latest" for x in found)})

    @app.post("/api/search")
    def search():
        from ..searcher import search as do_search
        b = request.get_json(silent=True) or {}
        store = _store_arg(b)
        pid = _project_arg(store, b)
        q = (b.get("query") or "").strip()
        if not q:
            raise ValueError("type a task: a title and a description")
        res = do_search(q, mode=b.get("mode") or "task", sort=b.get("sort") or "rank",
                        top_n=_num(b, "top_n", 10, lo=1, hi=200), top_k=_num(b, "top_k", 10, lo=1, hi=200),
                        top_m=_num(b, "top_m", 5, lo=1, hi=100), include_diff=bool(b.get("include_diff")),
                        exclude_blackholes=bool(b.get("exclude_blackholes")),
                        coverage_penalty=_num(b, "coverage_penalty", 0.0, float, 0.0, 1.0),
                        score_blend=_num(b, "score_blend", 1.0, float, 0.0, 1.0),
                        refine_top_k=_num(b, "refine_top_k", 10, lo=1, hi=200),
                        refine_top_m=_num(b, "refine_top_m", 8, lo=1, hi=100),
                        project_id=pid, store_dir=store)
        return jsonify(res)

    @app.post("/api/rrf")
    def rrf():
        from ..searcher import rrf_search
        b = request.get_json(silent=True) or {}
        store = _store_arg(b)
        q = (b.get("query") or "").strip()
        if not q:
            raise ValueError("type a task: a title and a description")
        sources = (b.get("sources") or "").strip()
        if not sources:
            raise ValueError("choose at least one source (mode:index)")
        return jsonify(rrf_search(q, sources=sources, top_n=_num(b, "top_n", 10, lo=1, hi=200),
                                  top_k=_num(b, "top_k", 10, lo=1, hi=200), k=_num(b, "k", 60, lo=1, hi=1000),
                                  sort=b.get("sort") or "freq", score_blend=_num(b, "score_blend", 1.0, float, 0.0, 1.0),
                                  coverage_penalty=_num(b, "coverage_penalty", 0.0, float, 0.0, 1.0), store_dir=store))

    @app.post("/api/retrieve")
    def retrieve():
        from ..searcher import retrieve as do_retrieve
        b = request.get_json(silent=True) or {}
        store = _store_arg(b)
        pid = _project_arg(store, b)
        q = (b.get("query") or "").strip()
        if not q:
            raise ValueError("type a task: a title and a description")
        src = (b.get("source_dir") or "").strip() or None
        text = do_retrieve(q, mode=b.get("mode") or "file", top_n=_num(b, "top_n", 5, lo=1, hi=50),
                           exclude_blackholes=bool(b.get("exclude_blackholes")),
                           coverage_penalty=_num(b, "coverage_penalty", 0.0, float, 0.0, 1.0),
                           score_blend=_num(b, "score_blend", 1.0, float, 0.0, 1.0),
                           project_id=pid, store_dir=store, source_dir=src)
        return jsonify({"text": text or ""})

    @app.post("/api/blackhole")
    def blackhole():
        from ..backends import make_backend
        b = request.get_json(silent=True) or {}
        store = _store_arg(b)
        pid = _project_arg(store, b)
        backend = make_backend("numpy", store_dir=store, project_id=pid)
        if b.get("list_only"):
            return jsonify({"paths": sorted(backend.blackhole_paths())})
        meta = backend.load_meta()
        method = b.get("method") or "centroid"
        thr = _num(b, "threshold", 0.85, float, 0.0, 1.0)
        if method == "coverage_float":
            r = backend.compute_file_coverage(meta["dim"], n_queries=_num(b, "n_queries", 200, lo=10, hi=5000),
                                              top_k=_num(b, "top_k", 10, lo=1, hi=200))
        elif method == "coverage":
            r = backend.compute_blackholes_coverage(meta["dim"], n_queries=_num(b, "n_queries", 200, lo=10, hi=5000),
                                                    threshold=thr, top_k=_num(b, "top_k", 10, lo=1, hi=200))
        else:
            r = backend.compute_blackholes(meta["dim"], threshold=thr)
        r["method"] = method
        r["paths"] = sorted(backend.blackhole_paths())
        return jsonify(r)

    @app.post("/api/status")
    def status():
        from ..backends import make_backend
        b = request.get_json(silent=True) or {}
        store = _store_arg(b)
        out = {"store": store}
        pid = (b.get("project") or "").strip()
        if pid:
            pid = _project_arg(store, b)
            out["stats"] = make_backend("numpy", store_dir=store, project_id=pid).stats()
            out["meta"] = json.loads((Path(store) / pid / "meta.json").read_text(encoding="utf-8"))
        return jsonify(out)

    @app.post("/api/admin")
    def admin():
        b = request.get_json(silent=True) or {}
        store = _store_arg(b)
        cwd = os.path.dirname(store)
        action = b.get("action")
        pid = (b.get("project") or "").strip()
        if not pid or "/" in pid or "\\" in pid or pid.startswith("."):
            raise ValueError("name the index (letters, digits, - and _)")
        model = (b.get("model") or "").strip()
        if action == "vacuum":
            _project_arg(store, b)
            return jsonify({"job": _cli_job(["vacuum", "--project", pid, "--store-dir", store], cwd)})
        if action == "units":
            db = (b.get("db") or "").strip()
            if not db:
                meta = Path(store) / pid / "meta.json"
                if meta.is_file():
                    db = json.loads(meta.read_text(encoding="utf-8")).get("db_path", "")
            if not db:
                # the database mokosh gathered: <project>/.mokosh/<name>/project.yaml (the only one of the
                # folder), or an older .simargl/project.yaml
                import yaml
                from mokosh import layout
                found = layout.stores_in(cwd)
                if len(found) > 1:
                    raise ValueError(f"{len(found)} mokosh datasets in {cwd} "
                                     f"({', '.join(os.path.basename(s) for s in found)}) — give the database")
                for st in found or ([store] if os.path.isfile(os.path.join(store, "project.yaml")) else []):
                    cfg = yaml.safe_load(Path(st, "project.yaml").read_text(encoding="utf-8")) or {}
                    rel = (cfg.get("project") or {}).get("db", layout.DB_FILE)
                    db = layout.abs_path(st, rel) if layout.is_store(st) else os.path.join(cwd, rel)
                    break
            if not db:
                raise ValueError("give the task database (units.db) — mokosh gathers it: mokosh ui")
            args = ["index", "units", db, "--project", pid, "--store-dir", store]
            if b.get("mode") in ("tasks", "commits"):
                args += ["--mode", b["mode"]]
            if model:
                args += ["--model", model]
            return jsonify({"job": _cli_job(args, cwd)})
        if action == "files":
            src = (b.get("source") or "").strip()
            if not src or not os.path.isdir(src):
                raise ValueError("give the folder to index (the source code)")
            args = ["index", "files", src, "--project", pid, "--store-dir", store,
                    "--chunk-size", str(_num(b, "chunk_size", 400, lo=50, hi=4000))]
            if model:
                args += ["--model", model]
            if b.get("full"):
                args.append("--full")
            return jsonify({"job": _cli_job(args, cwd)})
        raise ValueError("unknown action")

    @app.post("/api/pull")
    def pull():
        from ..embedder import ollama_pull
        b = request.get_json(silent=True) or {}
        key = (b.get("model") or "").strip()
        if not key.startswith("ollama://"):
            raise ValueError("only ollama:// models are pulled here; local models download on first use")

        def run(job):
            ollama_pull(key, log=lambda s: (job["log"].append(str(s)), job["log"].__delitem__(slice(None, -200))))
        return jsonify({"job": _start_job(run)})

    @app.get("/api/tri/sources")
    def tri_sources():
        return jsonify({"gamayun": _gamayun_projects(), "svitovyd": _svitovyd_maps()})

    @app.post("/api/triangulate")
    def triangulate():
        b = request.get_json(silent=True) or {}
        store = project = None
        errors = {}
        if b.get("store") and b.get("project"):
            try:
                store = _store_arg(b)
                project = _project_arg(store, b)
            except Exception as e:                      # the other tools still answer
                errors["simargl"] = str(e)
                store = project = None
        return jsonify(_triangulate(b.get("query"), store=store, project=project, errors=errors,
                                    gamayun=b.get("gamayun"), map_path=b.get("map"),
                                    k=_num(b, "k", 50, lo=5, hi=200), mode=b.get("mode") or "task",
                                    sort=b.get("sort") or "freq", top_k=_num(b, "top_k", 10, lo=1, hi=200)))

    @app.get("/api/jobs/<jid>")
    def job(jid):
        j = _jobs.get(jid)
        if not j:
            raise ValueError("unknown job")
        return jsonify(j)

    @app.get("/api/download")
    def download():
        store = _store_arg({"store": request.args.get("store", "")})
        pid = _project_arg(store, {"project": request.args.get("project", "")})
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted((Path(store) / pid).iterdir()):
                if not f.is_file():
                    continue
                if f.name == "meta.json":
                    meta = json.loads(f.read_text(encoding="utf-8"))
                    if "db_path" in meta:
                        meta["db_path"] = Path(meta["db_path"]).name     # no local paths in a shared index
                    zf.writestr(f"{pid}/meta.json", json.dumps(meta, indent=2))
                else:
                    zf.write(f, arcname=f"{pid}/{f.name}")
        buf.seek(0)
        return send_file(buf, as_attachment=True, download_name=f"{pid}.zip", mimetype="application/zip")

    # ── Export tab ──────────────────────────────────────────────────────────
    def _known_stores():
        seen, out = set(), []
        for p in _registry() + _discover(_start):
            a = os.path.abspath(p)
            if a not in seen and _is_store(a):
                seen.add(a)
                out.append(a)
        return out

    def _import_targets():
        """Stores an import may write into: those under the start folder or already registered,
        and a new .simargl in the start folder."""
        out = [s for s in _known_stores() if s in {os.path.abspath(r) for r in _registry()}
               or _under_start(s)]
        new = os.path.join(_start, STORE_DIR) if _start else None
        if new and os.path.abspath(new) not in out:
            out.append(os.path.abspath(new))
        return out

    def _under_start(p):
        try:
            transfer.inside(_start, p)
            return True
        except (transfer.TransferError, TypeError):
            return False

    def _transfer_list():
        items = []
        for st in _known_stores():
            d = _describe(st)
            for ix in d["indexes"]:
                what = "+".join(w for w, ok in (("tasks", ix["units"]), ("files", ix["files"])) if ok)
                items.append({"label": f"{d['name']} / {ix['project']}",
                              "detail": f"{ix['model_key']} · {what or '—'} · {ix['indexed_at'][:16]} · {st}",
                              "url": f"/api/download?store={quote(st)}&project={quote(ix['project'])}"})
        targets = [{"value": t, "label": t + ("" if os.path.isdir(t) else "  (new)")} for t in _import_targets()]
        return {"items": items, "targets": targets}

    def _transfer_import(data, filename, target, name):
        top = transfer.top_folder(data)
        if not top:
            raise ValueError("the zip should hold one index folder (as Export makes it)")
        name = transfer.safe_name(name or top, "index name")
        targets = _import_targets()
        store = os.path.abspath(target) if target else (targets[0] if targets else "")
        if store not in targets:
            raise ValueError(f"not a store this page may write into: {target}")
        dest = transfer.unpack(data, os.path.join(store, name), strip_top=top, require=("meta.json",))
        _remember(store)
        return {"path": str(dest), "store": store, "project": name}

    transfer.install(app, "simargl", _transfer_list, _transfer_import)
    return app


def serve(host=None, port=8099, store_dir=STORE_DIR, start=None):
    """host: --bind; None = "bind" in ~/.simargl/config.json, else 127.0.0.1."""
    global _start
    host = Guard("simargl", lambda: HOME).bind(host)
    _start = os.path.abspath(start or os.getcwd())
    if store_dir and _is_store(store_dir):
        _remember(store_dir)
    from waitress import serve as waitress_serve
    print(f"simargl UI: http://{'127.0.0.1' if host in ('0.0.0.0', '') else host}:{port}/")
    app = create_app()
    app.config["NETGUARD_BIND"] = host
    Guard("simargl", lambda: HOME).startup_note(host, port)
    waitress_serve(app, host=host, port=port, threads=8)
