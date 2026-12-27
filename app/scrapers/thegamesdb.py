"""TheGamesDB — source complémentaire (clé API gratuite)."""
from __future__ import annotations

import threading

from ..util import HttpError, http_json, pretty_name, qs, similarity
from ..catalog import system_by_name
from .base import Candidate, Scraper, ScraperError, ss_date

API = "https://api.thegamesdb.net"
_lists: dict[str, dict] = {}
_lock = threading.Lock()


class TheGamesDB(Scraper):
    id = "thegamesdb"
    label = "TheGamesDB"
    description = "Descriptions (anglais), jaquettes recto/verso, fanarts, logos."
    languages = "en"

    def ready(self):
        if not self.scfg.get("apikey"):
            return False, "Clé API manquante (gratuite sur forums.thegamesdb.net)"
        return True, ""

    def _get(self, path, params):
        try:
            return http_json(f"{API}{path}?" + qs({"apikey": self.scfg["apikey"], **params}), timeout=30)
        except HttpError as e:
            raise ScraperError(f"TheGamesDB : {e} {e.body[:120].decode('utf-8', 'replace')}") from None

    def _lookup(self, kind: str) -> dict:
        with _lock:
            if kind in _lists:
                return _lists[kind]
        data = self._get(f"/v1/{kind.capitalize()}", {})
        d = ((data.get("data") or {}).get(kind) or {})
        m = {str(k): v.get("name", "") for k, v in d.items()}
        with _lock:
            _lists[kind] = m
        return m

    def test(self):
        ok, why = self.ready()
        if not ok:
            raise ScraperError(why)
        data = self._get("/v1/Genres", {})
        return f"Clé valide — {data.get('remaining_monthly_allowance', '?')} requêtes restantes ce mois-ci"

    def search(self, ctx):
        ok, why = self.ready()
        if not ok:
            raise ScraperError(why)
        q = ctx.get("query") or pretty_name(ctx.get("dat_name") or ctx["rom"]["stem"])
        data = self._get("/v1.1/Games/ByGameName", {
            "name": q, "fields": "players,publishers,genres,overview,rating,platform,developers",
            "include": "boxart,platform"})
        games = (data.get("data") or {}).get("games") or []
        inc = data.get("include") or {}
        plats = ((inc.get("platform") or {}).get("data")) or {}
        box = inc.get("boxart") or {}
        base = ((box.get("base_url") or {}).get("original")) or ""
        boxdata = box.get("data") or {}
        sysname = ctx["system"].get("name", "")
        try:
            genres = self._lookup("genres")
            devs = self._lookup("developers")
            pubs = self._lookup("publishers")
        except ScraperError:
            genres, devs, pubs = {}, {}, {}
        out = []
        for g in games[:20]:
            pname = (plats.get(str(g.get("platform"))) or {}).get("name", "")
            score = similarity(g.get("game_title", ""), q) * 0.85 + similarity(pname, sysname) * 0.15
            other = None if ctx["system"].get("arcade") else system_by_name(pname)
            if other and other != ctx["system"].get("catalog_id"):
                score *= 0.8  # même titre, mais sur une autre console
            c = Candidate("thegamesdb", str(g["id"]), g.get("game_title", ""), score, platform=pname)
            c.fields = {
                "name": g.get("game_title", ""),
                "desc": g.get("overview") or "",
                "releasedate": ss_date(g.get("release_date")),
                "players": str(g.get("players") or ""),
                "genre": ", ".join(genres.get(str(x), "") for x in (g.get("genres") or []) if genres.get(str(x))),
                "developer": ", ".join(devs.get(str(x), "") for x in (g.get("developers") or []) if devs.get(str(x))),
                "publisher": ", ".join(pubs.get(str(x), "") for x in (g.get("publishers") or []) if pubs.get(str(x))),
            }
            for b in boxdata.get(str(g["id"])) or []:
                if b.get("type") == "boxart":
                    tag = "thumbnail" if b.get("side") == "front" else "boxback"
                    c.add_media(tag, base + b.get("filename", ""), "Recto" if tag == "thumbnail" else "Verso")
            out.append(c)
        out.sort(key=lambda c: c.score, reverse=True)
        out = out[:6]
        # images complémentaires pour les meilleurs candidats
        ids = ",".join(c.id for c in out[:3])
        if ids:
            try:
                im = self._get("/v1/Games/Images", {"games_id": ids,
                                                    "filter[type]": "fanart,screenshot,clearlogo,titlescreen"})
                ib = ((im.get("include") or {}).get("base_url") or (im.get("data") or {}).get("base_url") or {})
                ibase = ib.get("original", base)
                imgs = (im.get("data") or {}).get("images") or {}
                for c in out[:3]:
                    for img in imgs.get(c.id) or []:
                        t = img.get("type")
                        tag = {"fanart": "fanart", "screenshot": "image", "clearlogo": "marquee",
                               "titlescreen": "titleshot"}.get(t)
                        if tag:
                            c.add_media(tag, ibase + img.get("filename", ""), t)
            except ScraperError:
                pass
        return out
