"""Registre des médias distants proposés par les scrapers.

Les URL (qui peuvent contenir des identifiants, ex. ScreenScraper) restent côté
serveur : l'interface ne manipule que des jetons. Les fichiers téléchargés sont
mis en cache pour l'aperçu puis réutilisés lors de l'enregistrement.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time

from .util import CACHE_DIR, http_get

REMOTE_DIR = CACHE_DIR / "distant"
_reg: dict[str, dict] = {}
_lock = threading.Lock()
_fetch_locks: dict[str, threading.Lock] = {}
MAX_CACHE_AGE = 7 * 86400


def register(url: str, headers: dict | None = None, kind: str = "image") -> str:
    tok = hashlib.sha1(url.encode("utf-8")).hexdigest()[:20]
    with _lock:
        _reg[tok] = {"url": url, "headers": headers or {}, "kind": kind}
    return tok


def fetch(token: str) -> tuple[bytes, str]:
    REMOTE_DIR.mkdir(parents=True, exist_ok=True)
    f = REMOTE_DIR / token
    meta = REMOTE_DIR / (token + ".json")
    with _lock:
        lk = _fetch_locks.setdefault(token, threading.Lock())
        entry = _reg.get(token)
    with lk:
        if f.exists() and time.time() - f.stat().st_mtime < MAX_CACHE_AGE:
            ct = "application/octet-stream"
            try:
                ct = json.loads(meta.read_text()).get("ct", ct)
            except (OSError, ValueError):
                pass
            return f.read_bytes(), ct
        if not entry:
            raise KeyError("Média inconnu ou expiré : relancez la recherche")
        timeout = 120 if entry["kind"] in ("video", "manual") else 40
        if entry["url"].startswith("emumovies:"):
            from . import config
            from .scrapers.emumovies import EmuMovies
            data = EmuMovies(config.load()).download(entry["url"][len("emumovies:"):])
            ct = "video/mp4" if entry["url"].lower().endswith(".mp4") else "application/octet-stream"
        else:
            data, headers = http_get(entry["url"], timeout=timeout, headers=entry["headers"])
            ct = headers.get("Content-Type", "application/octet-stream")
        tmp = f.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(f)
        meta.write_text(json.dumps({"ct": ct}))
        return data, ct


def purge_old():
    if not REMOTE_DIR.is_dir():
        return
    now = time.time()
    for p in REMOTE_DIR.iterdir():
        try:
            if now - p.stat().st_mtime > MAX_CACHE_AGE:
                p.unlink()
        except OSError:
            pass
