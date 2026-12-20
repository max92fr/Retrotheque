"""Recherche globale (tous systèmes) et file « À identifier »."""
from __future__ import annotations

import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from . import config, library
from . import launchbox as lb
from .gamelist import norm_path
from .util import norm_title, pretty_name, similarity

# --------------------------------------------------------------------------- recherche globale

_index: dict = {"t": 0.0, "items": []}
_lock = threading.Lock()


def _read(sid: str) -> list[dict]:
    """Jeux d'un système d'après sa gamelist et le cache de Retrothèque (rapide, sans réinventaire)."""
    cached = library._sys_cache.get(sid)
    if cached:
        return [{"system": sid, "rel": g["rel"], "name": g["name"] or pretty_name(g["stem"]), "file": g["file"],
                 "thumb": g["media"].get("thumbnail") or g["media"].get("image"), "year": (g.get("releasedate") or "")[:4]}
                for g in cached[1]["games"] if g["exists"]]
    root = config.roms_root()
    out = []
    try:
        for g in ET.parse(root / sid / "gamelist.xml").getroot().iter("game"):
            p = norm_path(g.findtext("path") or "")
            if not p:
                continue
            out.append({"system": sid, "rel": "./" + p, "name": g.findtext("name") or pretty_name(p.rsplit("/", 1)[-1].rsplit(".", 1)[0]),
                        "file": p.rsplit("/", 1)[-1], "thumb": g.findtext("thumbnail") or g.findtext("image"),
                        "year": (g.findtext("releasedate") or "")[:4]})
    except (OSError, ET.ParseError):
        pass
    return out


def index(refresh: bool = False) -> list[dict]:
    with _lock:
        if not refresh and _index["items"] and time.time() - _index["t"] < 600:
            return _index["items"]
    hidden = set(config.get("hidden_systems") or [])
    sids = [s["id"] for s in library.overview()["systems"] if s["files"] and s["id"] not in hidden]
    with ThreadPoolExecutor(8) as ex:
        items = [x for lst in ex.map(_read, sids) for x in lst]
    for x in items:
        x["key"] = norm_title(x["name"]) + " " + x["file"].casefold()
    with _lock:
        _index.update(t=time.time(), items=items)
    return items


def search(q: str, limit: int = 40) -> dict:
    q = q.strip()
    if not q:
        return {"games": [], "systems": []}
    words = norm_title(q).split() or [q.casefold()]
    games = [x for x in index() if all(w in x["key"] for w in words)]
    games.sort(key=lambda x: (not x["key"].startswith(words[0]), len(x["name"])))
    ql = q.casefold()
    systems = [{"id": s["id"], "name": s["name"]} for s in library.overview()["systems"]
               if ql in s["name"].casefold() or ql in s["id"]][:8]
    return {"games": [{k: v for k, v in g.items() if k != "key"} for g in games[:limit]], "total": len(games),
            "systems": systems}


# --------------------------------------------------------------------------- à identifier

BIOS_STEMS = {"neogeo", "pgm", "skns", "decocass", "naomi", "naomi2", "hod2bios", "f355bios", "f355dlx",
              "airlbios", "awbios", "cpzn1", "cpzn2", "stvbios", "isgsm", "nmk004", "konamigx", "taitofx1", "coh1000c"}


def _is_bios(stem: str) -> bool:
    s = stem.casefold()
    return s in BIOS_STEMS or s.endswith("bios")


def pending(sid: str) -> dict:
    """Jeux sans fiche ou non reconnus, avec la meilleure proposition LaunchBox et un indice de confiance."""
    data = library.load_system(sid)
    rows = [g for g in data["games"] if g["exists"] and g.get("primary") is not False
            and not _is_bios(g["stem"])
            and (not g["in_gamelist"] or not (g["desc"] or "").strip() or (data["dat"].get("downloaded") and not g["dat"]))]
    out = []
    for g in rows[:400]:
        sug = None
        if lb.ready():
            refs = [(g.get("dat") or {}).get("name") or "", g.get("name") or "", pretty_name(g["stem"])]
            ids = lb.find_ids(sid, g["stem"], refs)
            exact = bool(ids)
            if not ids:
                ids = lb.search_ids(sid, pretty_name(g["stem"]))[:8]
            best = None
            for gid in ids[:8]:
                row = lb.game(gid)
                if not row:
                    continue
                sc = max(similarity(row["name"], r) for r in refs if r)
                if row["platform"] != lb.PLATFORMS.get(sid):
                    sc *= 0.8
                if exact and gid == ids[0]:
                    sc = max(sc, 0.92)
                if not best or sc > best["confidence"]:
                    best = {"id": gid, "title": row["name"], "platform": row["platform"], "confidence": round(sc, 2),
                            "year": (row["date"] or "")[:4]}
            sug = best if best and best["confidence"] >= 0.45 else None
        reason = "sans fiche" if not g["in_gamelist"] else ("sans description" if not (g["desc"] or "").strip() else "non reconnu")
        out.append({"rel": g["rel"], "file": g["file"], "name": g["name"] or pretty_name(g["stem"]), "reason": reason,
                    "suggestion": sug})
    out.sort(key=lambda x: -(x["suggestion"] or {}).get("confidence", 0))
    return {"items": out, "total": len(rows), "launchbox": lb.ready()}


def validate(sid: str, items: list[dict], job=None) -> dict:
    """Applique les propositions validées : textes (champs vides) et médias choisis dans les réglages."""
    from .scrapers.launchbox import LaunchBox
    cfg = config.load()
    src = LaunchBox(cfg)
    done = 0
    if job:
        job.total = len(items)
    for it in items:
        if job and job.cancelled:
            break
        c = src.candidate(int(it["id"]))
        if not c:
            continue
        row = library.game_row(sid, it["rel"])[0]
        fields = {f: v for f, v in c.fields.items() if v and (cfg.get("overwrite_text") or not (row.get(f) or "").strip())}
        tokens = {t: c.media[t][0]["token"] for t, on in (cfg.get("auto_media") or {}).items()
                  if on and c.media.get(t) and (cfg.get("overwrite_media") or not row["media"].get(t))}
        library.apply(sid, it["rel"], fields, tokens, {"launchbox": c.id})
        done += 1
        if job:
            job.count("identifiés")
            job.step(c.title)
    return {"done": done}
