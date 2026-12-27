"""Meldungen des Add-ons auf Deutsch und Englisch (Sprache von der Integration, §8b)."""

from __future__ import annotations

from typing import Any

TEXTE: dict[str, dict[str, str]] = {
    "de": {
        "token": "Falscher oder fehlender Token",
        "aktion_unbekannt": "Unbekannte Aktion „{name}“",
        "keine_kamera": "Keine Kamera – Yapaia Vision installiert oder Kamera-Option gesetzt?",
        "kamera_weg": "Kamera liefert kein Bild ({quelle})",
        "kein_go": "Yapaia Go nicht erreichbar – Navigation ohne Hinweise",
        "demo": "Demo-Fahrt (Sensoren melden nichts)",
        "bereit": "Bereit",
    },
    "en": {
        "token": "Wrong or missing token",
        "aktion_unbekannt": "Unknown action “{name}”",
        "keine_kamera": "No camera – is Yapaia Vision installed or the camera option set?",
        "kamera_weg": "Camera delivers no picture ({quelle})",
        "kein_go": "Yapaia Go not reachable – navigation without hints",
        "demo": "Demo drive (sensors report nothing)",
        "bereit": "Ready",
    },
}


def text(sprache: str | None, schluessel: str, **werte: Any) -> str:
    tabelle = TEXTE.get(sprache or "de", TEXTE["en"])
    return tabelle.get(schluessel, TEXTE["de"].get(schluessel, schluessel)).format(**werte)


def t(app: Any, schluessel: str, **werte: Any) -> str:
    return text(app.get("yapaia_sprache") if hasattr(app, "get") else None, schluessel, **werte)
