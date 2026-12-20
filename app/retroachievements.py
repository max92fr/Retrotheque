"""RetroAchievements : quels jeux ont des succès, et votre progression.

API web officielle : identifiant + clé d'API web (retroachievements.org → Paramètres → « Web API Key »).
Les listes de jeux par console sont mises en cache 7 jours, votre progression 15 minutes.
"""
from __future__ import annotations

import json
import time

from . import config
from .util import CACHE_DIR, http_json, norm_title, qs

API = "https://retroachievements.org/API/"
CACHE = CACHE_DIR / "retroachievements"

# Dossier Batocera -> identifiant de console RetroAchievements
CONSOLES = {
    "megadrive": 1, "genesis": 1, "n64": 2, "snes": 3, "gb": 4, "gba": 5, "gbc": 6, "nes": 7, "fds": 7,
    "pcengine": 8, "pcenginecd": 8, "supergrafx": 8, "segacd": 9, "megacd": 9, "sega32x": 10, "mastersystem": 11,
    "psx": 12, "lynx": 13, "ngp": 14, "ngpc": 14, "gamegear": 15, "gamecube": 16, "jaguar": 17, "nds": 18,
    "ps2": 21, "atari2600": 25, "fbneo": 27, "mame": 27, "neogeo": 27, "virtualboy": 28, "msx1": 29, "msx2": 29,
    "sg1000": 33, "amstradcpc": 37, "apple2": 38, "saturn": 39, "dreamcast": 40, "psp": 41, "3do": 43,
    "colecovision": 44, "intellivision": 45, "vectrex": 46, "pcfx": 49, "atari7800": 51, "wswan": 53,
    "wswanc": 53, "neogeocd": 56, "channelf": 57, "zx81": 58, "pokemini": 24, "atari5200": 50, "arduboy": 71,
    "wasm4": 72, "supervision": 63, "o2em": 23, "odyssey2": 23, "x68000": 52, "arcadia": 73, "nds2": 18,
}


class RAError(Exception):
    pass


def _cfg() -> dict:
    return config.get("retroachievements") or {}


def ready() -> tuple[bool, str]:
    c = _cfg()
    if not c.get("user") or not c.get("apikey"):
        return False, "Identifiant et clé d'API web RetroAchievements manquants"
    return True, ""


def _call(endpoint: str, **params):
    ok, why = ready()
    if not ok:
        raise RAError(why)
    c = _cfg()
    try:
        return http_json(API + endpoint + "?" + qs({"z": c["user"], "y": c["apikey"], **params}), timeout=40)
    except Exception as e:
        raise RAError(f"RetroAchievements : {e}") from None


def _cached(name: str, max_age: float, fetch):
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / name
    if p.exists() and time.time() - p.stat().st_mtime < max_age:
        return json.loads(p.read_text(encoding="utf-8"))
    try:
        data = fetch()
    except RAError:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
        raise
    p.write_text(json.dumps(data), encoding="utf-8")
    return data


def test() -> str:
    d = _call("API_GetUserSummary.php", u=_cfg()["user"], g=0, a=0)
    return f"Connecté : {d.get('User', _cfg()['user'])} — {d.get('TotalPoints', 0)} points"


def games(sid: str) -> dict[str, dict]:
    """Jeux de la console ayant des succès, indexés par titre normalisé."""
    cid = CONSOLES.get(sid)
    if not cid or not ready()[0]:
        return {}
    lst = _cached(f"console-{cid}.json", 7 * 86400, lambda: _call("API_GetGameList.php", i=cid, f=1))
    out = {}
    for g in lst or []:
        title = g.get("Title", "")
        if "~" in title:  # hacks, homebrews… marqués ~Hack~ par RetroAchievements
            continue
        out.setdefault(norm_title(title), {"id": g.get("ID"), "title": title, "achievements": g.get("NumAchievements", 0),
                                           "points": g.get("Points", 0)})
    return out


def progress() -> dict[int, dict]:
    """Votre progression : {id du jeu : {awarded, total, hardcore}}."""
    if not ready()[0]:
        return {}
    user = _cfg()["user"]

    def fetch():
        res, offset = [], 0
        while True:
            d = _call("API_GetUserCompletionProgress.php", u=user, c=500, o=offset)
            res += d.get("Results", [])
            offset += 500
            if offset >= d.get("Total", 0) or not d.get("Results"):
                return res
    out = {}
    for r in _cached("progress.json", 900, fetch):
        out[int(r.get("GameID", 0))] = {"awarded": r.get("NumAwarded", 0), "hardcore": r.get("NumAwardedHardcore", 0),
                                         "total": r.get("MaxPossible", 0)}
    return out


def annotate(sid: str, rows: list[dict]) -> None:
    """Ajoute à chaque jeu ses informations RetroAchievements (ra)."""
    try:
        idx = games(sid)
    except RAError:
        return
    if not idx:
        return
    try:
        prog = progress()
    except RAError:
        prog = {}
    for r in rows:
        if not r["exists"]:
            continue
        keys = [norm_title(x) for x in (r.get("name"), (r.get("dat") or {}).get("name"), r["stem"]) if x]
        hit = next((idx[k] for k in keys if k in idx), None)
        if hit and hit["achievements"]:
            p = prog.get(int(hit["id"]))
            r["ra"] = {**hit, **({"awarded": p["awarded"], "hardcore": p["hardcore"]} if p else {})}
