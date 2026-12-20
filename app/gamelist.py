"""Lecture et écriture des gamelist.xml de Batocera, sans perte de données.

Principes :
  - toutes les balises et tous les attributs inconnus sont conservés ;
  - l'ordre des entrées est conservé (les nouvelles sont ajoutées à la fin) ;
  - chaque écriture est précédée d'une sauvegarde horodatée et se fait de
    manière atomique (fichier temporaire puis remplacement).
"""
from __future__ import annotations

import os
import re
import shutil
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from . import config
from .util import now_stamp

_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()

_INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def lock_for(system_dir: Path) -> threading.RLock:
    key = str(system_dir).lower()
    with _locks_guard:
        if key not in _locks:
            _locks[key] = threading.RLock()
        return _locks[key]


def norm_path(p: str) -> str:
    p = (p or "").strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/")


class Gamelist:
    def __init__(self, system_dir: Path):
        self.system_dir = system_dir
        self.path = system_dir / "gamelist.xml"
        self.root: ET.Element = ET.Element("gameList")
        self.error: str | None = None
        self.existed = False
        self._index: dict[str, ET.Element] = {}
        self._index_ci: dict[str, ET.Element] = {}
        self.load()

    # ------------------------------------------------------------------ lecture
    def load(self):
        self._index.clear()
        self._index_ci.clear()
        if not self.path.exists():
            self.root = ET.Element("gameList")
            return
        self.existed = True
        try:
            raw = self.path.read_bytes()
            try:
                self.root = ET.fromstring(raw)
            except ET.ParseError:
                txt = _INVALID_XML.sub("", raw.decode("utf-8", "replace"))
                txt = re.sub(r"&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", txt)
                self.root = ET.fromstring(txt.encode("utf-8"))
                self.error = "Gamelist réparée automatiquement (caractères invalides)"
        except (ET.ParseError, OSError) as e:
            self.error = f"Gamelist illisible : {e}"
            self.root = ET.Element("gameList")
            return
        for el in self.root:
            if el.tag in ("game", "folder"):
                p = norm_path(el.findtext("path") or "")
                if p:
                    self._index.setdefault(p, el)
                    self._index_ci.setdefault(p.casefold(), el)

    def load_index(self):
        """Reconstruit l'index des chemins après des modifications de structure."""
        self._index.clear()
        self._index_ci.clear()
        for el in self.root:
            if el.tag in ("game", "folder"):
                p = norm_path(el.findtext("path") or "")
                if p:
                    self._index.setdefault(p, el)
                    self._index_ci.setdefault(p.casefold(), el)

    def entries(self, tag: str = "game"):
        return [el for el in self.root if el.tag == tag]

    def find(self, rel: str) -> ET.Element | None:
        p = norm_path(rel)
        return self._index.get(p) or self._index_ci.get(p.casefold())

    @staticmethod
    def to_dict(el: ET.Element) -> dict:
        d: dict = {}
        for c in el:
            if c.tag not in d and len(c) == 0:
                d[c.tag] = (c.text or "").strip() if c.tag != "desc" else (c.text or "")
        if el.get("id"):
            d["_ssid"] = el.get("id")
        scraps = el.findall("scrap")
        if scraps:
            scrap = max(scraps, key=lambda s: s.get("date") or "")
            d["_scrap"] = {"name": scrap.get("name"), "date": scrap.get("date")}
        return d

    # ------------------------------------------------------------------ écriture
    def ensure(self, rel: str, tag: str = "game") -> ET.Element:
        el = self.find(rel)
        if el is None:
            el = ET.SubElement(self.root, tag)
            pe = ET.SubElement(el, "path")
            pe.text = "./" + norm_path(rel)
            self._index[norm_path(rel)] = el
            self._index_ci[norm_path(rel).casefold()] = el
        return el

    def remove(self, rel: str) -> bool:
        p = norm_path(rel)
        removed = False
        for el in list(self.root):
            if el.tag in ("game", "folder") and norm_path(el.findtext("path") or "") == p:
                self.root.remove(el)
                removed = True
        self._index.pop(p, None)
        self._index_ci.pop(p.casefold(), None)
        return removed

    @staticmethod
    def set_field(el: ET.Element, tag: str, value) -> None:
        child = el.find(tag)
        if value is None or (isinstance(value, str) and value.strip() == ""):
            if child is not None:
                el.remove(child)
            return
        if child is None:
            child = ET.SubElement(el, tag)
        child.text = str(value)

    @staticmethod
    def mark_scraped(el: ET.Element, source: str, stamp: str):
        for s in el.findall("scrap"):
            if s.get("name") == source:
                el.remove(s)
        s = ET.SubElement(el, "scrap")
        s.set("name", source)
        s.set("date", stamp)

    def sort(self):
        games = [el for el in self.root if el.tag in ("game", "folder")]
        others = [el for el in self.root if el.tag not in ("game", "folder")]
        games.sort(key=lambda e: ((e.findtext("name") or e.findtext("path") or "").casefold()))
        for el in list(self.root):
            self.root.remove(el)
        for el in others + games:
            self.root.append(el)

    def backup(self) -> Path | None:
        if not self.path.exists():
            return None
        dest_dir = config.backup_dir() / self.system_dir.name
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"gamelist-{now_stamp()}.xml"
        n = 1
        while dest.exists():
            dest = dest_dir / f"gamelist-{now_stamp()}-{n}.xml"
            n += 1
        shutil.copy2(self.path, dest)
        keep = int(config.get("backup_keep", 15))
        olds = sorted(dest_dir.glob("gamelist-*.xml"))
        for f in olds[:-keep] if keep > 0 else []:
            try:
                f.unlink()
            except OSError:
                pass
        return dest

    def save(self):
        if self.error and self.error.startswith("Gamelist illisible"):
            raise RuntimeError("La gamelist d'origine est illisible : écriture refusée pour ne rien perdre. "
                               "Corrigez-la ou supprimez-la manuellement.")
        self.backup()
        # Nettoyage : éléments vides superflus
        for el in self.root:
            for c in list(el):
                if c.tag not in ("path", "scrap") and len(c) == 0 and not (c.text or "").strip() and not c.attrib:
                    el.remove(c)
        ET.indent(self.root, space="\t")
        xml = '<?xml version="1.0"?>\n' + ET.tostring(self.root, encoding="unicode") + "\n"
        tmp = self.path.with_name("gamelist.xml.retrotheque.tmp")
        tmp.write_text(xml, encoding="utf-8", newline="\n")
        # Sur un partage réseau, le remplacement échoue parfois (« Accès refusé ») tant qu'un autre
        # programme (indexation du NAS, lecture en cours…) garde le fichier ouvert : on réessaie,
        # puis on réécrit le fichier en place en dernier recours.
        for attempt in range(6):
            try:
                os.replace(tmp, self.path)
                break
            except PermissionError:
                if attempt < 5:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                self.path.write_text(xml, encoding="utf-8", newline="\n")
                try:
                    tmp.unlink()
                except OSError:
                    pass
        self.existed = True


def list_backups(system_dir: Path) -> list[dict]:
    d = config.backup_dir() / system_dir.name
    if not d.is_dir():
        return []
    out = []
    for f in sorted(d.glob("gamelist-*.xml"), reverse=True):
        st = f.stat()
        out.append({"file": f.name, "size": st.st_size, "mtime": st.st_mtime})
    return out


def restore_backup(system_dir: Path, name: str):
    src = config.backup_dir() / system_dir.name / Path(name).name
    if not src.is_file():
        raise FileNotFoundError(name)
    with lock_for(system_dir):
        gl = Gamelist(system_dir)
        gl.backup()
        shutil.copy2(src, system_dir / "gamelist.xml")
