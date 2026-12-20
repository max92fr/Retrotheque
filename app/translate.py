"""Traduction des descriptions (DeepL).

DeepL est le service de traduction le plus fidèle pour le français. L'offre « API Free » est gratuite
(500 000 caractères par mois, soit environ 1 000 descriptions) : créez un compte sur deepl.com/pro-api
et copiez votre clé d'authentification dans les réglages.
"""
from __future__ import annotations

import json
import urllib.parse

from . import config
from .util import HttpError, http_get

LANG_CODES = {"fr": "FR", "en": "EN-GB", "es": "ES", "de": "DE", "it": "IT", "pt": "PT-PT"}


class TranslateError(Exception):
    pass


def _cfg() -> dict:
    return config.get("translate") or {}


def ready() -> tuple[bool, str]:
    if not _cfg().get("deepl_key"):
        return False, "Clé DeepL manquante (gratuite : deepl.com/pro-api)"
    return True, ""


def _endpoint(path: str) -> str:
    key = _cfg().get("deepl_key", "")
    base = "https://api-free.deepl.com" if key.endswith(":fx") else "https://api.deepl.com"
    return base + path


def _headers() -> dict:
    return {"Authorization": f"DeepL-Auth-Key {_cfg().get('deepl_key', '')}"}


def translate(texts: list[str], target: str | None = None) -> list[str]:
    ok, why = ready()
    if not ok:
        raise TranslateError(why)
    target = LANG_CODES.get(target or config.get("language", "fr"), "FR")
    out: list[str] = []
    for i in range(0, len(texts), 40):
        chunk = texts[i:i + 40]
        body = urllib.parse.urlencode([("text", t) for t in chunk] + [("target_lang", target),
                                                                      ("preserve_formatting", "1")]).encode()
        try:
            raw, _ = http_get(_endpoint("/v2/translate"), data=body, method="POST", timeout=60,
                              headers={**_headers(), "Content-Type": "application/x-www-form-urlencoded"})
        except HttpError as e:
            msg = {403: "clé DeepL refusée", 456: "quota mensuel DeepL atteint", 429: "trop de requêtes, réessayez"}
            raise TranslateError(f"DeepL : {msg.get(e.status, e)}") from None
        out += [t["text"] for t in json.loads(raw)["translations"]]
    return out


def usage() -> str:
    ok, why = ready()
    if not ok:
        raise TranslateError(why)
    try:
        raw, _ = http_get(_endpoint("/v2/usage"), headers=_headers(), timeout=20)
    except HttpError as e:
        raise TranslateError("DeepL : clé refusée" if e.status == 403 else f"DeepL : {e}") from None
    d = json.loads(raw)
    return f"Clé valide — {d.get('character_count', 0):,} / {d.get('character_limit', 0):,} caractères utilisés ce mois-ci".replace(",", " ")
