"""Réglages de l'application, stockés dans config.json à la racine."""
from __future__ import annotations

import copy
import json
import os
import re
import threading
from pathlib import Path

from .util import ROOT_DIR

CONFIG_PATH = ROOT_DIR / "config.json"

# Types de médias Batocera : balise gamelist, libellé, dossier, suffixe de fichier
MEDIA_TYPES = [
    {"tag": "image",     "label": "Capture",        "folder": "images",    "suffix": "image"},
    {"tag": "thumbnail", "label": "Jaquette",       "folder": "images",    "suffix": "thumb"},
    {"tag": "marquee",   "label": "Logo",           "folder": "images",    "suffix": "marquee"},
    {"tag": "video",     "label": "Vidéo",          "folder": "videos",    "suffix": "video"},
    {"tag": "fanart",    "label": "Fanart",         "folder": "images",    "suffix": "fanart"},
    {"tag": "titleshot", "label": "Écran-titre",    "folder": "images",    "suffix": "titleshot"},
    {"tag": "boxart",    "label": "Boîte 3D",       "folder": "images",    "suffix": "boxart"},
    {"tag": "boxback",   "label": "Dos de boîte",   "folder": "images",    "suffix": "boxback"},
    {"tag": "wheel",     "label": "Wheel",          "folder": "images",    "suffix": "wheel"},
    {"tag": "cartridge", "label": "Support",        "folder": "images",    "suffix": "cartridge"},
    {"tag": "mix",       "label": "Mix",            "folder": "images",    "suffix": "mix"},
    {"tag": "bezel",     "label": "Bezel 16:9",     "folder": "images",    "suffix": "bezel"},
    {"tag": "map",       "label": "Carte",          "folder": "images",    "suffix": "map"},
    {"tag": "manual",    "label": "Manuel",         "folder": "manuals",   "suffix": "manual"},
    {"tag": "magazine",  "label": "Magazine",       "folder": "magazines", "suffix": "magazine"},
]
MEDIA_TAGS = [m["tag"] for m in MEDIA_TYPES]
MEDIA_BY_TAG = {m["tag"]: m for m in MEDIA_TYPES}

TEXT_FIELDS = ["name", "desc", "releasedate", "developer", "publisher", "genre",
               "players", "rating", "family", "region", "lang"]

DEFAULTS = {
    "roms_path": "",
    "language": "fr",
    "regions": ["fr", "eu", "wor", "us", "jp", "ss"],
    "batocera_host": "",
    "scrapers": {
        "screenscraper": {"enabled": True, "devid": "", "devpassword": "", "user": "", "password": "",
                           "softname": "Retrotheque"},
        "wikipedia": {"enabled": True},
        "launchbox": {"enabled": True},
        "emumovies": {"enabled": False, "user": "", "password": ""},
        "libretro": {"enabled": True},
        "arcadedb": {"enabled": True},
        "thegamesdb": {"enabled": False, "apikey": ""},
        "igdb": {"enabled": False, "client_id": "", "client_secret": ""},
    },
    "priority_text": ["screenscraper", "wikipedia", "launchbox", "igdb", "thegamesdb", "arcadedb", "libretro"],
    "priority_media": ["screenscraper", "emumovies", "launchbox", "libretro", "arcadedb", "igdb", "thegamesdb", "wikipedia"],
    # Traduction des descriptions qui ne sont pas dans la langue choisie
    "translate": {"deepl_key": "", "auto": True},
    # Romsets arcade : DAT de référence par système (vide = automatique), format, sources de reconstruction
    "romset_dats": {},
    "romset_format": "non-merged",
    "romset_sources": [],
    "romset_trash_copies": True,
    # Collections personnalisées (EmulationStation) gérées par Retrothèque
    "collections": [],
    # Médias récupérés par le scraping automatique
    "auto_media": {"image": True, "thumbnail": True, "marquee": True, "video": False, "fanart": False,
                   "titleshot": False, "boxart": False, "boxback": False, "wheel": False,
                   "cartridge": False, "mix": False, "bezel": False, "map": False, "manual": False,
                   "magazine": False},
    # Quelle image ScreenScraper utiliser pour <image> : ss | sstitle | mixrbv1 | mixrbv2 | box-2D
    "ss_image_kind": "ss",
    "ss_thumbnail_kind": "box-2D",
    "ss_marquee_kind": "wheel",
    "overwrite_text": False,
    "overwrite_media": False,
    "auto_min_score": 0.82,
    # Vue « 1G1R » des jeux manquants : catégories masquées
    "hide": {"beta": True, "proto": True, "demo": True, "unl": False, "pirate": True,
             "hack": True, "bios": True, "program": True, "aftermarket": False},
    "backup_keep": 15,
    # Systèmes masqués dans Retrothèque
    "hidden_systems": [],
    # Version de Batocera installée sur la console (vide = détection automatique)
    "batocera_version": "",
    # RetroAchievements : identifiant + clé d'API web
    "retroachievements": {"user": "", "apikey": ""},
    # Corbeille : auto (celle du NAS si elle existe) | nas | interne ; purge de la corbeille interne (jours)
    "trash_mode": "auto",
    "trash_days": 30,
    # Décors The Bezel Project : style « theme » (dépôts bezelproject-*) ou « sa » (bezelprojectSA-*)
    "bezel_style": "theme",
    "port": 8765,
}

_lock = threading.Lock()
_config: dict | None = None
_session_roms: str | None = None   # --roms : dossier temporaire, jamais enregistré
_saved_roms: str | None = None


def data_root() -> Path:
    """Dossier des sauvegardes, de la corbeille et des reconstructions.

    Avec --roms (dossier de test), ces données sont isolées à côté du dossier de test : un essai ne peut
    jamais toucher aux sauvegardes ni à la corbeille réelles."""
    if _session_roms:
        return Path(_session_roms).parent / "_retrotheque"
    return ROOT_DIR


def backup_dir() -> Path:
    return data_root() / "sauvegardes"


def trash_dir() -> Path:
    return data_root() / "corbeille"


def set_session_roms(path: str):
    global _session_roms, _saved_roms
    cfg = load()
    _saved_roms = cfg.get("roms_path")
    _session_roms = path
    cfg["roms_path"] = path


def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _complete_priorities(cfg: dict) -> dict:
    for key in ("priority_text", "priority_media"):
        for i, src in enumerate(DEFAULTS[key]):
            if src not in cfg[key]:  # nouvelle source : insérée à sa place par défaut
                cfg[key].insert(min(i, len(cfg[key])), src)
    return cfg


def _autodetect(cfg: dict) -> dict:
    if not cfg.get("roms_path"):
        cand = ROOT_DIR.parent / "roms"
        if cand.is_dir():
            cfg["roms_path"] = str(cand)
    if not cfg.get("batocera_host"):
        # la console s'annonce généralement sous le nom « batocera.local » (le partage peut être sur un NAS)
        try:
            import socket
            socket.setdefaulttimeout(2)
            cfg["batocera_host"] = socket.gethostbyname("batocera.local") and "batocera.local"
        except OSError:
            pass
        finally:
            import socket as _s
            _s.setdefaulttimeout(None)
    if not cfg.get("batocera_host"):
        # Partage réseau \\192.168.1.10\share -> hôte Batocera
        try:
            p = str(Path(cfg.get("roms_path") or ROOT_DIR).resolve())
            m = re.match(r"^\\\\([^\\]+)\\", p)
            if m:
                cfg["batocera_host"] = m.group(1)
        except OSError:
            pass
    return cfg


def load() -> dict:
    global _config
    with _lock:
        if _config is None:
            data = {}
            if CONFIG_PATH.exists():
                try:
                    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    data = {}
            _config = _complete_priorities(_autodetect(_deep_merge(DEFAULTS, data)))
        return _config


def save(new: dict) -> dict:
    global _config
    with _lock:
        merged = _deep_merge(_config or DEFAULTS, new)
        to_write = dict(merged)
        if _session_roms and merged.get("roms_path") == _session_roms:
            to_write["roms_path"] = _saved_roms or ""
        tmp = CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(to_write, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, CONFIG_PATH)
        _config = merged
        return _config


def set_value(key: str, value):
    """Remplace une valeur telle quelle (sans fusion des dictionnaires) puis enregistre."""
    load()[key] = value
    return save({})


def get(key, default=None):
    return load().get(key, default)


def roms_root() -> Path | None:
    p = load().get("roms_path")
    if p and Path(p).is_dir():
        return Path(p)
    return None


def public() -> dict:
    """Configuration renvoyée à l'interface : mots de passe masqués."""
    cfg = copy.deepcopy(load())
    for s in list(cfg["scrapers"].values()) + [cfg.get("translate") or {}, cfg.get("retroachievements") or {}]:
        for k in ("devpassword", "password", "client_secret", "apikey", "deepl_key"):
            if s.get(k):
                s[k] = "••••••••"
    return cfg


def strip_masked(new: dict) -> dict:
    """Retire les valeurs masquées renvoyées telles quelles par l'interface."""
    for s in list((new.get("scrapers") or {}).values()) + [new.get("translate") or {}, new.get("retroachievements") or {}]:
        for k in list(s.keys()):
            if s[k] == "••••••••":
                del s[k]
    return new
