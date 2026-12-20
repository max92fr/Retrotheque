"""Corbeille : celle du serveur (NAS) si elle existe, sinon une corbeille interne vidée automatiquement.

- Corbeille du serveur : sur un NAS Synology (dossier « #recycle ») ou un partage Samba avec corbeille
  (« .recycle »), un fichier supprimé par le réseau y part automatiquement. Retrothèque se contente donc
  de supprimer : la restauration et le vidage se font depuis le NAS (DSM → File Station, et une tâche
  planifiée « Vider la corbeille » pour la purge automatique).
- Corbeille interne : les fichiers sont déplacés dans retrotheque/corbeille/<date>/… et purgés
  automatiquement au bout de N jours (réglable). Restauration possible depuis Réglages.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config
from .util import CACHE_DIR, now_stamp

RECYCLE_NAMES = ("#recycle", ".recycle", "@Recycle", "$RECYCLE.BIN")


def nas_recycle() -> Path | None:
    """Corbeille réseau du partage qui contient les ROMs, si elle existe."""
    root = config.roms_root()
    if not root:
        return None
    for base in (root, *root.parents):
        for n in RECYCLE_NAMES[:3]:
            p = base / n
            try:
                if p.is_dir():
                    return p
            except OSError:
                pass
        if base.parent == base:
            break
    return None


def mode() -> str:
    m = config.get("trash_mode", "auto")
    if m == "auto":
        return "nas" if nas_recycle() else "interne"
    if m == "nas" and not nas_recycle():
        return "interne"  # sécurité : jamais de suppression sans filet
    return m


def internal_dir() -> Path:
    return config.trash_dir()


def _roots() -> dict[str, Path]:
    root = config.roms_root()
    return {"": root, "_decorations": root.parent / "decorations"} if root else {}


def _trash_rel(target: Path) -> Path:
    """Chemin dans un lot : relatif au dossier des ROMs, ou préfixé « _decorations » pour les décors."""
    for prefix, base in _roots().items():
        try:
            rel = target.relative_to(base)
            return Path(prefix) / rel if prefix else rel
        except ValueError:
            continue
    return Path("_autres") / target.name


def _origin(rel: Path) -> Path | None:
    roots = _roots()
    if rel.parts and rel.parts[0] == "_decorations":
        return roots["_decorations"] / Path(*rel.parts[1:])
    if rel.parts and rel.parts[0] in ("_autres", "_gamelists"):
        return None
    return roots[""] / rel if roots else None


def keep_entries(stamp: str, sid: str, elements: list) -> None:
    """Conserve, dans le lot, les entrées de gamelist des jeux supprimés (pour les restaurer avec eux)."""
    import xml.etree.ElementTree as ET
    if mode() != "interne" or not elements:
        return
    p = internal_dir() / stamp / "_gamelists" / f"{sid}.xml"
    p.parent.mkdir(parents=True, exist_ok=True)
    root = ET.parse(p).getroot() if p.exists() else ET.Element("gameList")
    for el in elements:
        root.append(el)
    ET.indent(root, space="\t")
    p.write_text('<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode"), encoding="utf-8")


def discard(sysdir: Path, target: Path, stamp: str | None = None) -> str:
    """Met un fichier ou un dossier à la corbeille. Renvoie un libellé de destination."""
    if mode() == "nas":
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return "corbeille du NAS"
    stamp = stamp or now_stamp()
    dest = internal_dir() / stamp / _trash_rel(target)
    dest.parent.mkdir(parents=True, exist_ok=True)
    n = 1
    while dest.exists():
        dest = dest.with_name(f"{dest.stem} ({n}){dest.suffix}")
        n += 1
    shutil.move(str(target), str(dest))
    return str(dest)


# --------------------------------------------------------------------------- corbeille interne

def _size(p: Path) -> tuple[int, int]:
    """Taille et nombre de fichiers, lus avec la liste du dossier (sans interroger chaque fichier)."""
    total = count = 0
    todo = [str(p)]
    while todo:
        try:
            with os.scandir(todo.pop()) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            todo.append(e.path)
                        else:
                            total += e.stat(follow_symlinks=False).st_size
                            count += 1
                    except OSError:
                        pass
        except OSError:
            pass
    return total, count


SIZES_FILE = CACHE_DIR / "corbeille.json"
_sizes_lock = threading.Lock()


def _sizes(dirs: list[Path]) -> dict[str, tuple[int, int]]:
    """Tailles des lots. Un lot de plus d'une heure ne change plus : sa taille est mémorisée."""
    with _sizes_lock:
        try:
            known = json.loads(SIZES_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            known = {}
        todo = [b for b in dirs if str(b) not in known]
        with ThreadPoolExecutor(max_workers=6) as ex:
            fresh = dict(zip(map(str, todo), ex.map(_size, todo)))
        keep = {str(b): known[str(b)] for b in dirs if str(b) in known}
        keep.update({str(b): fresh[str(b)] for b in todo if time.time() - _date(b) > 3600})
        if keep != known:
            try:
                SIZES_FILE.parent.mkdir(parents=True, exist_ok=True)
                SIZES_FILE.write_text(json.dumps(keep), encoding="utf-8")
            except OSError:
                pass
        return {**keep, **fresh}


def _forget_size(b: Path) -> None:
    with _sizes_lock:
        try:
            known = json.loads(SIZES_FILE.read_text(encoding="utf-8"))
            if known.pop(str(b), None) is not None:
                SIZES_FILE.write_text(json.dumps(known), encoding="utf-8")
        except (OSError, ValueError):
            pass


def _date(b: Path) -> float:
    try:
        return time.mktime(time.strptime(b.name[:15], "%Y%m%dT%H%M%S"))
    except ValueError:
        return b.stat().st_mtime


def _batch_dirs() -> list[Path]:
    d = internal_dir()
    return sorted((b for b in d.iterdir() if b.is_dir()), reverse=True) if d.is_dir() else []


def batches() -> list[dict]:
    out = []
    dirs = _batch_dirs()
    sizes = _sizes(dirs)
    for b in dirs:
        size, count = sizes[str(b)]
        systems = sorted(("décors" if x.name == "_decorations" else x.name) for x in b.iterdir()
                         if x.is_dir() and x.name not in ("_gamelists", "_autres"))
        out.append({"id": b.name, "date": _date(b), "size": size, "files": count, "systems": systems})
    return out


def restore(batch: str) -> dict:
    """Remet les fichiers d'un lot à leur emplacement d'origine (sans jamais écraser)."""
    root = config.roms_root()
    src = internal_dir() / Path(batch).name
    if not root or not src.is_dir():
        raise FileNotFoundError("Lot introuvable")
    restored = skipped = 0
    for dirpath, _dirs, files in os.walk(src):
        for f in files:
            p = Path(dirpath) / f
            dest = _origin(p.relative_to(src))
            if dest is None:
                continue
            if dest.exists():
                skipped += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), str(dest))
            restored += 1
    entries = _restore_entries(src)
    _forget_size(src)
    for dirpath, _dirs, _files in os.walk(src, topdown=False):
        try:
            os.rmdir(dirpath)
        except OSError:
            pass
    return {"restored": restored, "skipped": skipped, "entries": entries}


def _restore_entries(src: Path) -> int:
    """Remet dans leur gamelist les entrées des jeux supprimés, si elles n'y sont pas déjà."""
    import xml.etree.ElementTree as ET
    from .gamelist import Gamelist, lock_for
    d = src / "_gamelists"
    root = config.roms_root()
    n = 0
    if not d.is_dir() or not root:
        return 0
    for f in d.glob("*.xml"):
        sysdir = root / f.stem
        if not sysdir.is_dir():
            continue
        with lock_for(sysdir):
            gl = Gamelist(sysdir)
            for el in ET.parse(f).getroot():
                if gl.find(el.findtext("path") or "") is None:
                    gl.root.append(el)
                    n += 1
            gl.load_index()
            gl.save()
        f.unlink()
    return n


def purge(batch: str | None = None, older_than_days: float | None = None) -> int:
    """Vide un lot, ou les lots plus anciens que N jours. Sur un NAS avec corbeille, ils y passent encore."""
    n = 0
    for b in _batch_dirs():
        if batch and b.name != batch:
            continue
        if older_than_days is not None and time.time() - _date(b) < older_than_days * 86400:
            continue
        shutil.rmtree(b, ignore_errors=True)
        _forget_size(b)
        n += 1
    return n


def auto_purge_loop():
    """Purge quotidienne de la corbeille interne selon le délai réglé."""
    def run():
        while True:
            days = float(config.get("trash_days", 30) or 0)
            if days > 0:
                try:
                    purge(older_than_days=days)
                except Exception:
                    pass
            time.sleep(6 * 3600)
    threading.Thread(target=run, name="purge-corbeille", daemon=True).start()
