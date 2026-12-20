"""EmuMovies — vidéos (et manuels) via le FTP réservé aux membres, comme le faisait EmuMoviesSync.

L'API d'EmuMovies est réservée aux développeurs agréés ; le FTP (ftp.emumovies.com, chiffré TLS)
accepte en revanche l'identifiant et le mot de passe d'un compte membre. Les vidéos sont réservées aux
membres « supporters ». Les listes de fichiers sont mises en cache 7 jours pour ne pas solliciter le serveur.
"""
from __future__ import annotations

import ftplib
import io
import json
import threading
import time

from .. import dats
from .. import launchbox as lb
from ..util import CACHE_DIR, norm_title, similarity
from .base import Candidate, Scraper, ScraperError

HOSTS = ("files.emumovies.com", "files2.emumovies.com")  # serveur principal (USA) puis miroir européen
CACHE = CACHE_DIR / "emumovies"
# arborescence réelle du FTP : /Official/<type de média>/<Système (…)(…)>/<jeu>.<ext>
TYPE_DIRS = {"video": ("Video Snaps (HQ)", "Video Snaps (SQ)", "Video Snaps (HD)"), "manual": ("Game Manuals",)}
ARCADE_FALLBACK = ("MAME Arcade", "MAME")  # FBNeo & co : mêmes noms de sets que MAME
# noms des dossiers EmuMovies (sans les parenthèses) par identifiant Batocera, essayés dans l'ordre
EM_NAMES = {
    "nes": ("Nintendo Entertainment System", "Nintendo NES"), "fds": ("Nintendo Famicom Disk System",),
    "snes": ("Nintendo Super Nintendo", "Super Nintendo", "Nintendo Super Famicom", "Super Famicom"),
    "sfc": ("Nintendo Super Famicom", "Super Famicom"), "satellaview": ("Nintendo Super Famicom",),
    "n64": ("Nintendo 64",), "n64dd": ("Nintendo 64DD",), "gamecube": ("Nintendo GameCube",),
    "wii": ("Nintendo Wii",), "wiiu": ("Nintendo Wii U", "Nintendo WiiU"), "switch": ("Nintendo Switch",),
    "gb": ("Nintendo Game Boy",), "gbc": ("Nintendo Game Boy Color",), "gba": ("Nintendo GBA", "Nintendo Game Boy Advance"),
    "nds": ("Nintendo DS",), "3ds": ("Nintendo 3DS",), "virtualboy": ("Nintendo Virtual Boy",),
    "gameandwatch": ("Nintendo Game & Watch",), "pokemini": ("Nintendo Pokemon Mini",),
    "megadrive": ("Sega Mega Drive - Europe", "Sega Genesis - USA", "Sega Genesis"), "genesis": ("Sega Genesis - USA", "Sega Genesis"),
    "mastersystem": ("Sega Master System",), "gamegear": ("Sega Game Gear",), "sg1000": ("Sega SG-1000",),
    "segacd": ("Sega CD",), "megacd": ("Sega CD",), "sega32x": ("Sega 32X",), "saturn": ("Sega Saturn",),
    "dreamcast": ("Sega Dreamcast",), "naomi": ("Sega Naomi - Naomi 2",), "naomi2": ("Sega Naomi - Naomi 2",),
    "atomiswave": ("Sammy Atomiswave",), "model2": ("Sega Model 2",), "model3": ("Sega Model 3",), "triforce": ("Sega Triforce",),
    "psx": ("Sony Playstation", "Sony PlayStation"), "ps2": ("Sony Playstation 2", "Sony PlayStation 2"),
    "ps3": ("Sony Playstation 3 - Retail", "Sony PlayStation 3"), "psp": ("Sony PSP", "Sony PlayStation Portable"),
    "pcengine": ("NEC PC Engine", "NEC PC-Engine"), "pcenginecd": ("NEC PC Engine CD",), "supergrafx": ("NEC PC-Engine SuperGrafx",),
    "pcfx": ("NEC PC-FX",), "neogeo": ("SNK Neo Geo MVS", "SNK Neo-Geo MVS", "SNK Neo Geo AES"), "neogeocd": ("SNK Neo Geo CD",),
    "ngp": ("SNK Neo Geo Pocket",), "ngpc": ("SNK Neo Geo Pocket Color",),
    "atari2600": ("Atari 2600",), "atari5200": ("Atari 5200",), "atari7800": ("Atari 7800",), "jaguar": ("Atari Jaguar",),
    "lynx": ("Atari Lynx",), "atarist": ("Atari ST",), "3do": ("Panasonic 3DO", "3DO Interactive Multiplayer"),
    "c64": ("Commodore 64",), "amiga500": ("Commodore Amiga",), "amigacd32": ("Commodore Amiga CD32",),
    "colecovision": ("Colecovision", "ColecoVision"), "intellivision": ("Mattel Intellivision",), "vectrex": ("GCE Vectrex",),
    "msx1": ("Microsoft MSX - Carts",), "msx2": ("Microsoft MSX 2 - Carts",), "dos": ("Microsoft DOS", "Microsoft MS-DOS"),
    "xbox": ("Microsoft XBOX",), "xbox360": ("Microsoft XBOX 360",), "wswan": ("Bandai WonderSwan",),
    "wswanc": ("Bandai WonderSwan Color",), "x68000": ("Sharp X68000",), "zxspectrum": ("Sinclair ZX Spectrum",),
    "cps1": ("Capcom CPS-1",), "cps2": ("Capcom CPS-2",), "cps3": ("Capcom CPS-3",), "daphne": ("Daphne",),
    "openbor": ("OpenBOR",), "scummvm": ("ScummVM",), "cdi": ("Phillips CD-i",), "amstradcpc": ("Amstrad CPC",),
}
_lock = threading.Lock()


class EmuMovies(Scraper):
    id = "emumovies"
    label = "EmuMovies"
    description = "Vidéos de jeu (et manuels) depuis le FTP membres d'EmuMovies. Compte « supporter » requis pour les vidéos."
    languages = "—"

    def ready(self):
        s = self.scfg
        if not s.get("user") or not s.get("password"):
            return False, "Identifiant et mot de passe EmuMovies manquants"
        return True, ""

    # ---------------------------------------------------------------- FTP
    def _connect(self) -> ftplib.FTP:
        """Connexion chiffrée (TLS) si possible, sinon FTP simple, comme le recommande EmuMovies."""
        errors = []
        user, pwd = self.scfg["user"].strip(), self.scfg["password"]
        for host in HOSTS:
            for tls in (True, False):
                try:
                    f = ftplib.FTP_TLS(host, timeout=40) if tls else ftplib.FTP(host, timeout=40)
                    f.login(user, pwd)
                    if tls:
                        f.prot_p()
                    f.set_pasv(True)
                    f.encoding = "latin-1"  # certains noms ne sont pas en UTF-8
                    return f
                except ftplib.error_perm as e:
                    errors.append(f"{host}{' (TLS)' if tls else ''} : {str(e)[:60]}")
                except (OSError, ftplib.Error) as e:
                    errors.append(f"{host}{' (TLS)' if tls else ''} : {e}")
        if all("530" in e for e in errors):
            hint = (" — l'identifiant doit être votre pseudo du forum, pas votre adresse e-mail" if "@" in user
                    else " (utilisez le pseudo et le mot de passe du forum emumovies.com)")
            raise ScraperError("EmuMovies : identifiant ou mot de passe refusé" + hint)
        raise ScraperError("EmuMovies injoignable : " + " | ".join(errors[:3]))

    def _ls(self, path: str, ftp: ftplib.FTP | None = None) -> list[tuple[str, bool]]:
        """[(nom, est_un_dossier)], avec cache disque de 7 jours."""
        CACHE.mkdir(parents=True, exist_ok=True)
        cf = CACHE / "listings.json"
        with _lock:
            try:
                cache = json.loads(cf.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                cache = {}
        ent = cache.get(path)
        if ent and time.time() - ent["t"] < 7 * 86400:
            return [tuple(x) for x in ent["items"]]
        own = ftp is None
        ftp = ftp or self._connect()
        try:
            items = []
            try:
                for name, facts in ftp.mlsd(path):
                    if name in (".", ".."):
                        continue
                    items.append((name, facts.get("type") == "dir"))
            except ftplib.error_perm:
                for full in ftp.nlst(path):
                    name = full.rstrip("/").rsplit("/", 1)[-1]
                    items.append((name, "." not in name[-5:]))
        finally:
            if own:
                try:
                    ftp.quit()
                except Exception:
                    pass
        with _lock:
            try:
                cache = json.loads(cf.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                cache = {}
            cache[path] = {"t": time.time(), "items": items}
            cf.write_text(json.dumps(cache), encoding="utf-8")
        return items

    def test(self):
        ok, why = self.ready()
        if not ok:
            raise ScraperError(why)
        ftp = self._connect()
        try:
            root = [n for n, d in self._ls("/", ftp) if d]
        finally:
            ftp.quit()
        return f"Connecté. {len(root)} dossiers : " + ", ".join(root[:12]) + ("…" if len(root) > 12 else "")

    @staticmethod
    def _base(name: str) -> str:
        import re
        return re.sub(r"\s*[\(\[].*$", "", name).strip()

    def _system_folder(self, sysinfo: dict, typedir: str, ftp) -> str | None:
        """Dossier du système pour un type de média, avec repli sur MAME pour l'arcade."""
        names = [n for n, _d in self._ls(f"/Official/{typedir}", ftp)]  # « (EM .278) » trompe la détection des dossiers
        pref = lambda n: (("no-intro" in n.lower() or "redump" in n.lower()), "wip" not in n.lower())
        for alias in EM_NAMES.get(sysinfo.get("catalog_id") or sysinfo["id"], ()) + EM_NAMES.get(sysinfo["id"], ()):
            hits = [n for n in names if self._base(n).casefold() == alias.casefold()]
            if hits:
                return max(hits, key=pref)
        wanted = [w for w in (sysinfo.get("name", ""), lb.PLATFORMS.get(sysinfo.get("catalog_id") or sysinfo["id"], ""),
                              f"{sysinfo.get('manufacturer', '')} {sysinfo.get('name', '')}") if w.strip()]
        best, score = None, 0.0
        for n in names:
            sc = max(similarity(self._base(n), w) for w in wanted)
            if sc > score:
                best, score = n, sc
        if score >= 0.75:
            return best
        if sysinfo.get("arcade"):
            for fb in ARCADE_FALLBACK:
                for n in names:
                    if self._base(n).casefold() == fb.casefold():
                        return n
        return None

    def _media_files(self, sysinfo: dict, tag: str, ftp) -> list[tuple[str, str]]:
        """[(chemin du fichier, libellé)] pour le type demandé (meilleure qualité d'abord)."""
        out = []
        for typedir in TYPE_DIRS[tag]:
            folder = self._system_folder(sysinfo, typedir, ftp)
            if not folder:
                continue
            for name, _d in self._ls(f"/Official/{typedir}/{folder}", ftp):
                if name.rsplit(".", 1)[-1].lower() in ("mp4", "flv", "mkv", "avi", "pdf", "cbz"):
                    out.append((f"/Official/{typedir}/{folder}/{name}", self._base(folder) + " · " + typedir))
        return out

    # ---------------------------------------------------------------- recherche
    def search(self, ctx: dict) -> list[Candidate]:
        ok, why = self.ready()
        if not ok:
            raise ScraperError(why)
        sysinfo = ctx["system"]
        stem = ctx["rom"]["stem"]
        refs = [x for x in (ctx.get("query"), stem, ctx.get("dat_name")) if x]
        ftp = None
        try:
            ftp = self._connect()
            files_by_tag = {t: self._media_files(sysinfo, t, ftp) for t in TYPE_DIRS}
            if not any(files_by_tag.values()):
                raise ScraperError(f"EmuMovies : aucun dossier pour « {sysinfo.get('name')} » sur le FTP")
            c = Candidate("emumovies", stem, stem, 0.0, platform=sysinfo.get("name"))
            for tag in ("video", "manual"):
                files = files_by_tag[tag]
                by_stem = {}
                for path, label in files:
                    by_stem.setdefault(path.rsplit("/", 1)[-1].rsplit(".", 1)[0], []).append((path, label))
                hit = None
                for r in refs:  # nom exact, puis titre normalisé (même région de préférence)
                    if r in by_stem:
                        hit = r
                        break
                if hit is None:
                    k = norm_title(refs[-1] if not ctx.get("query") else refs[0])
                    cands = [s for s in by_stem if norm_title(s) == k]
                    if cands:
                        regs = set(dats.name_regions(ctx.get("dat_name") or stem))
                        hit = max(cands, key=lambda s: bool(regs & set(dats.name_regions(s))))
                if hit:
                    c.score = max(c.score, 1.0 if hit in (stem, ctx.get("dat_name")) else 0.9)
                    c.title = hit
                    for path, label in by_stem[hit][:2]:
                        c.add_media(tag, "emumovies:" + path, label)
            return [c] if c.media else []
        finally:
            if ftp:
                try:
                    ftp.quit()
                except Exception:
                    pass

    def download(self, path: str) -> bytes:
        ftp = self._connect()
        try:
            buf = io.BytesIO()
            ftp.retrbinary(f"RETR {path}", buf.write)
            return buf.getvalue()
        finally:
            try:
                ftp.quit()
            except Exception:
                pass
