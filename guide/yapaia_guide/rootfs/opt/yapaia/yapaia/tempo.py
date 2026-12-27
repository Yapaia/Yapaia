"""Tempolimit zusammenführen: Kamera (Schild) + Karte (Go) + Fahrzeug.

Regeln:
  * Ein erkanntes Schild gilt, bis `gilt_m` gefahren sind, ODER bis die Karte
    nach dem Schild (mehr als 150 m später) einen neuen Wert meldet – dann
    beginnt dort ein neuer Abschnitt, und die Karte weiß es besser.
  * Sonst gilt die Karte.
  * Für das Fahrzeug gilt zusätzlich das Minimum mit Gos Fahrzeug-Tempolimit
    (z. B. 80 km/h über 3,5 t auf der Autobahn).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Tempolimit:
    wert: int | None             # zusammengefasst (Straße)
    fahrzeug: int | None         # was für dieses Fahrzeug gilt
    quelle: str | None           # "kamera" | "karte" | None
    kamera: int | None
    karte: int | None
    karte_fahrzeug: int | None
    abweichung: bool             # Schild und Karte sagen Verschiedenes


class TempoZusammen:
    def __init__(self, gilt_m: float = 2000.0) -> None:
        self.gilt_m = gilt_m
        self.kamera: int | None = None
        self.weg_seit_schild = 0.0
        self.karte_bei_schild: int | None = None
        self.karte_vorher: int | None = None
        self.weg_seit_kartenwechsel = 0.0

    def schild(self, wert: int, karte: int | None) -> None:
        self.kamera, self.weg_seit_schild, self.karte_bei_schild = wert, 0.0, karte

    def schild_loeschen(self) -> None:
        self.kamera = None

    def fahren(self, meter: float, karte: int | None) -> None:
        """Pro Bild: gefahrene Meter seit dem letzten Aufruf und aktueller Kartenwert."""
        self.weg_seit_schild += meter
        if karte != self.karte_vorher:
            self.karte_vorher = karte
            if self.kamera is not None and self.weg_seit_schild > 150 and karte != self.karte_bei_schild:
                self.kamera = None               # neuer Abschnitt laut Karte
        if self.kamera is not None and self.weg_seit_schild > self.gilt_m:
            self.kamera = None

    def ergebnis(self, karte: int | None, karte_fahrzeug: int | None) -> Tempolimit:
        wert = self.kamera if self.kamera is not None else karte
        quelle = "kamera" if self.kamera is not None else ("karte" if karte is not None else None)
        kandidaten = [v for v in (wert, karte_fahrzeug) if v is not None]
        return Tempolimit(
            wert=wert,
            fahrzeug=min(kandidaten) if kandidaten else None,
            quelle=quelle,
            kamera=self.kamera,
            karte=karte,
            karte_fahrzeug=karte_fahrzeug,
            abweichung=self.kamera is not None and karte is not None and self.kamera != karte,
        )
