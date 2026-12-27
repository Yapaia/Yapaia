"""Werte aus Home Assistant, die andere Yapaia-Module dort veröffentlichen.

Go: Land (aus den Ländergrenzen, wie für die SIM-Umschaltung des Routers),
Tempolimit aus der Karte und das Tempolimit fürs Fahrzeug (Gewicht/Profil).
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.request

ENTITAETEN = {
    "land": ("sensor.yapaia_go_land", "land_code"),
    "karte_kmh": ("sensor.yapaia_go_tempolimit", None),
    "karte_fahrzeug_kmh": ("sensor.yapaia_go_tempolimit_fahrzeug", None),
}


class HADaten:
    def __init__(self, intervall: float = 5.0) -> None:
        self.token = os.environ.get("SUPERVISOR_TOKEN")
        self.werte: dict = {"land": None, "karte_kmh": None, "karte_fahrzeug_kmh": None}
        self.intervall = intervall
        if self.token:
            threading.Thread(target=self._abfragen, daemon=True).start()

    def _zustand(self, entitaet: str) -> dict | None:
        req = urllib.request.Request(f"http://supervisor/core/api/states/{entitaet}",
                                     headers={"Authorization": f"Bearer {self.token}"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read())

    def _abfragen(self) -> None:
        while True:
            for name, (entitaet, attribut) in ENTITAETEN.items():
                try:
                    z = self._zustand(entitaet) or {}
                    roh = z.get("attributes", {}).get(attribut) if attribut else z.get("state")
                    if attribut is None:
                        try:
                            roh = int(float(roh))
                        except (TypeError, ValueError):
                            roh = None
                    self.werte[name] = roh or None
                except Exception:
                    pass
            time.sleep(self.intervall)
