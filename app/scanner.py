"""Inventaire des fichiers de jeux d'un dossier système, avec cache d'empreintes CRC."""
from __future__ import annotations

import os
import re
import sqlite3
import threading
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from .catalog import ADDON_DIRS, IGNORED_FILES, MEDIA_DIRS, read_extensions
from .util import CACHE_DIR

MAX_HASH_SIZE = 64 * 1024 * 1024  # au-delà : identification par nom uniquement
MAX_DEPTH = 3


@dataclass
class RomFile:
    rel: str            # "./sous/dossier/jeu.zip"
    name: str           # "jeu.zip"
    stem: str           # "jeu"
    ext: str            # ".zip"
    size: int
    mtime: float
    is_dir: bool = False
    children: list[str] = field(default_factory=list)  # fichiers référencés par .m3u/.cue


def _read_refs(p: Path) -> list[str]:
    """Fichiers référencés par un .m3u, .cue ou .gdi (pour ne pas les compter en double)."""
    refs = []
    try:
        txt = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return refs
    ext = p.suffix.lower()
    for line in txt.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ext == ".m3u":
            refs.append(line.replace("\\", "/"))
        elif ext == ".cue":
            m = re.match(r'FILE\s+"([^"]+)"', line, re.I) or re.match(r"FILE\s+(\S+)", line, re.I)
            if m:
                refs.append(m.group(1))
        elif ext == ".gdi":
            m = re.match(r'\d+\s+\d+\s+\d+\s+\d+\s+"?([^"]+?)"?\s+\d+$', line)
            if m:
                refs.append(m.group(1))
    return refs


def scan_system(system_dir: Path, info: dict) -> list[RomFile]:
    exts = read_extensions(system_dir, info)
    roms: list[RomFile] = []
    referenced: set[str] = set()

    def walk(d: Path, depth: int):
        try:
            entries = list(os.scandir(d))
        except OSError:
            return
        for e in entries:
            name = e.name
            low = name.lower()
            if name.startswith(".") or low in IGNORED_FILES or low.startswith("_info"):
                continue
            if e.is_dir(follow_symlinks=False):
                if low in MEDIA_DIRS or low in ADDON_DIRS:
                    continue
                ext = os.path.splitext(low)[1]
                if ext and ext in exts:  # dossier-jeu (ex. Jeu.ps3, Jeu.pc, Jeu.wine)
                    st = e.stat()
                    p = Path(e.path)
                    roms.append(RomFile("./" + p.relative_to(system_dir).as_posix(), name,
                                        name[: -len(ext)], ext, 0, st.st_mtime, True))
                elif depth < MAX_DEPTH:
                    walk(Path(e.path), depth + 1)
                continue
            ext = os.path.splitext(low)[1]
            if ext not in exts:
                continue
            st = e.stat()
            p = Path(e.path)
            rf = RomFile("./" + p.relative_to(system_dir).as_posix(), name, name[: -len(ext)] if ext else name,
                         ext, st.st_size, st.st_mtime)
            if ext in (".m3u", ".cue", ".gdi"):
                refs = _read_refs(p)
                rf.children = refs
                for r in refs:
                    referenced.add((p.parent / r).resolve().as_posix().casefold())
            roms.append(rf)

    walk(system_dir, 0)
    if referenced:
        kept = []
        for r in roms:
            full = (system_dir / r.rel[2:]).resolve().as_posix().casefold()
            if full in referenced and r.ext not in (".m3u",):
                continue
            kept.append(r)
        roms = kept
    roms.sort(key=lambda r: r.rel.casefold())
    return roms


def quick_count(system_dir: Path, info: dict) -> int:
    """Comptage rapide (niveau supérieur + un sous-niveau) pour le tableau de bord."""
    exts = read_extensions(system_dir, info)
    n = 0
    try:
        for e in os.scandir(system_dir):
            low = e.name.lower()
            if low.startswith(".") or low in IGNORED_FILES or low.startswith("_info"):
                continue
            ext = os.path.splitext(low)[1]
            if e.is_dir(follow_symlinks=False):
                if low in MEDIA_DIRS or low in ADDON_DIRS:
                    continue
                if ext and ext in exts:
                    n += 1
                    continue
                try:
                    for e2 in os.scandir(e.path):
                        if e2.is_file() and os.path.splitext(e2.name.lower())[1] in exts:
                            n += 1
                except OSError:
                    pass
            elif ext in exts:
                if ext == ".bin" and ".cue" in exts:
                    continue  # pistes de CD : comptées via leur .cue
                n += 1
    except OSError:
        pass
    return n


# --------------------------------------------------------------------------- empreintes

class HashCache:
    def __init__(self):
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(CACHE_DIR / "empreintes.sqlite"), check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS h (path TEXT PRIMARY KEY, size INTEGER, mtime REAL, crc TEXT, inner TEXT)")
        self._db.commit()

    def get(self, full: Path, size: int, mtime: float):
        with self._lock:
            row = self._db.execute("SELECT size, mtime, crc, inner FROM h WHERE path=?", (str(full),)).fetchone()
        if row and row[0] == size and abs(row[1] - mtime) < 1:
            return {"crc": row[2], "inner": row[3]}
        return None

    def put(self, full: Path, size: int, mtime: float, crc: str | None, inner: str | None):
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO h VALUES (?,?,?,?,?)", (str(full), size, mtime, crc, inner))
            self._db.commit()

    def get_many(self, items: list[tuple[Path, int, float]]) -> dict[str, dict]:
        out = {}
        with self._lock:
            for full, size, mtime in items:
                row = self._db.execute("SELECT size, mtime, crc, inner FROM h WHERE path=?", (str(full),)).fetchone()
                if row and row[0] == size and abs(row[1] - mtime) < 1:
                    out[str(full)] = {"crc": row[2], "inner": row[3]}
        return out


_cache: HashCache | None = None


def hash_cache() -> HashCache:
    global _cache
    if _cache is None:
        _cache = HashCache()
    return _cache


def compute_crc(full: Path, ext: str) -> tuple[str | None, str | None]:
    """CRC32 du jeu. Pour un ZIP, lu dans l'en-tête (instantané, sans décompresser)."""
    if ext == ".zip":
        try:
            with zipfile.ZipFile(full) as z:
                infos = [i for i in z.infolist() if not i.is_dir()]
                if not infos:
                    return None, None
                best = max(infos, key=lambda i: i.file_size)
                return f"{best.CRC:08X}", best.filename
        except (zipfile.BadZipFile, OSError, ValueError):
            return None, None
    if ext in (".7z", ".rar", ".chd", ".iso", ".rvz", ".wbfs", ".cso", ".pbp", ".m3u", ".cue", ".gdi", ".xci", ".nsp"):
        return None, None
    try:
        if full.stat().st_size > MAX_HASH_SIZE:
            return None, None
        crc = 0
        with open(full, "rb") as f:
            while True:
                b = f.read(1 << 20)
                if not b:
                    break
                crc = zlib.crc32(b, crc)
        return f"{crc & 0xFFFFFFFF:08X}", None
    except OSError:
        return None, None
