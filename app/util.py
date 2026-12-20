"""Fonctions utilitaires partagées : chemins, normalisation de titres, HTTP."""
from __future__ import annotations

import gzip
import json
import os
import re
import ssl
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
ROOT_DIR = APP_DIR.parent
DATA_DIR = APP_DIR / "data"
# Cache sur le disque local (rapide, et SQLite n'aime pas les partages réseau)
CACHE_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache") / "Retrotheque" / "cache"
WEB_DIR = ROOT_DIR / "web"

USER_AGENT = "Retrotheque/1.0 (+gestionnaire de gamelists Batocera)"

# --------------------------------------------------------------------------- titres

_PAREN = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_ARTICLES = ("the ", "a ", "an ", "le ", "la ", "les ", "l'")


def strip_tags(name: str) -> str:
    """'Sonic (USA) [!]' -> 'Sonic'."""
    return _PAREN.sub("", name).strip()


def norm_title(name: str) -> str:
    """Clé de comparaison robuste : sans accents, tags, ponctuation ni article."""
    s = strip_tags(name)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = s.lower().replace("&", " and ")
    # "Addams Family, The - Fester" -> "the addams family - fester"
    m = re.match(r"^(.*?), (the|a|an|le|la|les)\b(.*)$", s)
    if m:
        s = f"{m.group(2)} {m.group(1)}{m.group(3)}"
    for a in _ARTICLES:
        if s.startswith(a):
            s = s[len(a):]
            break
    s = re.sub(r"[^a-z0-9]+", " ", s)
    # chiffres romains courants -> arabes
    roman = {" ii": " 2", " iii": " 3", " iv": " 4", " v": " 5", " vi": " 6"}
    s = " " + s.strip() + " "
    for r, a in roman.items():
        s = s.replace(r + " ", a + " ")
    return s.strip()


def similarity(a: str, b: str) -> float:
    na, nb = norm_title(a), norm_title(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


def pretty_name(stem: str) -> str:
    """Nom lisible à partir d'un nom de fichier No-Intro."""
    s = strip_tags(stem).replace("_", " ").strip()
    m = re.match(r"^(.*?), (The|A|An|Le|La|Les)( - .*)?$", s)
    if m:
        s = f"{m.group(2)} {m.group(1)}{m.group(3) or ''}"
    return s or stem


# --------------------------------------------------------------------------- chemins

def safe_join(base: Path, rel: str) -> Path:
    """Joint rel à base en refusant toute sortie du dossier base."""
    rel = rel.replace("\\", "/")
    if rel.startswith("./"):
        rel = rel[2:]
    p = (base / rel).resolve()
    b = base.resolve()
    if p != b and b not in p.parents:
        raise ValueError("Chemin hors du dossier autorisé")
    return p


def safe_join_fast(base: Path, rel: str) -> Path:
    """Comme safe_join, sans interroger le disque (la résolution est lente sur un partage réseau).
    Réservé à la lecture : refuse « .. », les lecteurs et les chemins absolus."""
    parts = [x for x in rel.replace("\\", "/").split("/") if x not in ("", ".")]
    if not parts or rel.startswith(("/", "\\")) or any(x == ".." or ":" in x or "\0" in x for x in parts):
        raise ValueError("Chemin hors du dossier autorisé")
    return base.joinpath(*parts)


def to_rel(base: Path, p: Path) -> str:
    return "./" + p.relative_to(base).as_posix()


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip()


# --------------------------------------------------------------------------- HTTP

_ctx = ssl.create_default_context()


class HttpError(Exception):
    def __init__(self, status: int, message: str, body: bytes = b""):
        super().__init__(message)
        self.status = status
        self.body = body


def http_get(url: str, *, timeout: float = 30, headers: dict | None = None,
             data: bytes | None = None, method: str | None = None) -> tuple[bytes, dict]:
    h = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r:
            body = r.read()
            if r.headers.get("Content-Encoding") == "gzip" or body[:2] == b"\x1f\x8b":
                try:
                    body = gzip.decompress(body)
                except OSError:
                    pass
            return body, dict(r.headers)
    except urllib.error.HTTPError as e:
        body = e.read() if hasattr(e, "read") else b""
        if body[:2] == b"\x1f\x8b":
            try:
                body = gzip.decompress(body)
            except OSError:
                pass
        raise HttpError(e.code, f"HTTP {e.code}", body) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise HttpError(0, f"Connexion impossible : {getattr(e, 'reason', e)}") from None


def http_json(url: str, **kw):
    body, _ = http_get(url, **kw)
    return json.loads(body.decode("utf-8", "replace"))


def http_exists(url: str, timeout: float = 10) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r:
            return 200 <= r.status < 300
    except Exception:
        return False


def qs(params: dict) -> str:
    return urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})


class RateLimiter:
    """Limite simple : un appel toutes les `interval` secondes."""

    def __init__(self, interval: float):
        self.interval = interval
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self):
        with self._lock:
            now = time.monotonic()
            delay = self._last + self.interval - now
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()


def now_stamp() -> str:
    return time.strftime("%Y%m%dT%H%M%S")


# --------------------------------------------------------------------------- langue d'un texte

_STOP = {
    "fr": {"le", "la", "les", "des", "du", "un", "une", "et", "est", "dans", "pour", "vous", "votre", "sur", "avec",
           "qui", "que", "au", "aux", "ce", "cette", "son", "sa", "ses", "il", "elle", "se", "en", "par", "jeu", "être"},
    "en": {"the", "and", "of", "to", "in", "is", "you", "your", "with", "for", "on", "this", "that", "game", "as",
           "are", "it", "from", "by", "an", "be", "his", "their", "can", "player", "players", "while"},
    "es": {"el", "los", "las", "del", "y", "es", "una", "con", "por", "para", "juego", "que", "su"},
    "de": {"der", "die", "das", "und", "ist", "mit", "ein", "eine", "sie", "spiel", "auf", "den", "zu"},
    "it": {"il", "di", "che", "gioco", "per", "una", "con", "sono", "della", "nel", "gli"},
}


def guess_lang(text: str) -> str:
    """Langue probable d'une description (fr, en, es, de, it) ou '' si trop courte."""
    words = re.findall(r"[a-zA-Zàâäéèêëïîôöùûüçñß']+", (text or "").lower())
    if len(words) < 6:
        return ""
    scores = {lang: sum(1 for w in words if w in sw) for lang, sw in _STOP.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] >= 2 else ""
