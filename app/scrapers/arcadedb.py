"""ArcadeDB (adb.arcadeitalia.net) — référence arcade, sans clé."""
from __future__ import annotations

import re

from ..util import http_json, qs, similarity, strip_tags
from .base import Candidate, Scraper, ScraperError, ss_date

API = "https://adb.arcadeitalia.net/service_scraper.php"


def clean_history(h: str) -> str:
    if not h:
        return ""
    h = h.replace("\r\n", "\n")
    h = re.split(r"\n- [A-Z ]+ -\n", h)[0]
    lines = h.strip().split("\n")
    if lines and "published" in lines[0].lower() and lines[0].rstrip().endswith(":"):
        lines = lines[1:]
    return "\n".join(lines).strip()


class ArcadeDB(Scraper):
    id = "arcadedb"
    label = "ArcadeDB"
    description = "Arcade (MAME, FBNeo, Naomi…) : historique, captures, marquees, flyers et vidéos."
    languages = "en"

    def supports(self, ctx):
        return bool(ctx["system"].get("arcade"))

    def search(self, ctx: dict) -> list[Candidate]:
        name = (ctx.get("query") or ctx["rom"]["stem"]).strip()
        if " " in name:
            raise ScraperError("ArcadeDB : recherche par nom de set MAME uniquement (ex. « pacman »)")
        try:
            data = http_json(API + "?" + qs({"ajax": "query_mame", "game_name": name, "use_parent": 1}), timeout=30)
        except Exception as e:
            raise ScraperError(f"ArcadeDB : {e}") from None
        out = []
        for r in data.get("result") or []:
            title = strip_tags(r.get("title") or "")
            score = 1.0 if r.get("game_name") == name else similarity(title, ctx.get("dat_name") or name)
            c = Candidate("arcadedb", r.get("game_name", name), title or name, score, platform="Arcade")
            c.fields = {
                "name": title,
                "desc": clean_history(r.get("history", "")),
                "developer": r.get("manufacturer", ""),
                "publisher": r.get("manufacturer", ""),
                "releasedate": ss_date(r.get("year")),
                "genre": r.get("genre", ""),
                "players": str(r.get("players") or ""),
            }
            c.add_media("image", r.get("url_image_ingame"), "En jeu")
            c.add_media("titleshot", r.get("url_image_title"), "Écran-titre")
            c.add_media("image", r.get("url_image_title"), "Écran-titre")
            c.add_media("marquee", r.get("url_image_marquee"), "Marquee")
            c.add_media("thumbnail", r.get("url_image_flyer"), "Flyer")
            c.add_media("boxart", r.get("url_image_cabinet"), "Borne")
            c.add_media("video", r.get("url_video_shortplay_hd") or r.get("url_video_shortplay"), "Vidéo")
            out.append(c)
        return out
