"""Add-on-Optionen (``/data/options.json``) mit vernünftigen Vorgaben."""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_LOGGER = logging.getLogger(__name__)

DATA_DIR = Path(os.environ.get("YAPAIA_DATA", "/data"))
APP_DIR = Path(os.environ.get("YAPAIA_APP", "/opt/yapaia"))
VERSION = os.environ.get("YAPAIA_VERSION", "dev")


AUFLOESUNG = re.compile(r"\d{2,4}x\d{2,4}")
NORMEN = ["PAL", "NTSC", "SECAM"]
KAMERAS_DATEI = "kameras.json"


@dataclass
class Kanal:
    """Ein Kamera-Eingang, so wie der Nutzer ihn benennt.

    `geraet` und `eingang` sind optional: ohne sie ordnet `quellen.zuordnen`
    selbst zu (siehe dort)."""

    nummer: int
    name: str
    geraet: str | None = None
    eingang: int | None = None
    # Einstellungen je Kanal (aus `kameras.json`); `None` = die Vorgabe der
    # Add-on-Optionen (`Options.norm` usw.) gilt.
    aufloesung: str | None = None
    bilder_pro_sekunde: int | None = None
    norm: str | None = None
    entflechten: bool | None = None


@dataclass
class Options:
    log_level: str = "info"
    # Ohne Grabber: ein erzeugtes Bild je Kanal, damit sich alles bis Home
    # Assistant prüfen lässt.
    testbild: bool = False
    # `auto` = das erste Aufnahmegerät, sonst z. B. `/dev/video0`.
    geraet: str = "auto"
    # Analoge Kameras in Europa senden PAL. Ein falscher Standard gibt ein
    # rollendes oder schwarz-weißes Bild.
    norm: str = "PAL"
    aufloesung: str = "720x576"
    bilder_pro_sekunde: int = 25
    # JPEG-Qualität wie bei ffmpeg: 2 = beste, 31 = kleinste.
    qualitaet: int = 5
    # Analoge Kameras senden Halbbilder. Ohne Entflechten zeigt jede Bewegung
    # Kammzacken -- beim Rückwärtsfahren also immer.
    entflechten: bool = True
    # So lange läuft die Aufnahme weiter, nachdem niemand mehr zusieht.
    nachlauf_s: int = 60
    # Die Aufnahme läuft immer -- das Bild der Rückfahrkamera ist dann sofort
    # da statt nach einer Sekunde.
    immer_an: bool = False
    install_integration: bool = True
    kanaele: list[Kanal] = field(default_factory=list)

    @property
    def breite_hoehe(self) -> tuple[int, int]:
        m = re.fullmatch(r"(\d{2,4})x(\d{2,4})", self.aufloesung.strip())
        return (int(m.group(1)), int(m.group(2))) if m else (720, 576)

    # ─── Werte je Kanal: die Einstellung des Kanals, sonst die Vorgabe ─────
    def norm_von(self, k: Kanal | None) -> str:
        return (k.norm if k and k.norm else None) or self.norm

    def fps_von(self, k: Kanal | None) -> int:
        return max(1, min(30, (k.bilder_pro_sekunde if k and k.bilder_pro_sekunde else None) or self.bilder_pro_sekunde))

    def entflechten_von(self, k: Kanal | None) -> bool:
        return k.entflechten if k is not None and k.entflechten is not None else self.entflechten

    def aufloesung_von(self, k: Kanal | None) -> str:
        text = (k.aufloesung if k and k.aufloesung else None) or self.aufloesung
        return text if AUFLOESUNG.fullmatch(text.strip()) else "720x576"

    def breite_hoehe_von(self, k: Kanal | None) -> tuple[int, int]:
        b, h = self.aufloesung_von(k).strip().split("x")
        return int(b), int(h)


STANDARD_KANAELE = [Kanal(1, "Rückfahrkamera"), Kanal(2, "Kamera 2"), Kanal(3, "Kamera 3"), Kanal(4, "Kamera 4")]


def _kanaele(raw: Any) -> list[Kanal]:
    if not isinstance(raw, list) or not raw:
        return [Kanal(k.nummer, k.name) for k in STANDARD_KANAELE]
    raus: list[Kanal] = []
    for i, k in enumerate(raw, start=1):
        if not isinstance(k, dict):
            continue
        name = str(k.get("name") or f"Kamera {i}").strip() or f"Kamera {i}"
        geraet = str(k.get("geraet") or "").strip() or None
        eingang = k.get("eingang")
        raus.append(
            Kanal(i, name, geraet, int(eingang) if isinstance(eingang, (int, float)) and eingang >= 0 else None)
        )
    return raus or [Kanal(k.nummer, k.name) for k in STANDARD_KANAELE]


def load_options(pfad: Path | None = None) -> Options:
    path = pfad or DATA_DIR / "options.json"
    opts = Options()
    try:
        raw = json.loads(path.read_text())
    except FileNotFoundError:
        _LOGGER.warning("%s fehlt, nehme die Vorgaben", path)
        raw = {}
    except ValueError as err:
        _LOGGER.error("%s nicht lesbar: %s", path, err)
        raw = {}
    for name in (
        "log_level", "testbild", "geraet", "norm", "aufloesung", "bilder_pro_sekunde",
        "qualitaet", "entflechten", "nachlauf_s", "immer_an", "install_integration",
    ):  # fmt: skip
        if name in raw and raw[name] is not None:
            try:
                setattr(opts, name, type(getattr(opts, name))(raw[name]))
            except (TypeError, ValueError):
                _LOGGER.warning("Ungültiger Wert für %s: %r", name, raw[name])
    opts.kanaele = _kanaele(raw.get("kanaele"))
    return opts


# ─── Einstellungen je Kanal (kameras.json) ───────────────────────────────
def _pfad(pfad: Path | None) -> Path:
    return pfad or DATA_DIR / KAMERAS_DATEI


def kameras_laden(opts: Options, pfad: Path | None = None) -> dict[str, dict[str, Any]]:
    """Die gespeicherten Überschreibungen auf `opts.kanaele` anwenden.

    Schlüssel ist die Kanalnummer. Was nicht gespeichert ist, bleibt wie in
    den Add-on-Optionen; Unbrauchbares wird übergangen. Gibt zurück, was
    gespeichert war (für `kameras_speichern`)."""
    try:
        raw = json.loads(_pfad(pfad).read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as err:
        _LOGGER.error("%s nicht lesbar: %s", _pfad(pfad), err)
        return {}
    if not isinstance(raw, dict):
        return {}
    gespeichert: dict[str, dict[str, Any]] = {}
    for k in opts.kanaele:
        e = raw.get(str(k.nummer))
        if not isinstance(e, dict):
            continue
        gespeichert[str(k.nummer)] = e
        name = str(e.get("name") or "").strip()
        if name:
            k.name = name
        if "quelle" in e:
            q = e["quelle"]
            if isinstance(q, dict) and isinstance(q.get("geraet"), str) and isinstance(q.get("eingang"), int):
                k.geraet, k.eingang = q["geraet"], max(0, q["eingang"])
            elif q is None:  # ausdrücklich „automatisch“
                k.geraet = k.eingang = None
        if isinstance(e.get("aufloesung"), str) and AUFLOESUNG.fullmatch(e["aufloesung"]):
            k.aufloesung = e["aufloesung"]
        fps = e.get("fps")
        if isinstance(fps, (int, float)) and not isinstance(fps, bool) and 1 <= fps <= 30:
            k.bilder_pro_sekunde = int(fps)
        if e.get("norm") in NORMEN:
            k.norm = e["norm"]
        if isinstance(e.get("entflechten"), bool):
            k.entflechten = e["entflechten"]
    return gespeichert


def kameras_speichern(daten: dict[str, dict[str, Any]], pfad: Path | None = None) -> None:
    """`daten` (Kanalnummer → nur die geänderten Einstellungen) nach `kameras.json`."""
    ziel = _pfad(pfad)
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        tmp = ziel.with_suffix(".tmp")
        tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1))
        tmp.replace(ziel)
    except OSError as err:
        _LOGGER.error("%s nicht speicherbar: %s", ziel, err)
