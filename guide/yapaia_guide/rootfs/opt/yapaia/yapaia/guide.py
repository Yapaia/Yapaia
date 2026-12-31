"""Der Kern von Yapaia Guide: Bild holen, erkennen, zusammenführen, zeichnen.

Läuft in einem eigenen Faden. Gerechnet wird nur, wenn es gebraucht wird:
jemand schaut zu (Kamera-Entität, Web-Seite) ODER es wird gefahren und eine
Erkennung ist eingeschaltet. Sonst ruht der Faden (spart CPU auf dem Mini-PC).
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any

import cv2
import numpy as np

from . import bild
from .config import Options
from .go import GoLive
from .hadaten import HADaten
from .kalibrierung import Kalibrierung
from .kamera import Kamera
from .schilder import Schilderkennung, schild_sprite
from .spur import Spurerkennung
from .tempo import TempoZusammen
from .texte import text

_LOGGER = logging.getLogger(__name__)


def spur_einrechnen(lage: bild.Lage, erk: Spurerkennung, sl) -> None:
    """Eigene Spur und seitlicher Abstand zur Zielspur aus der Spurerkennung –
    die Reihe >>>> wird beim Hinüberfahren kürzer."""
    if not lage.spuren:
        return
    idx = erk.spurnummer(lage.spuren, zielspur_da=lage.zielspur_ab_m < 20)
    lage.aktuelle_spur = idx
    empfohlen = [i for i, s in enumerate(lage.spuren) if s["empfohlen"]]
    if idx is None or not empfohlen or lage.spurwechsel_m == 0.0:
        return
    ziel = min(empfohlen, key=lambda i: abs(i - idx))
    lage.spurwechsel_m = (ziel - idx) * sl.breite_m - sl.versatz_m
    if ziel == idx and abs(sl.versatz_m) < 0.8:
        lage.spurwechsel_m = 0.0


class Guide:
    def __init__(self, opts: Options) -> None:
        self.opts = opts
        b, h = opts.groesse
        self.kam = bild.Kamera(breite=b, hoehe=h, fov_h_grad=opts.kamera_bildwinkel_grad,
                               hoehe_m=opts.kamera_hoehe_m, neigung_grad=opts.kamera_neigung_grad,
                               versatz_x_m=opts.kamera_versatz_m)
        self.kamera = Kamera()
        self.ha = HADaten()
        self.tempo = TempoZusammen(opts.kamera_tempolimit_m)
        self.spur = Spurerkennung(self.kam)
        self.kal = Kalibrierung(self.kam, hoehe_auto=opts.kamera_hoehe_auto) if opts.kalibrierung else None
        self._kal_gespeichert = time.monotonic()
        if self.kal is not None:
            self._kalibrierung_laden()
        self.schilder = Schilderkennung()
        self.schilder_an = opts.schildererkennung
        self.spur_an = opts.spurerkennung
        self.go: GoLive | None = None
        self.demo = bild.DemoFahrt() if opts.demo else None
        self.sprache: str | None = None
        self.quelle_text: str | None = None
        # Ausgabe
        self.jpeg = b""
        self.jpeg_zeit = 0.0
        self.bedingung = threading.Condition()
        self.zuschauer = 0
        self.standbild_bis = 0.0           # Standbild angefragt: kurz rechnen
        self.render_ms = 0.0
        self._bildzeiten: list[tuple[float, float]] = []
        # Zustand fürs Protokoll
        self.werte: dict[str, Any] = {}
        self._abos: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        self._halt = threading.Event()
        self._faden = threading.Thread(target=self._schleife, daemon=True)

    # --- gelernte Kalibrierung über Neustarts merken -----------------------
    def _kalibrierung_laden(self) -> None:
        """Zuletzt gelernte Neigung/Drehung als Startwert – sonst braucht die
        Selbstkalibrierung nach jedem Start Minuten (Testfahrt: ~2 min)."""
        import json
        from .config import DATA_DIR
        try:
            d = json.loads((DATA_DIR / "kalibrierung.json").read_text())
        except (OSError, ValueError):
            return
        if abs(d.get("einbau_neigung", self.opts.kamera_neigung_grad) - self.opts.kamera_neigung_grad) > 0.01:
            return                                      # Einbau-Option geändert: neu lernen
        self.kam.neigung_grad = float(d.get("neigung_grad", self.kam.neigung_grad))
        self.kam.gier_grad = float(d.get("gier_grad", 0.0))
        self.spur.modell_neu()
        _LOGGER.info("Kalibrierung geladen: Neigung %.1f°, Drehung %.1f°", self.kam.neigung_grad, self.kam.gier_grad)

    def _kalibrierung_speichern(self) -> None:
        import json
        from .config import DATA_DIR
        try:
            (DATA_DIR / "kalibrierung.json").write_text(json.dumps({
                "neigung_grad": round(self.kam.neigung_grad, 2), "gier_grad": round(self.kam.gier_grad, 2),
                "einbau_neigung": self.opts.kamera_neigung_grad}))
        except OSError:
            pass

    # --- Verbindung zu anderen Modulen ------------------------------------
    def partner(self, liste: list[dict]) -> None:
        """Partnerliste der Integration (§8): Go für die Navigation, Vision fürs Bild."""
        # nach Fähigkeiten, nie nach Modulnamen (Protokoll §8)
        go = next((p for p in liste if "navigation" in p.get("faehigkeiten", []) and p.get("url")), None)
        if go and (self.go is None or self.go.url != go["url"].rstrip("/")):
            self.go = GoLive(go["url"].rstrip("/"))
            _LOGGER.info("Navigation von %s", go.get("name"))
        self._kamera_waehlen(liste)

    def _kamera_waehlen(self, liste: list[dict]) -> None:
        k = self.opts.kamera.strip()
        if k == "auto" or k.startswith("vision"):
            nummer = int(k.split(":", 1)[1]) if ":" in k else 1
            partner = next((p for p in liste if "kamera" in p.get("faehigkeiten", []) and p.get("url")), None)
            if partner:
                threading.Thread(target=self._kamera_vom_partner, args=(partner, nummer), daemon=True).start()
            return
        self.kamera.setzen(k)
        self.quelle_text = k

    def _kamera_vom_partner(self, partner: dict, nummer: int) -> None:
        """Den Strom der n-ten Kamera aus der Beschreibung des Partners nehmen
        (Protokoll §5, `plattform: camera`, Pfad `stream`)."""
        import json
        import urllib.request
        url, token = partner["url"].rstrip("/"), partner.get("token")
        try:
            req = urllib.request.Request(f"{url}/yapaia/v1/beschreibung",
                                         headers={"Authorization": f"Bearer {token}"} if token else {})
            with urllib.request.urlopen(req, timeout=10) as r:
                kameras = [e for e in json.loads(r.read()).get("entitaeten", [])
                           if e.get("plattform") == "camera" and e.get("stream")]
        except Exception as err:
            _LOGGER.warning("Kamera von %s nicht lesbar: %s", partner.get("name"), err)
            return
        if not kameras:
            return
        e = kameras[min(nummer, len(kameras)) - 1]
        self.kamera.setzen(url + e["stream"], token)
        name = e.get("name", {})
        self.quelle_text = f"{partner.get('name')}: {name.get(self.sprache or 'de') or name.get('en') or e['schluessel']}"


    # --- Steuerung ----------------------------------------------------------
    def starten(self) -> None:
        if self.opts.kamera not in ("auto",) and not self.opts.kamera.startswith("vision"):
            self._kamera_waehlen([])
        self._faden.start()

    def stoppen(self) -> None:
        self._halt.set()
        self.kamera.anhalten()

    def schildererkennung(self, an: bool) -> None:
        self.schilder_an = bool(an)
        if not an:
            self.tempo.schild_loeschen()
            self.schilder.aktuell = None
        self._melden(sofort=True)

    def spurerkennung(self, an: bool) -> None:
        self.spur_an = bool(an)
        self._melden(sofort=True)

    def abonnieren(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=4)
        self._abos.append((asyncio.get_running_loop(), q))
        return q

    def abmelden(self, q: asyncio.Queue) -> None:
        self._abos = [(lo, qq) for lo, qq in self._abos if qq is not q]

    # --- Bildausgabe ----------------------------------------------------------
    @property
    def render_ms_max(self) -> float:
        """Längste Bildzeit der letzten Minute."""
        return max((m for _, m in self._bildzeiten), default=0.0)

    def zuschauen(self, ja: bool) -> None:
        with self.bedingung:
            self.zuschauer += 1 if ja else -1

    def standbild(self, timeout: float = 3.0) -> bytes:
        """Ein aktuelles Standbild – rechnet dafür kurz, auch wenn Guide ruht."""
        if time.monotonic() - self.jpeg_zeit < 1.5 and self.jpeg:
            return self.jpeg
        alt = self.jpeg
        self.standbild_bis = time.monotonic() + timeout
        with self.bedingung:
            self.bedingung.wait_for(lambda: self.jpeg is not alt and self.jpeg, timeout=timeout)
            return self.jpeg

    def warte_bild(self, letztes: bytes | None, timeout: float = 5.0) -> bytes:
        with self.bedingung:
            self.bedingung.wait_for(lambda: self.jpeg is not letztes and self.jpeg, timeout=timeout)
            return self.jpeg

    # --- die Schleife ---------------------------------------------------------
    def _tempo_ms(self) -> float:
        if self.demo:
            return self.demo.tempo
        fix = self.go.fix if self.go else None
        return float((fix or {}).get("speed") or 0.0)

    def _schleife(self) -> None:
        takt = 1.0 / self.opts.bilder_pro_sekunde
        letzte = time.monotonic()
        nr = 0
        while not self._halt.is_set():
            t0 = time.monotonic()
            dt, letzte = t0 - letzte, t0
            v = self._tempo_ms()
            karte = self.ha.werte.get("karte_kmh")
            self.tempo.fahren(v * dt, karte)
            gefahren = v > 1.5
            gebraucht = (self.zuschauer > 0 or t0 < self.standbild_bis
                         or (gefahren and (self.schilder_an or self.spur_an)) or self.demo)
            if not gebraucht:
                self._melden()
                self._halt.wait(0.5)
                continue
            try:
                self._ein_bild(nr)
            except Exception:
                _LOGGER.exception("Fehler beim Bild")
                self._halt.wait(1)
            nr += 1
            self.render_ms = (time.monotonic() - t0) * 1000
            # Diagnose: lange Bilder merken (Hänger auf der Anzeige finden)
            self._bildzeiten = [(z, m) for z, m in self._bildzeiten if t0 - z < 60] + [(t0, self.render_ms)]
            if self.render_ms > 300:
                _LOGGER.warning("Bild dauerte %.0f ms", self.render_ms)
            self._melden()
            if not self.demo and self.kamera.lebt:
                # auf das nächste Kamerabild warten statt auf einen festen Takt:
                # jedes neue Bild wird sofort verarbeitet (weniger Verzögerung)
                self.kamera.neues_bild(timeout=takt * 2)
            else:
                self._halt.wait(max(0.0, takt - (time.monotonic() - t0)))

    def _ein_bild(self, nr: int) -> None:
        kam = self.kam
        land = self.ha.werte.get("land") or "DE"
        # Lage (Navigation)
        if self.demo:
            g = ((time.monotonic() - self.demo.start) * self.demo.tempo) % self.demo.ZYKLUS
            lage = self.demo.lage(g)
        else:
            if self.go:
                self.go.land = land
            lage = self.go.lage(bild.Lage) if self.go else None
        # Bild
        roh = None if self.demo else self.kamera.holen()
        if self.demo:
            frame = self.demo.hintergrund(kam, g)
        elif roh is not None and self.kamera.lebt:
            frame = roh if roh.shape[1] == kam.breite and roh.shape[0] == kam.hoehe \
                else cv2.resize(roh, (kam.breite, kam.hoehe))
            frame = frame.copy()
        elif lage is not None:
            frame = bild.hintergrund_pfad(kam, lage)
        else:
            frame = np.full((kam.hoehe, kam.breite, 3), 24, np.uint8)
        echtes_bild = self.demo is not None or (roh is not None and self.kamera.lebt)
        # Erkennungen auf dem rohen Bild (vor dem Zeichnen)
        if echtes_bild and self.schilder_an and nr % 2 == 0:
            neu = self.schilder.erkenne(frame)
            if neu:
                self.tempo.schild(neu.wert, self.ha.werte.get("karte_kmh"))
                _LOGGER.info("Schild erkannt: %s km/h", neu.wert)
        self._spurlage = None
        # Selbstkalibrierung (nicht in der Demo: dort ist das Modell exakt)
        # unter ~5 km/h nicht kalibrieren: im Stand gibt es keinen Fluchtpunkt der
        # Straße, nur Störkanten (Testfahrt: Neigung kippte im Stand auf 3°)
        if self.kal is not None and roh is not None and self.kamera.lebt and nr % 3 == 0 and self._tempo_ms() > 1.4:
            vorher = self.spur.vorher
            if self.kal.aktualisieren(frame, vorher.roh_breite_m if vorher else None):
                self.spur.modell_neu()
            if time.monotonic() - self._kal_gespeichert > 60 and self.kal.punkt is not None:
                self._kal_gespeichert = time.monotonic()
                self._kalibrierung_speichern()
            self.spur.sicht_z = self.kal.sicht_z
        if echtes_bild and self.spur_an:
            self._spurlage = self.spur.erkenne(frame)
            if lage is not None:
                spur_einrechnen(lage, self.spur, self._spurlage)
        self._lage = lage
        if lage is not None:
            frame = bild.rendere(frame, kam, lage)
        tl = self.tempo.ergebnis(self.ha.werte.get("karte_kmh"), self.ha.werte.get("karte_fahrzeug_kmh"))
        self._tempolimit = tl
        if tl.fahrzeug:
            sp = bild.zwischengespeichert(("tempo", tl.fahrzeug), lambda: bild.vorbereiten(schild_sprite(tl.fahrzeug, 96)))
            bild.einblenden(frame, sp, 16, 16)
        # JPEG nur, wenn es jemand sieht (oder alle 2 s fürs Standbild)
        if self.zuschauer > 0 or time.monotonic() - self.jpeg_zeit > 2:
            aus = self.opts.ausgabe_groesse
            if aus != (kam.breite, kam.hoehe):
                frame = cv2.resize(frame, aus, interpolation=cv2.INTER_AREA)
            ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, self.opts.qualitaet])
            if ok:
                with self.bedingung:
                    self.jpeg, self.jpeg_zeit = jpg.tobytes(), time.monotonic()
                    self.bedingung.notify_all()

    # --- Zustand fürs Protokoll ---------------------------------------------
    def zustand(self) -> dict[str, Any]:
        demo = self.demo is not None
        tl = getattr(self, "_tempolimit", None)
        lage = getattr(self, "_lage", None) if not demo else None
        sl = getattr(self, "_spurlage", None) if not demo else None
        w: dict[str, Any] = {
            "schildererkennung": self.schilder_an,
            "spurerkennung": self.spur_an,
            "bild_live": bool(self.jpeg) and time.monotonic() - self.jpeg_zeit < 5,
            "kamera": self.quelle_text,
            "kamera_neigung_grad": round(self.kam.neigung_grad, 1),
            "kamera_gier_grad": round(self.kam.gier_grad, 1),
            "kamera_hoehe_m": round(self.kam.hoehe_m, 2),
            "kamera_sicht_ab_m": round(self.kal.sicht_z, 1) if self.kal and self.kal.sicht_z else None,
            "meldung": text(self.sprache, "demo") if demo else (
                text(self.sprache, "keine_kamera") if not self.quelle_text else (
                    text(self.sprache, "kein_go") if self.go is None else None)),
        }
        if tl is None or demo:
            karte = self.ha.werte.get("karte_kmh")
            tl = self.tempo.ergebnis(karte, self.ha.werte.get("karte_fahrzeug_kmh")) if not demo else None
        w.update({
            "tempolimit": tl.wert if tl else None,
            "tempolimit_fahrzeug": tl.fahrzeug if tl else None,
            "tempolimit_quelle": tl.quelle if tl else None,
            "tempolimit_karte": tl.karte if tl else None,
            "tempolimit_karte_fahrzeug": tl.karte_fahrzeug if tl else None,
            "tempolimit_abweichung": tl.abweichung if tl else None,
            "tempolimit_kamera": tl.kamera if tl and self.schilder_an else None,
        })
        if lage is not None and lage.tafel:
            ziel, _, rest = lage.tafel.partition("  (")
            w.update({
                "wegweiser": ziel, "wegweiser_ausfahrt": rest.rstrip(")") or None,
                "wegweiser_richtung": lage.richtung, "wegweiser_klasse": lage.tafel_klasse,
                "wegweiser_land": lage.land,
                "wegweiser_entfernung_m": int(round(lage.manoever_s / 50) * 50),
                "wegweiser_spur_empfohlen": [i + 1 for i, s in enumerate(lage.spuren) if s["empfohlen"]],
                "wegweiser_spuren": len(lage.spuren),
            })
        else:
            w.update({k: None for k in ("wegweiser", "wegweiser_ausfahrt", "wegweiser_richtung", "wegweiser_klasse",
                                        "wegweiser_land", "wegweiser_entfernung_m", "wegweiser_spur_empfohlen",
                                        "wegweiser_spuren")})
        if sl is not None and self.spur_an and sl.sicher:
            w.update({"spur": (self.spur.spur_index + 1) if self.spur.spur_index is not None else None,
                      "spur_versatz_m": round(sl.versatz_m, 2), "spur_breite_m": round(sl.breite_m, 2),
                      "spur_links": sl.links_art, "spur_rechts": sl.rechts_art})
        else:
            w.update({"spur": None, "spur_versatz_m": None, "spur_breite_m": None,
                      "spur_links": None, "spur_rechts": None})
        return w

    def _melden(self, sofort: bool = False) -> None:
        jetzt = time.monotonic()
        if not sofort and jetzt - getattr(self, "_gemeldet", 0) < 1.0:   # höchstens 1×/s (§6)
            return
        self._gemeldet = jetzt
        neu = self.zustand()
        if neu == self.werte:
            return
        self.werte = neu
        for loop, q in list(self._abos):
            try:
                loop.call_soon_threadsafe(lambda q=q: q.full() or q.put_nowait(True))
            except RuntimeError:
                pass
