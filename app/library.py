"""Logique métier : vue d'ensemble, détail d'un système, fiche jeu, enregistrement, scraping."""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

from . import arcade, config, dats, launchbox, media, remote, translate, trash
from .catalog import ADDON_DIRS, system_info
from .config import MEDIA_TAGS, TEXT_FIELDS
from .gamelist import Gamelist, lock_for, norm_path
from .scanner import compute_crc, hash_cache, quick_count, scan_system
from .scrapers import run_search
from .util import CACHE_DIR, guess_lang, norm_title, now_stamp, pretty_name, safe_join

# --------------------------------------------------------------------------- chemins


def system_dir(sid: str) -> Path:
    root = config.roms_root()
    if not root:
        raise FileNotFoundError("Dossier des ROMs non configuré")
    if not sid or "/" in sid or "\\" in sid or sid.startswith("."):
        raise ValueError("Système invalide")
    d = root / sid
    if not d.is_dir():
        raise FileNotFoundError(f"Dossier introuvable : {sid}")
    return d


def move_to_trash(sysdir: Path, target: Path, stamp: str | None = None) -> str:
    """Met un fichier à la corbeille (celle du NAS si elle existe, sinon la corbeille interne)."""
    return trash.discard(sysdir, target, stamp)


# --------------------------------------------------------------------------- vue d'ensemble

_overview = {"t": 0.0, "rows": None}
_ov_lock = threading.Lock()


COMP_FILE = CACHE_DIR / "completude.json"
_comp: dict | None = None
_comp_lock = threading.Lock()


def _completion(sid: str, value: dict | None = None):
    """Complétude DAT mémorisée par système (affichée sur le tableau de bord)."""
    global _comp
    with _comp_lock:
        if _comp is None:
            try:
                _comp = json.loads(COMP_FILE.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _comp = {}
        key = f"{config.roms_root()}|{sid}"  # un dossier de test n'écrase pas les chiffres du vrai dossier
        if value is None:
            return _comp.get(key)
        _comp[key] = value
        try:
            COMP_FILE.parent.mkdir(parents=True, exist_ok=True)
            COMP_FILE.write_text(json.dumps(_comp), encoding="utf-8")
        except OSError:
            pass
        return value


def _overview_row(path: Path) -> dict:
    info = system_info(path.name)
    try:
        n = quick_count(path, info)
    except OSError:
        n = 0
    gl = path / "gamelist.xml"
    g = {"exists": False, "games": 0, "desc": 0, "images": 0, "mtime": None}
    if gl.exists():
        try:
            raw = gl.read_bytes()
            g = {"exists": True, "games": raw.count(b"<game>") + raw.count(b"<game "),
                 "desc": raw.count(b"<desc>"), "images": raw.count(b"<image>"),
                 "mtime": gl.stat().st_mtime}
        except OSError:
            pass
    comp = _exact(path.name, n, g)
    if g.get("exact_files") is not None:
        n = g.pop("exact_files")
    return {"id": path.name, "name": info["name"], "manufacturer": info.get("manufacturer", ""),
            "group": info.get("group", ""),
            "year": info.get("year"), "hardware": info.get("hardware", ""), "known": info["known"],
            "files": n, "gamelist": g, "dat": dats.dat_status(info)["available"],
            "arcade": bool(info.get("arcade")), "completion": comp}


def _exact(sid: str, n: int, g: dict):
    """Chiffres exacts mémorisés lors de la dernière ouverture du système (plus fiables que le comptage
    rapide, qui ne voit pas les entrées en double). Corrige `g` en place."""
    comp = _completion(sid)
    st = (comp or {}).get("stats")
    if st and (st["files"] or not n) and g.get("exists") and comp.get("mtime") == g.get("mtime"):
        g.update(games=st["in_gamelist"], desc=st["with_desc"], images=st["with_image"], exact_files=st["files"])
    return comp if comp and comp.get("total") else None


OV_FILE = CACHE_DIR / "apercu.json"
_ov_state = {"refreshing": False, "done": 0, "total": 0}


def _refresh_overview(root: Path):
    try:
        dirs = sorted([Path(e.path) for e in os.scandir(root) if e.is_dir() and not e.name.startswith(".")],
                      key=lambda p: p.name.lower())
        _ov_state.update(done=0, total=len(dirs))
        rows = []

        def one(p):
            r = _overview_row(p)
            _ov_state["done"] += 1
            return r
        ex = ThreadPoolExecutor(max_workers=16)
        futs = [ex.submit(one, p) for p in dirs]
        wait(futs, timeout=45)
        old = {r["id"]: r for r in (_overview["rows"] or [])}
        late = set()
        for p, f in zip(dirs, futs):
            if f.done():
                rows.append(f.result())
            else:  # dossier qui ne répond pas : derniers chiffres connus, relu à la prochaine analyse
                late.add(p.name)
                if p.name in old:
                    rows.append(old[p.name])
        ex.shutdown(wait=False, cancel_futures=True)
        with _ov_lock:
            _overview.update(t=time.time(), rows=rows)
            _dirty.clear()
        if late:
            print("Dossiers trop lents, chiffres précédents conservés :", ", ".join(sorted(late)))
        try:
            OV_FILE.parent.mkdir(parents=True, exist_ok=True)
            OV_FILE.write_text(json.dumps({"root": str(root), "t": time.time(), "rows": rows}), encoding="utf-8")
        except OSError:
            pass
    finally:
        _ov_state["refreshing"] = False


def overview(refresh: bool = False) -> dict:
    """Vue d'ensemble immédiate (cache disque) ; actualisation en arrière-plan."""
    root = config.roms_root()
    if not root:
        return {"systems": [], "refreshing": False}
    with _ov_lock:
        rows = _overview["rows"]
        age = time.time() - _overview["t"]
    if rows is None and OV_FILE.exists():
        try:
            saved = json.loads(OV_FILE.read_text(encoding="utf-8"))
            if saved.get("root") == str(root):
                rows = saved["rows"]
                with _ov_lock:
                    _overview.update(t=saved.get("t", 0), rows=rows)
                age = time.time() - saved.get("t", 0)
        except (OSError, ValueError):
            rows = None
    if (rows is None or refresh or age > 600) and not _ov_state["refreshing"]:
        _ov_state["refreshing"] = True
        threading.Thread(target=_refresh_overview, args=(root,), daemon=True).start()
    if rows is not None:
        _refresh_dirty(rows)
    return {"systems": rows or [], "refreshing": _ov_state["refreshing"],
            "done": _ov_state["done"], "total": _ov_state["total"]}


def invalidate(sid: str | None = None, rescan: bool = False):
    """Marque un système comme modifié. rescan=True force un nouvel inventaire complet."""
    with _ov_lock:
        if sid:
            _dirty.add(sid)
    if rescan and sid:
        _sys_cache.pop(sid, None)


_dirty: set[str] = set()


def _refresh_dirty(rows: list[dict]):
    with _ov_lock:
        todo = list(_dirty)
        _dirty.clear()
    for sid in todo:
        for i, r in enumerate(rows):
            if r["id"] == sid:
                try:
                    rows[i] = _overview_row(system_dir(sid))
                except (OSError, ValueError):
                    pass


# --------------------------------------------------------------------------- détail d'un système

_sys_cache: dict[str, tuple[float, dict]] = {}


def _media_index(sysdir: Path):
    files = media.list_media_files(sysdir)
    return files, media.MediaIndex(sysdir, files, media.list_launchbox_files(sysdir))


def _media_ok(sysdir: Path, rel: str, by_name: dict) -> bool:
    if norm_path(rel).casefold() in by_name:
        return True
    return media.exists_fast(sysdir, rel)


HASHLESS_EXT = (".7z", ".chd", ".iso", ".rvz", ".m3u", ".cue", ".gdi", ".wbfs", ".cso", ".pbp", ".xci", ".nsp", ".rar")


def _make_row(sysdir: Path, rf, el, by_name: dict, crc: str | None, idx, arcade: bool = False) -> dict:
    """Ligne « jeu » : fichier + entrée de gamelist + médias + identification DAT."""
    d = Gamelist.to_dict(el) if el is not None else {}
    med, broken = {}, []
    for tag in MEDIA_TAGS:
        v = d.get(tag)
        if v:
            if (_media_ok(sysdir, v, by_name) if rf is not None else norm_path(v).casefold() in by_name):
                med[tag] = v
            else:
                broken.append(tag)
    if rf is None:  # entrée de gamelist dont le fichier a disparu
        p = norm_path(el.findtext("path") or "")
        return {"rel": "./" + p, "file": Path(p).name, "stem": Path(p).stem, "ext": Path(p).suffix.lower(),
                "size": 0, "is_dir": False, "in_gamelist": True, "crc": None,
                "name": d.get("name", ""), "desc": d.get("desc", ""),
                **{f: d.get(f, "") for f in TEXT_FIELDS if f not in ("name", "desc")},
                "favorite": d.get("favorite") == "true", "hidden": d.get("hidden") == "true", "media": med, "broken": [],
                "linkable": {}, "dat": None, "ssid": d.get("_ssid"), "scrap": d.get("_scrap"), "exists": False}
    dat = None
    if idx:
        i, how = idx.match(rf.stem, crc)
        if i is None and arcade and d.get("name") and any(x.startswith("mame:") for x in idx.sources):
            i, how = idx.match(d["name"])  # nom de fichier propre à un émulateur : on se fie au titre
            how = how and "titre"
        if i is not None:
            dat = {"name": idx.games[i]["name"], "how": how, "i": i}
    titles = tuple(t for t in (d.get("name"), dat and dat["name"]) if t)
    linkable = {k: v for k, v in media.convention_candidates(sysdir, rf.stem, by_name, titles).items() if k not in med}
    return {
        "rel": rf.rel, "file": rf.name, "stem": rf.stem, "ext": rf.ext, "size": rf.size, "is_dir": rf.is_dir,
        "in_gamelist": el is not None, "crc": crc,
        "name": d.get("name") or "", "desc": d.get("desc") or "",
        **{f: d.get(f, "") for f in TEXT_FIELDS if f not in ("name", "desc")},
        "favorite": d.get("favorite") == "true", "hidden": d.get("hidden") == "true",
        "media": med, "broken": broken, "linkable": linkable, "dat": dat,
        "ssid": d.get("_ssid"), "scrap": d.get("_scrap"), "exists": True,
        "hashable": (not arcade and not rf.is_dir and rf.ext not in HASHLESS_EXT and rf.size <= 64 * 1024 * 1024),
        "desc_lang": guess_lang(d.get("desc") or ""),
    }


# --------------------------------------------------------------------------- variantes

VARIANT_KEYS = ("flags", "regions", "group", "board", "variants", "primary", "parent_set", "ra")
ARCADE_REGIONS = [("world", "wor"), ("euro", "eu"), ("europe", "eu"), ("usa", "us"), ("us ", "us"), ("japan", "jp"),
                  ("asia", "asi"), ("korea", "kr"), ("brazil", "br"), ("hispanic", "sp"), ("taiwan", "tw"),
                  ("hong kong", "hk"), ("france", "fr"), ("germany", "de"), ("italy", "it"), ("spain", "sp")]
NEVER_PRIMARY = {"copie", "bad", "trainer"}


def _arcade_regions(desc: str) -> list[str]:
    out = []
    for grp in re.findall(r"\(([^)]*)\)", desc or ""):
        g = grp.lower() + " "
        for word, code in ARCADE_REGIONS:
            if g.startswith(word) or f", {word}" in g or f" {word} " in f" {g}":
                if code not in out:
                    out.append(code)
    return out


def compute_variants(sid: str, rows: list[dict]):
    """Regroupe les variantes d'un même jeu et désigne la version principale.

    Consoles : même titre (sans les balises de région/version).
    Arcade : même set parent (clones regroupés), d'après le référentiel du romset.
    Classement : pas de défaut (hack, bêta, copie…), région préférée, déjà dans la gamelist, décrite.
    """
    info = system_info(sid)
    is_arcade = bool(info.get("arcade"))
    rdat = None
    if is_arcade:
        try:
            rdat = arcade.load_dat(sid)
        except Exception:
            rdat = None
    regions = config.get("regions") or []
    secondary = {k for k, v in (config.get("hide") or {}).items() if v} | NEVER_PRIMARY
    groups: dict[str, list] = defaultdict(list)
    for r in rows:
        if not r["exists"]:
            continue
        ref = r["dat"]["name"] if r.get("dat") else r["stem"]
        flags = set(dats.name_flags(r["stem"])) | set(dats.name_flags(ref))
        regs = dats.name_regions(ref) or dats.name_regions(r["stem"])
        m = arcade.DUP_SUFFIX.match(r["stem"])
        if m:
            flags.add("copie")
        board, parent = "", None
        if is_arcade:
            s = rdat.sets.get(m.group(1) if m else r["stem"]) if rdat else None
            if s:
                parent = s.cloneof
                key = (s.cloneof or s.name).lower()
                board = s.board
                txt = f"{s.comment} {s.desc}".lower()
                if s.isbios:
                    flags.add("bios")
                if "hack" in txt:
                    flags.add("hack")
                if "bootleg" in txt:
                    flags.add("pirate")
                if "prototype" in txt:
                    flags.add("proto")
                if re.search(r"\bdemo\b", txt):
                    flags.add("demo")
                regs = _arcade_regions(s.desc)
            else:
                key = (m.group(1) if m else r["stem"]).lower()
                lbm = launchbox.mame_info(m.group(1) if m else r["stem"]) if launchbox.ready() else None
                if lbm:  # pas de référentiel : informations MAME de la base LaunchBox
                    parent = lbm["cloneof"]
                    key = (lbm["cloneof"] or key).lower()
                    board = arcade.board_of(lbm["source"])
                    for flag, col in (("pirate", "bootleg"), ("hack", "hack"), ("proto", "proto")):
                        if lbm[col]:
                            flags.add(flag)
        else:
            key = norm_title(ref) or r["stem"].casefold()
        r.update(flags=sorted(flags), regions=regs, group=key, board=board, parent_set=parent)
        groups[key].append(r)

    def score(r):
        bad = len(set(r["flags"]) & secondary)
        reg = min((regions.index(x) for x in r["regions"] if x in regions), default=len(regions))
        return (bad, reg, 0 if r.get("parent_set") is None else 1, 0 if r["in_gamelist"] else 1,
                0 if r["desc"] else 1, len(r["file"]))
    for members in groups.values():
        members.sort(key=score)
        for i, r in enumerate(members):
            r["variants"] = len(members)
            r["primary"] = i == 0


def compute_stats(rows: list[dict]) -> dict:
    present = [r for r in rows if r["exists"]]
    return {
        "files": len(present),
        "in_gamelist": sum(1 for r in present if r["in_gamelist"]),
        "not_in_gamelist": sum(1 for r in present if not r["in_gamelist"]),
        "with_desc": sum(1 for r in present if r["desc"].strip()),
        "with_image": sum(1 for r in present if r["media"].get("image") or r["media"].get("thumbnail")),
        "with_video": sum(1 for r in present if r["media"].get("video")),
        "ghosts": sum(1 for r in rows if not r["exists"]),
        "broken_media": sum(len(r["broken"]) for r in rows),
        "identified": sum(1 for r in present if r["dat"]),
        "hashed": sum(1 for r in present if r["crc"]),
        "hashable": sum(1 for r in present if r.get("hashable")),
        "desc_foreign": sum(1 for r in present if r.get("desc_lang") and r["desc_lang"] != config.get("language", "fr")),
        "secondary": sum(1 for r in present if r.get("primary") is False),
        "secondary_visible": sum(1 for r in present if r.get("primary") is False and not r["hidden"]),
    }


def load_system(sid: str, use_cache: bool = True) -> dict:
    with _ov_lock:  # met aussi à jour la ligne du bandeau latéral (jeux ajoutés depuis)
        _dirty.add(sid)
    if use_cache and sid in _sys_cache and time.time() - _sys_cache[sid][0] < 1800:
        return _sys_cache[sid][1]
    sysdir = system_dir(sid)
    info = system_info(sid)
    roms = scan_system(sysdir, info)
    gl = Gamelist(sysdir)
    _files, by_name = _media_index(sysdir)
    hashes = hash_cache().get_many([(sysdir / r.rel[2:], r.size, r.mtime) for r in roms if not r.is_dir])
    try:
        idx = dats.get_index(info, download=False)
    except Exception:
        idx = None
    rows = []
    seen_paths = set()
    for r in roms:
        crc = (hashes.get(str(sysdir / r.rel[2:])) or {}).get("crc")
        rows.append(_make_row(sysdir, r, gl.find(r.rel), by_name, crc, idx, bool(info.get("arcade"))))
        seen_paths.add(norm_path(r.rel).casefold())
    for el in gl.entries("game"):
        p = norm_path(el.findtext("path") or "")
        if p and p.casefold() not in seen_paths and p.split("/")[0].casefold() not in ADDON_DIRS:
            seen_paths.add(p.casefold())
            rows.append(_make_row(sysdir, None, el, by_name, None, None))
    from . import bezels
    data = {"system": {**{k: v for k, v in info.items() if k != "libretro"}, "dir": str(sysdir),
                       "bezel_repo": bezels.repo_for(sid),
                       "has_thumbs": bool((info.get("libretro") or {}).get("thumbs"))},
            "games": rows, "gamelist": {"exists": gl.existed, "error": gl.error},
            "_by_name": by_name, "_idx": idx}
    _finish(data)
    _sys_cache[sid] = (time.time(), data)
    return data


def _finish(data: dict):
    """(Re)calcule variantes, statistiques et complétude DAT."""
    rows = data["games"]
    compute_variants(data["system"]["id"], rows)
    try:
        from . import retroachievements
        retroachievements.annotate(data["system"]["id"], rows)
    except Exception:
        pass
    data["stats"] = compute_stats(rows)
    idx = data.get("_idx")
    info = system_info(data["system"]["id"])
    dat_info = dats.dat_status(info)
    owned = {r["dat"]["i"] for r in rows if r.get("dat") and "i" in r["dat"]}
    data["_owned"] = owned
    data["missing_count"] = None
    if idx:
        groups = _filtered_groups(idx, owned)
        mc = sum(1 for g in groups.values() if not any(i in owned for i in g))
        data["missing_count"] = mc
        dat_info["total_titles"] = len(groups)
        dat_info["owned_titles"] = len(groups) - mc
    data["dat"] = dat_info
    _save_comp(data)


def _save_comp(data: dict):
    dat_info = data.get("dat") or {}
    comp = {"stats": data["stats"]}
    if dat_info.get("total_titles"):
        comp.update(owned=dat_info["owned_titles"], total=dat_info["total_titles"])
    try:
        comp["mtime"] = (Path(data["system"]["dir"]) / "gamelist.xml").stat().st_mtime
    except OSError:
        comp["mtime"] = None
    _completion(data["system"]["id"], comp)


def _note_file(sid: str, sysdir: Path, rel: str):
    ent = _sys_cache.get(sid)
    if ent:
        ent[1]["_by_name"][norm_path(rel).casefold()] = sysdir / norm_path(rel)


def _update_cached_row(sid: str, row: dict):
    ent = _sys_cache.get(sid)
    if not ent:
        return
    data = ent[1]
    key = norm_path(row["rel"]).casefold()
    for i, r in enumerate(data["games"]):
        if norm_path(r["rel"]).casefold() == key:
            for k in VARIANT_KEYS:  # le regroupement des variantes ne change pas pour une simple édition
                if k in r and k not in row:
                    row[k] = r[k]
            data["games"][i] = row
            break
    else:
        data["games"].append(row)
    data["stats"] = compute_stats(data["games"])
    _save_comp(data)


def _filtered_groups(idx: dats.DatIndex, owned: set[int]) -> dict[str, list[int]]:
    hide = {k for k, v in (config.get("hide") or {}).items() if v}
    out = {}
    for key, members in idx.groups().items():
        keep = [i for i in members if not (set(idx.games[i]["flags"]) & hide)]
        if keep:  # une version masquée mais possédée (bootleg…) suffit à posséder le jeu
            out[key] = members if any(i in owned for i in members) else keep
    return out


def missing(sid: str) -> dict:
    info = system_info(sid)
    idx = dats.get_index(info, download=False)
    if not idx:
        return {"available": dats.dat_status(info)["available"], "loaded": False, "items": []}
    data = load_system(sid)
    owned = data["_owned"]
    regions = config.get("regions") or []
    items = []
    for _key, members in _filtered_groups(idx, owned).items():
        if any(i in owned for i in members):
            continue

        def rank(i):
            regs = idx.games[i]["regions"]
            best = min((regions.index(r) for r in regs if r in regions), default=len(regions))
            return (best, len(idx.games[i]["name"]))
        members_sorted = sorted(members, key=rank)
        g = idx.games[members_sorted[0]]
        regs = []
        for i in members:
            for r in idx.games[i]["regions"]:
                if r not in regs:
                    regs.append(r)
        items.append({"title": pretty_name(g["name"]), "name": g["name"], "variants": len(members),
                      "regions": regs, "year": g.get("year"), "publisher": g.get("publisher"),
                      "flags": g["flags"], "others": [idx.games[i]["name"] for i in members_sorted[1:6]]})
    items.sort(key=lambda x: x["title"].casefold())
    return {"available": True, "loaded": True, "items": items, "sources": idx.sources}


def public_system(data: dict) -> dict:
    return {k: v for k, v in data.items() if not k.startswith("_")}


# --------------------------------------------------------------------------- fiche jeu


def game_row(sid: str, rel: str) -> dict:
    """Recalcule la ligne d'un seul jeu, sans réinventorier tout le dossier."""
    sysdir = system_dir(sid)
    info = system_info(sid)
    full = safe_join(sysdir, rel)
    ent = _sys_cache.get(sid)
    by_name = ent[1]["_by_name"] if ent else _media_index(sysdir)[1]
    idx = ent[1]["_idx"] if ent else dats.get_index(info, download=False)
    gl = Gamelist(sysdir)
    el = gl.find(rel)
    rf = None
    if full.exists():
        from .scanner import RomFile
        st = full.stat()
        ext = full.suffix.lower()
        rf = RomFile("./" + full.relative_to(sysdir).as_posix(), full.name, full.stem, ext,
                     0 if full.is_dir() else st.st_size, st.st_mtime, full.is_dir())
    elif el is None:
        raise FileNotFoundError("Jeu introuvable")
    crc = None
    if rf and not rf.is_dir:
        crc = (hash_cache().get(full, rf.size, rf.mtime) or {}).get("crc")
    row = _make_row(sysdir, rf, el, by_name, crc, idx, bool(info.get("arcade")))
    _update_cached_row(sid, row)
    return row, el


def game_detail(sid: str, rel: str) -> dict:
    row, el = game_row(sid, rel)
    xml = ""
    extra = {}
    if el is not None:
        ET.indent(el, space="  ")
        xml = ET.tostring(el, encoding="unicode")
        known = set(TEXT_FIELDS) | set(MEDIA_TAGS) | {"path", "scrap", "desc"}
        for c in el:
            if c.tag not in known and len(c) == 0 and (c.text or "").strip():
                extra[c.tag] = c.text.strip()
    info = system_info(sid)
    from . import bezels
    b = bezels.game_bezel(sid, row["stem"])
    row["bezel"] = bool(b and b.exists())
    return {**row, "xml": xml, "extra": extra,
            "system": {"id": sid, "name": info["name"], "arcade": bool(info.get("arcade"))}}


def save_game(sid: str, rel: str, fields: dict) -> dict:
    sysdir = system_dir(sid)
    safe_join(sysdir, rel)
    allowed = set(TEXT_FIELDS) | {"favorite", "hidden", "kidgame", "sortname"}
    with lock_for(sysdir):
        gl = Gamelist(sysdir)
        el = gl.ensure(rel)
        for k, v in fields.items():
            if k not in allowed:
                continue
            if k in ("favorite", "hidden", "kidgame"):
                v = "true" if v in (True, "true", 1) else None
            Gamelist.set_field(el, k, v)
        if not el.findtext("name"):
            Gamelist.set_field(el, "name", pretty_name(Path(rel).stem))
        gl.save()
    invalidate(sid)
    return game_detail(sid, rel)


def remove_media(sid: str, rel: str, tag: str, trash_file: bool) -> dict:
    sysdir = system_dir(sid)
    with lock_for(sysdir):
        gl = Gamelist(sysdir)
        el = gl.find(rel)
        if el is not None:
            cur = el.findtext(tag)
            Gamelist.set_field(el, tag, None)
            gl.save()
            if trash_file and cur:
                p = media.resolve(sysdir, cur)
                if p and p.exists():
                    move_to_trash(sysdir, p)
    invalidate(sid)
    return game_detail(sid, rel)


def upload_media(sid: str, rel: str, tag: str, data: bytes) -> dict:
    if tag not in MEDIA_TAGS:
        raise ValueError("Type de média inconnu")
    if not media.is_valid_media(data):
        raise ValueError("Fichier non reconnu")
    sysdir = system_dir(sid)
    stem = Path(rel).stem
    ext = media.guess_ext("", None, data)
    with lock_for(sysdir):
        newrel = media.save_media(sysdir, stem, tag, data, ext)
        _note_file(sid, sysdir, newrel)
        gl = Gamelist(sysdir)
        el = gl.ensure(rel)
        if not el.findtext("name"):
            Gamelist.set_field(el, "name", pretty_name(stem))
        Gamelist.set_field(el, tag, newrel)
        gl.save()
    invalidate(sid)
    return game_detail(sid, rel)


def link_media(sid: str, rel: str) -> dict:
    """Associe les médias existants (convention Batocera) qui ne sont pas référencés."""
    sysdir = system_dir(sid)
    row = game_detail(sid, rel)
    if not row["linkable"]:
        return row
    with lock_for(sysdir):
        gl = Gamelist(sysdir)
        el = gl.ensure(rel)
        if not el.findtext("name"):
            Gamelist.set_field(el, "name", pretty_name(Path(rel).stem))
        for tag, p in row["linkable"].items():
            Gamelist.set_field(el, tag, p)
        gl.save()
    invalidate(sid)
    return game_detail(sid, rel)


# --------------------------------------------------------------------------- scraping


def build_ctx(sid: str, row: dict, query: str | None = None) -> dict:
    info = system_info(sid)
    return {"system": info, "rom": {"rel": row["rel"], "file": row["file"], "stem": row["stem"],
                                     "ext": row["ext"], "size": row["size"]},
            "crc": row.get("crc"), "dat_name": (row.get("dat") or {}).get("name"),
            "dat_how": (row.get("dat") or {}).get("how"), "query": (query or "").strip() or None}


def ensure_crc(sid: str, row: dict) -> dict:
    if row.get("crc") or row["is_dir"] or not row["exists"]:
        return row
    sysdir = system_dir(sid)
    full = sysdir / row["rel"][2:]
    info = system_info(sid)
    if info.get("arcade"):
        return row
    try:
        st = full.stat()
    except OSError:
        return row
    crc, inner = compute_crc(full, row["ext"])
    hash_cache().put(full, st.st_size, st.st_mtime, crc, inner)
    if crc:
        row = {**row, "crc": crc}
        idx = dats.get_index(info, download=False)
        if idx:
            i, how = idx.match(row["stem"], crc)
            if i is not None:
                row["dat"] = {"name": idx.games[i]["name"], "how": how, "i": i}
        _update_cached_row(sid, {k: v for k, v in row.items() if k not in ("xml", "extra", "system")})
    return row


def search(sid: str, rel: str, query: str | None, sources: list[str] | None) -> dict:
    row = game_detail(sid, rel)
    row = ensure_crc(sid, row)
    ctx = build_ctx(sid, row, query)
    res = run_search(config.load(), ctx, sources)
    out = {}
    for src, r in res.items():
        out[src] = {"label": r["label"], "error": r.get("error"),
                    "candidates": [c.to_dict() for c in r["candidates"]]}
    return {"results": out, "ctx": {"crc": ctx["crc"], "dat_name": ctx["dat_name"], "query": ctx["query"]}}


def apply(sid: str, rel: str, fields: dict, media_tokens: dict, sources: dict | None = None) -> dict:
    """Enregistre les champs et télécharge les médias choisis."""
    sysdir = system_dir(sid)
    safe_join(sysdir, rel)
    stem = Path(rel).stem
    saved = {}
    errors = {}

    def dl(item):
        tag, tok = item
        try:
            data, ct = remote.fetch(tok)
            if not media.is_valid_media(data):
                raise ValueError("fichier reçu invalide")
            return tag, data, media.guess_ext("", ct, data), None
        except Exception as e:
            return tag, None, None, str(e)

    items = [(t, k) for t, k in (media_tokens or {}).items() if t in MEDIA_TAGS and k]
    with ThreadPoolExecutor(max_workers=4) as ex:
        downloads = list(ex.map(dl, items))
    with lock_for(sysdir):
        for tag, data, ext, err in downloads:
            if err:
                errors[tag] = err
                continue
            saved[tag] = media.save_media(sysdir, stem, tag, data, ext)
            _note_file(sid, sysdir, saved[tag])
        gl = Gamelist(sysdir)
        el = gl.ensure(rel)
        for k, v in (fields or {}).items():
            if k in TEXT_FIELDS:
                Gamelist.set_field(el, k, v)
        for tag, p in saved.items():
            Gamelist.set_field(el, tag, p)
        if not el.findtext("name"):
            Gamelist.set_field(el, "name", pretty_name(stem))
        stamp = now_stamp()
        for src, gid in (sources or {}).items():
            if src == "screenscraper" and gid and str(gid).isdigit():
                el.set("id", str(gid))
            label = {"screenscraper": "ScreenScraper", "libretro": "Libretro", "arcadedb": "ArcadeDB",
                     "thegamesdb": "TheGamesDB", "igdb": "IGDB", "launchbox": "LaunchBox",
                     "wikipedia": "Wikipedia", "emumovies": "EmuMovies"}.get(src, src)
            Gamelist.mark_scraped(el, label, stamp)
        gl.save()
    invalidate(sid)
    detail = game_detail(sid, rel)
    detail["apply_errors"] = errors
    return detail


def auto_scrape_row(sid: str, row: dict, cfg: dict) -> dict:
    """Scraping automatique d'un jeu selon les priorités. Renvoie un résumé."""
    if row.get("linkable"):  # médias déjà présents dans le dossier : on les lie avant de télécharger
        d = link_media(sid, row["rel"])
        row = {k: v for k, v in d.items() if k not in ("xml", "extra", "system")}
    row = ensure_crc(sid, row)
    ctx = build_ctx(sid, row)
    res = run_search(cfg, ctx, None)
    min_score = float(cfg.get("auto_min_score", 0.82))
    best = {}
    errors = []
    for src, r in res.items():
        if r.get("error"):
            errors.append(f"{r['label']} : {r['error']}")
        cands = [c for c in r["candidates"] if c.score >= min_score]
        if cands:
            best[src] = max(cands, key=lambda c: c.score)
    if not best:
        return {"status": "introuvable", "errors": errors}
    fields = {}
    for f in TEXT_FIELDS:
        if not cfg.get("overwrite_text") and (row.get(f) or "").strip():
            continue
        for src in cfg.get("priority_text") or []:
            c = best.get(src)
            if c and (c.fields.get(f) or "").strip():
                fields[f] = c.fields[f]
                break
    tokens = {}
    for tag, wanted in (cfg.get("auto_media") or {}).items():
        if not wanted:
            continue
        if not cfg.get("overwrite_media") and row["media"].get(tag):
            continue
        for src in cfg.get("priority_media") or []:
            c = best.get(src)
            if c and c.media.get(tag):
                tokens[tag] = c.media[tag][0]["token"]
                break
    target = cfg.get("language", "fr")
    if fields.get("desc") and (cfg.get("translate") or {}).get("auto") and translate.ready()[0]:
        lang = guess_lang(fields["desc"])
        if lang and lang != target:
            try:
                fields["desc"] = translate.translate([fields["desc"]], target)[0]
            except translate.TranslateError as e:
                errors.append(str(e))
    if not fields and not tokens:
        return {"status": "complet", "errors": errors}
    used = {src: c.id for src, c in best.items()
            if any(c.fields.get(f) == v for f, v in fields.items()) or
            any(m["token"] == t for t in tokens.values() for lst in c.media.values() for m in lst)}
    d = apply(sid, row["rel"], fields, tokens, used)
    return {"status": "enrichi", "fields": list(fields), "media": [t for t in tokens if t not in d["apply_errors"]],
            "errors": errors + [f"{t} : {e}" for t, e in d["apply_errors"].items()]}


# --------------------------------------------------------------------------- traduction par lot


def translate_rows(sid: str, rels: list[str] | None, job) -> None:
    """Traduit les descriptions qui ne sont pas dans la langue choisie (par paquets de 20)."""
    target = config.get("language", "fr")
    data = load_system(sid, use_cache=False)
    rows = [g for g in data["games"] if g["exists"] and g["in_gamelist"] and g.get("desc_lang")
            and g["desc_lang"] != target and (rels is None or g["rel"] in rels)]
    job.total = len(rows)
    sysdir = system_dir(sid)
    for i in range(0, len(rows), 20):
        if job.cancelled:
            break
        chunk = rows[i:i + 20]
        out = translate.translate([g["desc"] for g in chunk], target)
        with lock_for(sysdir):
            gl = Gamelist(sysdir)
            for g, txt in zip(chunk, out):
                el = gl.find(g["rel"])
                if el is not None and txt.strip():
                    Gamelist.set_field(el, "desc", txt)
                    job.count("traduites")
            gl.save()
        job.step(chunk[-1]["name"] or chunk[-1]["file"], len(chunk))
    invalidate(sid, rescan=True)


# --------------------------------------------------------------------------- suppression de jeux


def delete_games(sid: str, rels: list[str], with_media: bool = True, force: bool = False) -> dict:
    """Met des jeux à la corbeille : fichier(s), médias propres au jeu, décor, entrée de gamelist."""
    from . import bezels, cleaner  # imports tardifs (dépendances circulaires)
    sysdir = system_dir(sid)
    data = load_system(sid, use_cache=False)
    by_rel = {norm_path(g["rel"]).casefold(): g for g in data["games"]}
    rows = [by_rel[norm_path(r).casefold()] for r in rels if norm_path(r).casefold() in by_rel]
    if not rows:
        raise FileNotFoundError("Jeu introuvable")
    allowed, protected = cleaner.protect(sid, sysdir, data["games"], rows)
    if protected and not force:
        names = ", ".join(r["file"] for r in protected[:5])
        raise ValueError(f"Suppression refusée : {names} est nécessaire à un autre jeu conservé (parent ou BIOS).")
    stamp = now_stamp()
    report = defaultdict(int)
    with lock_for(sysdir):
        gl = Gamelist(sysdir)
        others = set()
        for el in gl.entries("game"):
            if norm_path(el.findtext("path") or "").casefold() not in {norm_path(r["rel"]).casefold() for r in rows}:
                for t in MEDIA_TAGS:
                    v = el.findtext(t)
                    if v:
                        others.add(norm_path(v).casefold())
        for r in (rows if force else allowed):
            full = sysdir / norm_path(r["rel"])
            targets = [full]
            if r["ext"] in (".m3u", ".cue", ".gdi") and full.exists():  # disques et pistes du jeu
                from .scanner import _read_refs
                for ref in _read_refs(full):
                    p = (full.parent / ref)
                    if p.exists() and p not in targets:
                        targets.append(p)
                        if p.suffix.lower() == ".cue":
                            targets += [p.parent / x for x in _read_refs(p) if (p.parent / x).exists()]
            for t in targets:
                if t.exists():
                    move_to_trash(sysdir, t, stamp)
                    report["fichiers"] += 1
            if with_media:
                el = gl.find(r["rel"])
                paths = set(r.get("media", {}).values()) | set(r.get("linkable", {}).values())
                if el is not None:
                    paths |= {el.findtext(t) for t in MEDIA_TAGS if el.findtext(t)}
                for mrel in paths:
                    if norm_path(mrel).casefold() in others:
                        continue  # partagé avec un autre jeu
                    p = media.resolve(sysdir, mrel)
                    if p and p.exists():
                        move_to_trash(sysdir, p, stamp)
                        report["médias"] += 1
                b = bezels.game_bezel(sid, r["stem"])
                if b and b.exists():
                    move_to_trash(sysdir, b, stamp)
                    report["décors"] += 1
            el = gl.find(r["rel"])
            if el is not None:
                import copy
                trash.keep_entries(stamp, sid, [copy.deepcopy(el)])
            if gl.remove(r["rel"]):
                report["entrées"] += 1
            report["jeux"] += 1
        gl.save()
    invalidate(sid, rescan=True)
    return {"report": dict(report), "trash": trash.mode()}


# --------------------------------------------------------------------------- visuels en lot


def refresh_media(sid: str, tag: str, sources: list[str], overwrite: bool, clear_tags: list[str], job,
                  rels: list[str] | None = None, translate_desc: bool = False) -> None:
    """Remplace un visuel OU un champ texte pour tout un système, depuis les sources choisies (dans l'ordre).

    Ex. jaquettes 2D au lieu des boîtes 3D, logos LaunchBox, descriptions ScreenScraper uniquement."""
    cfg = config.load()
    is_text = tag in TEXT_FIELDS
    target_lang = cfg.get("language", "fr")
    can_tr = translate_desc and tag == "desc" and translate.ready()[0]
    data = load_system(sid, use_cache=False)
    rows = [g for g in data["games"] if g["exists"] and g["in_gamelist"] and (rels is None or g["rel"] in rels)]
    job.total = len(rows)
    sysdir = system_dir(sid)

    def one(g):
        if job.cancelled:
            return g, None, "annulé"
        have = (g.get(tag) or "").strip() if is_text else g["media"].get(tag)
        if have and not overwrite:
            return g, None, "déjà présent"
        try:
            res = run_search(cfg, build_ctx(sid, g), sources)
        except Exception as e:
            return g, None, str(e)
        for src in sources:  # dans l'ordre choisi
            r = res.get(src) or {}
            for c in r.get("candidates", []):
                if c.score < 0.8:
                    continue
                if is_text:
                    v = (c.fields.get(tag) or "").strip()
                    if not v:
                        continue
                    if can_tr:
                        lang = guess_lang(v)
                        if lang and lang != target_lang:
                            try:
                                v = translate.translate([v], target_lang)[0]
                            except translate.TranslateError:
                                pass
                    if v == have:
                        return g, None, "identique"
                    return g, (v, None, src), "ok"
                for m in c.media.get(tag, []):
                    try:
                        data_, ct = remote.fetch(m["token"])
                        if media.is_valid_media(data_):
                            return g, (data_, media.guess_ext("", ct, data_), src), "ok"
                    except Exception:
                        continue
        return g, None, "introuvable"

    pending: list = []

    def flush():
        if not pending:
            return
        with lock_for(sysdir):
            gl = Gamelist(sysdir)
            for g, got in pending:
                el = gl.find(g["rel"])
                if el is None:
                    continue
                if got:
                    Gamelist.set_field(el, tag, got)
                if clear_tags and not is_text and (got or g["media"].get(tag)):
                    for t in (t for t in clear_tags if t != tag):  # ex. ne plus afficher les boîtes 3D
                        if el.findtext(t):
                            Gamelist.set_field(el, t, None)
                            job.count(f"balises « {t} » retirées")
            gl.save()
        pending.clear()

    with ThreadPoolExecutor(max_workers=4) as ex:
        for g, got, status in ex.map(one, rows):
            newrel = None
            if got:
                data_, ext, src = got
                newrel = data_ if is_text else media.save_media(sysdir, g["stem"], tag, data_, ext)
                job.count(f"remplacés ({src})")
            else:
                job.count(status)
            if newrel or (clear_tags and not is_text and g["media"].get(tag)):
                pending.append((g, newrel))
            if len(pending) >= 50:
                flush()
            job.step(g["name"] or g["file"])
    flush()
    invalidate(sid, rescan=True)


def set_box_mode(sid: str, mode: str) -> dict:
    """Couverture affichée par Batocera : la boîte 3D (balise <boxart>) passe avant la jaquette 2D.
    « 2d » retire les balises <boxart> (fichiers conservés) ; « 3d » les remet pour les boîtes présentes."""
    data = load_system(sid, use_cache=False)
    rows = [g for g in data["games"] if g["exists"] and g["in_gamelist"]]
    sysdir = system_dir(sid)
    changed, missing = 0, 0
    with lock_for(sysdir):
        gl = Gamelist(sysdir)
        for g in rows:
            el = gl.find(g["rel"])
            if el is None:
                continue
            if mode == "2d":
                if el.findtext("boxart"):
                    Gamelist.set_field(el, "boxart", None)
                    changed += 1
            else:
                p = g["media"].get("boxart") or g["linkable"].get("boxart")
                if not p:
                    missing += 1
                elif not el.findtext("boxart"):
                    Gamelist.set_field(el, "boxart", p)
                    changed += 1
        if changed:
            gl.save()
    invalidate(sid, rescan=True)
    return {"changed": changed, "missing": missing}
