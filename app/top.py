"""Les jeux les plus emblématiques d'un système, pour une bibliothèque plus légère.

Classement : nombre de votes de la communauté LaunchBox (reflet fidèle de la notoriété), pondéré par la note.
Une seule ligne par jeu (la version principale) ; les variantes suivent le sort de leur jeu.
"""
from __future__ import annotations

from . import launchbox as lb
from . import library
from .gamelist import Gamelist, lock_for
from .util import norm_title, pretty_name


def rank(sid: str) -> dict:
    if not lb.ready() or not lb.has_votes():
        raise RuntimeError("La base LaunchBox (avec les votes) doit être préparée : Réglages → Sources → LaunchBox")
    data = library.load_system(sid)
    rows = [g for g in data["games"] if g["exists"] and g.get("primary") is not False
            and "bios" not in (g.get("flags") or [])]
    out = []
    owned_ids: set[int] = set()
    owned_norm: set[str] = set()
    for g in rows:
        ids = lb.find_ids(sid, g["stem"], [(g.get("dat") or {}).get("name") or "", g.get("name") or "", pretty_name(g["stem"])])
        owned_ids.update(ids[:3])
        owned_norm.update(norm_title(x) for x in (g.get("name"), (g.get("dat") or {}).get("name"), g["stem"]) if x)
        votes, rating, lb_name = 0, 0.0, None
        for gid in ids[:3]:
            row = lb.db().execute("SELECT name, votes, rating FROM games WHERE id=?", (gid,)).fetchone()
            if row and (row["votes"] or 0) > votes and not row["name"].upper().startswith("ZZZ"):
                votes, rating, lb_name = row["votes"] or 0, row["rating"] or 0.0, row["name"]
        score = votes * (0.6 + rating / 12.5)
        if not votes and g.get("rating"):  # repli : note déjà présente dans la gamelist
            try:
                score = float(g["rating"]) * 5
            except ValueError:
                pass
        out.append({"rel": g["rel"], "group": g.get("group"), "name": g.get("name") or pretty_name(g["stem"]),
                     "file": g["file"], "votes": votes, "rating": round(rating, 2), "score": round(score, 1),
                     "known": bool(ids), "thumb": g["media"].get("thumbnail") or g["media"].get("image"),
                     "hidden": g["hidden"], "favorite": g["favorite"]})
    out.sort(key=lambda x: (-x["score"], x["name"].casefold()))
    for i, x in enumerate(out):
        x["rank"] = i + 1
    return {"games": out, "total": len(out), "variants": sum(1 for g in data["games"] if g["exists"]) - len(out),
            "reference": reference(sid, owned_ids, owned_norm)}


def reference(sid: str, owned_ids: set, owned_norm: set, limit: int = 1000) -> list[dict]:
    """Classement de TOUS les jeux de la plateforme (base LaunchBox), avec ce que vous possédez ou non."""
    plat = lb.PLATFORMS.get(sid)
    if not plat:
        return []
    supported = None
    try:
        from . import arcade
        rdat = arcade.load_dat(sid) if lb.PLATFORMS.get(sid) == "Arcade" else None
        if rdat:  # titres que l'émulateur de ce dossier sait lancer
            supported = set()
            for st in rdat.sets.values():  # tous les débuts de titre : « metal slug 2 », « metal slug 2 super vehicle »…
                if st.isbios:
                    continue
                words = norm_title(st.desc.split(" - ")[0].split(":")[0]).split()
                full = norm_title(st.desc).split()
                for w in (words, full):
                    for i in range(1, len(w) + 1):
                        supported.add(" ".join(w[:i]))
                        supported.add("".join(w[:i]))  # « burger time » = « burgertime »
    except Exception:
        supported = None
    rows = lb.db().execute("SELECT id, name, votes, rating, date FROM games WHERE platform=? AND votes > 0 "
                           "ORDER BY votes DESC LIMIT ?", (plat, limit * 2)).fetchall()
    out = []
    for r in rows:
        if r["name"].upper().startswith("ZZZ"):
            continue
        n = norm_title(r["name"])
        out.append({"name": r["name"], "votes": r["votes"], "rating": round(r["rating"] or 0, 2),
                     "year": (r["date"] or "")[:4], "score": round(r["votes"] * (0.6 + (r["rating"] or 0) / 12.5), 1),
                     "owned": r["id"] in owned_ids or n in owned_norm,
                     "supported": None if supported is None else bool({n, n.replace(" ", ""), norm_title(r["name"].split(":")[0])} & supported),
                     })
    out.sort(key=lambda x: -x["score"])
    for i, x in enumerate(out[:limit]):
        x["rank"] = i + 1
    return out[:limit]


def _split(sid: str, n: int, keep_favorites: bool):
    r = rank(sid)
    keep_groups = {x["group"] for x in r["games"][:n]}
    if keep_favorites:
        keep_groups |= {x["group"] for x in r["games"] if x["favorite"]}
    rows = [g for g in library.load_system(sid)["games"] if g["exists"]]
    keep = [g for g in rows if g.get("group") in keep_groups or "bios" in (g.get("flags") or [])]
    drop = [g for g in rows if g not in keep]
    return keep, drop


def apply(sid: str, n: int, action: str, keep_favorites: bool = True) -> dict:
    keep, drop = _split(sid, n, keep_favorites)
    if action == "trash":
        res = library.delete_games(sid, [g["rel"] for g in drop])
        return {"kept": len(keep), "removed": res["report"].get("jeux", 0)}
    sysdir = library.system_dir(sid)
    hidden = shown = 0
    with lock_for(sysdir):
        gl = Gamelist(sysdir)
        for g in drop:
            el = gl.find(g["rel"])
            if el is None:  # Batocera affiche aussi les fichiers sans fiche : on en crée une pour pouvoir masquer
                el = gl.ensure(g["rel"])
                Gamelist.set_field(el, "name", g.get("name") or pretty_name(g["stem"]))
            if el.findtext("hidden") != "true":
                Gamelist.set_field(el, "hidden", "true")
                hidden += 1
        for g in keep:
            el = gl.find(g["rel"])
            if el is not None and el.findtext("hidden") == "true" and g.get("primary") is not False:
                Gamelist.set_field(el, "hidden", None)
                shown += 1
        gl.save()
    library.invalidate(sid, rescan=True)
    return {"kept": len(keep), "hidden": hidden, "shown": shown}


def unhide_all(sid: str) -> int:
    sysdir = library.system_dir(sid)
    n = 0
    with lock_for(sysdir):
        gl = Gamelist(sysdir)
        for el in gl.entries("game"):
            if el.findtext("hidden") == "true":
                Gamelist.set_field(el, "hidden", None)
                n += 1
        gl.save()
    library.invalidate(sid, rescan=True)
    return n
