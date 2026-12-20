"""IGDB (Twitch) — base très complète, couvertures HD et artworks."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone

from ..util import HttpError, http_get, pretty_name, qs, similarity
from .base import Candidate, Scraper, ScraperError

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
API = "https://api.igdb.com/v4/games"
IMG = "https://images.igdb.com/igdb/image/upload/{size}/{id}.jpg"
_tok = {"value": None, "exp": 0, "key": None}
_lock = threading.Lock()


class IGDB(Scraper):
    id = "igdb"
    label = "IGDB"
    description = "Base Twitch : résumés (anglais), couvertures HD, captures et artworks."
    languages = "en"

    def ready(self):
        s = self.scfg
        if not s.get("client_id") or not s.get("client_secret"):
            return False, "Client ID / secret Twitch manquants (gratuits sur dev.twitch.tv)"
        return True, ""

    def _token(self) -> str:
        s = self.scfg
        key = s["client_id"] + s["client_secret"]
        with _lock:
            if _tok["value"] and _tok["key"] == key and time.time() < _tok["exp"] - 60:
                return _tok["value"]
            try:
                body, _ = http_get(TOKEN_URL + "?" + qs({"client_id": s["client_id"], "client_secret": s["client_secret"],
                                                         "grant_type": "client_credentials"}), data=b"", method="POST")
            except HttpError as e:
                raise ScraperError(f"IGDB : authentification refusée ({e.status})") from None
            d = json.loads(body)
            _tok.update(value=d["access_token"], exp=time.time() + d.get("expires_in", 3600), key=key)
            return _tok["value"]

    def _query(self, q: str) -> list:
        headers = {"Client-ID": self.scfg["client_id"], "Authorization": f"Bearer {self._token()}",
                   "Accept": "application/json"}
        try:
            body, _ = http_get(API, data=q.encode("utf-8"), headers=headers, method="POST", timeout=30)
        except HttpError as e:
            raise ScraperError(f"IGDB : {e} {e.body[:120].decode('utf-8', 'replace')}") from None
        return json.loads(body)

    def test(self):
        ok, why = self.ready()
        if not ok:
            raise ScraperError(why)
        self._query("fields name; limit 1;")
        return "Connexion IGDB réussie"

    def search(self, ctx):
        ok, why = self.ready()
        if not ok:
            raise ScraperError(why)
        q = ctx.get("query") or pretty_name(ctx.get("dat_name") or ctx["rom"]["stem"])
        safe = q.replace('"', " ")
        res = self._query(
            f'search "{safe}"; fields name,summary,first_release_date,genres.name,'
            'involved_companies.company.name,involved_companies.developer,involved_companies.publisher,'
            'cover.image_id,screenshots.image_id,artworks.image_id,platforms.name,total_rating,'
            'franchises.name,collection.name; limit 10;')
        sysname = ctx["system"].get("name", "")
        out = []
        for g in res:
            plats = [p.get("name", "") for p in g.get("platforms") or []]
            pscore = max([similarity(p, sysname) for p in plats] or [0])
            score = similarity(g.get("name", ""), q) * 0.8 + pscore * 0.2
            c = Candidate("igdb", str(g["id"]), g.get("name", ""), score, platform=", ".join(plats[:3]))
            devs = [ic["company"]["name"] for ic in g.get("involved_companies") or [] if ic.get("developer") and ic.get("company")]
            pubs = [ic["company"]["name"] for ic in g.get("involved_companies") or [] if ic.get("publisher") and ic.get("company")]
            date = ""
            if g.get("first_release_date"):
                date = datetime.fromtimestamp(g["first_release_date"], tz=timezone.utc).strftime("%Y%m%dT000000")
            fam = ""
            if g.get("collection"):
                fam = g["collection"].get("name", "")
            elif g.get("franchises"):
                fam = g["franchises"][0].get("name", "")
            c.fields = {
                "name": g.get("name", ""),
                "desc": g.get("summary", ""),
                "releasedate": date,
                "developer": ", ".join(devs[:2]),
                "publisher": ", ".join(pubs[:2]),
                "genre": ", ".join(x.get("name", "") for x in (g.get("genres") or [])[:3]),
                "rating": f"{g['total_rating'] / 100:.2f}" if g.get("total_rating") else "",
                "family": fam,
            }
            if g.get("cover"):
                c.add_media("thumbnail", IMG.format(size="t_cover_big_2x", id=g["cover"]["image_id"]), "Couverture")
            for s in (g.get("screenshots") or [])[:4]:
                c.add_media("image", IMG.format(size="t_screenshot_big", id=s["image_id"]), "Capture")
            for a in (g.get("artworks") or [])[:3]:
                c.add_media("fanart", IMG.format(size="t_1080p", id=a["image_id"]), "Artwork")
            out.append(c)
        out.sort(key=lambda c: c.score, reverse=True)
        return out[:6]
