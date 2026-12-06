"""simargl triangulate: an adapter — the fusion lives in magura (simargl/triangulate.py forwards); the
sources of a project folder are found without arguments, the web route and the CLI still answer."""
import json

import pytest

from simargl import triangulate as tri

mt = pytest.importorskip("magura.triangulate")


def test_find_sources_in_a_project_folder(tmp_path):
    st = tmp_path / ".simargl"
    for name, units in (("default", False), ("proj", True)):
        (st / name).mkdir(parents=True)
        (st / name / "meta.json").write_text("{}", encoding="utf-8")
        if units:
            (st / name / "units.int8").write_bytes(b"")
    for name, files in (("code", True), ("hist", False)):
        d = tmp_path / ".gamayun" / name
        d.mkdir(parents=True)
        (d / "triples.txt").write_text("", encoding="utf-8")
        (d / "source.json").write_text(json.dumps({"files": "src"} if files else {"db": "x.db"}), encoding="utf-8")
    (tmp_path / ".svitovyd" / tmp_path.name).mkdir(parents=True)
    (tmp_path / ".svitovyd" / tmp_path.name / "map.txt").write_text("", encoding="utf-8")
    src = tri.find_sources(tmp_path)
    assert src["project"] == "proj"                       # 'default' has no task units
    assert src["gamayun"].endswith("hist")                # an ontology built from tasks first
    assert src["map"].endswith("map.txt")
    assert any("gamayun: 2 projects" in n for n in src["notes"])


def test_find_sources_in_an_empty_folder(tmp_path):
    src = tri.find_sources(tmp_path)
    assert src["store"] is None and src["gamayun"] is None and src["map"] is None


def test_no_source_is_an_error():
    with pytest.raises(ValueError):
        tri.triangulate("a task")


def test_route_reports_a_bad_store_as_the_tool_error(tmp_path):
    from simargl.ui.server import create_app
    c = create_app().test_client()
    r = c.post("/api/triangulate", json={"query": "a task", "store": str(tmp_path / "none"), "project": "p"})
    assert r.status_code == 200
    assert "simargl" in r.get_json()["errors"]


def test_the_adapter_answers_with_magura_s_fusion(tmp_path, monkeypatch):
    """The old signature, magura's answer (its singles); gone files kept and marked, read from the disk."""
    (tmp_path / "here.py").write_text("", encoding="utf-8")
    g = tmp_path / ".gamayun" / "p"
    g.mkdir(parents=True)
    (g / "triples.txt").write_text("", encoding="utf-8")
    monkeypatch.setattr(mt, "_gamayun", lambda q, d, k: [{"file": f, "why": ""} for f in ("here.py", "old/gone.py")])
    r = tri.triangulate("a task", gamayun=str(g), root=str(tmp_path))
    assert {"tools", "errors", "times", "identifiers", "fused", "top", "overlap", "moved", "singles"} <= set(r)
    assert {x["file"]: bool(x.get("gone")) for x in r["fused"]} == {"here.py": False, "old/gone.py": True}
    assert not hasattr(tri, "_own_triangulate")           # one home for the fusion


def test_the_cli_forwards_to_magura(tmp_path, monkeypatch, capsys):
    from simargl.ui import cli
    (tmp_path / "here.py").write_text("", encoding="utf-8")
    g = tmp_path / ".gamayun" / "p"
    g.mkdir(parents=True)
    (g / "triples.txt").write_text("", encoding="utf-8")
    monkeypatch.setattr(mt, "_gamayun", lambda q, d, k: [{"file": f, "why": ""} for f in ("here.py", "old/gone.py")])
    monkeypatch.setattr("sys.argv", ["simargl", "triangulate", "a task", "--root", str(tmp_path), "--format", "paths"])
    cli.main()
    assert capsys.readouterr().out.split() == ["here.py"]   # the gone file left out of paths
