"""Listes de jeux complètes (DAT No-Intro, Redump, FBNeo, MAME…) issues de libretro-database.

Quand libretro n'a pas de liste, d'autres sources la remplacent :
  « mame:hash/x.xml »        liste de logiciels de MAME (petites consoles, ordinateurs)
  « mame:src/mame/x.cpp »    jeux d'une carte d'arcade, déclarés dans le code de MAME
  « batocera:_info.txt »     tableau des jeux que Batocera écrit dans le dossier du système

Permet de savoir pour chaque système quels jeux existent, lesquels sont présents,
et d'identifier un fichier par son CRC ou son nom.
"""
from __future__ import annotations

import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
from collections import OrderedDict
from pathlib import Path

from .util import CACHE_DIR, HttpError, http_get, norm_title, strip_tags

LDB_RAW = "https://raw.githubusercontent.com/libretro/libretro-database/master/"
MAME_RAW = "https://raw.githubusercontent.com/mamedev/mame/mame0289/"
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


_STR = r'"((?:[^"\\]|\\.)*)"'
_MAME_GAME = re.compile(r"\bGAMEL?\s*\(\s*([\d?]+)\s*,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*,[^\"\n]*" + _STR
                        + r"\s*,\s*" + _STR + r"([^\n]*)")


def parse_mame_driver(text: str) -> list[dict]:
    """Jeux déclarés par les macros GAME(…) d'un pilote MAME (hors BIOS et jeux mis en commentaire)."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"^\s*//[^\n]*", "", text, flags=re.M)
    games, bios = [], set()
    for year, sid, parent, machine, maker, title, rest in _MAME_GAME.findall(text):
        if "IS_BIOS_ROOT" in rest or re.search(r"\bV?BIOS\b", title):
            bios.add(sid)
            continue
        g = {"id": sid, "name": title.replace('\\"', '"'), "manufacturer": maker, "machine": machine, "cloneof": parent}
        if year.isdigit():
            g["year"] = year
        games.append(g)
    for g in games:
        if g["cloneof"] == "0" or g["cloneof"] in bios:
            del g["cloneof"]
    return games


def parse_softlist(text: str) -> list[dict]:
    """Liste de logiciels MAME (hash/*.xml)."""
    games = []
    for sw in ET.fromstring(text).iter("software"):
        g = {"id": sw.get("name"), "name": sw.findtext("description") or sw.get("name"),
             "publisher": sw.findtext("publisher"), "year": sw.findtext("year"),
             "roms": [{"name": r.get("name"), "crc": r.get("crc")} for r in sw.iter("rom") if r.get("name")]}
        if sw.get("cloneof"):
            g["cloneof"] = sw.get("cloneof")
        games.append(g)
    return games


def parse_batocera_info(text: str) -> list[dict]:
    """Tableau « Jeu | … | nom.game » de _info.txt ; une ligne en retrait complète le titre du dessus."""
    games, base, seen = [], "", set()
    for line in text.splitlines():
        cells = line.split("|")
        m = re.fullmatch(r"([\w-]+)\.(?:acgame|game)", cells[-1].strip()) if len(cells) > 1 else None
        if not m:
            continue
        title = cells[0].strip()
        if line[:1].isspace():
            title = f"{base} {title}".strip()
        else:
            base = title.split(" (")[0]
        if title and m.group(1) not in seen:
            seen.add(m.group(1))
            games.append({"id": m.group(1), "name": title})
    return games


def _parse(path_in_repo: str, text: str) -> list[dict]:
    if path_in_repo.endswith(".cpp"):
        return parse_mame_driver(text)
    if path_in_repo.endswith(".xml"):
        return parse_softlist(text)
    return parse_clrmamepro(text)


def _batocera_games(info: dict) -> list[dict]:
    from . import config
    root = config.roms_root()
    try:
        return parse_batocera_info((root / info["id"] / "_info.txt").read_text(encoding="utf-8", errors="replace"))
    except (OSError, TypeError):
        return []


def _merge_batocera(mine: list[dict], games: list[dict]) -> list[dict]:
    """Les titres de Batocera priment (ils regroupent mieux les versions) ; année et éditeur viennent de MAME."""
    known = {g.get("id"): g for g in games}
    ids = {g["id"] for g in mine}
    return [{**known.get(g["id"], {}), **g} for g in mine] + [g for g in games if g.get("id") not in ids]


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
        parents: dict[int, str] = {}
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
                nt = norm_title(name)
                self.by_norm.setdefault(nt, []).append(idx)
                self.by_compact.setdefault(nt.replace(" ", ""), []).append(idx)
            gid = g.get("id")  # DAT arcade (Atomiswave, Naomi…) : nom court du set = nom du fichier
            if isinstance(gid, str) and gid and not gid.isdigit():
                self.by_name.setdefault(gid.casefold(), idx)
            if g.get("cloneof"):
                parents.setdefault(idx, g["cloneof"].casefold())
            for r in roms:
                crc = (r.get("crc") or "").upper().zfill(8) if r.get("crc") else ""
                if crc and crc != "00000000":
                    self.by_crc.setdefault(crc, idx)
                rn = r.get("name")
                if rn:
                    stem = rn.rsplit(".", 1)[0] if "." in rn else rn
                    self.games[idx]["rom_names"].append(rn)
                    self.by_name.setdefault(stem.casefold(), idx)
        # version d'un autre jeu, parfois sous un autre titre : rangée avec lui
        self.parents = {i: self.by_name[p] for i, p in parents.items() if self.by_name.get(p, i) != i}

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
            ref = self.games[self.parents.get(i, i)]
            key = norm_title(ref["name"]) or ref["name"].casefold()
            g.setdefault(key, []).append(i)
        return g


_lock = threading.Lock()
_mem: "OrderedDict[str, DatIndex]" = OrderedDict()
_meta_mem: "OrderedDict[str, dict]" = OrderedDict()
_dl_locks: dict[str, threading.Lock] = {}


def _local(path_in_repo: str) -> Path:
    return DAT_DIR / path_in_repo.replace("mame:", "mame/")


def _download(path_in_repo: str, force: bool = False) -> Path:
    dest = _local(path_in_repo)
    with _lock:
        lk = _dl_locks.setdefault(path_in_repo, threading.Lock())
    with lk:
        if dest.exists() and not force:
            return dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        if path_in_repo.startswith("mame:"):
            url = MAME_RAW + urllib.parse.quote(path_in_repo[5:])
        else:
            url = LDB_RAW + urllib.parse.quote(path_in_repo)
        body, _ = http_get(url, timeout=120)
        tmp = dest.with_suffix(dest.suffix + ".part")
        tmp.write_bytes(body)
        tmp.replace(dest)
        return dest


def dat_status(info: dict) -> dict:
    lr = info.get("libretro") or {}
    dats = [d for d in lr.get("dats") or [] if not d.startswith("batocera:")]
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
    if key in ("naomi", "naomi2"):
        return g.get("machine", "").startswith("naomi2") == (key == "naomi2")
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
        if d.startswith("batocera:"):
            continue
        p = _local(d)
        if not p.exists() or force:
            if not download:
                return None
            p = _download(d, force=force)
        games.extend(_parse(d, p.read_text(encoding="utf-8", errors="replace")))
    games = [g for g in games if _keep_for(key, g)]
    if any(d.startswith("batocera:") for d in dats):
        games = _merge_batocera(_batocera_games(info), games)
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
