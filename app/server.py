"""Serveur HTTP local : API JSON + interface web + diffusion des médias."""
from __future__ import annotations

import json
import mimetypes
import os
import re
import stat
import threading
import time
import traceback
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import (VERSION, arcade, bezels, bios, changelog, cleaner, collections_es, config, dats, finder, gamelist,
               jobs, launchbox, library, remote, retroachievements, scrapers, top, translate, trash)
from .catalog import system_info
from .config import MEDIA_TYPES, TEXT_FIELDS
from .scanner import compute_crc, hash_cache
from .util import ROOT_DIR, WEB_DIR, HttpError, http_get, safe_join_fast

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("video/mp4", ".mp4")

ROUTES: list[tuple[str, re.Pattern, callable]] = []


def route(method: str, pattern: str):
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), fn))
        return fn
    return deco


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


# =========================================================================== API

@route("GET", "/api/state")
def api_state(h, q, body):
    root = config.roms_root()
    return {"version": VERSION, "roms_path": config.get("roms_path"), "roms_ok": bool(root),
            "batocera_host": config.get("batocera_host"), "media_types": MEDIA_TYPES, "text_fields": TEXT_FIELDS,
            "scrapers": scrapers.describe(config.load()), "trash": str(config.trash_dir()), "trash_mode": trash.mode(),
            "nas_recycle": str(trash.nas_recycle() or "")}


@route("GET", "/api/systems")
def api_systems(h, q, body):
    return library.overview(refresh=q.get("refresh") == "1")


@route("GET", "/api/system/(?P<sid>[^/]+)")
def api_system(h, q, body, sid):
    data = library.load_system(sid, use_cache=q.get("refresh") != "1")
    return library.public_system(data)


@route("GET", "/api/system/(?P<sid>[^/]+)/missing")
def api_missing(h, q, body, sid):
    return library.missing(sid)


@route("GET", "/api/system/(?P<sid>[^/]+)/backups")
def api_backups(h, q, body, sid):
    return {"backups": gamelist.list_backups(library.system_dir(sid))}


@route("POST", "/api/system/(?P<sid>[^/]+)/boxmode")
def api_boxmode(h, q, body, sid):
    if body.get("mode") not in ("2d", "3d"):
        raise ApiError(400, "Mode inconnu")
    return library.set_box_mode(sid, body["mode"])


@route("POST", "/api/system/(?P<sid>[^/]+)/restore")
def api_restore(h, q, body, sid):
    gamelist.restore_backup(library.system_dir(sid), body["file"])
    library.invalidate(sid, rescan=True)
    return {"ok": True}


@route("GET", "/api/game")
def api_game(h, q, body):
    return library.game_detail(q["system"], q["path"])


@route("POST", "/api/game/save")
def api_game_save(h, q, body):
    return library.save_game(body["system"], body["path"], body.get("fields") or {})


@route("POST", "/api/game/media/remove")
def api_media_remove(h, q, body):
    return library.remove_media(body["system"], body["path"], body["tag"], bool(body.get("trash")))


@route("POST", "/api/game/media/link")
def api_media_link(h, q, body):
    return library.link_media(body["system"], body["path"])


@route("POST", "/api/game/media/upload")
def api_media_upload(h, q, body):
    import base64
    data = body.get("data", "")
    if "," in data[:100]:
        data = data.split(",", 1)[1]
    raw = base64.b64decode(data)
    return library.upload_media(body["system"], body["path"], body["tag"], raw)


@route("POST", "/api/scrape/search")
def api_scrape_search(h, q, body):
    return library.search(body["system"], body["path"], body.get("query"), body.get("sources"))


@route("POST", "/api/scrape/apply")
def api_scrape_apply(h, q, body):
    return library.apply(body["system"], body["path"], body.get("fields") or {}, body.get("media") or {},
                         body.get("sources") or {})


# ------------------------------------------------------------------ tâches

@route("GET", "/api/jobs")
def api_jobs(h, q, body):
    return {"jobs": jobs.all_jobs()}


@route("POST", "/api/jobs/(?P<jid>[^/]+)/cancel")
def api_job_cancel(h, q, body, jid):
    return {"ok": jobs.cancel(jid)}


@route("POST", "/api/jobs/start")
def api_job_start(h, q, body):
    kind = body.get("kind")
    sid = body.get("system")
    existing = jobs.running(kind, sid)
    if existing:
        return existing.to_dict()
    if kind == "dat":
        info = system_info(sid)

        def run(job):
            job.total = 1
            job.message = "Téléchargement de la liste complète des jeux…"
            dats.get_index(info, download=True, force=bool(body.get("force")))
            try:
                dats.get_meta(info)
            except Exception:
                pass
            job.step("Liste téléchargée")
            library.invalidate(sid, rescan=True)
        return jobs.start("dat", f"Liste des jeux — {info['name']}", sid, run).to_dict()

    if kind == "hash":
        info = system_info(sid)
        data = library.load_system(sid)
        todo = [g for g in data["games"] if g["exists"] and not g["crc"] and g.get("hashable")]
        sysdir = library.system_dir(sid)

        def run(job):
            job.total = len(todo)
            hc = hash_cache()
            for g in todo:
                if job.cancelled:
                    break
                full = sysdir / g["rel"][2:]
                try:
                    st = full.stat()
                    crc, inner = compute_crc(full, g["ext"])
                    hc.put(full, st.st_size, st.st_mtime, crc, inner)
                    job.count("calculées" if crc else "ignorées")
                except OSError:
                    job.count("erreurs")
                job.step(g["file"])
            library.invalidate(sid, rescan=True)
        return jobs.start("hash", f"Identification par empreinte — {info['name']}", sid, run, len(todo)).to_dict()

    if kind == "autoscrape":
        info = system_info(sid)
        data = library.load_system(sid)
        paths = body.get("paths")
        rows = [g for g in data["games"] if g["exists"]]
        if paths:
            ps = set(paths)
            rows = [g for g in rows if g["rel"] in ps]
        cfg = config.load()

        def run(job):
            job.total = len(rows)
            for g in rows:
                if job.cancelled:
                    break
                try:
                    res = library.auto_scrape_row(sid, g, cfg)
                    job.count(res["status"])
                    label = g["name"] or g["file"]
                    if res["status"] == "enrichi":
                        parts = res.get("fields", []) + res.get("media", [])
                        job.add_log("ok", f"{label} : {', '.join(parts)}")
                    elif res["status"] == "introuvable":
                        job.add_log("warn", f"{label} : aucun résultat fiable")
                    for e in res.get("errors", [])[:2]:
                        job.add_log("error", f"{label} : {e}")
                        if "Quota" in e or "fermée" in e:
                            job.message = e
                            job.cancelled = True
                except Exception as e:
                    job.count("erreurs")
                    job.add_log("error", f"{g['file']} : {e}")
                job.step(g["name"] or g["file"])
            library.invalidate(sid, rescan=True)
        return jobs.start("autoscrape", f"Scraping automatique — {info['name']}", sid, run, len(rows)).to_dict()
    if kind == "translate":
        info = system_info(sid)
        paths = body.get("paths")

        def run(job):
            ok, why = translate.ready()
            if not ok:
                raise RuntimeError(why)
            library.translate_rows(sid, set(paths) if paths else None, job)
        return jobs.start("translate", f"Traduction des descriptions — {info['name']}", sid, run).to_dict()

    if kind == "launchbox":
        def run(job):
            launchbox.build(job, force_download=bool(body.get("force")))
        return jobs.start("launchbox", "Préparation de la base LaunchBox", None, run, 100).to_dict()

    if kind == "romset_verify":
        info = system_info(sid)

        def run(job):
            job.message = "Lecture du contenu des ZIP…"
            ROMSET_RESULTS[sid] = arcade.verify(sid, library.system_dir(sid), job)
        return jobs.start("romset_verify", f"Vérification du romset — {info['name']}", sid, run).to_dict()

    if kind == "romset_rebuild":
        info = system_info(sid)

        def run(job):
            arcade.rebuild(sid, library.system_dir(sid), job)
            job.message = "Nouvelle vérification…"
            ROMSET_RESULTS[sid] = arcade.verify(sid, library.system_dir(sid))
            library.invalidate(sid, rescan=True)
        return jobs.start("romset_rebuild", f"Reconstruction du romset — {info['name']}", sid, run).to_dict()

    if kind == "bezels":
        info = system_info(sid)
        rows = library.load_system(sid)["games"]
        if body.get("paths"):
            ps = set(body["paths"])
            rows = [g for g in rows if g["rel"] in ps]

        def run(job):
            job.message = "Liste des décors disponibles…"
            bezels.install(sid, rows, job, overwrite=bool(body.get("overwrite")))
        return jobs.start("bezels", f"Décors The Bezel Project — {info['name']}", sid, run).to_dict()

    if kind == "media_refresh":
        info = system_info(sid)
        tag = body.get("tag", "thumbnail")

        def run(job):
            library.refresh_media(sid, tag, body.get("sources") or ["launchbox", "arcadedb", "libretro"],
                                  bool(body.get("overwrite")), body.get("clear_tags") or [], job, body.get("paths"),
                                  bool(body.get("translate")))
        what = "Champ" if tag in TEXT_FIELDS else "Visuels"
        return jobs.start("media_refresh", f"{what} « {tag} » — {info['name']}", sid, run).to_dict()

    if kind == "identify":
        info = system_info(sid)
        items = body.get("items") or []

        def run(job):
            finder.validate(sid, items, job)
            library.invalidate(sid, rescan=True)
        return jobs.start("identify", f"Identification — {info['name']}", sid, run, len(items)).to_dict()

    if kind == "collections":
        def run(job):
            cols = config.get("collections") or []
            job.total = len(cols)
            for c in cols:
                games = collections_es.evaluate(c.get("rules") or {})
                collections_es.write(c["name"], games)
                job.add_log("ok", f"{c['name']} : {len(games)} jeux")
                job.step(c["name"])
        return jobs.start("collections", "Mise à jour des collections", None, run).to_dict()
    raise ApiError(400, "Tâche inconnue")


ROMSET_RESULTS: dict[str, dict] = {}
_logo_cache: dict[tuple[str, bool], Path | None] = {}


def active_theme() -> Path | None:
    """Thème EmulationStation choisi dans Batocera (es_settings.cfg), pour reprendre ses logos."""
    root = config.roms_root()
    if not root:
        return None
    themes = root.parent / "themes"
    name = None
    try:
        txt = (root.parent / "system" / "configs" / "emulationstation" / "es_settings.cfg").read_text(encoding="utf-8")
        m = re.search(r'name="ThemeSet" value="([^"]+)"', txt)
        name = m.group(1) if m else None
    except OSError:
        pass
    for cand in [name, "ckau-book", "es-theme-carbon"]:
        if cand and (themes / cand).is_dir():
            return themes / cand
    return None


def system_logo(sid: str, white: bool) -> Path | None:
    key = (sid, white)
    if key in _logo_cache:
        return _logo_cache[key]
    found = None
    sid = {"segacd": "megacd"}.get(sid, sid)  # logo européen
    local = WEB_DIR / "logos"  # copie propre à Retrothèque, prioritaire
    for n in ([f"{sid}-w"] if white else []) + [sid]:
        for ext in (".svg", ".png"):
            if (local / f"{n}{ext}").is_file():
                _logo_cache[key] = local / f"{n}{ext}"
                return _logo_cache[key]
    theme = active_theme()
    if theme and re.match(r"^[\w+.-]+$", sid):
        cat = system_info(sid).get("catalog_id") or sid
        names = [f"{n}-w" for n in (sid, cat)] * white + [sid, cat]
        for sub_dir in ("_inc/logos", "art/logos", "_inc/systems/logos", "assets/logos"):
            for n in names:
                for ext in (".svg", ".png"):
                    p = theme / sub_dir / f"{n}{ext}"
                    if p.is_file():
                        found = p
                        break
                if found:
                    break
            if found:
                break
    _logo_cache[key] = found
    return found


# ------------------------------------------------------------------ suppression, corbeille, décors

@route("POST", "/api/game/delete")
def api_game_delete(h, q, body):
    return library.delete_games(body["system"], body.get("paths") or [], bool(body.get("with_media", True)),
                                bool(body.get("force")))


@route("GET", "/api/trash")
def api_trash(h, q, body):
    return {"mode": trash.mode(), "setting": config.get("trash_mode"), "nas": str(trash.nas_recycle() or ""),
            "days": config.get("trash_days"), "internal": str(trash.internal_dir()), "batches": trash.batches()}


@route("POST", "/api/trash/restore")
def api_trash_restore(h, q, body):
    r = trash.restore(body["id"])
    library._sys_cache.clear()
    return r


@route("POST", "/api/trash/purge")
def api_trash_purge(h, q, body):
    return {"purged": trash.purge(None if body.get("all") else body.get("id"))}


@route("GET", "/api/bezels/(?P<sid>[^/]+)")
def api_bezels(h, q, body, sid):
    return bezels.status(sid, library.load_system(sid)["games"])


@route("POST", "/api/bezels/(?P<sid>[^/]+)/clean")
def api_bezels_clean(h, q, body, sid):
    sysdir = library.system_dir(sid)
    n = 0
    for p in bezels.orphans(sid, library.load_system(sid)["games"]):
        trash.discard(sysdir, p)
        n += 1
    return {"removed": n}


@route("POST", "/api/bezels/(?P<sid>[^/]+)/remove")
def api_bezel_remove(h, q, body, sid):
    p = bezels.game_bezel(sid, body["stem"])
    if p and p.exists():
        trash.discard(library.system_dir(sid), p)
    return {"ok": True}


# ------------------------------------------------------------------ incontournables, BIOS, nouveautés

@route("GET", "/api/top/(?P<sid>[^/]+)")
def api_top(h, q, body, sid):
    try:
        return top.rank(sid)
    except RuntimeError as e:
        raise ApiError(400, str(e))


@route("POST", "/api/top/(?P<sid>[^/]+)/apply")
def api_top_apply(h, q, body, sid):
    if body.get("action") == "unhide":
        return {"shown": top.unhide_all(sid)}
    return top.apply(sid, int(body.get("n") or 100), body.get("action", "hide"), bool(body.get("keep_favorites", True)))


@route("GET", "/api/search")
def api_search(h, q, body):
    return finder.search(q.get("q", ""))


@route("GET", "/api/identify/(?P<sid>[^/]+)")
def api_identify(h, q, body, sid):
    return finder.pending(sid)


@route("GET", "/api/bios")
def api_bios(h, q, body):
    only = None
    if q.get("all") != "1":
        only = {s["id"] for s in library.overview()["systems"] if s["files"]}
    try:
        return bios.check(only)
    except Exception as e:
        raise ApiError(502, f"Liste des BIOS de Batocera indisponible : {e}")


@route("POST", "/api/bios/import")
def api_bios_import(h, q, body):
    return bios.import_folder((body.get("folder") or "").strip().strip('"'))


@route("GET", "/api/batocera/news")
def api_news(h, q, body):
    try:
        return changelog.overview()
    except Exception as e:
        raise ApiError(502, f"Notes de version de Batocera indisponibles : {e}")


# ------------------------------------------------------------------ romsets arcade

@route("GET", "/api/romset/(?P<sid>[^/]+)")
def api_romset(h, q, body, sid):
    info = system_info(sid)
    res = ROMSET_RESULTS.get(sid)
    out = {"dat": arcade.dat_info(sid), "format": config.get("romset_format"), "formats": arcade.FORMATS,
           "sources": config.get("romset_sources") or [], "result": res, "arcade": bool(info.get("arcade"))}
    if sid == "mame" and res:
        out["redundant"] = arcade.redundant_with("mame", "fbneo") if ROMSET_RESULTS.get("fbneo") else None
    return out


@route("POST", "/api/romset/(?P<sid>[^/]+)/dat")
def api_romset_dat(h, q, body, sid):
    p = (body.get("path") or "").strip().strip('"')
    dats_cfg = dict(config.get("romset_dats") or {})
    if p:
        if not Path(p).is_file():
            raise ApiError(400, "Fichier introuvable")
        dats_cfg[sid] = p
    else:
        dats_cfg.pop(sid, None)
    config.set_value("romset_dats", dats_cfg)
    ROMSET_RESULTS.pop(sid, None)
    try:
        return {"dat": arcade.dat_info(sid)}
    except Exception as e:
        dats_cfg.pop(sid, None)
        config.set_value("romset_dats", dats_cfg)
        raise ApiError(400, f"Ce fichier n'est pas un DAT lisible : {e}")


# ------------------------------------------------------------------ collections

@route("GET", "/api/collections")
def api_collections(h, q, body):
    return {"collections": config.get("collections") or [], "files": collections_es.existing(),
            "dir": str(collections_es.collections_dir() or ""), "boards": collections_es.board_choices(),
            "systems": [{"id": s["id"], "name": s["name"]} for s in library.overview()["systems"] if s["files"]]}


@route("POST", "/api/collections/preview")
def api_collections_preview(h, q, body):
    games = collections_es.evaluate(body.get("rules") or {})
    return {"count": len(games), "games": games[:500]}


@route("POST", "/api/collections/save")
def api_collections_save(h, q, body):
    cols = collections_es.save_definition(body, body.get("old_name"))
    games = collections_es.evaluate(body.get("rules") or {})
    f = collections_es.write(body["name"].strip(), games)
    return {"collections": cols, "files": collections_es.existing(), "written": f.name, "count": len(games)}


@route("POST", "/api/collections/delete")
def api_collections_delete(h, q, body):
    cols = collections_es.delete(body["name"], bool(body.get("delete_file", True)))
    return {"collections": cols, "files": collections_es.existing()}


# ------------------------------------------------------------------ traduction, LaunchBox

@route("POST", "/api/translate")
def api_translate(h, q, body):
    try:
        return {"text": translate.translate([body.get("text") or ""], body.get("lang"))[0]}
    except translate.TranslateError as e:
        raise ApiError(400, str(e))


@route("GET", "/api/launchbox")
def api_launchbox(h, q, body):
    return launchbox.status()


# ------------------------------------------------------------------ nettoyage

@route("GET", "/api/clean/(?P<sid>[^/]+)")
def api_clean(h, q, body, sid):
    return cleaner.analyze(sid)


@route("POST", "/api/clean/(?P<sid>[^/]+)/apply")
def api_clean_apply(h, q, body, sid):
    return cleaner.apply(sid, body.get("ids") or [])


# ------------------------------------------------------------------ réglages

@route("GET", "/api/config")
def api_config(h, q, body):
    return {"config": config.public(), "scrapers": scrapers.describe(config.load())}


@route("POST", "/api/config")
def api_config_save(h, q, body):
    new = config.strip_masked(body.get("config") or {})
    new.pop("collections", None)    # gérées par l'écran Collections
    new.pop("romset_dats", None)    # gérés par l'onglet Romset
    if new.get("roms_path"):
        new["roms_path"] = new["roms_path"].strip().strip('"')
        p = Path(new["roms_path"])
        if not p.is_dir():
            raise ApiError(400, "Ce dossier de ROMs est introuvable. La console ou le NAS est-il allumé ?")
        if p.name.lower() != "roms" and (p / "roms").is_dir():  # dossier « share » indiqué à la place de « roms »
            new["roms_path"] = str(p / "roms")
    config.save(new)
    library._overview.update(rows=None, t=0)
    return {"config": config.public(), "scrapers": scrapers.describe(config.load())}


@route("GET", "/api/setup")
def api_setup(h, q, body):
    """Premier lancement : dossiers « roms » trouvés aux emplacements habituels de Batocera."""
    cands = [ROOT_DIR.parent / "roms", Path("//batocera.local/share/roms"), Path("//BATOCERA/share/roms"),
             Path("/userdata/roms")]
    if os.name == "nt":
        cands += [Path(f"{d}:/{sub}") for d in "DEFGHIJKLMNOPQRSTUVWXYZ" for sub in ("roms", "share/roms")]
    else:
        cands += [Path("/Volumes/share/roms"), Path.home() / "roms"]
    ok: dict[Path, bool] = {}

    def probe(p):
        try:
            ok[p] = p.is_dir()
        except OSError:
            ok[p] = False
    # en parallèle et 4 s au plus : une machine éteinte peut mettre une minute à « répondre »
    threads = [threading.Thread(target=probe, args=(p,), daemon=True) for p in cands]
    for t in threads:
        t.start()
    end = time.monotonic() + 4
    for t in threads:
        t.join(max(0, end - time.monotonic()))
    found = list(dict.fromkeys(str(p) for p in cands if ok.get(p)))
    return {"found": found, "host": config.get("batocera_host") or "batocera.local"}


@route("POST", "/api/config/test")
def api_config_test(h, q, body):
    if body.get("source") == "retroachievements":
        try:
            return {"ok": True, "message": retroachievements.test()}
        except retroachievements.RAError as e:
            return {"ok": False, "message": str(e)}
    if body.get("source") == "deepl":
        try:
            return {"ok": True, "message": translate.usage()}
        except translate.TranslateError as e:
            return {"ok": False, "message": str(e)}
    cls = scrapers.BY_ID.get(body.get("source"))
    if not cls:
        raise ApiError(400, "Source inconnue")
    try:
        return {"ok": True, "message": cls(config.load()).test()}
    except scrapers.ScraperError as e:
        return {"ok": False, "message": str(e)}


@route("POST", "/api/batocera/reload")
def api_reload(h, q, body):
    host = config.get("batocera_host")
    if not host:
        raise ApiError(400, "Adresse de la machine Batocera non renseignée")
    try:
        http_get(f"http://{host}:1234/reloadgames", timeout=10)
    except HttpError as e:
        raise ApiError(502, f"Batocera injoignable ({e}). EmulationStation est-il lancé ?")
    return {"ok": True}


# =========================================================================== serveur

class Handler(BaseHTTPRequestHandler):
    server_version = "Retrotheque"
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True  # réponses envoyées sans attente

    def log_message(self, fmt, *args):  # silencieux
        pass

    # ---------------------------------------------------------------- utilitaires
    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, status=200):
        self._send(status, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"),
                   "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def _file(self, path: Path, cache: bool = True):
        try:
            st = path.stat()
        except OSError:
            st = None
        if st is None or not stat.S_ISREG(st.st_mode):
            return self._send(404, b"Introuvable", "text/plain")
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        size = st.st_size
        etag = f'"{st.st_mtime_ns:x}-{size:x}"'
        rng = self.headers.get("Range")
        headers = {"Accept-Ranges": "bytes",
                   "Cache-Control": "max-age=3600" if cache else "no-cache", "ETag": etag}
        if not rng and self.headers.get("If-None-Match") == etag:  # image inchangée : le navigateur garde la sienne
            return self._send(304, b"", ctype, headers)
        if rng and (m := re.match(r"bytes=(\d*)-(\d*)", rng)):
            start = int(m.group(1) or 0)
            end = int(m.group(2)) if m.group(2) else size - 1
            end = min(end, size - 1)
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            return self._stream(206, path, start, max(0, end - start + 1), ctype, headers)
        self._stream(200, path, 0, size, ctype, headers)

    def _stream(self, status: int, path: Path, start: int, length: int, ctype: str, headers: dict):
        """Envoie un fichier par morceaux : une vidéo démarre sans être lue en entier."""
        if length <= 1 << 20:
            with open(path, "rb") as f:
                f.seek(start)
                return self._send(status, f.read(length), ctype, headers)
        with open(path, "rb") as f:
            f.seek(start)
            self.send_response(status)
            for k, v in {"Content-Type": ctype, "Content-Length": str(length), **headers}.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                while length > 0:
                    b = f.read(min(1 << 18, length))
                    if not b:
                        break
                    self.wfile.write(b)
                    length -= len(b)
            except OSError:
                pass
            if length:  # envoi interrompu : la connexion n'est plus réutilisable
                self.close_connection = True

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ApiError(400, "JSON invalide")

    # ---------------------------------------------------------------- méthodes
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method: str):
        # Protection simple : refuse les requêtes venant d'autres sites (CSRF)
        origin = self.headers.get("Origin")
        if method == "POST" and origin and not re.match(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", origin):
            return self._json({"error": "Origine refusée"}, 403)
        url = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(url.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        try:
            if path.startswith("/api/"):
                body = self._body() if method == "POST" else {}
                for m, rx, fn in ROUTES:
                    if m != method:
                        continue
                    mt = rx.match(path)
                    if mt:
                        return self._json(fn(self, q, body, **mt.groupdict()))
                return self._json({"error": "Route inconnue"}, 404)
            if path.startswith("/media/"):
                _, _, rest = path.partition("/media/")
                sid, _, rel = rest.partition("/")
                sysdir = library.system_dir(sid)
                return self._file(safe_join_fast(sysdir, rel), cache=False)
            if path.startswith("/syslogo/"):
                sid = path.rsplit("/", 1)[-1]
                p = system_logo(sid, q.get("v") == "w")
                if not p:
                    return self._send(404, b"", "text/plain")
                return self._file(p, cache=False)
            if path.startswith("/deco/"):
                _, _, rest = path.partition("/deco/")
                sid, _, name = rest.partition("/")
                gd = bezels.games_dir(sid)
                if not gd:
                    return self._send(404, b"", "text/plain")
                return self._file(safe_join_fast(gd, name), cache=False)
            if path.startswith("/remote/"):
                tok = path.rsplit("/", 1)[-1]
                try:
                    data, ct = remote.fetch(tok)
                except KeyError as e:
                    return self._send(404, str(e).encode(), "text/plain")
                except HttpError as e:
                    return self._send(502, str(e).encode(), "text/plain")
                return self._send(200, data, ct, {"Cache-Control": "max-age=86400"})
            # interface web
            if path in ("/", ""):
                path = "/index.html"
            f = safe_join_fast(WEB_DIR, path.lstrip("/"))
            return self._file(f, cache=False)
        except ApiError as e:
            return self._json({"error": str(e)}, e.status)
        except (FileNotFoundError, KeyError) as e:
            return self._json({"error": f"Introuvable : {e}"}, 404)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as e:
            traceback.print_exc()
            try:
                return self._json({"error": f"{type(e).__name__} : {e}"}, 500)
            except OSError:
                return None


class Server(ThreadingHTTPServer):
    # Sous Windows, cette option laisserait plusieurs Retrothèque partager le même port : l'ancienne
    # continuerait de répondre après une mise à jour.
    allow_reuse_address = os.name != "nt"


def serve(port: int) -> ThreadingHTTPServer:
    srv = Server(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    return srv
