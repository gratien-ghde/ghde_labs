"""Shared translation catalog for the two web presentation adapters.

Locale preferences affect presentation only: no session, policy or business
state is persisted, and untranslated data returned by APIs stays unchanged.
"""
from functools import lru_cache
import json
from pathlib import Path
import re

from fastapi import Request
from fastapi.responses import Response

DEFAULT_LOCALE = "fr"
SUPPORTED_LOCALES = frozenset(("fr", "en"))
CATALOG = Path(__file__).resolve().parent / "static" / "i18n" / "messages.json"
PARTICIPANT_SCOPE = re.compile(r"^/participant/s/([0-9a-fA-F-]{36})/")


@lru_cache(maxsize=1)
def messages():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def preference(request: Request, participant: bool = False):
    if not participant:
        return "ghde_dashboard_locale", "/"
    match = PARTICIPANT_SCOPE.match(request.url.path)
    if match:
        session = match.group(1)
        return "ghde_participant_locale_" + session.replace("-", "").lower(), f"/participant/s/{session}/"
    return "ghde_participant_locale", "/participant/"


def context(request: Request, participant: bool = False):
    cookie, path = preference(request, participant)
    locale = request.cookies.get(cookie, DEFAULT_LOCALE)
    if locale not in SUPPORTED_LOCALES:
        locale = DEFAULT_LOCALE

    def tr(key):
        return messages().get(key, {}).get(locale, key)

    def status(value):
        return messages().get("status." + str(value), {}).get(locale, value)

    return {"locale": locale, "locale_cookie": cookie, "locale_path": path,
            "tr": tr, "display_status": status}


def dashboard_context(request: Request):
    return context(request)


def participant_context(request: Request):
    return context(request, participant=True)


def catalog_script():
    # Static, trusted catalogue only. No request or participant data is embedded.
    return Response("window.GHDEMessages = " + json.dumps(messages(), ensure_ascii=True) + ";",
                    media_type="application/javascript")
