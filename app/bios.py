"""BIOS : vérification selon la liste officielle de Batocera, pour la version installée.

Batocera décrit chaque BIOS attendu (chemin dans /userdata/bios et empreinte MD5) dans son script
« batocera-systems ». Retrothèque lit la version installée (system/data.version), télécharge la liste
de cette version depuis le dépôt Batocera (elle suit donc les mises à jour) et vérifie vos fichiers.
Aucun BIOS n'est téléchargé : on peut seulement importer ceux que vous possédez depuis un dossier.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import time
import zipfile
from pathlib import Path

from . import config
from .util import CACHE_DIR, http_get, http_json

REPO = "batocera-linux/batocera.linux"
RAW = "https://raw.githubusercontent.com/" + REPO + "/{ref}/package/batocera/core/batocera-scripts/scripts/batocera-systems"
TAGS = "https://api.github.com/repos/" + REPO + "/tags?per_page=100"
CACHE = CACHE_DIR / "batocera"
MD5_FILE = CACHE_DIR / "bios-md5.json"
_md5_cache: dict[str, str] | None = None


def _md5_known() -> dict[str, str]:
    """Empreintes déjà calculées, gardées d'un lancement à l'autre (clé : chemin, taille et date)."""
    global _md5_cache
    if _md5_cache is None:
        try:
            _md5_cache = json.loads(MD5_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _md5_cache = {}
    return _md5_cache


def _md5_store() -> None:
    try:
        MD5_FILE.parent.mkdir(parents=True, exist_ok=True)
        MD5_FILE.write_text(json.dumps(dict(_md5_known())), encoding="utf-8")
    except OSError:
        pass


def share_root() -> Path | None:
    root = config.roms_root()
    return root.parent if root else None


def console_root() -> Path | None:
    """Partage « share » de la console elle-même, s'il est joignable."""
    host = (config.get("batocera_host") or "batocera.local").strip()
    p = Path("//" + host + "/share")
    try:
        return p if (p / "system").is_dir() else None
    except OSError:
        return None


def _read_version(root: Path) -> tuple[str | None, float]:
    p = root / "system" / "data.version"
    txt = p.read_text(encoding="utf-8", errors="replace").strip()
    return (txt.split()[0] if txt else None), p.stat().st_mtime


def version_info() -> dict:
    """Version installée et origine de l'information : réglage forcé, console, puis copie du partage."""
    forced = (config.get("batocera_version") or "").strip()
    if forced:
        return {"version": forced, "source": "réglage", "stale": False}
    croot = console_root()
    if croot:
        try:
            v, _m = _read_version(croot)
            if v:
                return {"version": v, "source": f"console ({croot})", "stale": False, "age_days": 0}
        except OSError:
            pass
    root = share_root()
    try:
        v, mtime = _read_version(root)
        logs = root / "system" / "logs"
        recent = max((f.stat().st_mtime for f in logs.iterdir()), default=0) if logs.is_dir() else 0
        stale = time.time() - max(recent, mtime) > 30 * 86400
        return {"version": v, "source": "system/data.version du partage",
                "stale": stale, "age_days": int((time.time() - mtime) / 86400)}
    except (OSError, TypeError):
        return {"version": None, "source": None, "stale": True}


def installed_version() -> str | None:
    return version_info()["version"]


def _cached(name: str, max_age: float, fetch):
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / name
    if p.exists() and (max_age < 0 or time.time() - p.stat().st_mtime < max_age):
        return p.read_text(encoding="utf-8")
    try:
        data = fetch()
    except Exception:
        if p.exists():
            return p.read_text(encoding="utf-8")  # hors ligne : dernière version connue
        raise
    p.write_text(data, encoding="utf-8")
    return data


def tags() -> list[str]:
    txt = _cached("tags.json", 86400, lambda: json.dumps([t["name"] for t in http_json(TAGS, timeout=30)]))
    return json.loads(txt)


def _vkey(tag: str):
    m = re.match(r"batocera-(\d+)(?:\.(\d+))?$", tag)
    return (int(m.group(1)), int(m.group(2) or 0)) if m else None


def ref_for(version: str | None) -> str:
    """Étiquette Git correspondant à la version installée (ex. 43 -> batocera-43.1), sinon master."""
    if not version:
        return "master"
    try:
        major = int(re.match(r"\d+", version).group(0))
    except (AttributeError, ValueError):
        return "master"
    cands = [t for t in tags() if (_vkey(t) or (0,))[0] == major]
    return max(cands, key=_vkey) if cands else "master"


def systems(ref: str) -> dict:
    txt = _cached(f"batocera-systems-{ref}.py", 86400 if ref == "master" else -1,
                  lambda: http_get(RAW.format(ref=ref), timeout=60)[0].decode("utf-8", "replace"))
    tree = ast.parse(txt)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "systems" for t in node.targets):
            return ast.literal_eval(node.value)
    raise RuntimeError("Liste des BIOS illisible")


def _md5(path: Path, member: str | None = None) -> str | None:
    try:
        st = path.stat()
    except OSError:
        return None
    known = _md5_known()
    key = f"{path}|{member or ''}|{st.st_size}|{st.st_mtime}"
    if key in known:
        return known[key]
    h = hashlib.md5()
    try:
        if member:
            with zipfile.ZipFile(path) as z:
                with z.open(member) as f:
                    for b in iter(lambda: f.read(1 << 20), b""):
                        h.update(b)
        else:
            with open(path, "rb") as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
    except (OSError, KeyError, zipfile.BadZipFile):
        return None
    known[key] = h.hexdigest()
    return known[key]


def check(only: set[str] | None = None) -> dict:
    version = installed_version()
    ref = ref_for(version)
    root = share_root()
    before = len(_md5_known())
    out = []
    for sid, s in sorted(systems(ref).items(), key=lambda x: x[1].get("name", x[0]).casefold()):
        if only is not None and sid not in only:
            continue
        reqs: dict[tuple, dict] = {}
        for b in s.get("biosFiles", []):
            k = (b["file"], b.get("zippedFile"))
            r = reqs.setdefault(k, {"file": b["file"], "zipped": b.get("zippedFile"), "md5": [], "note": b.get("note", "")})
            m = b.get("md5")
            for x in (m if isinstance(m, list) else [m] if m else []):
                r["md5"].append(str(x).lower())
        files = []
        for r in reqs.values():
            p = root / r["file"]
            if not p.exists():
                st = "absent"
            elif not r["md5"]:
                st = "ok"
            else:
                m = _md5(p, r["zipped"])
                st = "ok" if m in r["md5"] else ("illisible" if m is None else "version inconnue")
            files.append({**r, "status": st, "name": f"{r['file']}" + (f" → {r['zipped']}" if r["zipped"] else "")})
        if not files:
            continue
        ok = sum(1 for f in files if f["status"] == "ok")
        out.append({"id": sid, "name": s.get("name", sid), "files": files, "ok": ok, "total": len(files)})
    if len(_md5_known()) != before:
        _md5_store()
    return {"version": version, "ref": ref, "systems": out}


def import_folder(folder: str) -> dict:
    """Copie dans bios/ les fichiers d'un dossier dont l'empreinte correspond à un BIOS manquant ou faux."""
    src = Path(folder)
    if not src.is_dir():
        raise FileNotFoundError("Dossier introuvable")
    res = check()
    wanted: dict[str, list[dict]] = {}
    for s in res["systems"]:
        for f in s["files"]:
            if f["status"] != "ok" and not f["zipped"]:
                for m in f["md5"]:
                    wanted.setdefault(m, []).append(f)
    root = share_root()
    copied, scanned = [], 0
    for dirpath, _dirs, names in os.walk(src):
        for n in names:
            p = Path(dirpath) / n
            try:
                if p.stat().st_size > 128 * 1024 * 1024:
                    continue
            except OSError:
                continue
            scanned += 1
            m = _md5(p)
            for f in wanted.get(m or "", []):
                dest = root / f["file"]
                if dest.exists() and _md5(dest) in f["md5"]:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dest)
                copied.append(f["file"])
    return {"scanned": scanned, "copied": sorted(set(copied))}
