"""Wikipédia en français — descriptions en français, sans compte ni clé.

On cherche l'article du jeu (« <titre> jeu vidéo »), on vérifie qu'il s'agit bien d'un jeu vidéo,
puis on reprend son introduction. Textes sous licence CC BY-SA : usage personnel sans souci.
"""
from __future__ import annotations

import re

from .. import launchbox as lb
import time

from ..util import HttpError, RateLimiter, http_json, pretty_name, qs, similarity
from .base import Candidate, Scraper, ScraperError

API = "https://{lang}.wikipedia.org/w/api.php"
GAME_WORDS = ("jeu vidéo", "jeu d'arcade", "jeu de", "shoot 'em up", "jeu d'action", "jeu de plates-formes",
              "jeu de combat", "jeu de rôle", "jeu de course", "jeu de tir", "jeu de sport", "jeu de réflexion")


_limiter = RateLimiter(1.5)  # Wikimédia demande de ne pas enchaîner les requêtes


def _clean(text: str, limit: int = 1400) -> str:
    text = re.sub(r"\s*\([^()]*[぀-ヿ㐀-鿿가-힯][^()]*\)", "", text)  # titres japonais/coréens
    text = re.sub(r"\s*\([^()]*(?:anglais|japonais|en anglais|en japonais|litt\.)[^()]*\)", "", text)
    text = re.sub(r"\n{2,}", "\n\n", text).strip()
    if len(text) > limit:  # coupe proprement à la fin d'une phrase
        cut = text[:limit]
        end = max(cut.rfind(". "), cut.rfind(".\n"))
        text = cut[: end + 1] if end > 200 else cut.rstrip() + "…"
    return text


class Wikipedia(Scraper):
    id = "wikipedia"
    label = "Wikipédia"
    description = "Descriptions en français tirées de l'introduction de l'article Wikipédia du jeu. Sans compte."
    languages = "fr"

    def _lang(self) -> str:
        return self.cfg.get("language", "fr")

    def _api(self, **params):
        url = API.format(lang=self._lang()) + "?" + qs({**params, "format": "json"})
        for attempt in range(3):
            _limiter.wait()
            try:
                return http_json(url, timeout=20)
            except HttpError as e:
                if e.status == 429 and attempt < 2:  # limite temporaire : Wikipédia demande ~20 s de pause
                    time.sleep(25)
                    continue
                raise ScraperError(f"Wikipédia : {e}") from None
            except Exception as e:
                raise ScraperError(f"Wikipédia : {e}") from None

    def test(self):
        self._api(action="query", meta="siteinfo")
        return "Wikipédia répond"

    def search(self, ctx: dict) -> list[Candidate]:
        sysinfo = ctx["system"]
        stem = ctx["rom"]["stem"]
        title = ctx.get("query") or ""
        if not title:
            m = lb.mame_info(stem) if sysinfo.get("arcade") and lb.ready() else None
            title = pretty_name(m["name"] if m else (ctx.get("dat_name") or stem))
        sysname = sysinfo.get("name", "")
        res = self._api(action="query", list="search", srsearch=f"{title} jeu vidéo", srlimit=8, srprop="")
        titles = [r["title"] for r in (res.get("query") or {}).get("search", [])]
        if not titles:
            return []
        ext = self._api(action="query", prop="extracts", exintro=1, explaintext=1, redirects=1,
                        titles="|".join(titles[:8]))
        pages = ((ext.get("query") or {}).get("pages") or {}).values()
        out = []
        for p in pages:
            text = (p.get("extract") or "").strip()
            low = text.lower()
            if not text or not any(w in low[:600] for w in GAME_WORDS):
                continue
            page_title = re.sub(r"\s*\((jeu vidéo|jeu d'arcade|jeu)[^)]*\)$", "", p.get("title", ""))
            score = similarity(page_title, title)
            if sysname and sysname.lower() in low:
                score = min(1.0, score + 0.08)
            if score < 0.5:
                continue
            c = Candidate("wikipedia", str(p.get("pageid")), p.get("title", ""), score, platform="Wikipédia")
            c.fields = {"desc": _clean(text)}
            c.note = f"https://{self._lang()}.wikipedia.org/wiki/{p.get('title', '').replace(' ', '_')}"
            out.append(c)
        out.sort(key=lambda c: c.score, reverse=True)
        return out[:4]
