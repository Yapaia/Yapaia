"""Add-on-Optionen (``/data/options.json``) mit vernünftigen Vorgaben."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, fields
from pathlib import Path

_LOGGER = logging.getLogger(__name__)

DATA_DIR = Path(os.environ.get("YAPAIA_DATA", "/data"))
APP_DIR = Path(os.environ.get("YAPAIA_APP", "/opt/yapaia"))
VERSION = os.environ.get("YAPAIA_VERSION", "dev")


@dataclass
class Options:
    # Bildquelle: "auto" = erste Kamera von Yapaia Vision (Partner), "vision:<n>"
    # = Kamera n von Vision, eine MJPEG-URL oder ein Gerät wie /dev/video0.
    kamera: str = "auto"
    aufloesung: str = "1280x720"
    # Größe des Bilds, das ans Display geht ("wie_erkennung" = wie `aufloesung`).
    # Kleiner spart Rechenzeit beim JPEG und Daten zum Display; erkannt wird
    # immer in `aufloesung`.
    ausgabe_aufloesung: str = "wie_erkennung"
    bilder_pro_sekunde: int = 15
    qualitaet: int = 80
    # Kameramodell (Einbau hinter der Windschutzscheibe)
    kamera_hoehe_m: float = 2.0
    kamera_neigung_grad: float = 15.0
    kamera_bildwinkel_grad: float = 60.0
    kamera_versatz_m: float = 0.0
    # Neigung und Drehung laufend aus dem Fluchtpunkt der Fahrbahn bestimmen
    # (kalibrierung.py); die eingestellte Neigung ist dann nur der Startwert.
    kalibrierung: bool = True
    # Kamerahöhe aus der Spurbreite schätzen (experimentell, unsicher bei wenig Linien)
    kamera_hoehe_auto: bool = False
    schildererkennung: bool = True
    spurerkennung: bool = True
    # So lange gilt ein erkanntes Tempolimit, wenn kein neues Schild kommt
    kamera_tempolimit_m: int = 2000
    # Demo-Fahrt statt Go (zum Ausprobieren ohne Fahrt); Sensoren melden dann nichts
    demo: bool = False
    install_integration: bool = True
    log_level: str = "info"

    @staticmethod
    def _groesse(text: str) -> tuple[int, int] | None:
        try:
            b, h = (int(x) for x in text.lower().split("x"))
            return b, h
        except ValueError:
            return None

    @property
    def groesse(self) -> tuple[int, int]:
        return self._groesse(self.aufloesung) or (1280, 720)

    @property
    def ausgabe_groesse(self) -> tuple[int, int]:
        """Größe fürs Display; nie größer als die Erkennung."""
        g = self._groesse(self.ausgabe_aufloesung) or self.groesse
        return (min(g[0], self.groesse[0]), min(g[1], self.groesse[1]))


def load_options(pfad: Path | None = None) -> Options:
    pfad = pfad or DATA_DIR / "options.json"
    daten = {}
    try:
        daten = json.loads(pfad.read_text())
    except (OSError, ValueError) as err:
        _LOGGER.warning("Keine Optionen gelesen (%s) – nehme Vorgaben", err)
    bekannt = {f.name for f in fields(Options)}
    opts = Options(**{k: v for k, v in daten.items() if k in bekannt})
    opts.bilder_pro_sekunde = max(1, min(30, int(opts.bilder_pro_sekunde)))
    opts.qualitaet = max(30, min(95, int(opts.qualitaet)))
    return opts
