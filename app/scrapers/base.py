"""Interface commune des scrapers."""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import remote


class ScraperError(Exception):
    pass


@dataclass
class Candidate:
    source: str
    id: str
    title: str
    score: float
    platform: str = ""
    fields: dict = field(default_factory=dict)
    # tag -> [ {token, label, region} ]
    media: dict = field(default_factory=dict)
    note: str = ""

    def add_media(self, tag: str, url: str, label: str = "", region: str = "", kind: str = "image",
                  headers: dict | None = None):
        if not url:
            return
        tok = remote.register(url, headers, "video" if tag == "video" else ("manual" if tag in ("manual", "magazine") else kind))
        lst = self.media.setdefault(tag, [])
        if any(m["token"] == tok for m in lst):
            return
        lst.append({"token": tok, "label": label, "region": region})

    def to_dict(self) -> dict:
        return {"source": self.source, "id": self.id, "title": self.title, "score": round(self.score, 3),
                "platform": self.platform, "fields": {k: v for k, v in self.fields.items() if v},
                "media": self.media, "note": self.note}


class Scraper:
    id = "base"
    label = "Base"
    description = ""
    languages = "en"

    def __init__(self, cfg: dict):
        self.cfg = cfg

    @property
    def scfg(self) -> dict:
        return self.cfg["scrapers"].get(self.id, {})

    def enabled(self) -> bool:
        return bool(self.scfg.get("enabled"))

    def ready(self) -> tuple[bool, str]:
        return True, ""

    def supports(self, ctx: dict) -> bool:
        return True

    def search(self, ctx: dict) -> list[Candidate]:
        raise NotImplementedError

    def test(self) -> str:
        ok, why = self.ready()
        if not ok:
            raise ScraperError(why)
        return "Prêt"


def ss_date(text: str | None) -> str:
    """'1990-10-26' | '1990' -> '19901026T000000' (format Batocera)."""
    if not text:
        return ""
    t = str(text).strip()
    digits = "".join(ch for ch in t if ch.isdigit())
    if len(digits) >= 8:
        return digits[:8] + "T000000"
    if len(digits) == 6:
        return digits + "01T000000"
    if len(digits) == 4:
        return digits + "0101T000000"
    return ""
