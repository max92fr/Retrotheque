"""Base de données LaunchBox (Games Database) : téléchargement et index local.

LaunchBox publie toute sa base (jeux, descriptions, médias, correspondance des noms de fichiers
No-Intro et des sets MAME) dans une seule archive, Metadata.zip (~110 Mo), mise à jour chaque jour.
Retrothèque la télécharge une fois, puis la transforme en index SQLite local pour des recherches instantanées.
Les images sont ensuite téléchargées à la demande depuis images.launchbox-app.com.
"""
from __future__ import annotations

import sqlite3
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .util import CACHE_DIR, USER_AGENT, norm_title

URL = "https://gamesdb.launchbox-app.com/Metadata.zip"
IMG = "https://images.launchbox-app.com/{}"
DIR = CACHE_DIR / "launchbox"
DB = DIR / "launchbox.sqlite"          # ancien nom (versions précédentes)
CURRENT = DIR / "current.txt"          # nom de l'index en service (permet la mise à jour à chaud)


def db_path() -> Path:
    try:
        p = DIR / CURRENT.read_text(encoding="utf-8").strip()
        if p.exists():
            return p
    except OSError:
        pass
    return DB
ZIP = DIR / "Metadata.zip"

# Dossier Batocera -> plateforme LaunchBox
PLATFORMS = {
    "nes": "Nintendo Entertainment System", "fds": "Nintendo Famicom Disk System",
    "snes": "Super Nintendo Entertainment System", "snes-msu1": "Super Nintendo Entertainment System",
    "satellaview": "Nintendo Satellaview", "n64": "Nintendo 64", "n64dd": "Nintendo 64DD", "gb": "Nintendo Game Boy",
    "gbc": "Nintendo Game Boy Color", "gba": "Nintendo Game Boy Advance", "sgb": "Nintendo Game Boy",
    "nds": "Nintendo DS", "3ds": "Nintendo 3DS", "virtualboy": "Nintendo Virtual Boy", "gamecube": "Nintendo GameCube",
    "wii": "Nintendo Wii", "wiiu": "Nintendo Wii U", "switch": "Nintendo Switch", "gameandwatch": "Nintendo Game & Watch",
    "pokemini": "Nintendo Pokemon Mini", "megadrive": "Sega Genesis", "genesis": "Sega Genesis",
    "mastersystem": "Sega Master System", "gamegear": "Sega Game Gear", "sega32x": "Sega 32X", "segacd": "Sega CD",
    "megacd": "Sega CD", "saturn": "Sega Saturn", "dreamcast": "Sega Dreamcast", "sg1000": "Sega SG-1000",
    "pico": "Sega Pico", "naomi": "Sega Naomi", "naomi2": "Sega Naomi 2", "model2": "Sega Model 2",
    "model3": "Sega Model 3", "atomiswave": "Sammy Atomiswave", "triforce": "Sega Triforce", "hikaru": "Sega Hikaru",
    "psx": "Sony Playstation", "ps2": "Sony Playstation 2", "ps3": "Sony Playstation 3", "ps4": "Sony Playstation 4",
    "psp": "Sony PSP", "psvita": "Sony Playstation Vita", "xbox": "Microsoft Xbox", "xbox360": "Microsoft Xbox 360",
    "pcengine": "NEC TurboGrafx-16", "pcenginecd": "NEC TurboGrafx-CD", "supergrafx": "PC Engine SuperGrafx",
    "pcfx": "NEC PC-FX", "pc88": "NEC PC-8801", "pc98": "NEC PC-9801", "neogeo": "SNK Neo Geo MVS",
    "neogeocd": "SNK Neo Geo CD", "ngp": "SNK Neo Geo Pocket", "ngpc": "SNK Neo Geo Pocket Color",
    "3do": "3DO Interactive Multiplayer", "cdi": "Philips CD-i", "jaguar": "Atari Jaguar", "jaguarcd": "Atari Jaguar CD",
    "lynx": "Atari Lynx", "atari2600": "Atari 2600", "atari5200": "Atari 5200", "atari7800": "Atari 7800",
    "atari800": "Atari 800", "xegs": "Atari XEGS", "atarist": "Atari ST", "amiga500": "Commodore Amiga",
    "amiga1200": "Commodore Amiga", "amigacd32": "Commodore Amiga CD32", "amigacdtv": "Commodore CDTV",
    "c64": "Commodore 64", "c128": "Commodore 128", "c20": "Commodore VIC-20", "cplus4": "Commodore Plus 4",
    "pet": "Commodore PET", "amstradcpc": "Amstrad CPC", "gx4000": "Amstrad GX4000", "zxspectrum": "Sinclair ZX Spectrum",
    "zx81": "Sinclair ZX-81", "msx1": "Microsoft MSX", "msx2": "Microsoft MSX2", "msx2+": "Microsoft MSX2+",
    "x68000": "Sharp X68000", "x1": "Sharp X1", "fmtowns": "Fujitsu FM Towns Marty", "fm7": "Fujitsu FM-7",
    "colecovision": "ColecoVision", "intellivision": "Mattel Intellivision", "vectrex": "GCE Vectrex",
    "o2em": "Magnavox Odyssey 2", "odyssey2": "Magnavox Odyssey 2", "videopacplus": "Philips Videopac+",
    "channelf": "Fairchild Channel F", "arcadia": "Emerson Arcadia 2001", "advision": "Entex Adventure Vision",
    "scv": "Epoch Super Cassette Vision", "gamecom": "Tiger Game.com", "supervision": "Watara Supervision",
    "crvision": "VTech CreatiVision", "vsmile": "VTech V.Smile", "socrates": "VTech Socrates", "loopy": "Casio Loopy",
    "pv1000": "Casio PV-1000", "gmaster": "Hartung Game Master", "supracan": "Funtech Super Acan",
    "vc4000": "Interton VC 4000", "gp32": "GamePark GP32", "wswan": "WonderSwan", "wswanc": "WonderSwan Color",
    "megaduck": "Mega Duck", "astrocde": "Bally Astrocade", "astrocade": "Bally Astrocade", "apple2": "Apple II",
    "apple2gs": "Apple IIGS", "macintosh": "Apple Mac OS", "bbc": "BBC Microcomputer System",
    "electron": "Acorn Electron", "atom": "Acorn Atom", "archimedes": "Acorn Archimedes", "oricatmos": "Oric Atmos",
    "ti99": "Texas Instruments TI 99/4A", "trs80": "Tandy TRS-80", "coco": "TRS-80 Color Computer",
    "dragon64": "Dragon 32/64", "spectravideo": "Spectravideo", "tutor": "Tomy Tutor", "camplynx": "Camputers Lynx",
    "adam": "Coleco ADAM", "enterprise": "Enterprise", "cgenie": "EACA EG2000 Colour Genie", "bk": "Elektronika BK",
    "sv8000": "Bandai Super Vision 8000", "gamepock": "Epoch Game Pocket Computer", "mz2500": "Sharp MZ-2500",
    "dos": "MS-DOS", "windows": "Windows", "scummvm": "ScummVM", "pico8": "PICO-8", "uzebox": "Uzebox",
    "wasm4": "WASM-4", "arduboy": "Arduboy", "openbor": "OpenBOR", "mugen": "MUGEN", "samcoupe": "SAM Coupé",
    "mame": "Arcade", "fbneo": "Arcade", "cps1": "Arcade", "cps2": "Arcade", "cps3": "Arcade", "daphne": "Arcade",
}
ARCADE_IDS = {"mame", "fbneo", "cps1", "cps2", "cps3", "daphne", "neogeo"}

# Type d'image LaunchBox -> balise Batocera (premier = préféré)
IMAGE_TAGS = {
    "Box - Front": "thumbnail", "Box - Front - Reconstructed": "thumbnail", "Advertisement Flyer - Front": "thumbnail",
    "Box - 3D": "boxart", "Arcade - Cabinet": "boxart", "Box - Back": "boxback", "Box - Back - Reconstructed": "boxback",
    "Clear Logo": "marquee", "Arcade - Marquee": "marquee", "Screenshot - Gameplay": "image",
    "Screenshot - Game Title": "titleshot", "Fanart - Background": "fanart", "Cart - Front": "cartridge",
    "Disc": "cartridge", "Cart - 3D": "cartridge",
}
REGION_NAMES = {"fr": ["France"], "eu": ["Europe", "United Kingdom", "Germany"], "wor": ["World", None],
                "us": ["North America", "United States", "Canada"], "jp": ["Japan"], "ss": []}

_state = {"building": False, "step": "", "done": 0, "total": 0, "error": ""}
_lock = threading.Lock()


def status() -> dict:
    out = {"ready": db_path().exists(), **_state}
    if db_path().exists():
        try:
            with sqlite3.connect(str(db_path())) as c:
                row = c.execute("SELECT value FROM meta WHERE key='built'").fetchone()
                n = c.execute("SELECT COUNT(*) FROM games").fetchone()[0]
            out["built"] = row[0] if row else None
            out["games"] = n
        except sqlite3.Error:
            out["ready"] = False
    return out


def _download(job=None):
    DIR.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
    tmp = ZIP.with_suffix(".part")
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        if job:
            job.total = total // (1 << 20) or 1
            job.message = "Téléchargement de la base LaunchBox…"
        got = 0
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
            got += len(b)
            if job:
                job.done = got // (1 << 20)
                if job.cancelled:
                    raise RuntimeError("Annulé")
    tmp.replace(ZIP)


def build(job=None, force_download: bool = False):
    """Télécharge Metadata.zip et construit l'index SQLite (2 à 4 minutes)."""
    with _lock:
        if _state["building"]:
            raise RuntimeError("Construction déjà en cours")
        _state.update(building=True, error="")
    try:
        if force_download or not ZIP.exists() or time.time() - ZIP.stat().st_mtime > 30 * 86400:
            _download(job)
        tmp_db = DIR / f"construction-{int(time.time())}.tmp"
        if tmp_db.exists():
            tmp_db.unlink()
        c = sqlite3.connect(str(tmp_db))
        c.executescript("""
            PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
            CREATE TABLE games (id INTEGER PRIMARY KEY, platform TEXT, name TEXT, norm TEXT, date TEXT,
                                overview TEXT, players TEXT, developer TEXT, publisher TEXT, genres TEXT,
                                rating REAL, series TEXT, votes INTEGER);
            CREATE TABLE names (norm TEXT, platform TEXT, id INTEGER);
            CREATE TABLE images (id INTEGER, file TEXT, type TEXT, region TEXT);
            CREATE TABLE files (fname TEXT, platform TEXT, gname TEXT);
            CREATE TABLE mame (setname TEXT PRIMARY KEY, name TEXT, cloneof TEXT, source TEXT, bootleg INT,
                               hack INT, proto INT, mechanical INT, nonarcade INT, genre TEXT);
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        """)
        z = zipfile.ZipFile(ZIP)
        size = z.getinfo("Metadata.xml").file_size
        if job:
            job.total = 100
            job.done = 0
            job.message = "Indexation des jeux et des médias…"
        raw = z.open("Metadata.xml")
        games, names, images = [], [], []
        platform_of: dict[int, str] = {}
        alt_pending = []
        depth = 0
        root = None
        for ev, el in ET.iterparse(raw, events=("start", "end")):
            if ev == "start":
                if root is None:
                    root = el
                depth += 1
                continue
            depth -= 1
            if depth != 1:
                continue
            t = el.tag
            if t == "Game":
                gid = int(el.findtext("DatabaseID") or 0)
                plat = el.findtext("Platform") or ""
                name = el.findtext("Name") or ""
                date = (el.findtext("ReleaseDate") or el.findtext("ReleaseYear") or "")[:10]
                try:
                    rating = float(el.findtext("CommunityRating") or 0)
                except ValueError:
                    rating = 0.0
                games.append((gid, plat, name, norm_title(name), date, el.findtext("Overview") or "",
                              el.findtext("MaxPlayers") or "", el.findtext("Developer") or "",
                              el.findtext("Publisher") or "", el.findtext("Genres") or "", rating,
                              el.findtext("Series") or "", int(el.findtext("CommunityRatingCount") or 0)))
                names.append((norm_title(name), plat, gid))
                platform_of[gid] = plat
            elif t == "GameImage":
                images.append((int(el.findtext("DatabaseID") or 0), el.findtext("FileName"), el.findtext("Type"),
                               el.findtext("Region")))
            elif t == "GameAlternateName":
                alt_pending.append((norm_title(el.findtext("AlternateName") or ""), int(el.findtext("DatabaseID") or 0)))
            el.clear()
            root.clear()  # libère la mémoire : l'élément est entièrement traité
            if len(images) >= 50000:
                c.executemany("INSERT INTO images VALUES (?,?,?,?)", images)
                images.clear()
            if len(games) >= 20000:
                c.executemany("INSERT OR REPLACE INTO games VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", games)
                c.executemany("INSERT INTO names VALUES (?,?,?)", names)
                games.clear()
                names.clear()
                if job:
                    try:
                        job.done = min(95, int(raw.tell() * 95 / size)) if hasattr(raw, "tell") else job.done
                    except Exception:
                        pass
                    if job.cancelled:
                        raise RuntimeError("Annulé")
        c.executemany("INSERT INTO images VALUES (?,?,?,?)", images)
        c.executemany("INSERT OR REPLACE INTO games VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", games)
        c.executemany("INSERT INTO names VALUES (?,?,?)", names)
        c.executemany("INSERT INTO names VALUES (?,?,?)",
                      [(n, platform_of.get(gid, ""), gid) for n, gid in alt_pending if n])
        if job:
            job.message = "Correspondances des fichiers et des sets MAME…"
        rows = []
        for ev, el in ET.iterparse(z.open("Files.xml")):
            if el.tag == "File":
                rows.append(((el.findtext("FileName") or "").casefold(), el.findtext("Platform") or "",
                             el.findtext("GameName") or ""))
                el.clear()
        c.executemany("INSERT INTO files VALUES (?,?,?)", rows)
        rows = []
        b = lambda el, k: 1 if (el.findtext(k) or "").lower() == "true" else 0  # noqa: E731
        for ev, el in ET.iterparse(z.open("Mame.xml")):
            if el.tag == "MameFile":
                rows.append((el.findtext("FileName"), el.findtext("Name"), el.findtext("CloneOf"),
                             el.findtext("Source"), b(el, "IsBootleg"), b(el, "IsHack"), b(el, "IsPrototype"),
                             b(el, "IsMechanical"), b(el, "IsNonArcade"), el.findtext("Genre")))
                el.clear()
        c.executemany("INSERT OR REPLACE INTO mame VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
        c.executescript("""
            CREATE INDEX i_names ON names(platform, norm);
            CREATE INDEX i_names2 ON names(norm);
            CREATE INDEX i_images ON images(id);
            CREATE INDEX i_files ON files(fname);
            CREATE INDEX i_games ON games(platform, norm);
        """)
        c.execute("INSERT INTO meta VALUES ('built', ?)", (time.strftime("%d/%m/%Y %H:%M"),))
        c.commit()
        c.close()
        final = DIR / f"launchbox-{time.strftime('%Y%m%d-%H%M%S')}.sqlite"
        tmp_db.replace(final)
        CURRENT.write_text(final.name, encoding="utf-8")
        for old in list(DIR.glob("launchbox*.sqlite")):  # anciens index (ignorés s'ils sont encore ouverts)
            if old != final:
                try:
                    old.unlink()
                except OSError:
                    pass
        if job:
            job.done = 100
            job.message = "Base LaunchBox prête"
    except Exception as e:
        _state["error"] = str(e)
        raise
    finally:
        _state["building"] = False


# --------------------------------------------------------------------------- requêtes

_local = threading.local()


def db() -> sqlite3.Connection:
    path = db_path()
    c = getattr(_local, "c", None)
    if c is None or getattr(_local, "path", None) != path:
        if c is not None:
            c.close()
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
        c.row_factory = sqlite3.Row
        _local.c, _local.path = c, path
    return c


def ready() -> bool:
    return db_path().exists()


def mame_info(setname: str) -> dict | None:
    if not ready():
        return None
    r = db().execute("SELECT * FROM mame WHERE setname=?", (setname,)).fetchone()
    return dict(r) if r else None


def find_ids(sid: str, stem: str, names: list[str]) -> list[int]:
    plat = PLATFORMS.get(sid)
    if not plat or not ready():
        return []
    c = db()
    ids: list[int] = []

    def add(rows):
        for r in rows:
            if r["id"] not in ids:
                ids.append(r["id"])
    if sid in ARCADE_IDS:
        m = mame_info(stem)
        if m:
            add(c.execute("SELECT id FROM names WHERE platform='Arcade' AND norm=?", (norm_title(m["name"]),)))
            if not ids and m["cloneof"]:
                p = mame_info(m["cloneof"])
                if p:
                    add(c.execute("SELECT id FROM names WHERE platform='Arcade' AND norm=?", (norm_title(p["name"]),)))
    for r in c.execute("SELECT gname FROM files WHERE fname=? AND platform=?", (stem.casefold(), plat)):
        add(c.execute("SELECT id FROM names WHERE platform=? AND norm=?", (plat, norm_title(r["gname"]))))
    for n in names:
        if n:
            add(c.execute("SELECT id FROM names WHERE platform=? AND norm=?", (plat, norm_title(n))))
    return ids[:6]


def search_ids(sid: str, query: str) -> list[int]:
    plat = PLATFORMS.get(sid)
    if not ready():
        return []
    q = norm_title(query)
    if not q:
        return []
    words = q.split()
    sql = "SELECT DISTINCT id FROM names WHERE " + " AND ".join("norm LIKE ?" for _ in words)
    params = [f"%{w}%" for w in words]
    if plat:
        rows = db().execute(sql + " AND platform=? LIMIT 40", params + [plat]).fetchall()
        if rows:
            return [r["id"] for r in rows]
    return [r["id"] for r in db().execute(sql + " LIMIT 40", params).fetchall()]


def game(gid: int) -> dict | None:
    r = db().execute("SELECT * FROM games WHERE id=?", (gid,)).fetchone()
    return dict(r) if r else None


def images(gid: int) -> list[dict]:
    return [dict(r) for r in db().execute("SELECT file, type, region FROM images WHERE id=?", (gid,))]


def has_votes() -> bool:
    try:
        db().execute("SELECT votes FROM games LIMIT 1")
        return True
    except sqlite3.Error:
        return False
