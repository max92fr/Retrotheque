"""Médias des jeux : convention de nommage Batocera, détection, enregistrement."""
from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import MEDIA_BY_TAG, MEDIA_TYPES
from .util import norm_title, safe_join, sanitize_filename

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
VIDEO_EXT = {".mp4", ".mkv", ".avi", ".webm", ".mov"}
DOC_EXT = {".pdf", ".cbz"}
MEDIA_FOLDERS = sorted({m["folder"] for m in MEDIA_TYPES} |
                       {"maps", "media", "downloaded_images", "downloaded_videos", "downloaded_media"})

# Suffixes laissés par d'autres outils (ARRM, Skraper…) -> type Batocera
FOREIGN_SUFFIX = re.compile(r"_(screenscraper|skraper|arrm)?_?(boxart|box|cartridge|mix|screenshot|wheel|marquee|"
                            r"fanart|video|manual|titleshot|support|3dbox|snap)(_arrm)?$", re.I)


def media_target(system_dir: Path, rom_stem: str, tag: str, ext: str) -> tuple[Path, str]:
    """Chemin de destination d'un média selon la convention Batocera."""
    mt = MEDIA_BY_TAG[tag]
    ext = ext.lower() if ext.startswith(".") else "." + ext.lower()
    if ext == ".jpeg":
        ext = ".jpg"
    stem = sanitize_filename(Path(rom_stem).name)
    folder = system_dir / mt["folder"]
    p = folder / f"{stem}-{mt['suffix']}{ext}"
    rel = f"./{mt['folder']}/{p.name}"
    return p, rel


def resolve(system_dir: Path, rel: str | None) -> Path | None:
    if not rel:
        return None
    try:
        p = safe_join(system_dir, rel)
    except ValueError:
        return None
    return p


def exists_fast(system_dir: Path, rel: str) -> bool:
    """Test d'existence sans résolution de chemin (coûteuse sur un partage réseau)."""
    r = rel.replace("\\", "/")
    while r.startswith("./"):
        r = r[2:]
    if not r or ".." in r.split("/") or r.startswith("/") or ":" in r:
        return False
    return os.path.exists(os.path.join(system_dir, r))


def exists(system_dir: Path, rel: str | None) -> bool:
    p = resolve(system_dir, rel)
    return bool(p and p.exists())


def list_media_files(system_dir: Path) -> dict[str, list[Path]]:
    """Tous les fichiers présents dans les dossiers de médias, par dossier."""
    def walk(f):
        d = system_dir / f
        if not d.is_dir():
            return None
        files = []
        for root, _dirs, names in os.walk(d):
            for n in names:
                if n.lower() in ("thumbs.db", "desktop.ini") or n.startswith("."):
                    continue
                files.append(Path(root) / n)
        return files
    with ThreadPoolExecutor(max_workers=8) as ex:  # dossiers lus en parallèle : l'attente vient du réseau
        return {f: files for f, files in zip(MEDIA_FOLDERS, ex.map(walk, MEDIA_FOLDERS)) if files is not None}


# Dossiers « typés » d'autres outils (ES-DE, Skraper, Skyscraper…) : <dossier>/<nom du jeu>.<ext>
FOLDER_TAGS = {
    "videos": "video", "video": "video", "snap": "video",
    "box3d": "boxart", "3dboxes": "boxart", "box-3d": "boxart",
    "box2d": "thumbnail", "covers": "thumbnail", "boxart": "thumbnail", "boxfront": "thumbnail", "box": "thumbnail",
    "screenshots": "image", "screenshot": "image", "snaps": "image", "images": "image", "ingame": "image",
    "titlescreens": "titleshot", "titles": "titleshot", "titleshots": "titleshot",
    "wheel": "marquee", "wheels": "marquee", "marquees": "marquee", "logos": "marquee", "logo": "marquee",
    "fanart": "fanart", "fanarts": "fanart", "manuals": "manual", "manual": "manual",
    "backcovers": "boxback", "boxback": "boxback", "physicalmedia": "cartridge", "support": "cartridge",
    "cartridges": "cartridge", "miximages": "mix", "mix": "mix", "mixes": "mix", "bezels": "bezel", "maps": "map",
    "downloaded_images": "image", "downloaded_videos": "video",
}
MEDIA_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".mkv", ".webm", ".avi", ".pdf", ".cbz"}


# Dossiers créés par LaunchBox à la racine d'un système : <Type>/<Région>/<Titre du jeu>-01.png
LB_FOLDER_TAGS = {
    "box - front": "thumbnail", "box - front - reconstructed": "thumbnail", "box - 3d": "boxart",
    "box - back": "boxback", "clear logo": "marquee", "screenshot - gameplay": "image",
    "screenshot - game title": "titleshot", "fanart - background": "fanart", "cart - front": "cartridge",
    "disc": "cartridge", "arcade - marquee": "marquee", "advertisement flyer - front": "thumbnail",
    "arcade - cabinet": "boxart", "manual": "manual",
}
LB_REGIONS = ["france", "europe", "world", "north america", "united states", "japan"]


def list_launchbox_files(system_dir: Path) -> list[tuple[str, Path]]:
    out = []
    try:
        entries = list(os.scandir(system_dir))
    except OSError:
        return out
    for e in entries:
        tag = LB_FOLDER_TAGS.get(e.name.casefold())
        if not tag or not e.is_dir():
            continue
        for root, _dirs, names in os.walk(e.path):
            for n in names:
                p = Path(root) / n
                if p.suffix.lower() in MEDIA_EXTS:
                    out.append((tag, p))
    return out


def _lb_rank(p: Path) -> int:
    reg = p.parent.name.casefold()
    return LB_REGIONS.index(reg) if reg in LB_REGIONS else len(LB_REGIONS)


class MediaIndex(dict):
    """chemin relatif (casse ignorée) -> Path, plus deux index :
    - typed : (type, nom de fichier du jeu) -> chemin (dossiers typés d'autres outils) ;
    - lb    : (type, titre normalisé) -> chemin (dossiers LaunchBox, nommés d'après le titre)."""

    def __init__(self, system_dir: Path, files: dict[str, list[Path]], lb_files: list | None = None):
        super().__init__()
        self.typed: dict[tuple[str, str], Path] = {}
        self.lb: dict[tuple[str, str], Path] = {}
        for _folder, lst in files.items():
            for p in lst:
                rel = p.relative_to(system_dir).as_posix()
                self[rel.casefold()] = p
                tag = FOLDER_TAGS.get(p.parent.name.casefold())
                if tag and p.suffix.lower() in MEDIA_EXTS:
                    self.typed.setdefault((tag, p.stem.casefold()), p)
        for tag, p in sorted(lb_files or [], key=lambda x: _lb_rank(x[1])):
            self[p.relative_to(system_dir).as_posix().casefold()] = p
            title = re.sub(r"-\d+$", "", p.stem)
            self.lb.setdefault((tag, norm_title(title)), p)


def convention_candidates(system_dir: Path, rom_stem: str, files_by_name: dict,
                          titles: tuple = ()) -> dict[str, str]:
    """Médias présents dans le dossier mais absents de la gamelist :
    convention Batocera (images/<jeu>-<type>.png), dossiers typés d'autres outils (media/videos/<jeu>.mp4)
    ou dossiers LaunchBox (Box - 3D/Europe/<Titre>-01.png, retrouvés par le titre du jeu)."""
    found = {}
    stem = sanitize_filename(Path(rom_stem).name).casefold()
    for mt in MEDIA_TYPES:
        for ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".mkv", ".pdf", ".cbz"):
            key = f"{mt['folder']}/{stem}-{mt['suffix']}{ext}"
            p = files_by_name.get(key)
            if p is not None:
                found[mt["tag"]] = "./" + p.relative_to(system_dir).as_posix()
                break
    typed = getattr(files_by_name, "typed", None)
    if typed:
        for mt in MEDIA_TYPES:
            if mt["tag"] in found:
                continue
            p = typed.get((mt["tag"], stem)) or typed.get((mt["tag"], Path(rom_stem).name.casefold()))
            if p is not None:
                found[mt["tag"]] = "./" + p.relative_to(system_dir).as_posix()
    lb = getattr(files_by_name, "lb", None)
    if lb:
        keys = [norm_title(t) for t in (*titles, rom_stem) if t]
        for mt in MEDIA_TYPES:
            if mt["tag"] in found:
                continue
            for k in keys:
                p = lb.get((mt["tag"], k))
                if p is not None:
                    found[mt["tag"]] = "./" + p.relative_to(system_dir).as_posix()
                    break
    return found


def is_conventional(rel: str, rom_stem: str, tag: str) -> bool:
    """Le média est-il déjà rangé selon la convention Batocera ?"""
    mt = MEDIA_BY_TAG[tag]
    r = rel.replace("\\", "/")
    while r.startswith("./"):
        r = r[2:]
    stem = sanitize_filename(Path(rom_stem).name)
    return Path(r).parent.as_posix().casefold() == mt["folder"] and Path(r).stem.casefold() == f"{stem}-{mt['suffix']}".casefold()


def guess_ext(url: str, content_type: str | None, data: bytes) -> str:
    sig = data[:12]
    if sig.startswith(b"\x89PNG"):
        return ".png"
    if sig[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if sig[:4] == b"GIF8":
        return ".gif"
    if sig[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if sig[:4] == b"%PDF":
        return ".pdf"
    if data[4:8] == b"ftyp":
        return ".mp4"
    if sig[:4] == b"\x1a\x45\xdf\xa3":
        return ".mkv"
    ct = (content_type or "").lower()
    for k, v in (("png", ".png"), ("jpeg", ".jpg"), ("jpg", ".jpg"), ("gif", ".gif"), ("webp", ".webp"),
                 ("pdf", ".pdf"), ("mp4", ".mp4")):
        if k in ct:
            return v
    m = re.search(r"\.(png|jpe?g|gif|webp|pdf|mp4|mkv)(\?|$)", url, re.I)
    return "." + m.group(1).lower() if m else ".png"


def is_valid_media(data: bytes) -> bool:
    if len(data) < 64:
        return False
    head = data[:200].lstrip().lower()
    return not (head.startswith(b"<!doctype") or head.startswith(b"<html") or head.startswith(b"{") or
                head.startswith(b"erreur") or head.startswith(b"<?xml"))


def save_media(system_dir: Path, rom_stem: str, tag: str, data: bytes, ext: str) -> str:
    """Écrit un média et renvoie son chemin relatif pour la gamelist."""
    dest, rel = media_target(system_dir, rom_stem, tag, ext)
    dest.parent.mkdir(parents=True, exist_ok=True)
    # supprime un éventuel média du même type avec une autre extension
    for old in dest.parent.glob(f"{dest.stem}.*"):
        if old != dest and old.suffix.lower() in IMAGE_EXT | VIDEO_EXT | DOC_EXT:
            try:
                old.unlink()
            except OSError:
                pass
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    return rel
