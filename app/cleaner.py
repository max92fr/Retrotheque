"""Nettoyage et rangement d'un dossier système : analyse (aperçu) puis application des opérations choisies.

Rien n'est jamais supprimé définitivement : les fichiers retirés sont déplacés dans la corbeille de
Retrothèque, et la gamelist est sauvegardée avant chaque écriture.
"""
from __future__ import annotations

import os
import shutil
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import arcade, config, library, media
from .config import MEDIA_TAGS
from .gamelist import Gamelist, lock_for, norm_path
from .util import now_stamp, pretty_name

FOREIGN_DIRS = set(media.LB_FOLDER_TAGS) | {"theme", "banner", "box - spine", "fanart - box - front",
                                             "screenshot - game select", "downloaded_images", "downloaded_videos",
                                             "downloaded_media", "media"}
# Défauts qui peuvent être mis à la corbeille (jamais les BIOS, ni les traductions françaises)
JUNK_FLAGS = {"hack", "beta", "proto", "demo", "pirate", "bad", "trainer"}
COUNTERS = ("playcount", "gametime")
BOOLS = ("favorite", "hidden", "kidgame")


def _media_refs(gl: Gamelist) -> set[str]:
    refs = set()
    for el in gl.root:
        if el.tag not in ("game", "folder"):
            continue
        for tag in MEDIA_TAGS:
            for c in el.findall(tag):
                if c.text and c.text.strip():
                    refs.add(norm_path(c.text).casefold())
    return refs


def _junk_flags() -> set[str]:
    hide = {k for k, v in (config.get("hide") or {}).items() if v}
    return (hide & JUNK_FLAGS) | {"bad", "trainer"}


def _variant_rows(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["exists"] and r.get("primary") is False]


def _junk_rows(rows: list[dict], info: dict) -> list[dict]:
    jf = _junk_flags()
    return [r for r in rows if r["exists"] and set(r.get("flags", [])) & jf and "bios" not in r.get("flags", [])
            and not (r.get("primary") and r.get("variants", 1) == 1 and info.get("arcade"))]


def protect(sid: str, sysdir: Path, rows: list[dict], victims: list[dict]) -> tuple[list[dict], list[dict]]:
    """Retire de `victims` les sets arcade indispensables à un jeu conservé.

    Un parent (cloneof) ou un BIOS (romof) est protégé si un set conservé en dépend et ne contient pas
    lui-même toutes les ROM nécessaires (set au format séparé). Renvoie (autorisés, protégés)."""
    rdat = arcade.load_dat(sid) if library.system_info(sid).get("arcade") else None
    seen, uniq = set(), []
    for r in victims:
        if r["rel"] not in seen:
            seen.add(r["rel"])
            uniq.append(r)
    if rdat is None:
        return uniq, []
    gone = {r["stem"].lower() for r in uniq}
    kept = [r for r in rows if r["exists"] and r["stem"].lower() not in gone and r["ext"] == ".zip"]
    needed: set[str] = set()
    for r in kept:
        s = rdat.sets.get(r["stem"])
        if not s:
            continue
        deps = {d.lower() for d in (s.cloneof, s.romof, rdat.bios_of(s.name)) if d}
        if not deps & gone:
            continue
        mem = arcade.zipdir().members(sysdir / r["rel"][2:]) or []
        crcs = {c for _n, _s, c in mem}
        bios = rdat.bios_of(s.name)
        if any(rom[2] not in crcs for rom in rdat.required(s.name, "non-merged")):
            needed |= {d for d in deps if d != (bios or "").lower()} & gone  # parent nécessaire
        if bios and bios.lower() in gone:
            needed.add(bios.lower())  # le BIOS reste toujours à part
    allowed = [r for r in uniq if r["stem"].lower() not in needed and "bios" not in r.get("flags", [])]
    protected = [r for r in uniq if r not in allowed]
    return allowed, protected


def _addable(r: dict, rdat) -> tuple[bool, str]:
    """Un fichier peut-il être ajouté à la gamelist ? (pas les copies, ni les sets inconnus de l'émulateur)"""
    if "copie" in r.get("flags", []):
        return False, "copie"
    if rdat is not None and r["ext"] == ".zip":
        base = r["stem"]
        if base not in rdat.sets and base.lower() not in rdat.sets:
            return False, "inconnu"
    return True, ""


def _normalize_plan(sysdir: Path, gl: Gamelist, extra_links: dict | None = None) -> list[dict]:
    """Médias à ranger selon la convention Batocera : images/<jeu>-<type>.png, videos/<jeu>-video.mp4…"""
    plan = []
    refcount: dict[str, int] = defaultdict(int)
    entries = []
    for el in gl.entries("game"):
        rel = el.findtext("path") or ""
        stem = Path(norm_path(rel)).stem
        tags = {}
        for tag in MEDIA_TAGS:
            v = el.findtext(tag)
            if v and v.strip():
                tags[tag] = v.strip()
        for tag, v in ((extra_links or {}).get(norm_path(rel).casefold()) or {}).items():
            tags.setdefault(tag, v)
        for v in tags.values():
            refcount[norm_path(v).casefold()] += 1
        entries.append((el, stem, tags))
    for el, stem, tags in entries:
        for tag, v in tags.items():
            if media.is_conventional(v, stem, tag):
                continue
            if not media.exists_fast(sysdir, v):
                continue
            src = sysdir / norm_path(v)
            dst, dst_rel = media.media_target(sysdir, stem, tag, src.suffix)
            plan.append({"el": el, "tag": tag, "src": src, "src_rel": v, "dst": dst, "dst_rel": dst_rel,
                         "shared": refcount[norm_path(v).casefold()] > 1, "game": el.findtext("name") or stem})
    return plan


def _empty_dirs(sysdir: Path):
    """Supprime les dossiers de médias étrangers devenus vides (jamais un dossier contenant un fichier)."""
    removed = 0
    for d in list(sysdir.iterdir()):
        if not d.is_dir() or d.name.lower() not in FOREIGN_DIRS:
            continue
        for root, dirs, files in os.walk(d, topdown=False):
            if not os.listdir(root):
                try:
                    os.rmdir(root)
                    removed += 1
                except OSError:
                    pass
    return removed


def analyze(sid: str) -> dict:
    data = library.load_system(sid, use_cache=False)
    sysdir = library.system_dir(sid)
    gl = Gamelist(sysdir)
    rows = data["games"]
    present = [r for r in rows if r["exists"]]
    info = data["system"]
    rdat = arcade.load_dat(sid) if info.get("arcade") else None
    cats = []

    def add(cid, label, desc, items, action, danger=False, default=True, group="gamelist"):
        cats.append({"id": cid, "label": label, "description": desc, "count": len(items),
                     "samples": items[:40], "action": action, "danger": danger, "group": group,
                     "default": default and bool(items)})

    # ------------------------------------------------------------------ gamelist
    relinks = find_relinks(rows)
    add("relink", "Rattacher les fiches aux fichiers renommés",
        "Fiches dont le fichier a été renommé, converti (.iso → .rvz/.chd) ou regroupé dans un .m3u : la fiche "
        "(description, médias, favori, temps de jeu) est rattachée au fichier actuel au lieu d'être perdue.",
        [f"{', '.join(g['file'] for g in gs)} → {c['file']}" for c, gs in relinks], "Rattacher")
    relinked = {g["rel"] for _c, gs in relinks for g in gs}
    ghosts = [r for r in rows if not r["exists"] and r["rel"] not in relinked]
    add("ghosts", "Entrées sans fichier", "Jeux présents dans la gamelist mais dont le fichier n'existe plus.",
        [f"{r['name'] or r['file']} — {r['rel']}" for r in ghosts], "Retirer de la gamelist")

    seen = defaultdict(int)
    for el in gl.entries("game"):
        seen[norm_path(el.findtext("path") or "").casefold()] += 1
    dups = [p for p, n in seen.items() if n > 1]
    add("dup_entries", "Entrées en double", "Plusieurs entrées pointent vers le même fichier. Elles sont "
        "fusionnées : aucun champ n'est perdu (textes et médias complétés, compteurs de jeu et favoris conservés).",
        dups, "Fusionner")

    broken = [(r, t) for r in rows if r["exists"] for t in r["broken"]]
    add("broken_media", "Liens de médias cassés", "Balises pointant vers un fichier inexistant.",
        [f"{r['name'] or r['file']} — {t}" for r, t in broken], "Vider ces balises")

    notin = [r for r in present if not r["in_gamelist"]]
    ok_add = [r for r in notin if _addable(r, rdat)[0]]
    skipped = len(notin) - len(ok_add)
    desc = ("Fichiers présents mais non déclarés : ils seront ajoutés avec leur nom officiel. Les BIOS sont "
            "ajoutés masqués.")
    if skipped:
        desc += (f" {skipped} fichier(s) ignoré(s) : copies « (1) »"
                 + (" et sets inconnus de l'émulateur (voir l'onglet Romset)" if rdat else "") + ".")
    add("add_missing", "Jeux absents de la gamelist", desc, [r["file"] for r in ok_add], "Ajouter à la gamelist")

    linkable = [(r, t, p) for r in present for t, p in r["linkable"].items()]
    add("link_media", "Médias présents mais non liés",
        "Images et vidéos déjà dans le dossier (convention Batocera, dossiers media/… d'autres outils, dossiers "
        "LaunchBox) mais non déclarées dans la gamelist.",
        [f"{r['name'] or r['file']} — {t} ← {p}" for r, t, p in linkable], "Lier aux jeux")

    # ------------------------------------------------------------------ rangement
    extra = defaultdict(dict)
    for r, t, p in linkable:
        extra[norm_path(r["rel"]).casefold()][t] = p
    norm = _normalize_plan(sysdir, gl, extra)
    add("normalize", "Ranger les médias selon la convention Batocera",
        "Chaque média est déplacé vers images/<jeu>-<type>.png, videos/<jeu>-video.mp4 ou manuals/<jeu>-manual.pdf, "
        "et la gamelist est mise à jour. Tous vos dossiers seront ainsi rangés de manière identique. Un média "
        "partagé par plusieurs jeux est copié au lieu d'être déplacé. Les dossiers d'autres outils devenus vides "
        "sont supprimés.",
        [f"{x['src_rel']} → {x['dst_rel']}" for x in norm], "Ranger", group="rangement")

    # ------------------------------------------------------------------ variantes
    sec = [r for r in present if r.get("primary") is False and not r["hidden"]]
    add("hide_variants", "Masquer les variantes secondaires",
        "Une seule version par jeu reste visible dans Batocera (la meilleure selon vos régions préférées, sans "
        "hack ni bêta) ; les autres reçoivent la mention « masqué ». Rien n'est supprimé, et l'opération est "
        "réversible.", [f"{r['file']}  ({', '.join(r['flags']) or 'autre région/version'})" for r in sec],
        "Masquer", default=False, group="variantes")
    hidden_sec = [r for r in present if r["hidden"] and r.get("primary") is False]
    if hidden_sec:
        add("unhide_variants", "Réafficher les variantes masquées", "Annule l'opération précédente.",
            [r["file"] for r in hidden_sec], "Réafficher", default=False, group="variantes")
    sec_t, sec_p = protect(sid, sysdir, rows, _variant_rows(rows))
    add("trash_variants", "Supprimer les variantes secondaires",
        "Déplace dans la corbeille toutes les versions sauf la principale de chaque jeu. Un set parent ou un BIOS "
        "dont un jeu conservé a besoin n'est jamais retiré"
        + (f" ({len(sec_p)} protégé(s) : {', '.join(r['file'] for r in sec_p[:6])}{'…' if len(sec_p) > 6 else ''})"
           if sec_p else "") + ".",
        [f"{r['file']}  ({', '.join(r['flags']) or 'autre région/version'})" for r in sec_t],
        "Déplacer dans la corbeille", danger=True, default=False, group="variantes")
    junk_flags = _junk_flags()
    junk, junk_p = protect(sid, sysdir, rows, _junk_rows(rows, info))
    add("trash_junk", "Écarter les hacks, bêtas, prototypes, démos, pirates et mauvais dumps",
        f"Déplace dans la corbeille les fichiers marqués {', '.join(sorted(junk_flags))}, quand une meilleure "
        "version du même jeu existe (un jeu unique, comme un prototype jamais commercialisé, est conservé). "
        "Les traductions et les BIOS ne sont jamais concernés.",
        [f"{r['file']}  ({', '.join(sorted(set(r['flags']) & junk_flags))})" for r in junk],
        "Déplacer dans la corbeille", danger=True, default=False, group="variantes")

    dupfiles = [f"{x['file']}  (identique à {k['file']})" for x, k in find_dup_files(rows, sysdir)]
    add("dup_files", "Fichiers de jeux en double", "Copies au contenu strictement identique (vérifié fichier par "
        "fichier à l'intérieur des ZIP). La copie est déplacée dans la corbeille.", dupfiles,
        "Déplacer les copies dans la corbeille", danger=True, default=False, group="variantes")

    # ------------------------------------------------------------------ fichiers inutiles
    refs = _media_refs(gl) | {norm_path(p).casefold() for _, _, p in linkable}
    orphans = []
    for _folder, lst in media.list_media_files(sysdir).items():
        for p in lst:
            rel = p.relative_to(sysdir).as_posix()
            if rel.casefold() not in refs:
                orphans.append(rel)
    orphans.sort(key=str.casefold)
    arrm = sum(1 for o in orphans if "_arrm" in o.lower())
    desc = "Fichiers des dossiers de médias utilisés par aucun jeu (souvent des doublons d'anciennes versions)"
    if arrm:
        desc += f", dont {arrm} laissés par ARRM"
    add("orphans", "Médias orphelins", desc + ". À faire après « Lier » et « Ranger ».", orphans,
        "Déplacer dans la corbeille", danger=True, default=False, group="fichiers")

    foreign = []
    for d in sysdir.iterdir():
        if d.is_dir() and d.name.lower() in FOREIGN_DIRS:
            n = sum(1 for _ in d.rglob("*") if _.is_file())
            if n:
                foreign.append(f"{d.name}/  ({n} fichiers)")
    add("foreign", "Dossiers d'autres logiciels", "Dossiers créés par LaunchBox, ES-DE ou d'autres outils, "
        "ignorés par Batocera. À faire après « Lier » et « Ranger », qui en récupèrent les médias utiles.",
        foreign, "Déplacer dans la corbeille", danger=True, default=False, group="fichiers")

    cats.append({"id": "sort", "label": "Trier la gamelist", "group": "gamelist", "description":
                 "Classe les entrées par ordre alphabétique et supprime les balises vides.",
                 "count": len(gl.entries("game")), "samples": [], "action": "Trier", "danger": False,
                 "default": False})
    return {"categories": cats, "stats": data["stats"]}


def find_relinks(rows: list[dict]) -> list[tuple[dict, list[dict]]]:
    """Fiches orphelines dont le jeu est présent sous un autre nom : [(fichier actuel, [fiches orphelines])]."""
    from .util import norm_title
    present = [r for r in rows if r["exists"]]
    idx: dict[str, list[dict]] = defaultdict(list)
    for r in present:
        k = norm_title(r["stem"])
        idx[k].append(r)
        idx[k.replace(" ", "")].append(r)
    plan: dict[str, tuple[dict, list[dict]]] = {}
    for g in rows:
        if g["exists"]:
            continue
        k = norm_title(g["stem"])
        cands = idx.get(k) or idx.get(k.replace(" ", ""))
        if not cands:
            continue
        uniq = {c["rel"]: c for c in cands}
        if len(uniq) > 1:  # plusieurs candidats : préférer un fichier sans fiche, puis sans description
            ranked = sorted(uniq.values(), key=lambda c: (c["in_gamelist"], bool(c["desc"].strip())))
            if ranked[0]["in_gamelist"] and ranked[1]["in_gamelist"]:
                continue  # ambigu : on ne touche à rien
            c = ranked[0]
        else:
            c = next(iter(uniq.values()))
        plan.setdefault(c["rel"], (c, []))[1].append(g)
    return list(plan.values())


def merge_into(sysdir: Path, dst, src):
    """Fusionne l'entrée `src` dans `dst` sans rien perdre."""
    for c in list(src):
        if c.tag == "path":
            continue
        if c.tag == "scrap":
            if not any(s.get("name") == c.get("name") and s.get("date") == c.get("date") for s in dst.findall("scrap")):
                dst.append(c)
            continue
        cur = dst.find(c.tag)
        val = (c.text or "").strip()
        if cur is None:
            dst.append(c)
            continue
        cv = (cur.text or "").strip()
        if not cv and val:
            cur.text = c.text
        elif c.tag in COUNTERS:
            try:
                cur.text = str(max(int(cv or 0), int(val or 0)))
            except ValueError:
                pass
        elif c.tag == "lastplayed":
            cur.text = max(cv, val)
        elif c.tag in BOOLS:
            cur.text = "true" if "true" in (cv, val) else cv
        elif c.tag in MEDIA_TAGS and not media.exists_fast(sysdir, cv) and media.exists_fast(sysdir, val):
            cur.text = c.text
        elif c.tag == "desc" and len(val) > len(cv):
            cur.text = c.text
    for k, v in src.attrib.items():
        dst.attrib.setdefault(k, v)


def apply(sid: str, ids: list[str]) -> dict:
    ids = set(ids)
    data = library.load_system(sid, use_cache=False)
    sysdir = library.system_dir(sid)
    rows = data["games"]
    info = data["system"]
    rdat = arcade.load_dat(sid) if info.get("arcade") else None
    stamp = now_stamp()
    report = defaultdict(int)
    with lock_for(sysdir):
        gl = Gamelist(sysdir)
        if "relink" in ids:
            for cand, gs in find_relinks(rows):
                target = gl.find(cand["rel"])
                els = [e for e in (gl.find(g["rel"]) for g in gs) if e is not None]
                if not els:
                    continue
                if target is None:  # la fiche orpheline devient celle du fichier actuel
                    target = els.pop(0)
                    target.find("path").text = "./" + norm_path(cand["rel"])
                for e in els:
                    merge_into(sysdir, target, e)
                    gl.root.remove(e)
                report["Fiches rattachées"] += len(gs)
            gl.load_index()
        if "ghosts" in ids:
            for r in rows:
                if not r["exists"] and gl.remove(r["rel"]):
                    report["Entrées retirées"] += 1
        if "dup_entries" in ids:
            groups = defaultdict(list)
            for el in gl.entries("game"):
                groups[norm_path(el.findtext("path") or "").casefold()].append(el)
            for lst in groups.values():
                if len(lst) > 1:
                    lst.sort(key=lambda e: -len(list(e)))
                    for el in lst[1:]:
                        merge_into(sysdir, lst[0], el)
                        gl.root.remove(el)
                        report["Entrées fusionnées"] += 1
            gl.load_index()
        if "broken_media" in ids:
            for r in rows:
                if r["exists"] and r["broken"]:
                    el = gl.find(r["rel"])
                    if el is not None:
                        for t in r["broken"]:
                            Gamelist.set_field(el, t, None)
                            report["Liens cassés vidés"] += 1
        if "add_missing" in ids:
            for r in rows:
                if r["exists"] and not r["in_gamelist"] and _addable(r, rdat)[0]:
                    el = gl.ensure(r["rel"])
                    name = pretty_name(r["dat"]["name"]) if r.get("dat") else None
                    if rdat is not None and not name:
                        s = rdat.sets.get(r["stem"])
                        name = pretty_name(s.desc) if s and s.desc else None
                    Gamelist.set_field(el, "name", name or pretty_name(r["stem"]))
                    if "bios" in r.get("flags", []):
                        Gamelist.set_field(el, "hidden", "true")
                    for t, p in r["linkable"].items():
                        Gamelist.set_field(el, t, p)
                    report["Jeux ajoutés"] += 1
        if "link_media" in ids or "normalize" in ids:
            for r in rows:
                if r["exists"] and r["linkable"] and (r["in_gamelist"] or gl.find(r["rel"]) is not None):
                    el = gl.ensure(r["rel"])
                    for t, p in r["linkable"].items():
                        if not el.findtext(t):
                            Gamelist.set_field(el, t, p)
                            report["Médias liés"] += 1
        if "hide_variants" in ids:
            for r in rows:
                if r["exists"] and r.get("primary") is False and not r["hidden"]:
                    el = gl.find(r["rel"])
                    if el is not None:
                        Gamelist.set_field(el, "hidden", "true")
                        report["Variantes masquées"] += 1
        if "unhide_variants" in ids:
            for r in rows:
                if r["exists"] and r.get("primary") is False and r["hidden"]:
                    el = gl.find(r["rel"])
                    if el is not None:
                        Gamelist.set_field(el, "hidden", None)
                        report["Variantes réaffichées"] += 1
        if "normalize" in ids:
            for x in _normalize_plan(sysdir, gl):
                try:
                    x["dst"].parent.mkdir(parents=True, exist_ok=True)
                    if x["dst"].exists() and x["dst"].resolve() != x["src"].resolve():
                        library.move_to_trash(sysdir, x["dst"], stamp)
                    if x["shared"]:
                        shutil.copy2(x["src"], x["dst"])
                    else:
                        shutil.move(str(x["src"]), str(x["dst"]))
                    Gamelist.set_field(x["el"], x["tag"], x["dst_rel"])
                    report["Médias rangés"] += 1
                except OSError:
                    report["Échecs de rangement"] += 1
        if "sort" in ids:
            gl.sort()
            report["Gamelist triée"] = 1
        gl.save()

        # ---------------------------------------------------------- opérations sur les fichiers
        if {"dup_files", "trash_junk", "trash_variants"} & ids:
            gl2 = Gamelist(sysdir)
            victims = {}
            if "dup_files" in ids:
                for extra, _keep in find_dup_files(rows, sysdir):
                    victims[extra["rel"]] = "Copies déplacées"
            cand = []
            if "trash_junk" in ids:
                cand += [(r, "Hacks/bêtas/protos/pirates écartés") for r in _junk_rows(rows, info)]
            if "trash_variants" in ids:
                cand += [(r, "Variantes secondaires supprimées") for r in _variant_rows(rows)]
            # même sélection et mêmes protections que l'aperçu, calculées sur l'ensemble des fichiers retirés
            allowed, protected = protect(sid, sysdir, rows, [r for r, _ in cand] +
                                         [r for r in rows if r["rel"] in victims])
            ok_rel = {r["rel"] for r in allowed}
            for r, label in cand:
                if r["rel"] in ok_rel:
                    victims.setdefault(r["rel"], label)
            if protected:
                report["Sets conservés car nécessaires à un autre jeu"] = len(protected)
            changed = False
            for rel, label in victims.items():
                try:
                    library.move_to_trash(sysdir, sysdir / rel[2:], stamp)
                    changed = gl2.remove(rel) or changed
                    report[label] += 1
                except OSError:
                    report["Échecs de déplacement"] += 1
            if changed:
                gl2.save()
        if "orphans" in ids:
            refs = _media_refs(Gamelist(sysdir))
            for _folder, lst in media.list_media_files(sysdir).items():
                for p in lst:
                    if p.relative_to(sysdir).as_posix().casefold() not in refs:
                        try:
                            library.move_to_trash(sysdir, p, stamp)
                            report["Médias orphelins déplacés"] += 1
                        except OSError:
                            report["Échecs de déplacement"] += 1
        if "foreign" in ids:
            refs = _media_refs(Gamelist(sysdir))
            for d in list(sysdir.iterdir()):
                if d.is_dir() and d.name.lower() in FOREIGN_DIRS:
                    # sécurité : on ne jette pas un dossier dont un fichier est encore utilisé
                    used = any(p.relative_to(sysdir).as_posix().casefold() in refs for p in d.rglob("*") if p.is_file())
                    if used:
                        report["Dossiers conservés (encore utilisés)"] += 1
                        continue
                    try:
                        library.move_to_trash(sysdir, d, stamp)
                        report["Dossiers déplacés"] += 1
                    except OSError:
                        report["Échecs de déplacement"] += 1
        if "normalize" in ids:
            n = _empty_dirs(sysdir)
            if n:
                report["Dossiers vides supprimés"] += n
    library.invalidate(sid, rescan=True)
    return {"report": dict(report), "trash": stamp}


def _same_bytes(a: Path, b: Path) -> bool:
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                x, y = fa.read(1 << 20), fb.read(1 << 20)
                if x != y:
                    return False
                if not x:
                    return True
    except OSError:
        return False


def find_dup_files(rows: list[dict], sysdir: Path | None = None) -> list[tuple[dict, dict]]:
    """Copies superflues : (copie, original conservé).

    Une copie « xxx(1).ext » n'est retenue que si son contenu est strictement identique à « xxx.ext » :
    pour un ZIP, mêmes fichiers internes avec les mêmes CRC (même si la compression diffère) ;
    sinon, même taille et même CRC.
    """
    present = [r for r in rows if r["exists"] and not r["is_dir"]]
    by_name = {(r["rel"].rsplit("/", 1)[0], r["stem"].strip().casefold(), r["ext"]): r for r in present}
    candidates = []
    for r in present:
        m = arcade.DUP_SUFFIX.match(r["stem"])
        if not m:
            continue
        orig = by_name.get((r["rel"].rsplit("/", 1)[0], m.group(1).strip().casefold(), r["ext"]))
        if orig and orig is not r:
            candidates.append((r, orig))
    # même CRC et même taille, noms différents (ex. « Jeu (USA).nes » et « Jeu (USA) copy.nes »)
    by_crc = defaultdict(list)
    for r in present:
        if r["crc"]:
            by_crc[(r["crc"], r["size"])].append(r)

    def same(pair):
        a, b = pair
        if a["ext"] == ".zip" and sysdir is not None:
            sa, sb = arcade.zip_signature(sysdir / a["rel"][2:]), arcade.zip_signature(sysdir / b["rel"][2:])
            return sa is not None and sa == sb
        if a["crc"] and b["crc"]:
            return a["crc"] == b["crc"] and a["size"] == b["size"]
        if a["size"] == b["size"] and a["size"] <= 256 * 1024 * 1024 and sysdir is not None:
            return _same_bytes(sysdir / a["rel"][2:], sysdir / b["rel"][2:])
        return False  # impossible de prouver l'identité : on ne touche à rien

    out, seen = [], set()
    with ThreadPoolExecutor(max_workers=12) as ex:
        for pair, ok in zip(candidates, ex.map(same, candidates)):
            if ok and pair[0]["rel"] not in seen:
                seen.add(pair[0]["rel"])
                out.append(pair)
    for lst in by_crc.values():
        if len(lst) < 2:
            continue
        lst = sorted(lst, key=lambda r: (not r["in_gamelist"], bool(arcade.DUP_SUFFIX.match(r["stem"])), len(r["file"])))
        keep = lst[0]
        for extra in lst[1:]:
            if extra["rel"] not in seen and keep["rel"] not in seen and extra["ext"] != ".zip":
                seen.add(extra["rel"])
                out.append((extra, keep))
    return out
