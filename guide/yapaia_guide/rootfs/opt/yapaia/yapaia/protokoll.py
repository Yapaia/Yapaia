"""Das Yapaia-Protokoll für Guide (docs/integration-protokoll.md).

Guide wird das Gerät „Yapaia Guide“: das Navigationsbild als Kamera, das
zusammengeführte Tempolimit, der nächste Wegweiser, die eigene Spur und
Schalter für Schilder- und Spurerkennung.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import secrets
import uuid
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

from .config import DATA_DIR, VERSION
from .bild import design_setzen
from .guide import Guide
from .texte import t

_LOGGER = logging.getLogger(__name__)

PROTOKOLL = 1
MODUL = "guide"
NAME = "Yapaia Guide"
API = "/yapaia/v1"
# Siehe docs/faehigkeiten.md.
FAEHIGKEITEN = ["guide.bild", "tempolimit"]


class Identitaet:
    """Instanz-Kennung und Token: einmal erzeugt, in /data aufbewahrt."""

    def __init__(self, pfad: Path | None = None) -> None:
        self.pfad = pfad or DATA_DIR / "yapaia.json"
        daten: dict[str, Any] = {}
        with contextlib.suppress(OSError, ValueError):
            daten = json.loads(self.pfad.read_text())
        # Gab es die Kennung schon, lief Guide hier bereits (wichtig für `beschreibung_neu`).
        self.frisch = not daten.get("instanz")
        self.instanz = str(daten.get("instanz") or uuid.uuid4().hex[:12])
        self.token = str(daten.get("token") or secrets.token_urlsafe(32))
        if daten.get("instanz") != self.instanz or daten.get("token") != self.token:
            self.pfad.parent.mkdir(parents=True, exist_ok=True)
            self.pfad.write_text(json.dumps({"instanz": self.instanz, "token": self.token}))
            with contextlib.suppress(OSError):
                self.pfad.chmod(0o600)


def _sensor(schluessel, de, en, symbol, **mehr):
    return {"schluessel": schluessel, "plattform": "sensor", "name": {"de": de, "en": en}, "symbol": symbol, **mehr}


def beschreibung(ident: Identitaet, guide: Guide | None = None) -> dict[str, Any]:
    tempo = {"einheit": "km/h", "geraeteklasse": "speed", "zustandsklasse": "measurement"}
    entitaeten: list[dict[str, Any]] = [
        {
            "schluessel": "bild",
            "plattform": "camera",
            "name": {"de": "Navigationsbild", "en": "Navigation view"},
            "symbol": "mdi:road-variant",
            "bild": f"{API}/bild.jpg",
            "stream": f"{API}/stream.mjpeg",
            "attribute": ["bild_live"],
        },
        _sensor("tempolimit", "Tempolimit", "Speed limit", "mdi:speedometer", **tempo,
                attribute=["tempolimit_fahrzeug", "tempolimit_quelle", "tempolimit_karte",
                           "tempolimit_karte_fahrzeug", "tempolimit_kamera", "tempolimit_abweichung"]),
        _sensor("tempolimit_fahrzeug", "Tempolimit Fahrzeug", "Speed limit vehicle", "mdi:truck-fast", **tempo),
        _sensor("tempolimit_kamera", "Tempolimit Kamera", "Speed limit camera", "mdi:sign-caution", **tempo),
        _sensor("wegweiser", "Wegweiser", "Signpost", "mdi:sign-direction",
                attribute=["wegweiser_ausfahrt", "wegweiser_richtung", "wegweiser_klasse", "wegweiser_land",
                           "wegweiser_entfernung_m", "wegweiser_spur_empfohlen", "wegweiser_spuren"]),
        _sensor("spur", "Spur", "Lane", "mdi:road", attribute=["spur_versatz_m", "spur_breite_m", "spur_links",
                                                              "spur_rechts"]),
        {"schluessel": "schildererkennung", "plattform": "switch",
         "name": {"de": "Schildererkennung", "en": "Sign recognition"}, "symbol": "mdi:sign-caution",
         "aktion": "schildererkennung", "kategorie": "config"},
        {"schluessel": "spurerkennung", "plattform": "switch",
         "name": {"de": "Spurerkennung", "en": "Lane detection"}, "symbol": "mdi:road-variant",
         "aktion": "spurerkennung", "kategorie": "config"},
        _sensor("kamera", "Bildquelle", "Picture source", "mdi:cctv", kategorie="diagnostic",
                attribute=["kamera_neigung_grad", "kamera_gier_grad", "kamera_hoehe_m", "kamera_sicht_ab_m"]),
        _sensor("meldung", "Meldung", "Message", "mdi:alert-circle-outline", kategorie="diagnostic"),
    ]
    schalten = {"wert": {"typ": "bool", "pflicht": True, "titel": {"de": "An", "en": "On"}}}
    return {
        "protokoll": PROTOKOLL,
        "modul": MODUL,
        "instanz": ident.instanz,
        "name": NAME,
        "version": VERSION,
        "hersteller": "Yapaia",
        "faehigkeiten": FAEHIGKEITEN,
        "entitaeten": entitaeten,
        "aktionen": [
            {"name": "schildererkennung", "titel": {"de": "Schildererkennung schalten", "en": "Switch sign recognition"},
             "beschreibung": {"de": "Verkehrszeichen im Kamerabild erkennen (an/aus).",
                              "en": "Recognise traffic signs in the camera picture (on/off)."},
             "felder": schalten},
            {"name": "spurerkennung", "titel": {"de": "Spurerkennung schalten", "en": "Switch lane detection"},
             "beschreibung": {"de": "Fahrspuren im Kamerabild erkennen (an/aus).",
                              "en": "Detect lanes in the camera picture (on/off)."},
             "felder": schalten},
        ],
        "ereignisse": [],
    }


def _fingerabdruck(ident: Identitaet) -> str:
    return hashlib.sha256(json.dumps(beschreibung(ident), sort_keys=True).encode()).hexdigest()


def beschreibung_neu(ident: Identitaet) -> bool:
    """Hat sich die Beschreibung seit dem letzten Lauf geändert (Update mit
    neuer Aktion oder Entität)?

    Die Integration liest die Beschreibung nur beim Einrichten. Nach einem
    Update kennt sie eine neue Aktion deshalb erst nach einem Neustart von
    Home Assistant – außer Guide sagt es ihr (`beschreibung_geaendert`, siehe
    `_live`). Beim allerersten Start gibt es nichts zu melden: die Integration
    wird erst danach eingerichtet und liest dann ohnehin frisch. Fehlt nur der
    Fingerabdruck (Update von einer Version, die ihn noch nicht schrieb; auch: Kanal umbenannt), gilt
    die Beschreibung als geändert."""
    pfad = ident.pfad.with_name("yapaia-beschreibung.sha256")
    neu = _fingerabdruck(ident)
    alt = None
    with contextlib.suppress(OSError):
        alt = pfad.read_text().strip()
    if alt != neu:
        with contextlib.suppress(OSError):
            pfad.write_text(neu)
    return alt != neu and not (alt is None and ident.frisch)


@web.middleware
async def nur_mit_token(request: web.Request, handler):
    if request.path.startswith(API + "/"):
        ident: Identitaet = request.app["yapaia_identitaet"]
        if request.headers.get("Authorization") != f"Bearer {ident.token}":
            return web.json_response({"ok": False, "fehler": t(request.app, "token")}, status=401)
    return await handler(request)


async def _beschreibung(request: web.Request) -> web.Response:
    return web.json_response(beschreibung(request.app["yapaia_identitaet"]))


async def _live(request: web.Request) -> web.WebSocketResponse:
    guide: Guide = request.app["guide"]
    ws = web.WebSocketResponse(heartbeat=30)
    await ws.prepare(request)
    queue = guide.abonnieren()
    letzter = guide.zustand()
    await ws.send_str(json.dumps({"typ": "zustand", "werte": letzter}, ensure_ascii=False))
    if request.app["yapaia_beschreibung_neu"]:
        # einmal: die Integration lädt daraufhin neu und verbindet sich wieder
        request.app["yapaia_beschreibung_neu"] = False
        await ws.send_str(json.dumps({"typ": "beschreibung_geaendert"}))

    async def senden() -> None:
        nonlocal letzter
        while True:
            await queue.get()
            neu = guide.zustand()
            diff = {k: v for k, v in neu.items() if letzter.get(k) != v}
            if diff:
                letzter = neu
                await ws.send_str(json.dumps({"typ": "zustand", "werte": diff}, ensure_ascii=False))

    task = asyncio.create_task(senden())
    try:
        async for msg in ws:
            if msg.type == WSMsgType.ERROR:
                break
    finally:
        task.cancel()
        guide.abmelden(queue)
    return ws


async def _aktion(request: web.Request) -> web.Response:
    name = request.match_info["name"]
    guide: Guide = request.app["guide"]
    if name not in ("schildererkennung", "spurerkennung"):
        return web.json_response({"ok": False, "fehler": t(request.app, "aktion_unbekannt", name=name)}, status=404)
    try:
        daten = await request.json()
    except ValueError:
        daten = None
    wert = bool(daten.get("wert")) if isinstance(daten, dict) else False
    getattr(guide, name)(wert)
    return web.json_response({"ok": True})


async def _partner(request: web.Request) -> web.Response:
    try:
        daten = await request.json()
    except ValueError:
        return web.json_response({"ok": False, "fehler": "kein JSON"}, status=400)
    liste = daten.get("partner") if isinstance(daten, dict) else None
    if not isinstance(liste, list):
        return web.json_response({"ok": False, "fehler": "partner fehlt"}, status=400)
    request.app["yapaia_partner"] = liste
    request.app["guide"].partner(liste)
    with contextlib.suppress(OSError):
        PARTNER_DATEI.parent.mkdir(parents=True, exist_ok=True)
        PARTNER_DATEI.write_text(json.dumps(liste))
    _LOGGER.info("Yapaia-Partner: %s", ", ".join(f"{p.get('name')} ({p.get('modul')})" for p in liste) or "keine")
    return web.json_response({"ok": True})


DESIGN_DATEI = DATA_DIR / "design.json"
# Letzte Partnerliste: nach einem Neustart sofort wieder Bild und Navigation,
# auch bevor die Integration die Liste neu schickt.
PARTNER_DATEI = DATA_DIR / "partner.json"


def design_laden() -> dict[str, Any] | None:
    """Das zuletzt von der Integration geschickte Design (§8a), auch nach Neustart."""
    with contextlib.suppress(OSError, ValueError):
        daten = json.loads(DESIGN_DATEI.read_text())
        if isinstance(daten, dict) and isinstance(daten.get("schema"), dict):
            return daten
    return None


async def _design(request: web.Request) -> web.Response:
    """Das Design-Schema von der Integration (docs/integration-protokoll.md §8a)."""
    try:
        daten = await request.json()
    except ValueError:
        return web.json_response({"ok": False, "fehler": "kein JSON"}, status=400)
    if not isinstance(daten, dict) or not isinstance(daten.get("schema"), dict):
        return web.json_response({"ok": False, "fehler": "schema fehlt"}, status=400)
    request.app["yapaia_design"] = daten
    design_setzen(daten["schema"])
    with contextlib.suppress(OSError):
        DESIGN_DATEI.parent.mkdir(parents=True, exist_ok=True)
        DESIGN_DATEI.write_text(json.dumps(daten))
    _LOGGER.info("Design: %s", daten["schema"].get("name"))
    return web.json_response({"ok": True})


SPRACHE_DATEI = DATA_DIR / "sprache.json"


def sprache_laden() -> str | None:
    """Die zuletzt von der Integration geschickte HA-Sprache ("de"/"en"), auch nach Neustart."""
    with contextlib.suppress(OSError, ValueError):
        daten = json.loads(SPRACHE_DATEI.read_text())
        if isinstance(daten, dict) and daten.get("sprache") in ("de", "en"):
            return daten["sprache"]
    return None


async def _sprache(request: web.Request) -> web.Response:
    """Die HA-Sprache von der Integration (docs/integration-protokoll.md §8b)."""
    try:
        daten = await request.json()
    except ValueError:
        return web.json_response({"ok": False, "fehler": "kein JSON"}, status=400)
    if not isinstance(daten, dict) or not isinstance(daten.get("sprache"), str):
        return web.json_response({"ok": False, "fehler": "sprache fehlt"}, status=400)
    sprache = daten["sprache"] if daten["sprache"] in ("de", "en") else "en"
    request.app["yapaia_sprache"] = sprache
    request.app["guide"].sprache = sprache
    with contextlib.suppress(OSError):
        SPRACHE_DATEI.parent.mkdir(parents=True, exist_ok=True)
        SPRACHE_DATEI.write_text(json.dumps({"sprache": sprache}))
    _LOGGER.info("Sprache: %s", sprache)
    return web.json_response({"ok": True})


def einbinden(app: web.Application, ident: Identitaet) -> None:
    """Braucht `app["guide"]`. Bild und Strom unter `API` legt `web.py` an;
    die Middleware schützt sie mit dem Token wie alles andere hier."""
    app["yapaia_identitaet"] = ident
    app["yapaia_partner"] = []
    with contextlib.suppress(OSError, ValueError):
        gemerkt = json.loads(PARTNER_DATEI.read_text())
        if isinstance(gemerkt, list):
            app["yapaia_partner"] = gemerkt
            app["guide"].partner(gemerkt)
    app["yapaia_design"] = design_laden()
    app["yapaia_sprache"] = sprache_laden()
    app["yapaia_beschreibung_neu"] = beschreibung_neu(ident)
    if app["yapaia_design"]:
        design_setzen(app["yapaia_design"]["schema"])
    app["guide"].sprache = app["yapaia_sprache"]
    app.middlewares.insert(0, nur_mit_token)
    app.router.add_get(f"{API}/beschreibung", _beschreibung)
    app.router.add_get(f"{API}/live", _live)
    app.router.add_post(API + "/aktion/{name}", _aktion)
    app.router.add_post(f"{API}/partner", _partner)
    app.router.add_post(f"{API}/design", _design)
    app.router.add_post(f"{API}/sprache", _sprache)
