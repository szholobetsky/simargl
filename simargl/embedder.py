"""Pluggable embedder factory.

Usage:
    emb = get_embedder('bge-small')
    emb = get_embedder('bge-large')
    emb = get_embedder('ollama://nomic-embed-text')          # Ollama at the address of Settings / --host
    emb = get_embedder('ollama://nomic-embed-text@192.168.1.10:11434')
    emb = get_embedder('openai://localhost:1234/nomic-embed-text')   # LM Studio
    emb = get_embedder('openai://localhost:8080/all-minilm')         # llama.cpp
    vectors = emb.encode(['text1', 'text2'])   # float32, L2-normalized, shape (N, dim)

openai:// means OpenAI-compatible API — works with LM Studio, llama.cpp server,
LiteLLM, Jan, Koboldcpp, or any server that exposes POST /v1/embeddings.
No cloud required.

Where Ollama is:
  1. --host of the command line (set_host)
  2. simargl's Settings: "ollama_host" in ~/.simargl/config.json (the web UI's Settings tab)
  3. the host written in the index's model key (ollama://name@host)
  4. this machine, 127.0.0.1:11434 (not "localhost": on Windows it tries ::1 first and waits ~2 s
     a request, Ollama listening on IPv4 only)
No Ollama there, or not the model -> an error saying what to set (Settings, --host, --model).
The model for NEW indexes: --model, else Settings "model", else config.DEFAULT_MODEL; a search
always uses the model its index was built with.
"""
from __future__ import annotations

import os
import urllib.request
import urllib.error
import json
from pathlib import Path

import sys
import numpy as np
from abc import ABC, abstractmethod

from .config import MODELS, DEFAULT_MODEL, OLLAMA_BATCH


class BaseEmbedder(ABC):
    dim: int
    index_flush_size: int = 256  # how many texts to accumulate before flushing in indexer

    @abstractmethod
    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        """Return float32 array of shape (N, dim), L2-normalized."""
        ...

    @staticmethod
    def _normalize(vecs: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        return (vecs / norms).astype(np.float32)


class SentenceTransformerEmbedder(BaseEmbedder):
    def __init__(self, model_name: str, dim: int,
                 trust_remote_code: bool = False,
                 batch_size: int = 32,
                 max_seq_length: int | None = None):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as e:
            raise RuntimeError(
                f"model '{model_name}' runs locally on torch, which is not installed.\n"
                f"  Install it:      pip install simargl[torch]\n"
                f"  Or use Ollama:   --model ollama://granite-embedding:30m   (no torch needed)") from e
        self.dim = dim
        self._batch_size = batch_size
        print(f"[simargl] Loading model {model_name} ...", file=sys.stderr, flush=True)
        self._model = SentenceTransformer(model_name, trust_remote_code=trust_remote_code)
        if max_seq_length is not None:
            self._model.max_seq_length = max_seq_length
        print(f"[simargl] Model ready (batch_size={batch_size}"
              + (f", max_seq_length={max_seq_length}" if max_seq_length else "")
              + ").", file=sys.stderr, flush=True)

    def encode(self, texts: list[str], batch_size: int | None = None) -> np.ndarray:
        bs = batch_size if batch_size is not None else self._batch_size
        # show_progress_bar only when stderr is a tty — never when running under MCP stdio
        show_bar = len(texts) > 1 and sys.stderr.isatty()
        vecs = self._model.encode(
            texts,
            batch_size=bs,
            normalize_embeddings=True,
            show_progress_bar=show_bar,
        )
        return vecs.astype(np.float32)


class OllamaEmbedder(BaseEmbedder):
    """Calls POST {host}/api/embed — Ollama new batch API (v0.1.26+).

    model_key formats:
      ollama://nomic-embed-text                  → --host / Settings (ollama_host) / 127.0.0.1:11434
      ollama://nomic-embed-text@192.168.1.10     → that machine, port 11434, when neither is set
      ollama://nomic-embed-text@192.168.1.10:9999
    """

    # /api/embed takes a list: texts go OLLAMA_BATCH per request instead of one request each
    index_flush_size = OLLAMA_BATCH * 4

    def __init__(self, model_name: str, host: str):
        self._model = model_name
        self._host = host.rstrip("/")
        self._url = f"{self._host}/api/embed"
        self.dim = self._probe_dim()

    def _probe_dim(self) -> int:
        return len(self._embed_batch(["hello"])[0])

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        payload = json.dumps({"model": self._model, "input": texts}).encode()
        req = urllib.request.Request(
            self._url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            if e.code == 404 or "not found" in body.lower():
                raise RuntimeError(no_model_message(self._model, self._host)) from e
            raise RuntimeError(f"Ollama error {e.code}: {body}") from e
        except (urllib.error.URLError, OSError) as e:
            raise RuntimeError(no_ollama_message(self._host, e)) from e
        return data["embeddings"]

    def encode(self, texts: list[str], batch_size: int = OLLAMA_BATCH) -> np.ndarray:
        vecs = []
        for i in range(0, len(texts), batch_size):
            vecs.extend(self._embed_batch(texts[i : i + batch_size]))
        arr = np.array(vecs, dtype=np.float32)
        return self._normalize(arr)


class OpenAICompatibleEmbedder(BaseEmbedder):
    """Calls POST {base_url}/v1/embeddings — OpenAI-compatible API.

    Works with: LM Studio, llama.cpp server, LiteLLM, Jan, Koboldcpp,
    or any server that exposes the OpenAI embeddings endpoint locally.

    model_key format:  openai://host:port/model-name
      openai://localhost:1234/nomic-embed-text    → LM Studio
      openai://localhost:8080/all-minilm          → llama.cpp
      openai://localhost:4000/nomic-embed-text    → LiteLLM
    """

    def __init__(self, host: str, model_name: str):
        self._host = host.rstrip("/")
        self._model = model_name
        self._url = f"{self._host}/v1/embeddings"
        self.dim = self._probe_dim()

    def _probe_dim(self) -> int:
        vecs = self._embed_batch(["hello"])
        return len(vecs[0])

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        payload = json.dumps({
            "model": self._model,
            "input": texts,
        }).encode()
        req = urllib.request.Request(
            self._url,
            data=payload,
            headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Embedding server error {e.code}: {e.read().decode()}") from e
        # OpenAI format: data[].embedding
        return [item["embedding"] for item in sorted(data["data"], key=lambda x: x["index"])]

    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        vecs = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            vecs.extend(self._embed_batch(batch))
        arr = np.array(vecs, dtype=np.float32)
        return self._normalize(arr)


OLLAMA_PORT = 11434          # Ollama's own port, used when an address names none
DEFAULT_HOST = f"http://127.0.0.1:{OLLAMA_PORT}"   # nothing set anywhere: Ollama on this machine
_override: str | None = None


def no_ollama_message(host: str, err=None) -> str:
    why = getattr(err, "reason", err)
    return (f"no Ollama answers at {host}" + (f" ({why})" if why else "") +
            ": set the Ollama URL in simargl's Settings (simargl ui -> Settings) or pass --host <address>")


def no_model_message(model: str, host: str) -> str:
    return (f"Ollama at {host} has no model '{model}': pull it (simargl download --model ollama://{model}, "
            f"or Pull on the Index tab), or choose another: Settings -> model / --model when indexing; "
            f"another Ollama: Settings -> Ollama URL / --host")


def config_path() -> Path:
    return Path.home() / ".simargl" / "config.json"


def normalize_host(host: str) -> str:
    """'panteon.local' / '192.168.1.10:9999' / 'http://h:1' -> 'http://host:port' ('' stays '')."""
    h = (host or "").strip().rstrip("/")
    if not h:
        return ""
    if "://" not in h:
        h = "http://" + h
    if ":" not in h.split("//", 1)[1]:
        h += f":{OLLAMA_PORT}"
    return h


def _read_config() -> dict:
    try:
        cfg = json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return cfg if isinstance(cfg, dict) else {}


def settings_host() -> str:
    """simargl's own Settings: "ollama_host" in ~/.simargl/config.json ('' when not set)."""
    return normalize_host(_read_config().get("ollama_host") or "")


def settings_model() -> str:
    """simargl's own Settings: "model" for new indexes ('' when not set)."""
    return str(_read_config().get("model") or "").strip()


def default_model() -> str:
    """The model of a NEW index when --model is not given: Settings, else config.DEFAULT_MODEL."""
    return settings_model() or DEFAULT_MODEL


def save_settings(ollama_host: str | None = None, model: str | None = None) -> dict:
    """Write "ollama_host" / "model" into ~/.simargl/config.json, merged with the keys already there
    (netguard's password keys live in the same file); None = left as it is, '' = not set."""
    cfg = _read_config()
    if ollama_host is not None:
        cfg["ollama_host"] = normalize_host(ollama_host)
    if model is not None:
        cfg["model"] = model.strip()
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)
    return cfg


def save_settings_host(host: str) -> str:
    return save_settings(ollama_host=host)["ollama_host"]


def set_host(host: str | None) -> None:
    """The command line's --host: wins over Settings and over a host written in a model key."""
    global _override
    _override = normalize_host(host or "") or None


def split_ollama_key(model_key: str) -> tuple[str, str]:
    """'ollama://name[@host[:port]]' -> (model name, the key's own host or '')."""
    rest = model_key[len("ollama://"):]
    if "@" in rest:
        model_name, host_part = rest.rsplit("@", 1)
        return model_name, normalize_host(host_part)
    return rest, ""


def resolve_host(key_host: str = "") -> str:
    """--host, else Settings, else the key's own host, else this machine (DEFAULT_HOST)."""
    return _override or settings_host() or normalize_host(key_host) or DEFAULT_HOST


def parse_ollama_key(model_key: str) -> tuple[str, str]:
    """'ollama://name[@host[:port]]' -> (model name, http://host:port) — the host as resolve_host decides."""
    model_name, key_host = split_ollama_key(model_key)
    return model_name, resolve_host(key_host)


def ollama_models(host: str, timeout: float = 3) -> list[str]:
    """Models Ollama has at `host` ([] if it does not answer)."""
    try:
        with urllib.request.urlopen(f"{host.rstrip('/')}/api/tags", timeout=timeout) as resp:
            return [m["name"] for m in json.loads(resp.read()).get("models", [])]
    except Exception:
        return []


def ollama_pull(model_key: str, log=print) -> None:
    """Pull an ollama:// model into Ollama (it downloads the model there, not here)."""
    model_name, host = parse_ollama_key(model_key)
    log(f"[simargl] pulling {model_name} into Ollama at {host} …")
    req = urllib.request.Request(f"{host}/api/pull", data=json.dumps({"model": model_name}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    last = ""
    try:
        resp = urllib.request.urlopen(req, timeout=3600)
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(no_ollama_message(host, e)) from e
    with resp:
        for line in resp:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("error"):
                raise RuntimeError(f"Ollama: {ev['error']}")
            status = ev.get("status", "")
            if ev.get("total"):
                status += f" {100 * ev.get('completed', 0) // ev['total']}%"
            if status != last:
                log(status)
                last = status


def torch_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("sentence_transformers") is not None


_cache: dict[str, BaseEmbedder] = {}


def get_embedder(model_key: str = DEFAULT_MODEL) -> BaseEmbedder:
    """Factory.

    model_key formats:
      'bge-small'                               → SentenceTransformerEmbedder (local, CPU/GPU)
      'bge-large'                               → SentenceTransformerEmbedder (local, CPU/GPU)
      'ollama://nomic-embed-text'               → OllamaEmbedder (--host / Settings / 127.0.0.1)
      'ollama://nomic-embed-text@host:port'     → OllamaEmbedder (remote)
      'openai://localhost:1234/nomic-embed-text' → OpenAICompatibleEmbedder (LM Studio)
      'openai://localhost:8080/all-minilm'      → OpenAICompatibleEmbedder (llama.cpp)
    """
    if model_key.startswith("ollama://"):
        model_name, host_part = parse_ollama_key(model_key)
        ck = f"{model_key} -> {host_part}"            # the address can change (Settings saved, --host)
        if ck not in _cache:
            _cache[ck] = OllamaEmbedder(model_name, host=host_part)
        return _cache[ck]

    if model_key not in _cache:
        if model_key.startswith("openai://"):
            rest = model_key[len("openai://"):]
            if "/" in rest:
                host_part, model_name = rest.rsplit("/", 1)
            else:
                raise ValueError(
                    f"openai:// model key must include model name: openai://host:port/model-name\n"
                    f"  e.g. openai://localhost:1234/nomic-embed-text"
                )
            _cache[model_key] = OpenAICompatibleEmbedder(
                host=f"http://{host_part}", model_name=model_name
            )

    if model_key in _cache:
        return _cache[model_key]

    if model_key not in MODELS:
        raise ValueError(
            f"Unknown model key '{model_key}'.\n"
            f"  Known local models: {list(MODELS)}\n"
            f"  Local server: ollama://nomic-embed-text  or  openai://localhost:1234/model-name"
        )

    if model_key not in _cache:
        cfg = MODELS[model_key]
        _cache[model_key] = SentenceTransformerEmbedder(
            cfg["name"], cfg["dim"],
            trust_remote_code=cfg.get("trust_remote_code", False),
            batch_size=cfg.get("batch_size", 32),
            max_seq_length=cfg.get("max_seq_length"),
        )
    return _cache[model_key]
