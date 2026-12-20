"""Listes de jeux complètes (DAT No-Intro, Redump, FBNeo, MAME…) issues de libretro-database.

Permet de savoir pour chaque système quels jeux existent, lesquels sont présents,
et d'identifier un fichier par son CRC ou son nom.
"""
from __future__ import annotations

import re
import threading
import time
import urllib.parse
from difflib import SequenceMatcher
from collections import OrderedDict
from pathlib import Path

from .util import CACHE_DIR, HttpError, http_get, norm_title, strip_tags

LDB_RAW = "https://raw.githubusercontent.com/libretro/libretro-database/master/"
DAT_DIR = CACHE_DIR / "dats"
META_FIELDS = ["genre", "developer", "publisher", "releaseyear", "releasemonth", "maxusers", "franchise"]

_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|(\()|(\))|([^\s()"]+)')

REGION_WORDS = {
    "france": "fr", "europe": "eu", "world": "wor", "usa": "us", "japan": "jp", "germany": "de",
    "spain": "sp", "italy": "it", "uk": "uk", "united kingdom": "uk", "korea": "kr", "brazil": "br",
    "australia": "au", "asia": "asi", "netherlands": "nl", "sweden": "se", "canada": "ca", "china": "cn",
    "taiwan": "tw", "russia": "ru", "portugal": "pt", "scandinavia": "nl", "hong kong": "hk",
}

FLAG_PATTERNS = {
    "beta": re.compile(r"\((beta|alpha)[^)]*\)", re.I),
    "proto": re.compile(r"\((proto|prototype)[^)]*\)", re.I),
    "demo": re.compile(r"\((demo|sample|kiosk)[^)]*\)", re.I),
    "unl": re.compile(r"\(unl\)", re.I),
    "pirate": re.compile(r"\(pirate\)|\(bootleg", re.I),
    "hack": re.compile(r"\(hack\)|\[h\d*[^\]]*\]|\bhack\b", re.I),
    "bios": re.compile(r"\[bios\]|\(bios\)", re.I),
    "program": re.compile(r"\((program|test program|enhancement chip|application)[^)]*\)", re.I),
    "aftermarket": re.compile(r"\(aftermarket\)|\(homebrew\)", re.I),
    # codes GoodTools / TOSEC : [h] hack, [b] mauvais dump, [t] trainer, [o] overdump, [T+Fre] traduction
    "bad": re.compile(r"\[b\d*\]|\[o\d*\]|\(bad dump\)", re.I),
    "trainer": re.compile(r"\[t\d*\]|\(trainer\)|\(cheat", re.I),
    "translation": re.compile(r"\[T[+-]|\(translated|\(traduction|\(trad\.", re.I),
}


def parse_clrmamepro(text: str) -> list[dict]:
    """Analyse un DAT au format clrmamepro -> liste de jeux."""
    games = []
    stack: list = []
    cur: dict | list | None = None
    key: str | None = None
    pending_key: str | None = None
    for m in _TOKEN.finditer(text):
        s, lp, rp, w = m.groups()
        if lp:
            new: dict = {}
            if cur is None:
                stack.append((None, pending_key))
            else:
                stack.append((cur, pending_key))
            cur = new
            pending_key = None
            key = None
            continue
        if rp:
            if not stack:
                continue
            parent, pk = stack.pop()
            if parent is None:
                if pk == "game" or pk == "machine":
                    games.append(cur)
                cur = None
            else:
                if pk == "rom" or pk == "disk":
                    parent.setdefault("roms", []).append(cur)
                else:
                    parent[pk] = cur
                cur = parent
            key = None
            continue
        tok = s if s is not None else w
        if cur is None:
            pending_key = tok
            continue
        if key is None:
            key = tok
            pending_key = tok
        else:
            if key not in cur:
                cur[key] = tok
            key = None
            pending_key = None
    return games


def name_flags(name: str) -> set[str]:
    return {f for f, rx in FLAG_PATTERNS.items() if rx.search(name)}


def name_regions(name: str) -> list[str]:
    out = []
    for grp in re.findall(r"\(([^)]*)\)", name):
        for part in grp.split(","):
            r = REGION_WORDS.get(part.strip().lower())
            if r and r not in out:
                out.append(r)
    return out


class DatIndex:
    def __init__(self, system: str, games: list[dict], sources: list[str], arcade: bool):
        self.system = system
        self.sources = sources
        self.arcade = arcade
        self.games = []
        self.by_crc: dict[str, int] = {}
        self.by_name: dict[str, int] = {}
        self.by_norm: dict[str, list[int]] = {}
        self.by_compact: dict[str, list[int]] = {}
        seen_names: dict[str, int] = {}
        for g in games:
            name = g.get("name") or g.get("description") or g.get("comment")
            if not name:
                continue
            roms = g.get("roms") or []
            if name in seen_names:  # même jeu sous plusieurs formats (.nes / .unh)
                idx = seen_names[name]
            else:
                idx = len(self.games)
                seen_names[name] = idx
                self.games.append({
                    "name": name,
                    "year": g.get("year") or g.get("releaseyear"),
                    "publisher": g.get("publisher") or g.get("developer") or g.get("manufacturer"),
                    "serial": g.get("serial"),
                    "flags": sorted(name_flags(name)),
                    "regions": name_regions(name),
                    "base": strip_tags(name),
                    "rom_names": [],
                })
                self.by_name.setdefault(name.casefold(), idx)
                gid = g.get("id")  # DAT arcade (Atomiswave, Naomi…) : nom court du set = nom du fichier
                if isinstance(gid, str) and gid and not gid.isdigit():
                    self.by_name.setdefault(gid.casefold(), idx)
                nt = norm_title(name)
                self.by_norm.setdefault(nt, []).append(idx)
                self.by_compact.setdefault(nt.replace(" ", ""), []).append(idx)
            for r in roms:
                crc = (r.get("crc") or "").upper().zfill(8) if r.get("crc") else ""
                if crc and crc != "00000000":
                    self.by_crc.setdefault(crc, idx)
                rn = r.get("name")
                if rn:
                    stem = rn.rsplit(".", 1)[0] if "." in rn else rn
                    self.games[idx]["rom_names"].append(rn)
                    self.by_name.setdefault(stem.casefold(), idx)

    # ------------------------------------------------------------------ correspondances
    def match(self, stem: str, crc: str | None = None) -> tuple[int | None, str]:
        if crc:
            i = self.by_crc.get(crc.upper())
            if i is not None:
                return i, "crc"
        i = self.by_name.get(stem.casefold())
        if i is not None:
            return i, "nom"
        nt = norm_title(stem)
        cands = self.by_norm.get(nt) or self.by_compact.get(nt.replace(" ", ""))
        if cands:
            return self._best(cands, stem), "titre"
        return None, ""

    def _best(self, cands: list[int], stem: str) -> int:
        """Parmi les variantes d'un même titre, celle dont le nom complet ressemble le plus au fichier."""
        low = stem.lower()
        flags_in_stem = name_flags(stem)
        regs = set(name_regions(stem))

        def score(i):
            g = self.games[i]
            sc = SequenceMatcher(None, low, g["name"].lower()).ratio()
            if set(g["flags"]) - flags_in_stem:
                sc -= 0.35
            if regs and regs & set(g["regions"]):
                sc += 0.2
            return sc
        return max(cands, key=score)

    def groups(self) -> dict[str, list[int]]:
        """Regroupement « 1G1R » : variantes d'un même titre."""
        g: dict[str, list[int]] = OrderedDict()
        for i, game in enumerate(self.games):
            key = norm_title(game["name"]) or game["name"].casefold()
            g.setdefault(key, []).append(i)
        return g


_lock = threading.Lock()
_mem: "OrderedDict[str, DatIndex]" = OrderedDict()
_meta_mem: "OrderedDict[str, dict]" = OrderedDict()
_dl_locks: dict[str, threading.Lock] = {}


def _local(path_in_repo: str) -> Path:
    return DAT_DIR / path_in_repo


def _download(path_in_repo: str, force: bool = False) -> Path:
    dest = _local(path_in_repo)
    with _lock:
        lk = _dl_locks.setdefault(path_in_repo, threading.Lock())
    with lk:
        if dest.exists() and not force:
            return dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = LDB_RAW + urllib.parse.quote(path_in_repo)
        body, _ = http_get(url, timeout=120)
        tmp = dest.with_suffix(dest.suffix + ".part")
        tmp.write_bytes(body)
        tmp.replace(dest)
        return dest


def dat_status(info: dict) -> dict:
    lr = info.get("libretro") or {}
    dats = lr.get("dats") or []
    if not dats:
        return {"available": False, "downloaded": False, "files": []}
    files = []
    for d in dats:
        p = _local(d)
        files.append({"path": d, "downloaded": p.exists(),
                      "date": time.strftime("%d/%m/%Y", time.localtime(p.stat().st_mtime)) if p.exists() else None})
    return {"available": True, "downloaded": all(f["downloaded"] for f in files), "files": files}


def _keep_for(key: str, g: dict) -> bool:
    """Une même liste sert parfois à deux systèmes : on la partage (ex. Amiga AGA / Amiga OCS-ECS)."""
    if key in ("amiga1200", "amiga500"):
        aga = "(aga" in (g.get("name") or "").lower()
        return aga if key == "amiga1200" else not aga
    return True


def get_index(info: dict, download: bool = True, force: bool = False) -> DatIndex | None:
    lr = info.get("libretro") or {}
    dats = lr.get("dats") or []
    if not dats:
        return None
    key = info.get("catalog_id") or info["id"]
    with _lock:
        if key in _mem and not force:
            _mem.move_to_end(key)
            return _mem[key]
    games: list[dict] = []
    for d in dats:
        p = _local(d)
        if not p.exists() or force:
            if not download:
                return None
            p = _download(d, force=force)
        games.extend(parse_clrmamepro(p.read_text(encoding="utf-8", errors="replace")))
    games = [g for g in games if _keep_for(key, g)]
    idx = DatIndex(key, games, dats, bool(info.get("arcade")))
    with _lock:
        _mem[key] = idx
        while len(_mem) > 6:
            _mem.popitem(last=False)
    return idx


def get_meta(info: dict) -> dict[str, dict]:
    """Métadonnées libretro (genre, développeur, éditeur, année, joueurs…) indexées par CRC."""
    lr = info.get("libretro") or {}
    sysname = lr.get("meta")
    if not sysname:
        return {}
    with _lock:
        if sysname in _meta_mem:
            return _meta_mem[sysname]
    out: dict[str, dict] = {}
    for f in META_FIELDS:
        try:
            p = _download(f"metadat/{f}/{sysname}.dat")
        except HttpError:
            continue
        for g in parse_clrmamepro(p.read_text(encoding="utf-8", errors="replace")):
            val = g.get(f) or g.get("users")
            for r in g.get("roms") or []:
                crc = (r.get("crc") or "").upper().zfill(8)
                if crc and val:
                    out.setdefault(crc, {})[f] = val
    with _lock:
        _meta_mem[sysname] = out
    return out
