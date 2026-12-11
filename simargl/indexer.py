"""Indexer: index_files() and index_units() with auto-detect.

Incremental indexing:
  - Skips files whose mtime <= indexed_at (unchanged)
  - Re-embeds modified files (marks old chunks deleted, appends new)
  - Marks deleted files (in index but missing on disk) as deleted
  - Use simargl vacuum to compact the int8 file after many incremental runs

One model per index (index_model): a new index is built with the model asked for, else Settings'
"model", else config.DEFAULT_MODEL; an index that exists is updated with ITS OWN model (meta.json
"model_key") whatever Settings says now - a search embeds the query with that same model, so the
vectors and the query always come from one place. Asking an existing index for another model is
refused (the vectors are appended: two models would mix, silently when their sizes match).
"""
from __future__ import annotations

import datetime
import sys
import time
import sqlite3
from pathlib import Path

from tqdm import tqdm

from . import schema
from .config import LEGACY_MODEL, STORE_DIR
from .embedder import default_model, get_embedder, split_ollama_key
from .backends import make_backend
from .utils import preprocess_text, combine_fields, norm_path, module_from_path, chunk_text

SKIP_DIRS = {
    ".git", ".svn", "__pycache__", "node_modules", ".tox", ".venv", "venv",
    ".idea", ".vscode", "dist", "build", "target",
}
TEXT_EXTENSIONS = {
    ".py", ".java", ".kt", ".js", ".ts", ".jsx", ".tsx", ".go", ".rs",
    ".cpp", ".c", ".h", ".cs", ".rb", ".php", ".scala", ".swift",
    ".sql", ".yaml", ".yml", ".json", ".toml", ".ini", ".cfg",
    ".md", ".txt", ".xml", ".html", ".css",
    ".adoc", ".asciidoc", ".rst", ".org",
}
KNOWN_NAMES = {
    "Gemfile", "Rakefile", "Makefile", "Dockerfile",
    "Procfile", "Vagrantfile", "Brewfile", "Justfile",
    "Capfile", "Guardfile",
}


class IndexModelError(RuntimeError):
    """An existing index asked to take vectors of another model."""


def same_model(a: str, b: str) -> bool:
    """Two model keys name one model: an Ollama key's own host does not matter
    ('ollama://granite-embedding:30m@panteon.local' = 'ollama://granite-embedding:30m')."""
    if a.startswith("ollama://") and b.startswith("ollama://"):
        return split_ollama_key(a)[0] == split_ollama_key(b)[0]
    return a == b


def _has_vectors(backend) -> bool:
    path = getattr(backend, "_path", None)
    if path is None:                    # another backend: a meta.json means an index
        return True
    return path("files.int8").exists() or path("units.int8").exists()


def index_model(backend, requested: str | None = None, where: str = "") -> str:
    """The model to build / update this index with (see the module's docstring)."""
    try:
        meta = backend.load_meta()
    except FileNotFoundError:
        meta = None
    if not meta or not _has_vectors(backend):
        return requested or default_model()
    current = meta.get("model_key") or LEGACY_MODEL
    if not requested or same_model(requested, current):
        return current
    raise IndexModelError(
        f"the index {where or ''} was built with {current}: it is updated and searched with that model "
        f"only. To use {requested}: build a new index (another --project), or remove this index's "
        f"folder and index again.")


def index_files(
    path: str,
    model_key: str | None = None,
    project_id: str = "default",
    store_dir: str = STORE_DIR,
    chunk_size: int = 400,
    full: bool = False,
    backend_type: str = "numpy",
    db_url: str | None = None,
) -> dict:
    """Walk path, chunk text files, embed, store in numpy backend.

    Incremental by default: skips files unchanged since last index (mtime check).
    Pass full=True to re-embed everything regardless of mtime.

    model_key: None = the index's own model, or Settings' for a new index (index_model).
    Returns: {files_new, files_modified, files_deleted, chunks_added, model}
    """
    backend = make_backend(backend_type, store_dir=store_dir,
                           project_id=project_id, db_url=db_url)
    model_key = index_model(backend, model_key, f"{store_dir}/{project_id}")
    embedder = get_embedder(model_key)

    # load previous indexed_at timestamp (unix) — 0 means index everything
    prev_ts: float = 0.0
    if not full:
        try:
            meta = backend.load_meta()
            prev_ts = float(meta.get("indexed_at_ts", 0))
            # If files.db was deleted manually, reset timestamp so all files
            # are re-indexed — otherwise mtime check skips everything and
            # files.db is never recreated.
            if not backend._path("files.db").exists():
                prev_ts = 0.0
        except FileNotFoundError:
            pass

    root = Path(path)
    texts: list[str] = []
    rel_paths: list[str] = []
    chunk_ns: list[int] = []

    files_new = 0
    files_modified = 0
    chunks_added = 0
    disk_paths: set[str] = set()
    modified_paths: list[str] = []

    # collect candidate files first so tqdm can show total
    candidates = []
    store_root = (Path(store_dir) / project_id).resolve() if store_dir else None
    for fpath in root.rglob("*"):
        parts = fpath.relative_to(root).parts
        if any(p.startswith(".") or p in SKIP_DIRS for p in parts):
            continue
        # the index's own files (meta.json, ...) when the store lies inside the indexed folder
        if store_root and store_root in fpath.resolve().parents:
            continue
        if fpath.is_file() and (
            fpath.suffix.lower() in TEXT_EXTENSIONS or fpath.name in KNOWN_NAMES
        ):
            candidates.append(fpath)

    indexed = backend.indexed_paths()

    with tqdm(candidates, desc="Scanning files", unit="file") as bar:
        for fpath in bar:
            rel = norm_path(str(fpath.relative_to(root)))
            disk_paths.add(rel)

            mtime = fpath.stat().st_mtime
            if mtime <= prev_ts:
                continue

            try:
                content = fpath.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            if not content.strip():
                continue

            bar.set_postfix_str(rel[-40:])

            if rel in indexed:
                files_modified += 1
                modified_paths.append(rel)
            else:
                files_new += 1

            chunks = chunk_text(content, chunk_size=chunk_size)
            for i, chunk in enumerate(chunks):
                texts.append(chunk)
                rel_paths.append(rel)
                chunk_ns.append(i)

            if len(texts) >= embedder.index_flush_size:
                if modified_paths:
                    backend.mark_deleted(modified_paths)
                    modified_paths = []
                vecs = embedder.encode(texts)
                backend.write_files(rel_paths, chunk_ns, vecs, embedder.dim)
                chunks_added += len(texts)
                texts, rel_paths, chunk_ns = [], [], []

    # flush remainder
    if texts:
        if modified_paths:
            backend.mark_deleted(modified_paths)
        vecs = embedder.encode(texts)
        backend.write_files(rel_paths, chunk_ns, vecs, embedder.dim)
        chunks_added += len(texts)

    # detect deleted files (in index, not on disk)
    indexed_now = backend.indexed_paths()
    gone = [p for p in indexed_now if p not in disk_paths]
    files_deleted = 0
    if gone:
        files_deleted = len(gone)
        backend.mark_deleted(gone)

    now_ts = time.time()
    meta = {
        "model_key": model_key,
        "dim": embedder.dim,
        "chunk_size": chunk_size,
        "indexed_at": datetime.datetime.utcnow().isoformat(),
        "indexed_at_ts": now_ts,
    }
    try:
        existing = backend.load_meta()
        existing.update(meta)
        meta = existing
    except FileNotFoundError:
        pass
    backend.save_meta(meta)

    return {
        "files_new": files_new,
        "files_modified": files_modified,
        "files_deleted": files_deleted,
        "chunks_added": chunks_added,
        "model": model_key,
    }


def index_units(
    db_path: str,
    model_key: str | None = None,
    project_id: str = "default",
    store_dir: str = STORE_DIR,
    mode: str = "auto",
    last: int | None = None,
    backend_type: str = "numpy",
    db_url: str | None = None,
) -> dict:
    """Index semantic units (tasks or commits) from SQLite.

    mode="auto"    → detect by TASK_NAME coverage in the COMMIT table
    mode="tasks"   → TASK.TITLE + TASK.DESCRIPTION
    mode="commits" → COMMIT.MESSAGE grouped by SHA
    Table names are resolved per file (TASK/TASKS, COMMIT/COMMITS) — see schema.py.
    last=N         → use only the N most recent tasks/commits (by commit date)
    model_key: None = the index's own model, or Settings' for a new index (index_model).
    """
    backend = make_backend(backend_type, store_dir=store_dir,
                           project_id=project_id, db_url=db_url)
    model_key = index_model(backend, model_key, f"{store_dir}/{project_id}")
    embedder = get_embedder(model_key)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    task_t, commit_t = schema.tables(conn)

    # auto-detect mode
    if mode == "auto":
        total = conn.execute(f"SELECT COUNT(*) FROM {commit_t}").fetchone()[0]
        if total == 0:
            mode = "tasks"
        else:
            named = conn.execute(
                f"SELECT COUNT(*) FROM {commit_t} WHERE TASK_NAME IS NOT NULL AND TASK_NAME != ''"
            ).fetchone()[0]
            mode = "tasks" if (named / total) > 0.5 else "commits"

    unit_ids: list[str] = []
    unit_types: list[str] = []
    previews: list[str] = []
    texts: list[str] = []
    unit_file_rows: list[tuple] = []

    # SQL fragment that selects the N most-recent task names / SHAs
    _RECENT_TASKS_SQL = (
        f"SELECT TASK_NAME FROM {commit_t} WHERE TASK_NAME IS NOT NULL "
        "GROUP BY TASK_NAME ORDER BY MAX(CMT_DATE) DESC LIMIT ?"
    )
    _RECENT_SHA_SQL = (
        f"SELECT SHA FROM {commit_t} WHERE SHA IS NOT NULL "
        "GROUP BY SHA ORDER BY MAX(CMT_DATE) DESC LIMIT ?"
    )

    empty = 0                                   # units with no text: a task without title and description
    if mode == "tasks":
        if last:
            tasks = conn.execute(
                f"SELECT NAME, TITLE, DESCRIPTION FROM {task_t} "
                f"WHERE NAME IN ({_RECENT_TASKS_SQL})",
                (last,),
            ).fetchall()
        else:
            tasks = conn.execute(
                f"SELECT NAME, TITLE, DESCRIPTION FROM {task_t}"
            ).fetchall()

        for task in tqdm(tasks, desc="Reading tasks", unit="task"):
            name = task["NAME"]
            text = combine_fields(dict(task), ["TITLE", "DESCRIPTION"])
            if not (preprocess_text(task["TITLE"]) or preprocess_text(task["DESCRIPTION"])):
                empty += 1
            unit_ids.append(name)
            unit_types.append("task")
            previews.append(text[:120])
            texts.append(text)

        if last:
            rows = conn.execute(
                f"SELECT TASK_NAME, PATH, SHA FROM {commit_t} "
                f"WHERE TASK_NAME IS NOT NULL "
                f"AND TASK_NAME IN ({_RECENT_TASKS_SQL})",
                (last,),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT TASK_NAME, PATH, SHA FROM {commit_t} WHERE TASK_NAME IS NOT NULL"
            ).fetchall()
        for r in rows:
            fp = norm_path(r["PATH"])
            unit_file_rows.append((r["TASK_NAME"], fp, module_from_path(fp),
                                   r["SHA"] or "", db_path))

    else:  # commits
        if last:
            rows = conn.execute(
                f"SELECT SHA, MESSAGE, PATH FROM {commit_t} "
                f"WHERE SHA IS NOT NULL AND SHA IN ({_RECENT_SHA_SQL}) "
                f"GROUP BY SHA",
                (last,),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT SHA, MESSAGE, PATH FROM {commit_t} WHERE SHA IS NOT NULL GROUP BY SHA"
            ).fetchall()

        seen_sha: set[str] = set()
        for r in rows:
            sha = r["SHA"]
            if sha in seen_sha:
                continue
            seen_sha.add(sha)
            text = preprocess_text(r["MESSAGE"])
            if not text:
                empty += 1
            unit_ids.append(sha)
            unit_types.append("commit")
            previews.append(text[:120])
            texts.append(text)

        if last:
            all_rows = conn.execute(
                f"SELECT SHA, PATH FROM {commit_t} "
                f"WHERE SHA IS NOT NULL AND SHA IN ({_RECENT_SHA_SQL})",
                (last,),
            ).fetchall()
        else:
            all_rows = conn.execute(
                f"SELECT SHA, PATH FROM {commit_t} WHERE SHA IS NOT NULL"
            ).fetchall()
        for r in all_rows:
            fp = norm_path(r["PATH"])
            unit_file_rows.append((r["SHA"], fp, module_from_path(fp), r["SHA"], db_path))

    conn.close()

    if texts and empty:
        warn_empty(empty, len(texts), mode)

    if texts:
        vecs = embedder.encode(texts)
        # the units are read whole from the database (or its last N): they replace the index's units -
        # appending doubled every task on each re-index. Cleared only now, after the embedding: a
        # failed run leaves the old units in place.
        backend.clear_units()
        backend.write_units(unit_ids, unit_types, previews, vecs, embedder.dim)
        backend.write_unit_files(unit_file_rows)

    meta = {
        "model_key": model_key,
        "dim": embedder.dim,
        "unit_mode": mode,
        "unit_last": last,
        "db_path": db_path,
        "indexed_at": datetime.datetime.utcnow().isoformat(),
    }
    try:
        existing = backend.load_meta()
        existing.update(meta)
        meta = existing
    except FileNotFoundError:
        pass
    backend.save_meta(meta)

    return {"units_indexed": len(texts), "mode_used": mode, "last": last, "empty_units": empty,
            "model": model_key}


EMPTY_SHARE = 0.2   # above this share of empty units the index is likely useless


def warn_empty(empty: int, total: int, mode: str) -> None:
    """Say on stderr how many units have no text: they are all embedded as the same word, every
    query gives them the same score — an index of only such units finds nothing (it happened:
    sqlfluff, 4346 of 4346, built before the tasks' texts were in the database)."""
    what = "tasks without title and description" if mode == "tasks" else "commits without a message"
    msg = f"[simargl] WARNING {empty} of {total} units have no text ({what})"
    if empty == total:
        msg += " - ALL of them: this index will find nothing; check the database (mokosh status / mokosh ingest)"
    elif empty / total > EMPTY_SHARE:
        msg += f" - {100 * empty // total}%: the search will be poor; check the database (mokosh status)"
    print(msg, file=sys.stderr, flush=True)
