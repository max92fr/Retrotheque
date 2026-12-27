"""ScreenScraper.fr — source la plus riche (descriptions en français, 20+ types de médias)."""
from __future__ import annotations

import json
import threading

from ..util import HttpError, RateLimiter, http_get, pretty_name, qs, similarity
from .base import Candidate, Scraper, ScraperError, ss_date

API = "https://api.screenscraper.fr/api2/"

ERRORS = {
    400: "Requête mal formée",
    401: "API fermée aux non-membres (serveur surchargé) : réessayez plus tard ou connectez votre compte",
    403: "Identifiants développeur invalides",
    404: "Jeu introuvable",
    423: "API ScreenScraper fermée temporairement",
    426: "Logiciel non autorisé par ScreenScraper",
    429: "Trop de requêtes simultanées : patientez",
    430: "Quota quotidien atteint",
    431: "Trop de ROM non reconnues aujourd'hui",
}

# Pour chaque balise Batocera : types ScreenScraper proposés, du préféré au moins préféré
MEDIA_MAP = {
    "image": ["ss", "mixrbv2", "sstitle", "mixrbv1"],
    "thumbnail": ["box-2D", "box-3D"],
    "marquee": ["wheel", "wheel-hd", "screenmarquee", "screenmarqueesmall"],
    "video": ["video-normalized", "video"],
    "fanart": ["fanart"],
    "titleshot": ["sstitle"],
    "boxart": ["box-3D"],
    "boxback": ["box-2D-back"],
    "wheel": ["wheel-hd", "wheel"],
    "cartridge": ["support-2D"],
    "mix": ["mixrbv2", "mixrbv1"],
    "bezel": ["bezel-16-9"],
    "map": ["maps"],
    "manual": ["manuel"],
}
LABELS = {"ss": "Capture", "mixrbv2": "Mix v2", "mixrbv1": "Mix v1", "sstitle": "Écran-titre", "box-2D": "Boîte 2D",
          "box-3D": "Boîte 3D", "wheel": "Wheel", "wheel-hd": "Wheel HD", "screenmarquee": "Marquee",
          "screenmarqueesmall": "Marquee", "video-normalized": "Vidéo normalisée", "video": "Vidéo",
          "fanart": "Fanart", "box-2D-back": "Dos", "support-2D": "Support", "bezel-16-9": "Bezel 16:9",
          "maps": "Carte", "manuel": "Manuel"}

_limiter = RateLimiter(1.1)
_sem = threading.Semaphore(1)


def _pick(items, key, prefs, text="text"):
    if not items:
        return ""
    if isinstance(items, dict):
        return items.get(text, "")
    by = {}
    for it in items:
        by.setdefault(str(it.get(key, "")).lower(), it.get(text, ""))
    for p in prefs:
        if by.get(p):
            return by[p]
    return next((v for v in by.values() if v), "")


class ScreenScraper(Scraper):
    id = "screenscraper"
    label = "ScreenScraper"
    description = "Descriptions en français, tous types de médias, identification par CRC/MD5."
    languages = "fr"

    def ready(self):
        s = self.scfg
        if not s.get("devid") or not s.get("devpassword"):
            return False, ("Identifiants développeur manquants (gratuits, à demander sur le forum "
                           "screenscraper.fr)")
        return True, ""

    def _base(self) -> dict:
        s = self.scfg
        return {"devid": s.get("devid"), "devpassword": s.get("devpassword"),
                "softname": s.get("softname") or "Retrotheque", "output": "json",
                "ssid": s.get("user"), "sspassword": s.get("password")}

    def _call(self, endpoint: str, params: dict, empty_on: tuple = (404,)) -> dict:
        url = API + endpoint + "?" + qs({**self._base(), **params})
        with _sem:
            _limiter.wait()
            try:
                body, _ = http_get(url, timeout=40)
            except HttpError as e:
                if e.status in empty_on:
                    return {}
                msg = ERRORS.get(e.status) or e.body.decode("utf-8", "replace")[:160] or str(e)
                raise ScraperError(f"ScreenScraper : {msg}") from None
        txt = body.decode("utf-8", "replace").strip()
        if not txt.startswith("{"):
            if "non trouv" in txt.lower():
                return {}
            raise ScraperError("ScreenScraper : " + txt[:160])
        return json.loads(txt)

    def test(self) -> str:
        ok, why = self.ready()
        if not ok:
            raise ScraperError(why)
        data = self._call("ssuserInfos.php", {})
        u = (data.get("response") or {}).get("ssuser") or {}
        if not u:
            return "Identifiants développeur valides (aucun compte utilisateur renseigné : quota réduit)"
        return (f"Connecté : {u.get('id')} — niveau {u.get('niveau', '?')}, {u.get('maxthreads', '1')} thread(s), "
                f"{u.get('requeststoday', '0')}/{u.get('maxrequestsperday', '?')} requêtes aujourd'hui")

    # ------------------------------------------------------------------ recherche
    def search(self, ctx: dict) -> list[Candidate]:
        ok, why = self.ready()
        if not ok:
            raise ScraperError(why)
        info = ctx["system"]
        ss_id = info.get("ss_id")
        rom = ctx["rom"]
        results = []
        # sans empreinte, ScreenScraper exige le système (sinon erreur 400) : on passe à la recherche par nom
        if not ctx.get("query") and (ss_id or ctx.get("crc")):
            params = {"romtype": "rom", "romnom": rom["file"], "systemeid": ss_id}
            if ctx.get("crc"):
                params["crc"] = ctx["crc"]
            if rom.get("size"):
                params["romtaille"] = rom["size"]
            data = self._call("jeuInfos.php", params, empty_on=(400, 404))
            jeu = (data.get("response") or {}).get("jeu")
            if jeu:
                c = self._candidate(jeu, ctx)
                c.score = 1.0 if ctx.get("crc") else max(c.score, 0.9)
                c.note = "Identifié par empreinte" if ctx.get("crc") else "Identifié par nom de fichier"
                results.append(c)
        if not results:
            q = ctx.get("query") or pretty_name(ctx.get("dat_name") or rom["stem"])
            data = self._call("jeuRecherche.php", {"recherche": q, "systemeid": ss_id})
            jeux = [j for j in (data.get("response") or {}).get("jeux") or [] if j and j.get("id")]
            same = [self._on_system(j, ss_id) for j in jeux]
            strict = any(same) and not info.get("arcade")  # certains systèmes (arcade) répondent avec les numéros de leurs sous-systèmes
            for jeu, ok in zip(jeux, same):
                c = self._candidate(jeu, ctx)
                if not ss_id:
                    c.score *= 0.8  # toutes consoles confondues : jamais retenu seul en automatique
                    c.note = "Dossier non reconnu : recherche sur toutes les consoles"
                elif strict and not ok:
                    c.score *= 0.8
                    c.note = "Autre console"
                results.append(c)
            results.sort(key=lambda c: c.score, reverse=True)
            results = results[:8]
        return results

    @staticmethod
    def _on_system(jeu: dict, ss_id) -> bool:
        s = jeu.get("systeme") or {}
        return bool(ss_id) and str(ss_id) in (str(s.get("id", "")), str(s.get("parentid", "")))

    def _candidate(self, jeu: dict, ctx: dict) -> Candidate:
        regions = self.cfg.get("regions") or ["fr", "eu", "wor", "us", "jp", "ss"]
        lang = self.cfg.get("language", "fr")
        langs = [lang, "en", "fr"]
        name = _pick(jeu.get("noms"), "region", regions)
        ref = ctx.get("dat_name") or ctx["rom"]["stem"]
        c = Candidate("screenscraper", str(jeu.get("id", "")), name or "?", similarity(name, ref))
        sys_ = jeu.get("systeme") or {}
        c.platform = sys_.get("text", "")
        genres = []
        for g in jeu.get("genres") or []:
            n = _pick(g.get("noms"), "langue", langs)
            if n and n not in genres:
                genres.append(n)
        fam = ""
        for f in jeu.get("familles") or []:
            fam = _pick(f.get("noms"), "langue", langs) or ""
            if fam:
                break
        note = (jeu.get("note") or {}).get("text") if isinstance(jeu.get("note"), dict) else jeu.get("note")
        rating = ""
        try:
            if note:
                rating = f"{min(float(note) / 20.0, 1.0):.2f}".rstrip("0").rstrip(".")
        except ValueError:
            pass
        rom = jeu.get("rom") or {}
        c.fields = {
            "name": name,
            "desc": _pick(jeu.get("synopsis"), "langue", langs),
            "releasedate": ss_date(_pick(jeu.get("dates"), "region", regions)),
            "developer": (jeu.get("developpeur") or {}).get("text", ""),
            "publisher": (jeu.get("editeur") or {}).get("text", ""),
            "genre": ", ".join(genres[:3]),
            "players": (jeu.get("joueurs") or {}).get("text", ""),
            "rating": rating,
            "family": fam,
            "region": (rom.get("romregions") or "").split(",")[0] if rom.get("romregions") else "",
            "lang": (rom.get("romlangues") or "").split(",")[0] if rom.get("romlangues") else "",
        }
        # médias
        medias = jeu.get("medias") or []
        by_type: dict[str, list] = {}
        for m in medias:
            by_type.setdefault(m.get("type"), []).append(m)
        kinds_pref = {"image": self.cfg.get("ss_image_kind"), "thumbnail": self.cfg.get("ss_thumbnail_kind"),
                      "marquee": self.cfg.get("ss_marquee_kind")}
        for tag, kinds in MEDIA_MAP.items():
            pref = kinds_pref.get(tag)
            order = ([pref] if pref in kinds else []) + [k for k in kinds if k != pref]
            for k in order:
                lst = by_type.get(k) or []
                if not lst:
                    continue
                # meilleure région d'abord, puis deux variantes régionales au plus
                def rkey(m):
                    r = (m.get("region") or "").lower()
                    return regions.index(r) if r in regions else len(regions)
                for m in sorted(lst, key=rkey)[:3]:
                    reg = (m.get("region") or "").lower()
                    c.add_media(tag, m.get("url"), LABELS.get(k, k), reg)
        return c
