"""Triangulation lives in magura (`magura triangulate`, magura.triangulate) — this module is simargl's adapter.

The fusion of simargl (meaning), gamayun (statistics), svitovyd (structure), the glossary and boyan (the
project's own vocabulary) moved to magura on 2026-10-30, and simargl's own copy was removed on 2026-11-04
(the author's decision: one home for the fusion). What stays here, for the callers that knew simargl:

  find_sources(root, store_dir)   magura's, as it was
  triangulate(query, store, project, gamayun, map_path, k, mode, sort, top_k, errors, root)
                                  the old signature, answered by magura: the explicit sources given, the
                                  folder's glossary and boyan added when root is given; gone files kept and
                                  marked (simargl's web page and its JSON); "gone" read from the disk when
                                  root is given, else from the map
  `simargl triangulate ...`       forwards to `magura triangulate ...` (simargl/ui/cli.py)
  POST /api/triangulate           simargl's web page, through triangulate() below

exp10 / exp11 keep their own fusion inside their scripts; nothing here is needed to rerun them.
"""
from __future__ import annotations

MOVED = "triangulation lives in magura now: pip install magura (simargl only forwards to it)"


def _magura():
    try:
        from magura import triangulate as m
    except ImportError as e:
        raise ImportError(MOVED) from e
    return m


def find_sources(root=".", store_dir=".simargl"):
    """What a project folder has (magura's find_sources)."""
    return _magura().find_sources(root, store_dir)


def triangulate(query, store=None, project=None, gamayun=None, map_path=None, k=50,
                mode="task", sort="freq", top_k=10, errors=None, root=None):
    m = _magura()
    src = {"store": store if store and project else None, "project": project, "gamayun": gamayun,
           "map": map_path, "glossary": None, "boyan": None, "notes": []}
    if root:                                   # inside a project folder: its glossary and boyan too
        found = m.find_sources(root)
        src["glossary"], src["boyan"] = found.get("glossary"), found.get("boyan")
    return m.triangulate(query, root or ".", k=k, sources=src, mode=mode, sort=sort, top_k=top_k,
                         errors=errors, drop_gone=False, root_given=bool(root))
