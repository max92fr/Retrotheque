"""Catalogue des systèmes Batocera et identification des dossiers."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .util import DATA_DIR

ALIASES = {
    "genesis": "megadrive", "msx": "msx1", "sfc": "snes", "famicom": "nes", "tg16": "pcengine",
    "turbografx16": "pcengine", "pce": "pcengine", "gc": "gamecube", "ngc": "gamecube",
    "ps1": "psx", "playstation": "psx", "arcade": "mame", "fba": "fbneo", "md": "megadrive",
    "sms": "mastersystem", "gg": "gamegear", "32x": "sega32x", "dc": "dreamcast", "amiga": "amiga500",
    "cpc": "amstradcpc", "zx": "zxspectrum", "spectrum": "zxspectrum", "a2600": "atari2600",
    "playstation2": "ps2", "playstation3": "ps3", "supernintendo": "snes", "supernes": "snes", "segagenesis": "megadrive",
    "segacd": "megacd", "astrocde": "astrocade", "bbc": "bbcmicro", "o2em": "odyssey2",
}

# Systèmes absents de la liste de Batocera, et noms propres à certains dossiers
EXTRA_SYSTEMS = {
    "fpinball": {"name": "Future Pinball", "manufacturer": "Chris Leathley", "year": 2005, "hardware": "pinball",
                 "platforms": [], "ss_id": None},
    "switch": {"name": "Nintendo Switch", "manufacturer": "Nintendo", "year": 2017, "hardware": "console",
               "platforms": ["switch"], "ss_id": 225,
               "libretro": {"dats": ["dat/Nintendo - Nintendo Switch.dat"], "thumbs": "Nintendo - Nintendo Switch"}},
}
FOLDER_NAMES = {"segacd": "Mega-CD", "megacd": "Mega-CD", "nes": "NES", "snes": "Super NES", "switch": "Switch"}
# Rubrique de la barre latérale, à la place du constructeur
GROUPS = {"pinball": "Flippers"}

# Extensions génériques si _info.txt est absent
GENERIC_EXT = {".zip", ".7z", ".chd", ".iso", ".cue", ".m3u", ".bin", ".rvz", ".gdi", ".cdi", ".pbp",
               ".cso", ".nes", ".sfc", ".smc", ".gb", ".gbc", ".gba", ".n64", ".z64", ".v64", ".md",
               ".gen", ".sms", ".gg", ".pce", ".nds", ".3ds", ".a26", ".lnx", ".adf", ".ipf", ".hdf",
               ".dsk", ".tap", ".tzx", ".st", ".msa", ".xci", ".nsp", ".wbfs", ".wad", ".squashfs",
               ".sh", ".pc", ".wine", ".ps3", ".exe", ".lnk", ".xex", ".wua", ".wud", ".wux", ".rpx",
               ".swf", ".mp4",
               # formats propres à Batocera (jeux en dossier compressé, ports, consoles récentes…)
               ".wsquashfs", ".wtgz", ".psn", ".psvita", ".game", ".daphne", ".cannonball", ".pico8", ".tic",
               ".solarus", ".easyrpg", ".openbor", ".pak", ".zar", ".scummvm", ".dosbox", ".singe", ".ldb"}

# Extensions par système quand _info.txt est absent (listes de Batocera)
SYSTEM_EXT = {
    "windows": {".pc", ".wine", ".wsquashfs", ".wtgz", ".exe", ".lnk", ".bat", ".cmd"},
    "windows_installers": {".exe", ".iso", ".msi"},
    "ps3": {".ps3", ".psn", ".squashfs"},
    "psvita": {".psvita", ".zip"},
    "steam": {".steam"},
    "flatpak": {".flatpak"},
    "lindbergh": {".game"},
    "singe": {".singe", ".daphne"},
    "daphne": {".daphne", ".squashfs"},
}

# Fichiers et dossiers jamais considérés comme des jeux
IGNORED_FILES = {"gamelist.xml", "gamelist.xml.old", "_info.txt", "desktop.ini", "thumbs.db",
                 "steam.steam"}  # lanceur créé par Batocera, pas un jeu
# Dossiers de mises à jour / DLC (ex. switch_updates de Batocera) : ce ne sont pas des jeux
ADDON_DIRS = {"switch_updates", "updates", "update", "dlc", "dlcs"}

MEDIA_DIRS = {"images", "videos", "manuals", "magazines", "maps", "media", "downloaded_images",
              "downloaded_videos", "downloaded_media", "snap", "snaps", "wheel", "box", "boxart",
              "marquees", "screenshots", "titles", "fanart", "covers", "bezels", "mixes", "screenshot",
              "box - 3d", "box - front", "box - back", "clear logo", "theme", "banner", "cart - front",
              "fanart - background", "screenshot - gameplay", "screenshot - game title", "arcade - marquee",
              ".retrotheque"}


@lru_cache(maxsize=1)
def systems() -> dict:
    return {**EXTRA_SYSTEMS, **json.loads((DATA_DIR / "systems.json").read_text(encoding="utf-8"))}


def _name_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


@lru_cache(maxsize=1)
def _by_name() -> dict:
    """Noms complets -> système : « PlayStation 2 », « Sony - PlayStation 2 », « Nintendo Game Boy »…"""
    out: dict[str, str] = {}
    for sid, d in systems().items():
        thumbs = (d.get("libretro") or {}).get("thumbs") or ""
        for n in (d["name"], f"{d.get('manufacturer', '')} {d['name']}", thumbs):
            k = _name_key(n)
            if not k:
                continue
            if out.setdefault(k, sid) != sid and k == _name_key(d["name"]):
                out[k] = sid  # le nom exact d'un système prime sur un nom composé
    return out


def system_by_name(name: str) -> str | None:
    """Identifiant du système portant ce nom complet, ou None."""
    return _by_name().get(_name_key(name))


def system_info(folder: str) -> dict:
    """Informations d'un dossier de ROMs (nom, constructeur, année, ids…)."""
    key = folder.lower()
    data = systems()
    sid = key if key in data else ALIASES.get(key) or ALIASES.get(_name_key(key)) or system_by_name(key)
    if sid and sid in data:
        info = dict(data[sid])
        info["id"] = folder
        info["catalog_id"] = sid
        info["known"] = True
        info["name"] = FOLDER_NAMES.get(key, info["name"])
        info["group"] = GROUPS.get(info.get("hardware")) or info.get("manufacturer", "")
        return info
    return {"id": folder, "catalog_id": None, "known": False, "name": folder, "manufacturer": "",
            "year": None, "hardware": "", "platforms": [], "ss_id": None}


_EXT_RE = re.compile(r'accepted:\s*"([^"]+)"', re.I)
_EXT_RE_FR = re.compile(r'permises:\s*"([^"]+)"', re.I)
# format récent : une ligne par émulateur, « - amiberry/A500: .adf .adz .hdf .lha … »
_EXT_LINE = re.compile(r'^-[ \t]*[^:\n]+:[ \t]*((?:\.[\w+-]+[ \t]*)+)$', re.M)


def read_extensions(system_dir: Path, info: dict) -> set[str]:
    """Extensions acceptées, d'après _info.txt (généré par Batocera)."""
    f = system_dir / "_info.txt"
    try:
        txt = f.read_text(encoding="utf-8", errors="replace")
        m = _EXT_RE.search(txt) or _EXT_RE_FR.search(txt)
        lines = _EXT_LINE.findall(txt)
        if not m and lines:
            exts = {e.lower() for ln in lines for e in ln.split() if e.startswith(".")}
            if exts:
                return exts
        if m:
            exts = {e.strip().lower() for e in re.split(r"[\s,;]+", m.group(1)) if e.strip().startswith(".")}
            if exts:
                return exts
    except OSError:
        pass
    if info.get("extensions"):
        return set(info["extensions"])
    key = info.get("catalog_id") or system_dir.name
    if key in SYSTEM_EXT:
        return set(SYSTEM_EXT[key])
    return set(GENERIC_EXT)
