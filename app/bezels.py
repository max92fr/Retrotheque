"""Décors latéraux (bezels) de The Bezel Project, au format des décorations Batocera.

Batocera cherche le décor d'un jeu dans /userdata/decorations/<pack>/games/<système>/<nom de la ROM>.png
(et le décor par défaut d'un système dans systems/<système>.png). Le pack « thebezelproject » utilise
le gabarit default.info (image 1920×1080, zone de jeu 4:3 au centre).

The Bezel Project publie un dépôt GitHub par système, avec des images nommées d'après les noms No-Intro
(ou les noms de sets MAME pour l'arcade). Retrothèque télécharge uniquement les décors de VOS jeux et les
enregistre sous le nom exact de vos fichiers : un jeu nommé autrement que dans No-Intro trouve donc
quand même son décor.
"""
from __future__ import annotations

import json
import os
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config, dats
from .catalog import system_info
from .util import CACHE_DIR, http_get, http_json, norm_title

PACK = "thebezelproject"
RAW = "https://raw.githubusercontent.com/thebezelproject/{repo}/master/{path}"
TREE = "https://api.github.com/repos/thebezelproject/{repo}/git/trees/master?recursive=1"

# Dossier Batocera -> suffixe du dépôt bezelproject-<suffixe>
REPOS = {
    "3do": "3DO", "amiga500": "Amiga", "amiga1200": "Amiga", "amstradcpc": "AmstradCPC", "gx4000": "AmstradGX4000",
    "apple2": "AppleII", "arcadia": "Arcadia2001", "atari2600": "Atari2600", "atari5200": "Atari5200",
    "atari7800": "Atari7800", "atari800": "Atari800", "jaguar": "AtariJaguar", "lynx": "AtariLynx",
    "atarist": "AtariST", "xegs": "AtariXEGS", "atomiswave": "Atomiswave", "c64": "C64", "amigacd32": "CD32",
    "amigacdtv": "CDTV", "cdi": "CDiMono1", "channelf": "ChannelF", "colecovision": "ColecoVision",
    "daphne": "Daphne", "dreamcast": "Dreamcast", "fds": "FDS", "fmtowns": "FMTownsMarty", "gb": "GB", "gba": "GBA",
    "gbc": "GBC", "gamecube": "GC", "vectrex": "GCEVectrex", "gamegear": "GameGear", "intellivision": "Intellivision",
    "mame": "MAME", "fbneo": "MAME", "neogeo": "MAME", "msx1": "MSX", "msx2": "MSX2", "msx2+": "MSX2Plus",
    "msxturbor": "MSXTurbo", "mastersystem": "MasterSystem", "megadrive": "MegaDrive", "3ds": "N3DS", "n64": "N64",
    "n64dd": "N64DD", "nds": "NDS", "nes": "NES", "neogeocd": "NG-CD", "ngp": "NGP", "ngpc": "NGPC", "naomi": "Naomi",
    "pcenginecd": "PCE-CD", "pcengine": "PCEngine", "pcfx": "PCFX", "ps2": "PS2", "psx": "PSX", "pico": "Pico",
    "scv": "SCV", "snes": "SNES", "saturn": "Saturn", "scummvm": "ScummVM", "sega32x": "Sega32X",
    "segacd": "SegaCD", "megacd": "SegaCD", "sufami": "SufamiTurbo", "supergrafx": "SuperGrafx",
    "supervision": "Supervision", "trs80": "TRS-80", "o2em": "Videopac", "videopacplus": "Videopac",
    "virtualboy": "Virtualboy", "wii": "Wii", "wswan": "WonderSwan", "wswanc": "WonderSwanColor",
    "x68000": "X68000", "zx81": "ZX81", "zxspectrum": "ZXSpectrum",
}


def decorations_root() -> Path | None:
    root = config.roms_root()
    return root.parent / "decorations" if root else None


def pack_dir() -> Path | None:
    d = decorations_root()
    return d / PACK if d else None


def games_dir(sid: str) -> Path | None:
    p = pack_dir()
    return p / "games" / sid if p else None


def game_bezel(sid: str, stem: str) -> Path | None:
    d = games_dir(sid)
    return d / f"{stem}.png" if d else None


def repo_for(sid: str) -> str | None:
    suffix = REPOS.get(sid) or REPOS.get(system_info(sid).get("catalog_id") or "")
    if not suffix:
        return None
    return ("bezelprojectSA-" if config.get("bezel_style") == "sa" else "bezelproject-") + suffix


def repo_files(repo: str) -> dict:
    """Liste des décors du dépôt (mise en cache 7 jours) : {"games": {nom: chemin}, "system": chemin}."""
    cache = CACHE_DIR / "bezels" / f"{repo}.json"
    if cache.exists() and time.time() - cache.stat().st_mtime < 7 * 86400:
        return json.loads(cache.read_text(encoding="utf-8"))
    tree = http_json(TREE.format(repo=repo), timeout=60)
    games, system = {}, None
    for e in tree.get("tree", []):
        p = e["path"]
        if not p.lower().endswith(".png") or not p.startswith("retroarch/overlay/"):
            continue
        parts = p.split("/")
        if len(parts) == 3:
            system = p
        elif len(parts) >= 4:
            games[Path(p).stem] = p
    out = {"games": games, "system": system}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out), encoding="utf-8")
    return out


def _index(names: list[str]) -> tuple[dict, dict]:
    exact = {n.casefold(): n for n in names}
    norm: dict[str, list[str]] = {}
    for n in names:
        k = norm_title(n)
        norm.setdefault(k, []).append(n)
        norm.setdefault(k.replace(" ", ""), []).append(n)
    return exact, norm


def match(row: dict, exact: dict, norm: dict) -> str | None:
    """Décor correspondant à un jeu : nom exact, puis nom No-Intro, puis titre (même région de préférence)."""
    for cand in (row["stem"], (row.get("dat") or {}).get("name")):
        if cand and cand.casefold() in exact:
            return exact[cand.casefold()]
    ref = (row.get("dat") or {}).get("name") or row["stem"]
    k = norm_title(ref)
    lst = norm.get(k) or norm.get(k.replace(" ", ""))
    if not lst:
        return None
    regs = set(dats.name_regions(ref))
    return max(lst, key=lambda n: (bool(regs & set(dats.name_regions(n))), -len(n)))


def status(sid: str, rows: list[dict]) -> dict:
    repo = repo_for(sid)
    gd = games_dir(sid)
    installed = {p.stem.casefold(): p for p in gd.glob("*.png")} if gd and gd.is_dir() else {}
    present = [r for r in rows if r["exists"]]
    have = sum(1 for r in present if r["stem"].casefold() in installed)
    stems = {r["stem"].casefold() for r in present}
    orphans = [p.name for k, p in installed.items() if k not in stems]
    out = {"repo": repo, "pack": PACK, "dir": str(gd) if gd else None, "games": len(present), "installed": have,
           "orphans": len(orphans), "orphan_samples": orphans[:20],
           "system_bezel": bool(pack_dir() and (pack_dir() / "systems" / f"{sid}.png").exists())}
    if repo:
        try:
            files = repo_files(repo)
            exact, norm = _index(list(files["games"]))
            out["available"] = sum(1 for r in present if r["stem"].casefold() not in installed and match(r, exact, norm))
            out["repo_total"] = len(files["games"])
        except Exception as e:
            out["error"] = f"The Bezel Project injoignable : {e}"
    return out


def install(sid: str, rows: list[dict], job, overwrite: bool = False) -> None:
    repo = repo_for(sid)
    if not repo:
        raise RuntimeError("Pas de décors The Bezel Project pour ce système")
    files = repo_files(repo)
    exact, norm = _index(list(files["games"]))
    gd = games_dir(sid)
    gd.mkdir(parents=True, exist_ok=True)
    todo = []
    for r in rows:
        if not r["exists"]:
            continue
        dest = gd / f"{r['stem']}.png"
        if dest.exists() and not overwrite:
            continue
        name = match(r, exact, norm)
        if name:
            todo.append((dest, files["games"][name], name))
        else:
            job.count("sans décor")
    job.total = len(todo)

    def dl(item):
        dest, path, _name = item
        if job.cancelled:
            return False
        data, _ = http_get(RAW.format(repo=repo, path=urllib.parse.quote(path)), timeout=60)
        if not data.startswith(b"\x89PNG"):
            return False
        tmp = dest.with_suffix(".part")
        tmp.write_bytes(data)
        os.replace(tmp, dest)
        return True

    with ThreadPoolExecutor(max_workers=6) as ex:
        for item, ok in zip(todo, ex.map(lambda it: _safe(dl, it), todo)):
            job.count("installés" if ok else "échecs")
            if ok and item[2] != item[0].stem:
                job.add_log("ok", f"{item[0].stem} ← {item[2]}")
            job.step(item[0].stem)
    # décor par défaut du système
    sysdir = pack_dir() / "systems"
    sp = sysdir / f"{sid}.png"
    if files.get("system") and not sp.exists():
        sysdir.mkdir(parents=True, exist_ok=True)
        data, _ = http_get(RAW.format(repo=repo, path=urllib.parse.quote(files["system"])), timeout=60)
        if data.startswith(b"\x89PNG"):
            sp.write_bytes(data)
            job.count("décor du système")
    _ensure_default()


def _safe(fn, item):
    try:
        return fn(item)
    except Exception:
        return False


def _ensure_default():
    """Le pack a besoin d'un default.info (gabarit 1920×1080, zone 4:3) : on le crée s'il manque."""
    p = pack_dir()
    info = p / "default.info"
    if not info.exists():
        p.mkdir(parents=True, exist_ok=True)
        info.write_text(json.dumps({"width": 1920, "height": 1080, "top": 0, "left": 240, "bottom": 0, "right": 240,
                                    "opacity": 1.0, "messagex": 0.22, "messagey": 0.12}, indent=3), encoding="utf-8")


def orphans(sid: str, rows: list[dict]) -> list[Path]:
    gd = games_dir(sid)
    if not gd or not gd.is_dir():
        return []
    stems = {r["stem"].casefold() for r in rows if r["exists"]}
    return [p for p in gd.glob("*.png") if p.stem.casefold() not in stems]
