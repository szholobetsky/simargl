"""Tests for simargl indexer — uses MockEmbedder, no GPU required."""
import pytest
from simargl.indexer import index_files, index_units


def test_index_units_returns_stats(mock_embedder, tiny_db, tmp_path):
    result = index_units(
        str(tiny_db),
        model_key="bge-small",
        project_id="test",
        store_dir=str(tmp_path),
        backend_type="numpy",
    )
    assert "units_indexed" in result
    assert result["units_indexed"] > 0


def test_index_units_mode_detected(mock_embedder, tiny_db, tmp_path):
    result = index_units(
        str(tiny_db),
        model_key="bge-small",
        project_id="test",
        store_dir=str(tmp_path),
        backend_type="numpy",
    )
    assert result["mode_used"] in ("tasks", "commits")


def test_index_files_returns_stats(mock_embedder, tiny_repo, tmp_path):
    result = index_files(
        str(tiny_repo),
        model_key="bge-small",
        project_id="test",
        store_dir=str(tmp_path),
        backend_type="numpy",
    )
    assert "files_new" in result
    assert result["files_new"] > 0
    assert result["chunks_added"] > 0


def test_index_files_incremental(mock_embedder, tiny_repo, tmp_path):
    """Second run should find no new files (mtime unchanged)."""
    index_files(str(tiny_repo), project_id="test",
                store_dir=str(tmp_path), backend_type="numpy")
    result2 = index_files(str(tiny_repo), project_id="test",
                          store_dir=str(tmp_path), backend_type="numpy")
    assert result2["files_new"] == 0
    assert result2["files_modified"] == 0


def test_index_units_missing_db(tmp_path):
    with pytest.raises(Exception):
        index_units(str(tmp_path / "nonexistent.db"),
                    project_id="test", store_dir=str(tmp_path))


def test_index_units_warns_on_empty_units(mock_embedder, tiny_db, tmp_path, capsys):
    """Units with no text are all embedded as one word: said on stderr, counted in the result."""
    import sqlite3
    from simargl.schema import tables
    con = sqlite3.connect(tiny_db)
    task_t = tables(con)[0]
    con.execute(f"UPDATE {task_t} SET TITLE = '', DESCRIPTION = NULL")
    con.commit()
    con.close()
    result = index_units(str(tiny_db), model_key="bge-small", project_id="t", store_dir=str(tmp_path),
                         mode="tasks", backend_type="numpy")
    assert result["empty_units"] == result["units_indexed"] == 2
    assert "ALL of them" in capsys.readouterr().err


# ── one model per index (index_model) ────────────────────────────────────────

def _meta(tmp_path, project="test"):
    import json
    return json.loads((tmp_path / project / "meta.json").read_text(encoding="utf-8"))


def test_new_index_takes_settings_model(mock_embedder, tiny_repo, tmp_path, monkeypatch):
    monkeypatch.setattr("simargl.indexer.default_model", lambda: "ollama://embeddinggemma")
    r = index_files(str(tiny_repo), project_id="test", store_dir=str(tmp_path), backend_type="numpy")
    assert r["model"] == "ollama://embeddinggemma"
    assert _meta(tmp_path)["model_key"] == "ollama://embeddinggemma"


def test_existing_index_keeps_its_model_when_settings_change(mock_embedder, tiny_repo, tmp_path, monkeypatch):
    monkeypatch.setattr("simargl.indexer.default_model", lambda: "ollama://granite-embedding:30m")
    index_files(str(tiny_repo), project_id="test", store_dir=str(tmp_path), backend_type="numpy")
    monkeypatch.setattr("simargl.indexer.default_model", lambda: "ollama://embeddinggemma")   # Settings changed
    (tiny_repo / "new_file.py").write_text("def added(): pass\n")
    r = index_files(str(tiny_repo), project_id="test", store_dir=str(tmp_path), backend_type="numpy")
    assert r["files_new"] == 1 and r["model"] == "ollama://granite-embedding:30m"
    assert _meta(tmp_path)["model_key"] == "ollama://granite-embedding:30m"


def test_existing_index_refuses_another_model(mock_embedder, tiny_repo, tmp_path):
    from simargl.indexer import IndexModelError
    index_files(str(tiny_repo), model_key="ollama://granite-embedding:30m", project_id="test",
                store_dir=str(tmp_path), backend_type="numpy")
    with pytest.raises(IndexModelError, match="granite-embedding:30m"):
        index_files(str(tiny_repo), model_key="ollama://embeddinggemma", project_id="test",
                    store_dir=str(tmp_path), backend_type="numpy", full=True)
    # the same model on another host is the same model
    r = index_files(str(tiny_repo), model_key="ollama://granite-embedding:30m@panteon.local:11434",
                    project_id="test", store_dir=str(tmp_path), backend_type="numpy")
    assert r["model"] == "ollama://granite-embedding:30m"


def test_units_into_a_files_index_take_its_model(mock_embedder, tiny_repo, tiny_db, tmp_path, monkeypatch):
    index_files(str(tiny_repo), model_key="ollama://granite-embedding:30m", project_id="test",
                store_dir=str(tmp_path), backend_type="numpy")
    monkeypatch.setattr("simargl.indexer.default_model", lambda: "ollama://embeddinggemma")
    r = index_units(str(tiny_db), project_id="test", store_dir=str(tmp_path), backend_type="numpy")
    assert r["model"] == "ollama://granite-embedding:30m"


def test_index_without_recorded_model_is_legacy(mock_embedder, tiny_repo, tmp_path):
    import json
    index_files(str(tiny_repo), model_key="bge-small", project_id="test", store_dir=str(tmp_path),
                backend_type="numpy")
    m = _meta(tmp_path); del m["model_key"]
    (tmp_path / "test" / "meta.json").write_text(json.dumps(m), encoding="utf-8")
    r = index_files(str(tiny_repo), project_id="test", store_dir=str(tmp_path), backend_type="numpy")
    assert r["model"] == "bge-small"


def test_index_units_again_replaces_not_doubles(mock_embedder, tiny_db, tmp_path):
    import sqlite3

    def count(db, sql):
        con = sqlite3.connect(db)
        try:
            return con.execute(sql).fetchone()
        finally:
            con.close()

    d = tmp_path / "t"
    index_units(str(tiny_db), model_key="bge-small", project_id="t", store_dir=str(tmp_path), backend_type="numpy")
    first = count(d / "unit_files.db", "SELECT COUNT(*) FROM unit_files")[0]
    for _ in range(2):
        index_units(str(tiny_db), model_key="bge-small", project_id="t", store_dir=str(tmp_path),
                    backend_type="numpy")
    n, distinct = count(d / "units.db", "SELECT COUNT(*), COUNT(DISTINCT unit_id) FROM units")
    assert n == distinct
    assert (d / "units.int8").stat().st_size == n * mock_embedder.dim          # one vector per unit
    assert count(d / "unit_files.db", "SELECT COUNT(*) FROM unit_files")[0] == first


def test_clear_units_while_the_db_is_open_elsewhere(mock_embedder, tiny_db, tmp_path):
    import sqlite3
    index_units(str(tiny_db), model_key="bge-small", project_id="t", store_dir=str(tmp_path), backend_type="numpy")
    held = sqlite3.connect(tmp_path / "t" / "units.db")           # a running ui reading it
    try:
        index_units(str(tiny_db), model_key="bge-small", project_id="t", store_dir=str(tmp_path),
                    backend_type="numpy")
        n, distinct = held.execute("SELECT COUNT(*), COUNT(DISTINCT unit_id) FROM units").fetchone()
        assert n == distinct
    finally:
        held.close()


def test_index_units_keeps_the_files_of_the_index(mock_embedder, tiny_repo, tiny_db, tmp_path):
    index_files(str(tiny_repo), model_key="bge-small", project_id="t", store_dir=str(tmp_path), backend_type="numpy")
    before = (tmp_path / "t" / "files.int8").stat().st_size
    index_units(str(tiny_db), project_id="t", store_dir=str(tmp_path), backend_type="numpy")
    index_units(str(tiny_db), project_id="t", store_dir=str(tmp_path), backend_type="numpy")
    assert (tmp_path / "t" / "files.int8").stat().st_size == before
