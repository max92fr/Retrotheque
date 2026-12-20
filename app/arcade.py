"""Romsets arcade : référentiel exact par système, vérification et reconstruction.

Chaque version d'émulateur attend un romset précis (ex. Batocera v43 : FBNeo 1.0.0.03, MAME 0.285).
Le référentiel est un DAT (Logiqx XML, sortie `mame -listxml` ou DAT clrmamepro). Batocera fournit
celui de FBNeo dans /userdata/bios/fbneo ; pour MAME, il faut le DAT de la version exacte.

Vérification : pour chaque ZIP, on compare les fichiers internes (CRC) à ceux attendus par le DAT.
Reconstruction : on reconstruit les sets incomplets ou mal nommés à partir de toutes les ROM que vous
possédez déjà (tous dossiers arcade confondus). Rien n'est téléchargé : il est impossible de créer une
ROM que vous n'avez pas.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import threading
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .dats import parse_clrmamepro
from .util import CACHE_DIR, ROOT_DIR, now_stamp

DUP_SUFFIX = re.compile(r"^(.*?)\s?\((\d)\)$")
FORMATS = {"non-merged": "Non fusionné (chaque jeu complet, BIOS à part)",
           "split": "Séparé (les clones ne contiennent que leurs différences)"}

BOARD_LABELS = {
    "cps1": "CPS-1", "cps2": "CPS-2", "cps3": "CPS-3", "neogeo": "Neo Geo", "pgm": "PGM", "pgm2": "PGM2",
    "cave": "Cave", "toaplan1": "Toaplan", "toaplan2": "Toaplan", "sys16a": "Sega System 16", "sys16b": "Sega System 16",
    "segas16a": "Sega System 16", "segas16b": "Sega System 16", "sys18": "Sega System 18", "segas18": "Sega System 18",
    "sys1": "Sega System 1", "system1": "Sega System 1", "segas32": "Sega System 32", "taitof2": "Taito F2",
    "taitof3": "Taito F3", "taito_f2": "Taito F2", "taito_f3": "Taito F3", "galaxian": "Galaxian", "pacman": "Pac-Man",
    "konamigx": "Konami GX", "zn": "Sony ZN", "midyunit": "Midway Y-Unit", "midtunit": "Midway T-Unit",
    "midwunit": "Midway Wolf", "seta": "Seta", "seta2": "Seta 2", "psikyo": "Psikyo", "psikyosh": "Psikyo SH",
    "nmk16": "NMK16", "kaneko16": "Kaneko 16", "irem_m72": "Irem M72", "m72": "Irem M72", "m92": "Irem M92",
    "dec0": "Data East DEC0", "deco32": "Data East DEC32", "itech32": "Incredible Technologies", "sys24": "Sega System 24",
    "naomi": "Naomi", "model2": "Model 2", "model3": "Model 3", "stv": "Sega ST-V", "namcos22": "Namco System 22",
    "m58": "Irem M58", "m62": "Irem M62", "m63": "Irem M63", "m90": "Irem M90", "m107": "Irem M107",
    "xbrd": "Sega X Board", "segaxbd": "Sega X Board", "ybrd": "Sega Y Board", "segaybd": "Sega Y Board",
    "hangon": "Sega Hang-On", "outrun": "Sega OutRun", "1942": "Capcom (avant CPS)", "1943": "Capcom (avant CPS)",
    "commando": "Capcom (avant CPS)", "gng": "Capcom (avant CPS)", "lwings": "Capcom (avant CPS)",
    "sidearms": "Capcom (avant CPS)", "blktiger": "Capcom (avant CPS)", "vulgus": "Capcom (avant CPS)",
    "toaplan": "Toaplan", "cps1_s": "CPS-1", "kaneko": "Kaneko", "taitob": "Taito B", "taitox": "Taito X",
    "taitoz": "Taito Z", "taito_b": "Taito B", "taito_z": "Taito Z", "konamigt": "Konami GT", "tmnt": "Konami TMNT",
    "simpsons": "Konami", "segae": "Sega System E", "sys2": "Sega System 2", "segas24": "Sega System 24",
}


# Constructeurs dont tous les pilotes partagent un dossier (ex. cave/d_donpachi.cpp, cave/d_cv1k.cpp)
FAMILY_FOLDERS = {"cave": "Cave", "psikyo": "Psikyo", "toaplan": "Toaplan", "kaneko": "Kaneko", "seta": "Seta"}


def board_of(sourcefile: str | None) -> str:
    if not sourcefile:
        return ""
    parts = sourcefile.replace("\\", "/").lower().split("/")
    if len(parts) > 1 and parts[-2] in FAMILY_FOLDERS:
        return FAMILY_FOLDERS[parts[-2]]
    key = Path(sourcefile.replace("\\", "/")).stem.lower()
    if key.startswith("d_"):
        key = key[2:]
    return BOARD_LABELS.get(key, key.upper())


@dataclass
class RSet:
    name: str
    desc: str = ""
    year: str = ""
    manuf: str = ""
    cloneof: str | None = None
    romof: str | None = None
    isbios: bool = False
    isdevice: bool = False
    source: str = ""
    comment: str = ""
    roms: list = field(default_factory=list)   # [ (name, size, crc, merge) ]
    disks: list = field(default_factory=list)
    devices: list = field(default_factory=list)

    @property
    def board(self) -> str:
        return board_of(self.source)


class RomsetDat:
    def __init__(self, path: Path):
        self.path = path
        self.title = path.stem
        self.version = ""
        self.sets: dict[str, RSet] = {}
        self._parse()

    def _parse(self):
        with open(self.path, "rb") as f:
            head = f.read(512).lstrip()
        if head.startswith(b"<"):
            self._parse_xml()
        else:
            self._parse_cmp()

    def _parse_xml(self):
        depth = 0
        for ev, el in ET.iterparse(str(self.path), events=("start", "end")):
            if ev == "start":
                depth += 1
                if depth == 1 and el.tag == "mame":
                    self.version = el.get("build", "")
                continue
            depth -= 1
            if el.tag == "header":
                self.title = el.findtext("description") or el.findtext("name") or self.title
                self.version = el.findtext("version") or self.version
            elif el.tag in ("game", "machine") and depth == 1:
                s = RSet(el.get("name"), el.findtext("description") or "", el.findtext("year") or "",
                         el.findtext("manufacturer") or "", el.get("cloneof"), el.get("romof"),
                         el.get("isbios") == "yes", el.get("isdevice") == "yes", el.get("sourcefile") or "",
                         el.findtext("comment") or "")
                for r in el.findall("rom"):
                    crc = (r.get("crc") or "").lower()
                    if r.get("status") == "nodump" or not crc:
                        continue
                    s.roms.append((r.get("name"), int(r.get("size") or 0), crc.zfill(8), r.get("merge")))
                s.disks = [d.get("name") for d in el.findall("disk") if d.get("status") != "nodump"]
                s.devices = [d.get("name") for d in el.findall("device_ref")]
                self.sets[s.name] = s
                el.clear()
            if depth <= 1 and el.tag not in ("game", "machine"):
                pass

    def _parse_cmp(self):
        txt = self.path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'clrmamepro\s*\((.*?)\n\)', txt, re.S)
        if m:
            v = re.search(r'version\s+"?([^"\n]+)', m.group(1))
            self.version = v.group(1).strip() if v else ""
        for g in parse_clrmamepro(txt):
            s = RSet(g.get("name"), g.get("description", ""), g.get("year", ""), g.get("manufacturer", ""),
                     g.get("cloneof"), g.get("romof"))
            for r in g.get("roms") or []:
                crc = (r.get("crc") or "").lower()
                if crc:
                    s.roms.append((r.get("name"), int(r.get("size") or 0), crc.zfill(8), r.get("merge")))
            self.sets[s.name] = s
        for s in self.sets.values():  # un set référencé comme romof sans cloneof est un BIOS
            if s.romof and not s.cloneof and s.romof in self.sets:
                self.sets[s.romof].isbios = True

    # ---------------------------------------------------------------- dépendances
    def bios_of(self, name: str) -> str | None:
        seen = set()
        s = self.sets.get(name)
        while s and s.romof and s.romof not in seen:
            seen.add(s.romof)
            p = self.sets.get(s.romof)
            if p is None:
                return None
            if p.isbios:
                return p.name
            s = p
        return None

    def parent_of(self, name: str) -> str | None:
        s = self.sets.get(name)
        return s.cloneof if s and s.cloneof in self.sets else None

    def bios_crcs(self, name: str) -> set[str]:
        b = self.bios_of(name)
        return {r[2] for r in self.sets[b].roms} if b else set()

    def required(self, name: str, fmt: str) -> list[tuple]:
        """ROM attendues dans <name>.zip selon le format."""
        s = self.sets[name]
        if fmt == "split" or s.isbios:
            return [r for r in s.roms if not r[3]]
        bios = self.bios_crcs(name)
        out, seen = [], set()
        for r in s.roms:
            if r[2] in bios and r[3]:
                continue
            if (r[0].lower(), r[2]) not in seen:
                seen.add((r[0].lower(), r[2]))
                out.append(r)
        return out


_dat_cache: dict[str, tuple[float, RomsetDat]] = {}
_dat_lock = threading.Lock()


def default_dat(sid: str) -> Path | None:
    root = config.roms_root()
    if not root:
        return None
    if sid in ("fbneo", "neogeo"):
        p = root.parent / "bios" / "fbneo" / "FinalBurn Neo (ClrMame Pro XML, Arcade only).dat"
        if p.exists():
            return p
    return None


def dat_path(sid: str) -> Path | None:
    p = (config.get("romset_dats") or {}).get(sid)
    if p and Path(p).is_file():
        return Path(p)
    return default_dat(sid)


def load_dat(sid: str) -> RomsetDat | None:
    p = dat_path(sid)
    if not p:
        return None
    key = str(p)
    mt = p.stat().st_mtime
    with _dat_lock:
        c = _dat_cache.get(key)
        if c and c[0] == mt:
            return c[1]
    d = RomsetDat(p)
    with _dat_lock:
        _dat_cache[key] = (mt, d)
    return d


def dat_info(sid: str) -> dict:
    p = dat_path(sid)
    if not p:
        return {"path": None}
    d = load_dat(sid)
    return {"path": str(p), "title": d.title, "version": d.version, "sets": len(d.sets),
            "auto": (config.get("romset_dats") or {}).get(sid) is None}


# --------------------------------------------------------------------------- contenu des ZIP (cache)

class ZipDirCache:
    def __init__(self):
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(CACHE_DIR / "zips.sqlite"), check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS z (path TEXT PRIMARY KEY, size INTEGER, mtime REAL, members TEXT)")
        self._db.commit()

    def members(self, p: Path) -> list | None:
        """[(nom, taille, crc)] des fichiers du ZIP ; lu dans le répertoire central (rapide)."""
        try:
            st = p.stat()
        except OSError:
            return None
        with self._lock:
            row = self._db.execute("SELECT size, mtime, members FROM z WHERE path=?", (str(p),)).fetchone()
        if row and row[0] == st.st_size and abs(row[1] - st.st_mtime) < 1:
            return json.loads(row[2])
        try:
            with zipfile.ZipFile(p) as z:
                mem = [(i.filename, i.file_size, f"{i.CRC:08x}") for i in z.infolist() if not i.is_dir()]
        except (zipfile.BadZipFile, OSError, ValueError):
            mem = None
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO z VALUES (?,?,?,?)",
                             (str(p), st.st_size, st.st_mtime, json.dumps(mem)))
            self._db.commit()
        return mem


_zc: ZipDirCache | None = None


def zipdir() -> ZipDirCache:
    global _zc
    if _zc is None:
        _zc = ZipDirCache()
    return _zc


def zip_signature(p: Path):
    m = zipdir().members(p)
    return frozenset((n.lower(), c) for n, _s, c in m) if m else None


# --------------------------------------------------------------------------- vérification

def _zips(sysdir: Path) -> list[Path]:
    out = []
    for root, dirs, names in os.walk(sysdir):
        dirs[:] = [d for d in dirs if d.lower() not in ("images", "videos", "manuals", "media", "magazines", "maps")
                   and not d.startswith(".")]
        for n in names:
            if n.lower().endswith(".zip"):
                out.append(Path(root) / n)
    return out


def verify(sid: str, sysdir: Path, job=None) -> dict:
    dat = load_dat(sid)
    if dat is None:
        return {"dat": None, "items": [], "summary": {}}
    fmt = config.get("romset_format", "non-merged")
    zips = _zips(sysdir)
    if job:
        job.total = len(zips)
    present = {p.stem.lower(): p for p in zips if p.parent == sysdir}
    items = []
    summary: dict[str, int] = {}
    for p in zips:
        if job and job.cancelled:
            break
        rel = "./" + p.relative_to(sysdir).as_posix()
        stem = p.stem
        it = {"rel": rel, "set": stem, "status": "", "detail": "", "missing": [], "board": ""}
        m = DUP_SUFFIX.match(stem)
        s = dat.sets.get(stem) or dat.sets.get(stem.lower())
        if p.parent != sysdir:
            it["status"] = "sous-dossier"
            it["detail"] = "Les sets arcade doivent être à la racine du dossier pour être trouvés avec leur parent et leur BIOS."
        if s is None:
            if m and (dat.sets.get(m.group(1)) is not None):
                base = m.group(1)
                sig_a, sig_b = zip_signature(p), (zip_signature(present[base.lower()]) if base.lower() in present else None)
                it["status"] = "copie"
                it["set"] = base
                it["detail"] = ("Copie identique de " + base + ".zip") if sig_a and sig_a == sig_b else \
                    ("Copie mal nommée de « " + base + " »" + (" (contenu différent)" if sig_b else " — l'original est absent"))
                it["identical"] = bool(sig_a and sig_a == sig_b)
            else:
                it["status"] = "inconnu"
                it["detail"] = f"Ce set n'existe pas dans {dat.title}"
        elif not it["status"]:
            it["board"] = s.board
            it["desc"] = s.desc
            it["cloneof"] = s.cloneof
            mem = zipdir().members(p)
            if mem is None:
                it["status"] = "illisible"
                it["detail"] = "ZIP endommagé"
            else:
                crcs = {c for _n, _s, c in mem}
                req = dat.required(s.name, fmt)
                miss = [r for r in req if r[2] not in crcs]
                # en format séparé, un ZIP non fusionné contient plus que nécessaire : ce n'est pas une erreur
                if miss and fmt == "non-merged":
                    req_split = dat.required(s.name, "split")
                    miss_split = [r for r in req_split if r[2] not in crcs]
                    if not miss_split and s.cloneof and s.cloneof.lower() in present:
                        miss = []  # set au format séparé dont le parent est présent : il fonctionne
                if miss:
                    names = {n.lower() for n, _s, _c in mem}
                    wrong = [r for r in miss if r[0].lower() in names]
                    it["status"] = "mauvaise version" if len(wrong) >= max(1, len(miss) // 2) else "incomplet"
                    it["missing"] = [r[0] for r in miss][:12]
                    it["detail"] = f"{len(miss)} ROM sur {len(req)} manquante(s) ou différente(s)"
                else:
                    it["status"] = "ok"
                deps = []
                b = dat.bios_of(s.name)
                if b and b.lower() not in present:
                    deps.append(f"BIOS « {b} » absent")
                if fmt == "split" and s.cloneof and s.cloneof.lower() not in present:
                    deps.append(f"parent « {s.cloneof} » absent")
                for d in s.disks:
                    if not (sysdir / s.name / f"{d}.chd").exists():
                        deps.append(f"disque {d}.chd absent")
                if deps:
                    it["deps"] = deps
                    if it["status"] == "ok":
                        it["status"] = "dépendance manquante"
                        it["detail"] = ", ".join(deps)
        summary[it["status"]] = summary.get(it["status"], 0) + 1
        items.append(it)
        if job:
            job.step(stem)
    order = {"ok": 9, "copie": 1, "inconnu": 2, "mauvaise version": 0, "incomplet": 0, "dépendance manquante": 3,
             "illisible": 0, "sous-dossier": 4}
    items.sort(key=lambda x: (order.get(x["status"], 5), x["set"].lower()))
    return {"dat": dat_info(sid), "format": fmt, "items": items, "summary": summary}


# --------------------------------------------------------------------------- reconstruction

def arcade_dirs() -> list[Path]:
    root = config.roms_root()
    out = []
    if root:
        for sid in ("fbneo", "mame", "neogeo", "naomi", "atomiswave", "cps1", "cps2", "cps3"):
            if (root / sid).is_dir():
                out.append(root / sid)
    for extra in config.get("romset_sources") or []:
        if extra and Path(extra).is_dir():
            out.append(Path(extra))
    return out


def build_pool(job=None) -> dict[str, list[tuple[Path, str]]]:
    """Toutes les ROM que vous possédez, indexées par CRC : crc -> [(zip, nom interne)]."""
    pool: dict[str, list] = {}
    zips = [z for d in arcade_dirs() for z in _zips(d)]
    if job:
        job.total = len(zips)
        job.message = "Inventaire de vos ROM arcade…"
    for z in zips:
        if job and job.cancelled:
            break
        for n, _s, c in zipdir().members(z) or []:
            pool.setdefault(c, []).append((z, n))
        if job:
            job.step(z.name)
    return pool


def plan_rebuild(sid: str, sysdir: Path, pool: dict) -> list[dict]:
    """Sets à reconstruire : présents mais incomplets/mal nommés, et parents/BIOS manquants."""
    dat = load_dat(sid)
    fmt = config.get("romset_format", "non-merged")
    res = verify(sid, sysdir)
    targets: dict[str, dict] = {}
    status = {it["set"].lower(): it["status"] for it in res["items"] if it["status"] not in ("copie",)}
    for it in res["items"]:
        name = it["set"]
        if it["status"] in ("incomplet", "mauvaise version") and name in dat.sets:
            targets.setdefault(name, {"set": name, "replace": [], "reason": it["status"], "extra_copies": []})
            targets[name]["replace"].append(it["rel"])
        elif it["status"] == "copie" and name in dat.sets:
            if status.get(name.lower()) == "ok":
                continue  # l'original est correct : la copie sera simplement mise à la corbeille
            t = targets.setdefault(name, {"set": name, "replace": [], "reason": "copie", "extra_copies": []})
            t["replace"].append(it["rel"])
        for dep in it.get("deps") or []:
            mm = re.search(r"« (.+?) »", dep)
            if mm and mm.group(1) in dat.sets:
                targets.setdefault(mm.group(1), {"set": mm.group(1), "replace": [], "reason": "dépendance",
                                                 "extra_copies": []})
    plan = []
    for name, t in targets.items():
        req = dat.required(name, fmt)
        sources, missing = [], []
        for rn, size, crc, _m in req:
            cands = pool.get(crc)
            if not cands:
                missing.append(rn)
                continue
            src = next((c for c in cands if c[1].lower() == rn.lower()), cands[0])
            sources.append((rn, src[0], src[1]))
        t.update(missing=missing, sources=sources, buildable=not missing and bool(req))
        plan.append(t)
    return plan


def useless_copies(sid: str, sysdir: Path) -> list[str]:
    """Copies « (1) » dont l'original est désormais correct."""
    res = verify(sid, sysdir)
    ok = {it["set"].lower() for it in res["items"] if it["status"] == "ok"}
    return [it["rel"] for it in res["items"] if it["status"] == "copie" and it["set"].lower() in ok]


def rebuild(sid: str, sysdir: Path, job) -> dict:
    from .library import move_to_trash  # import tardif : évite une dépendance circulaire
    pool = build_pool(job)
    plan = plan_rebuild(sid, sysdir, pool)
    ok = [p for p in plan if p["buildable"]]
    job.total = len(ok)
    job.done = 0
    job.message = "Reconstruction…"
    stamp = now_stamp()
    staging = config.data_root() / "reconstruction" / stamp / sid
    staging.mkdir(parents=True, exist_ok=True)
    opened: dict[Path, zipfile.ZipFile] = {}
    staged: list[tuple[dict, Path]] = []
    built = 0
    # 1) construction de tous les nouveaux ZIP à part (les originaux restent intacts et lisibles)
    try:
        for t in ok:
            if job.cancelled:
                break
            out = staging / f"{t['set']}.zip"
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zw:
                written = set()
                for rn, zpath, member in t["sources"]:
                    if rn.lower() in written:
                        continue
                    zr = opened.get(zpath)
                    if zr is None:
                        if len(opened) > 32:
                            for z in opened.values():
                                z.close()
                            opened.clear()
                        zr = opened[zpath] = zipfile.ZipFile(zpath)
                    zw.writestr(rn, zr.read(member))
                    written.add(rn.lower())
            staged.append((t, out))
            job.step(t["set"])
    finally:
        for z in opened.values():
            z.close()
        opened.clear()
    # 2) installation : les anciens ZIP partent dans la corbeille, les nouveaux prennent leur place
    job.message = "Installation des sets reconstruits…"
    for t, out in staged:
        dest = sysdir / f"{t['set']}.zip"
        try:
            for rel in t["replace"]:
                old = sysdir / rel[2:]
                if old.exists() and old != dest:
                    move_to_trash(sysdir, old, stamp)
            if dest.exists():
                move_to_trash(sysdir, dest, stamp)
            shutil.move(str(out), str(dest))
            built += 1
            job.count("reconstruits")
            job.add_log("ok", f"{t['set']}.zip ({t['reason']})")
        except OSError as e:
            job.count("erreurs")
            job.add_log("error", f"{t['set']} : {e} (le set reconstruit reste dans {out})")
    try:
        staging.rmdir()
        staging.parent.rmdir()
        staging.parent.parent.rmdir()
    except OSError:
        pass
    impossible = [p for p in plan if not p["buildable"]]
    for p in impossible[:200]:
        job.add_log("warn", f"{p['set']} : ROM introuvables dans votre collection ({', '.join(p['missing'][:4])}"
                            f"{'…' if len(p['missing']) > 4 else ''})")
    job.count("impossibles", len(impossible))
    if config.get("romset_trash_copies", True) and not job.cancelled:
        for rel in useless_copies(sid, sysdir):
            try:
                move_to_trash(sysdir, sysdir / rel[2:], stamp)
                job.count("copies à la corbeille")
            except OSError:
                pass
    return {"built": built, "impossible": len(impossible)}


def redundant_with(sid: str, other: str) -> list[str]:
    """Sets présents dans `sid` qui existent aussi, complets, dans le dossier `other` (ex. MAME vs FBNeo)."""
    root = config.roms_root()
    if not root or not (root / other).is_dir():
        return []
    res = verify(other, root / other)
    ok = {it["set"].lower() for it in res["items"] if it["status"] == "ok"}
    return sorted(p.stem for p in (root / sid).glob("*.zip") if p.stem.lower() in ok)
