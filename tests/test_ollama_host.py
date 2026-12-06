"""Where Ollama is: --host, else simargl's Settings, else the model key's own host, else this machine
(127.0.0.1, not "localhost": ::1 first costs ~2 s a request on Windows). No Ollama / no model -> an error
that says what to set."""
import json
import urllib.error

import pytest

from simargl import embedder
from simargl.ui import server


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    p = tmp_path / "home" / "config.json"
    monkeypatch.setattr(embedder, "config_path", lambda: p)
    monkeypatch.setattr(embedder, "_override", None)
    return p


def test_nothing_set_is_this_machine(cfg):
    assert embedder.parse_ollama_key("ollama://granite-embedding:30m") == ("granite-embedding:30m", "http://127.0.0.1:11434")
    assert "localhost" not in embedder.DEFAULT_HOST


def test_order_host_then_settings_then_key(cfg):
    key = "ollama://granite-embedding:30m@keyhost"
    assert embedder.parse_ollama_key(key) == ("granite-embedding:30m", "http://keyhost:11434")
    embedder.save_settings_host("192.168.1.10")
    assert embedder.parse_ollama_key(key)[1] == "http://192.168.1.10:11434"
    embedder.set_host("panteon.local:9999")
    assert embedder.parse_ollama_key(key)[1] == "http://panteon.local:9999"
    embedder.set_host(None)
    assert embedder.parse_ollama_key("ollama://m")[1] == "http://192.168.1.10:11434"


def test_settings_keep_the_other_keys(cfg):
    cfg.parent.mkdir(parents=True)
    cfg.write_text(json.dumps({"auth": True, "auth_user": "u", "auth_pass": "p"}), encoding="utf-8")
    embedder.save_settings(ollama_host="http://h:1/", model="ollama://nomic-embed-text")
    d = json.loads(cfg.read_text(encoding="utf-8"))
    assert d == {"auth": True, "auth_user": "u", "auth_pass": "p", "ollama_host": "http://h:1",
                 "model": "ollama://nomic-embed-text"}
    assert embedder.default_model() == "ollama://nomic-embed-text"
    embedder.save_settings(ollama_host="", model="")
    assert embedder.settings_host() == "" and embedder.default_model() == embedder.DEFAULT_MODEL


def test_no_ollama_and_no_model_say_what_to_set(cfg, monkeypatch):
    def refused(*a, **k):
        raise urllib.error.URLError(ConnectionRefusedError(10061, "refused"))
    monkeypatch.setattr(embedder.urllib.request, "urlopen", refused)
    with pytest.raises(RuntimeError, match=r"no Ollama answers at http://127\.0\.0\.1:11434.*Settings.*--host"):
        embedder.OllamaEmbedder("granite-embedding:30m", "http://127.0.0.1:11434")

    def missing(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, __import__("io").BytesIO(b'{"error":"model not found"}'))
    monkeypatch.setattr(embedder.urllib.request, "urlopen", missing)
    with pytest.raises(RuntimeError, match=r"has no model 'x'.*--model.*--host"):
        embedder.OllamaEmbedder("x", "http://127.0.0.1:11434")


def test_settings_page(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "HOME", tmp_path / "home")
    monkeypatch.setattr(server, "REGISTRY", tmp_path / "home" / "stores.json")
    monkeypatch.setattr(server, "_start", str(tmp_path))
    monkeypatch.setattr(server, "_reachable", lambda h: False)
    monkeypatch.setattr(embedder, "ollama_models", lambda h, timeout=3: [])
    c = server.create_app().test_client()
    r = c.get("/api/settings").get_json()
    assert r["ollama_host"] == "" and r["host_used"] == "http://127.0.0.1:11434" and r["reachable"] is False
    r = c.post("/api/settings", json={"ollama_host": "10.0.0.5", "model": ""}).get_json()
    assert r["ollama_host"] == r["host_used"] == "http://10.0.0.5:11434" and r["model_used"] == embedder.DEFAULT_MODEL
    m = c.post("/api/models", json={}).get_json()
    assert m["configured"] == "http://10.0.0.5:11434" and [h["host"] for h in m["ollama"]] == [m["configured"]]
