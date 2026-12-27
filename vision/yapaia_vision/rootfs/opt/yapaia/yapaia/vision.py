"""Alle Kanäle, ihre Geräte und der Zustand für Home Assistant."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from . import quellen
from .aufnahme import Erfassung
from .config import AUFLOESUNG, NORMEN, Kanal, Options, kameras_laden, kameras_speichern
from .quellen import Geraet, Quelle
from .texte import Meldung, t, uebersetzen

_LOGGER = logging.getLogger(__name__)


class Vision:
    def __init__(
        self,
        opts: Options,
        gefunden: list[Geraet] | None = None,
        hinweise: list[str] | None = None,
        firmware_fehlt: bool = False,
        kameras_datei: Path | None = None,
    ) -> None:
        self.opts = opts
        # Einstellungen je Kanal aus `kameras.json` (nur mit Pfad, damit
        # Tests nichts vom Gerät lesen oder schreiben).
        self._kameras_datei = kameras_datei
        self.gespeichert: dict[str, dict[str, Any]] = kameras_laden(opts, kameras_datei) if kameras_datei else {}
        self.gefunden = quellen.geraete() if gefunden is None else gefunden
        # Hinweise von vorher (Somagic: Firmware fehlt …) zuerst -- sie
        # erklären, warum danach „kein Grabber gefunden“ folgt.
        self.firmware_fehlt = firmware_fehlt
        self._vorab_hinweise = list(hinweise or [])
        self._abos: set[asyncio.Queue[None]] = set()
        self.zuordnung: dict[int, Quelle] = {}
        self.hinweise: list[str] = []
        self.erfassungen: dict[str, Erfassung] = {}
        self._aufbauen()
        for h in self.hinweise:
            _LOGGER.warning("%s", h)
        for g in self.gefunden:
            _LOGGER.info("Grabber: %s, Eingänge: %s", g.beschreibung, ", ".join(g.eingaenge))
        for k in opts.kanaele:
            q = self.zuordnung.get(k.nummer)
            _LOGGER.info("Kanal %d „%s“ → %s", k.nummer, k.name, f"{q.geraet} Eingang {q.eingang + 1}" if q else "—")

    def _aufbauen(self) -> None:
        """Kanäle den Geräten zuordnen und je Gerät eine Aufnahme anlegen."""
        self.zuordnung, eigene = quellen.zuordnen(self.opts, self.gefunden)
        self.hinweise = [*self._vorab_hinweise, *eigene]
        nach_pfad = {g.pfad: g for g in self.gefunden}
        gruppen: dict[str, list[tuple[Kanal, Quelle]]] = {}
        for k in self.opts.kanaele:
            q = self.zuordnung.get(k.nummer)
            if q is not None:
                gruppen.setdefault(q.geraet, []).append((k, q))
        self.erfassungen = {
            pfad: Erfassung(self.opts, pfad, liste, nach_pfad.get(pfad), self._melden) for pfad, liste in gruppen.items()
        }

    # ─── Kanäle ────────────────────────────────────────────────────────────
    def kanal(self, wert: Any) -> Kanal | None:
        """Ein Kanal nach Nummer („1“) oder Name („Rückfahrkamera“)."""
        text = str(wert or "").strip()
        for k in self.opts.kanaele:
            if text == str(k.nummer) or text.casefold() == k.name.casefold():
                return k
        return None

    def erfassung(self, nummer: int) -> Erfassung | None:
        q = self.zuordnung.get(nummer)
        return self.erfassungen.get(q.geraet) if q else None

    @property
    def umschaltbar(self) -> list[Kanal]:
        """Kanäle, die sich ein Gerät mit anderen teilen -- nur sie brauchen eine Wahl."""
        raus: list[Kanal] = []
        for e in self.erfassungen.values():
            if len(e.kanaele) > 1:
                raus.extend(k for k, _ in e.kanaele.values())
        return raus

    def waehlen(self, wert: Any) -> Kanal:
        k = self.kanal(wert)
        if k is None:
            raise ValueError(Meldung("kanal_unbekannt", wert=wert))
        e = self.erfassung(k.nummer)
        if e is None:
            raise ValueError(Meldung("kanal_ohne_geraet", name=k.name))
        e.waehlen(k.nummer)
        return k

    # ─── Einstellungen je Kanal ────────────────────────────────────────────
    def geraet_von(self, nummer: int) -> Geraet | None:
        q = self.zuordnung.get(nummer)
        return next((g for g in self.gefunden if q and g.pfad == q.geraet), None)

    def hat_normen(self, nummer: int) -> bool:
        g = self.geraet_von(nummer)
        return g is not None and g.normen

    def quell_optionen(self, sprache: Any = None) -> dict[str, Quelle | None]:
        """Anzeige → Quelle („automatisch“ = `None`)."""
        return {t(sprache, "automatisch"): None, **quellen.quell_optionen(self.gefunden)}

    def quell_anzeige_von(self, quelle: Quelle) -> str:
        """Die Anzeige („Gerät · Eingang“) einer Quelle."""
        return next((n for n, q in quellen.quell_optionen(self.gefunden).items() if q == quelle), "")

    def quell_anzeige(self, k: Kanal, sprache: Any = None) -> str:
        if not k.geraet:
            return t(sprache, "automatisch")
        eingang = k.eingang or 0
        for name, q in quellen.quell_optionen(self.gefunden).items():
            if q.geraet == k.geraet and q.eingang == eingang:
                return name
        return f"{k.geraet} · {eingang + 1}"

    def aufloesungen(self, k: Kanal) -> list[str]:
        """Die wählbaren Auflösungen; die eingestellte ist immer dabei."""
        liste = quellen.aufloesungen(self.geraet_von(k.nummer), self.opts.norm_von(k))
        aktuell = self.opts.aufloesung_von(k)
        return liste if aktuell in liste else [*liste, aktuell]

    async def einstellen(self, nummer: Any, feld: str, wert: Any) -> Kanal:
        """Eine Einstellung eines Kanals ändern, speichern und anwenden."""
        k = self.kanal(nummer) if str(nummer).isdigit() else None
        if k is None:
            raise ValueError(Meldung("kanal_unbekannt", wert=nummer))
        fehler = ValueError(Meldung("wert_ungueltig", feld=feld, wert=wert))
        eintrag: dict[str, Any] = self.gespeichert.setdefault(str(k.nummer), {})
        neu_zuordnen = False
        if feld == "name":
            name = str(wert or "").strip()
            if not name:
                raise fehler
            k.name = eintrag["name"] = name
        elif feld == "quelle":
            if isinstance(wert, str) and wert.casefold() in ("automatisch", "automatic", "auto"):
                q = None
            else:
                optionen = self.quell_optionen()
                if not isinstance(wert, str) or wert not in optionen or optionen[wert] is None:
                    raise fehler
                q = optionen[wert]
            k.geraet, k.eingang = (q.geraet, q.eingang) if q else (None, None)
            eintrag["quelle"] = {"geraet": q.geraet, "eingang": q.eingang} if q else None
            neu_zuordnen = True
        elif feld == "aufloesung":
            if not isinstance(wert, str) or not AUFLOESUNG.fullmatch(wert.strip()):
                raise fehler
            k.aufloesung = eintrag["aufloesung"] = wert.strip()
        elif feld == "fps":
            if isinstance(wert, bool) or not isinstance(wert, (int, float)) or not 1 <= wert <= 30:
                raise fehler
            k.bilder_pro_sekunde = eintrag["fps"] = int(round(wert))
        elif feld in ("norm", "entflechten"):
            if not self.hat_normen(k.nummer):
                raise ValueError(Meldung("ohne_normen", name=k.name))
            if feld == "norm":
                if wert not in NORMEN:
                    raise fehler
                k.norm = eintrag["norm"] = wert
            else:
                if not isinstance(wert, bool):
                    raise fehler
                k.entflechten = eintrag["entflechten"] = wert
        else:
            raise fehler
        if self._kameras_datei:
            kameras_speichern(self.gespeichert, self._kameras_datei)
        if neu_zuordnen:
            alt = dict(self.zuordnung)
            neu, _ = quellen.zuordnen(self.opts, self.gefunden)
            if neu != alt:
                await self.stoppen()
                self._aufbauen()
                if self.opts.immer_an:
                    for e in self.erfassungen.values():
                        e.starten()
        elif feld != "name":
            e = self.erfassung(k.nummer)
            if e is not None:
                e.neu_starten(k.nummer)
        self._melden()
        return k

    async def stoppen(self) -> None:
        for e in self.erfassungen.values():
            await e.stoppen()

    # ─── Zustand ───────────────────────────────────────────────────────────
    def geraet_text(self) -> str:
        if self.opts.testbild:
            return "Testbild"
        if not self.gefunden:
            return "kein Grabber gefunden"
        return "; ".join(g.beschreibung for g in self.gefunden)

    def gewaehlt(self) -> str | None:
        """Der gewählte Kanal des ersten Geräts mit mehreren Kanälen."""
        for e in self.erfassungen.values():
            if len(e.kanaele) > 1:
                return e.kanaele[e.gewaehlt][0].name
        return None

    def status(self, sprache: Any = None) -> dict[str, Any]:
        """`sprache`: App oder "de"/"en"; übersetzt die Meldungen."""
        kanaele = []
        for k in self.opts.kanaele:
            q = self.zuordnung.get(k.nummer)
            e = self.erfassung(k.nummer)
            kanaele.append(
                {
                    "nummer": k.nummer,
                    "name": k.name,
                    "geraet": q.geraet if q else None,
                    "eingang": q.eingang + 1 if q else None,
                    "aufloesung": self.opts.aufloesung_von(k),
                    "fps": self.opts.fps_von(k),
                    "norm": self.opts.norm_von(k) if self.hat_normen(k.nummer) else None,
                    "entflechten": self.opts.entflechten_von(k) if self.hat_normen(k.nummer) else None,
                    "gewaehlt": bool(e and e.gewaehlt == k.nummer),
                    "live": bool(e and e.gewaehlt == k.nummer and e.laeuft),
                    "zuschauer": e.zuschauer(k.nummer) if e else 0,
                    "fehler": uebersetzen(e.fehler, sprache) if e else None,
                }
            )
        return {
            "geraet": self.geraet_text(),
            "geraete": [
                {
                    "pfad": g.pfad, "treiber": g.treiber, "karte": g.karte, "eingaenge": g.eingaenge,
                    "normen": g.normen, "aufloesungen": quellen.aufloesungen(g, self.opts.norm),
                }  # fmt: skip
                for g in self.gefunden
            ],
            "testbild": self.opts.testbild,
            "firmware_fehlt": self.firmware_fehlt,
            "gewaehlt": self.gewaehlt(),
            "aufnahme": any(e.laeuft for e in self.erfassungen.values()),
            "hinweise": [uebersetzen(h, sprache) for h in self.hinweise],
            "kanaele": kanaele,
        }

    # ─── Änderungen melden ─────────────────────────────────────────────────
    def abonnieren(self) -> asyncio.Queue[None]:
        q: asyncio.Queue[None] = asyncio.Queue(maxsize=1)
        self._abos.add(q)
        return q

    def abmelden(self, q: asyncio.Queue[None]) -> None:
        self._abos.discard(q)

    def _melden(self) -> None:
        for q in self._abos:
            if not q.full():
                q.put_nowait(None)
