"""LaunchBox Games Database — médias de grande qualité (boîtes 2D/3D, logos, fanarts, supports)."""
from __future__ import annotations

from .. import launchbox as lb
from ..util import pretty_name, similarity
from .base import Candidate, Scraper, ScraperError, ss_date


def _players(v: str) -> str:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return ""
    return "1" if n <= 1 else f"1-{n}"


class LaunchBox(Scraper):
    id = "launchbox"
    label = "LaunchBox"
    description = "Médias de grande qualité (boîtes 2D et 3D, logos, fanarts, supports), descriptions en anglais. Sans compte."
    languages = "en"

    def ready(self):
        if not lb.ready():
            return False, "Base LaunchBox à préparer (Réglages → Sources → Préparer, ~110 Mo, une seule fois)"
        return True, ""

    def supports(self, ctx):
        return ctx["system"]["id"] in lb.PLATFORMS or (ctx["system"].get("catalog_id") in lb.PLATFORMS)

    def test(self):
        st = lb.status()
        if not st["ready"]:
            raise ScraperError(self.ready()[1])
        return f"Base prête : {st.get('games', 0):,} jeux (construite le {st.get('built')})".replace(",", " ")

    def search(self, ctx: dict) -> list[Candidate]:
        ok, why = self.ready()
        if not ok:
            raise ScraperError(why)
        sid = ctx["system"].get("catalog_id") or ctx["system"]["id"]
        stem = ctx["rom"]["stem"]
        if ctx.get("query"):
            ids = lb.search_ids(sid, ctx["query"])
            ref = ctx["query"]
        else:
            ids = lb.find_ids(sid, stem, [ctx.get("dat_name") or "", pretty_name(stem)])
            ref = ctx.get("dat_name") or stem
            m = lb.mame_info(stem) if sid in lb.ARCADE_IDS else None
            if m:
                ref = m["name"]
        plat = lb.PLATFORMS.get(sid, "")
        out = []
        for gid in ids:
            g = lb.game(gid)
            if not g:
                continue
            score = similarity(g["name"], pretty_name(ref))
            if g["platform"] != plat:
                score *= 0.8
            if not ctx.get("query") and ids and gid == ids[0]:
                score = max(score, 0.9)
            out.append(self.candidate(gid, score))
        out = [c for c in out if c]
        out.sort(key=lambda c: c.score, reverse=True)
        return out[:6]

    def candidate(self, gid: int, score: float = 1.0) -> Candidate | None:
        """Fiche LaunchBox complète (textes et médias) d'un jeu de la base."""
        g = lb.game(gid)
        if not g:
            return None
        regions = self.cfg.get("regions") or ["fr", "eu", "wor", "us", "jp"]
        order = []
        for r in regions:
            order += lb.REGION_NAMES.get(r, [])
        c = Candidate("launchbox", str(gid), g["name"], score, platform=g["platform"])
        rating = ""
        if g["rating"]:
            rating = f"{min(g['rating'] / 5, 1):.2f}".rstrip("0").rstrip(".")
        c.fields = {
            "name": g["name"], "desc": g["overview"], "releasedate": ss_date(g["date"]),
            "developer": g["developer"], "publisher": g["publisher"],
            "genre": ", ".join(x.strip() for x in (g["genres"] or "").split(";") if x.strip()),
            "players": _players(g["players"]), "rating": rating, "family": g["series"] or "",
        }
        imgs = lb.images(gid)

        def rank(im):
            reg = im["region"]
            return order.index(reg) if reg in order else len(order) + (0 if reg is None else 1)
        for type_, tag in lb.IMAGE_TAGS.items():
            for im in sorted((i for i in imgs if i["type"] == type_), key=rank)[:3]:
                c.add_media(tag, lb.IMG.format(im["file"]), type_, (im["region"] or "").lower()[:12])
                if tag == "marquee" and type_ == "Clear Logo":
                    c.add_media("wheel", lb.IMG.format(im["file"]), type_, (im["region"] or "").lower()[:12])
        return c
