"""Navigationsdaten aus Yapaia Go für den Guide-Prototyp.

Zwei Betriebsarten:
  GoFahrt  – Go berechnet eine echte Route (POST /api/v1/routes, aktiviert
             nichts in Go); Guide fährt sie selbst ab (Tempo aus Gos Planung).
  GoLive   – liest /navigation/state, /position und die aktive Route
             (/routes/{id}); zwischen zwei GPS-Punkten wird mit Tempo
             weitergerechnet, damit die Pfeile flüssig wandern.

Beide liefern pro Bild eine `Lage` (siehe guide.py).
"""
from __future__ import annotations

import json
import math
import re
import threading
import time
import urllib.request

import numpy as np

ERD_R = 6371008.8
SPUR_RECHTS = 32 | 64 | 128 | 1024     # leicht/rechts/scharf rechts/einfädeln rechts
SPUR_LINKS = 4 | 8 | 16 | 512
AUTOBAHN = re.compile(r"^(A|N|E|M)\s?\d")   # A 5, E 35, CH N 1, GB M 6
SPURBREITE = 3.6
AUSFAEDELN_M = 250.0                   # typische Länge eines Ausfädelungsstreifens


def polyline6(text: str) -> np.ndarray:
    """Polyline mit Präzision 6 -> (N,2) [lat, lon]."""
    pts, idx, lat, lon = [], 0, 0, 0
    while idx < len(text):
        for k in range(2):
            ergebnis, shift = 0, 0
            while True:
                b = ord(text[idx]) - 63
                idx += 1
                ergebnis |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            d = ~(ergebnis >> 1) if ergebnis & 1 else ergebnis >> 1
            if k == 0:
                lat += d
            else:
                lon += d
        pts.append((lat / 1e6, lon / 1e6))
    return np.array(pts)


def holen(url: str, daten: dict | None = None, timeout: float = 60):
    req = urllib.request.Request(url, data=json.dumps(daten).encode() if daten is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        antwort = json.loads(r.read())
    return antwort.get("data", antwort)


class Route:
    """Route aus Go mit Bogenlänge je Formpunkt."""

    def __init__(self, daten: dict):
        self.id = daten["id"]
        self.ll = polyline6(daten["geometry"])
        self.maneuvers = daten["maneuvers"]
        lat0 = math.radians(self.ll[0, 0])
        self.lat0, self.lon0, self.cos0 = self.ll[0, 0], self.ll[0, 1], math.cos(lat0)
        self.xy = self.lokal(self.ll)                  # Meter, x Ost, y Nord
        d = np.diff(self.xy, axis=0)
        self.kum = np.concatenate([[0], np.cumsum(np.hypot(d[:, 0], d[:, 1]))])
        self.laenge = float(self.kum[-1])
        # Tempo je Manöver-Abschnitt aus Gos Planung (für die Simulation)
        self.tempo_abschnitte = []
        for m in self.maneuvers:
            v = m["distance_m"] / m["duration_s"] if m.get("duration_s") else 22.0
            self.tempo_abschnitte.append((self.kum[min(m["begin_shape_index"], len(self.kum) - 1)],
                                          float(np.clip(v, 5.0, 33.0))))

    def lokal(self, ll: np.ndarray) -> np.ndarray:
        x = np.radians(ll[:, 1] - self.lon0) * ERD_R * self.cos0
        y = np.radians(ll[:, 0] - self.lat0) * ERD_R
        return np.stack([x, y], axis=1)

    def punkt(self, s: float) -> tuple[np.ndarray, float]:
        """Ort (x,y) und Kurs (rad, 0 = Nord, im Uhrzeigersinn) bei Bogenlänge s."""
        s = float(np.clip(s, 0, self.laenge - 1e-3))
        i = int(np.searchsorted(self.kum, s, side="right") - 1)
        i = min(i, len(self.xy) - 2)
        seg = self.xy[i + 1] - self.xy[i]
        l = max(float(self.kum[i + 1] - self.kum[i]), 1e-6)
        p = self.xy[i] + seg * (s - self.kum[i]) / l
        return p, math.atan2(seg[0], seg[1])

    def kurs_geglaettet(self, s: float, vor: float = 15.0) -> float:
        """Kurs über ein Stück Strecke gemittelt (ruhigeres Bild)."""
        a, _ = self.punkt(s)
        b, _ = self.punkt(s + vor)
        d = b - a
        return math.atan2(d[0], d[1]) if np.hypot(*d) > 1 else self.punkt(s)[1]

    def projizieren(self, xy: np.ndarray, s_vorher: float | None) -> float:
        """Bogenlänge des nächsten Routenpunkts (bevorzugt nahe s_vorher)."""
        if s_vorher is not None:
            m = (self.kum > s_vorher - 100) & (self.kum < s_vorher + 400)
            idx = np.nonzero(m)[0]
        else:
            idx = np.arange(len(self.xy))
        if len(idx) < 2:
            idx = np.arange(len(self.xy))
        a, b = self.xy[idx[:-1]], self.xy[idx[1:]]
        ab = b - a
        t = np.clip(np.einsum("ij,ij->i", xy - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-9), 0, 1)
        nah = a + ab * t[:, None]
        k = int(np.argmin(np.hypot(*(nah - xy).T)))
        return float(self.kum[idx[k]] + t[k] * (self.kum[idx[k] + 1] - self.kum[idx[k]]))

    def tempo_bei(self, s: float) -> float:
        v = self.tempo_abschnitte[0][1]
        for s0, vv in self.tempo_abschnitte:
            if s0 <= s:
                v = vv
        return v


def _spurart(maske: int) -> str:
    if maske & SPUR_RECHTS and not maske & 2:
        return "rechts"
    if maske & SPUR_LINKS and not maske & 2:
        return "links"
    return "geradeaus"


def lage_aus(route: Route, s: float, kurs: float, tempo_ms: float, land: str, Lage):
    """Baut die Lage für Bogenlänge s, Fahrzeugkurs `kurs` (rad)."""
    p, _ = route.punkt(s)
    # Route vor dem Fahrzeug (−10 … +600 m) ins Fahrzeugsystem
    st = np.arange(max(0.0, s - 10), min(route.laenge, s + 600), 2.0)   # dicht abtasten
    vor = np.stack([np.interp(st, route.kum, route.xy[:, 0]), np.interp(st, route.kum, route.xy[:, 1])], axis=1)
    if len(vor) < 2:
        vor = np.array([p, route.punkt(s + 50)[0]])
    d = vor - p
    c, si = math.cos(kurs), math.sin(kurs)
    pfad = np.stack([d[:, 0] * c - d[:, 1] * si, d[:, 0] * si + d[:, 1] * c], axis=1)  # x rechts, z vorwärts

    # nächstes Manöver
    naechstes, s_man = None, None
    for mv in route.maneuvers[1:]:
        sm = float(route.kum[min(mv["begin_shape_index"], len(route.kum) - 1)])
        if sm > s + 1:
            naechstes, s_man = mv, sm
            break
    if naechstes is None:
        return Lage(pfad=pfad, manoever_s=max(0.0, route.laenge - s), tempo_kmh=tempo_ms * 3.6, land=land)
    idx = route.maneuvers.index(naechstes)
    vorher = route.maneuvers[idx - 1]

    schild = naechstes.get("sign") or {}
    ziele = [e["text"] for e in schild.get("exit_toward", [])]
    zweig = [e["text"] for e in schild.get("exit_branch", [])]
    tafel = ziele[0] if ziele else (zweig[0] if zweig else "")
    nummer = (schild.get("exit_number") or [{}])[0].get("text")
    if nummer and tafel:
        tafel = f"{tafel}  ({nummer})"
    auf_autobahn = any(AUTOBAHN.match(n) for n in vorher.get("street_names", []))
    zur_autobahn = any(AUTOBAHN.match(z) for z in zweig + naechstes.get("street_names", []))
    klasse = "autobahn" if (auf_autobahn or zur_autobahn) else "andere"

    spuren, empfohlen = [], []
    for i, sp in enumerate(naechstes.get("lanes") or []):
        art = _spurart(sp.get("active") or sp["directions"])
        aktiv = bool(sp.get("active"))
        spuren.append({"richtungen": [art], "empfohlen": aktiv})
        if aktiv:
            empfohlen.append(i)

    # Eigene Spur ist ohne Spurerkennung unbekannt. Annahme: rechte Geradeaus-Spur
    # (Rechtsfahrgebot). Liegt die empfohlene Spur daneben, zeigt die Reihe >>>>
    # hinüber; die Reihe endet 60 m vor dem Manöver. Später: Spurerkennung.
    spurwechsel, aktuell = 0.0, None
    if spuren and empfohlen:
        gerade = [i for i, sp in enumerate(spuren) if sp["richtungen"] == ["geradeaus"]]
        if gerade:
            aktuell = max(gerade)
            if aktuell not in empfohlen:
                ziel = min(empfohlen, key=lambda i: abs(i - aktuell))
                spurwechsel = (ziel - aktuell) * SPURBREITE
    abstand = s_man - s
    if abstand < 60:
        spurwechsel = 0.0
    typ = naechstes.get("type", "")
    richtung = "links" if "left" in typ else "rechts" if "right" in typ else "gerade"
    return Lage(
        pfad=pfad,
        richtung=richtung,
        manoever_s=abstand,
        tafel=tafel,
        land=land,
        tafel_klasse=klasse,
        spuren=spuren,
        tempo_kmh=tempo_ms * 3.6,
        aktuelle_spur=aktuell,
        spurwechsel_m=spurwechsel,
        strassen_winkel=0.0,
        zielspur_ab_m=max(0.0, abstand - AUSFAEDELN_M),
    )


class GoFahrt:
    """Fährt eine von Go berechnete Route ab (nur lesen, Go bleibt unberührt)."""

    def __init__(self, go_url: str, von: tuple, nach: tuple, land: str = "DE", zeitraffer: float = 1.0,
                 start_m: float = 0.0):
        profile = holen(f"{go_url}/api/v1/profiles", timeout=10)
        aktiv = next((p for p in profile if p.get("active")), profile[0])
        routen = holen(f"{go_url}/api/v1/routes", {
            "origin": {"lat": von[0], "lon": von[1]}, "destination": {"lat": nach[0], "lon": nach[1]},
            "waypoints": [], "profile_id": aktiv["id"], "alternatives": 0})
        self.route = Route(routen[0] if isinstance(routen, list) else routen)
        self.land, self.zeitraffer = land, zeitraffer
        self.s, self.t = start_m, time.monotonic()

    def lage(self, Lage):
        jetzt = time.monotonic()
        v = self.route.tempo_bei(self.s)
        self.s += v * (jetzt - self.t) * self.zeitraffer
        self.t = jetzt
        if self.s >= self.route.laenge - 5:
            self.s = 0.0
        return lage_aus(self.route, self.s, self.route.kurs_geglaettet(self.s), v, self.land, Lage)

    def lage_bei(self, s: float, Lage):
        self.s = s
        return lage_aus(self.route, s, self.route.kurs_geglaettet(s), self.route.tempo_bei(s), self.land, Lage)

    def manoever_bei(self, index: int) -> float:
        return float(self.route.kum[self.route.maneuvers[index]["begin_shape_index"]])


VORAUS_S = 0.3


def _fix_alter(fix: dict, empfangen_vor: float) -> float:
    """Alter des GPS-Punkts in s: aus seiner Messzeit (UTC), sonst seit Empfang."""
    try:
        from datetime import datetime
        gemessen = datetime.fromisoformat(str(fix["ts"]).replace("Z", "+00:00")).timestamp()
        alter = time.time() - gemessen
        if 0 <= alter < 3:
            return alter
    except (KeyError, ValueError):
        pass
    return max(0.0, empfangen_vor)


class GoLive:
    """Liest den laufenden Navigationsstand aus Go (Abfrage im Hintergrund)."""

    def __init__(self, go_url: str, land: str = "DE"):
        self.url, self.land = go_url, land
        self.route: Route | None = None
        self.zustand: dict = {}
        self.fix: dict | None = None
        self.fix_zeit = 0.0
        self.s: float | None = None
        threading.Thread(target=self._abfragen, daemon=True).start()

    def _abfragen(self):
        while True:
            try:
                self.zustand = holen(f"{self.url}/api/v1/navigation/state", timeout=5)
                rid = self.zustand.get("route_id")
                if rid and (self.route is None or self.route.id != rid):
                    self.route, self.s = Route(holen(f"{self.url}/api/v1/routes/{rid}", timeout=10)), None
                fix = holen(f"{self.url}/api/v1/position", timeout=5)
                if fix and fix.get("ts") != (self.fix or {}).get("ts"):
                    self.fix, self.fix_zeit = fix, time.monotonic()
            except Exception:
                pass
            time.sleep(0.5)

    def _bis_manoever(self, s: float) -> float:
        for mv in self.route.maneuvers[1:]:
            sm = float(self.route.kum[min(mv["begin_shape_index"], len(self.route.kum) - 1)])
            if sm > s:
                return sm - s
        return 1e9

    def lage(self, Lage):
        if not self.route or not self.fix or self.zustand.get("status") not in ("navigating", "off_route"):
            return None
        xy = self.route.lokal(np.array([[self.fix["lat"], self.fix["lon"]]]))[0]
        v = self.fix.get("speed") or 0.0
        s_fix = self.route.projizieren(xy[None, :], self.s)
        # Vom GPS-Punkt aus mit Tempo vorausrechnen: um sein Alter (Messzeit laut
        # GPS) plus VORAUS_S – so weit hinkt das Kamerabild auf der Anzeige
        # hinterher (Testfahrt 31.12.: Anzeige im Mittel 0,4 s hinter dem Bild).
        alter = _fix_alter(self.fix, time.monotonic() - self.fix_zeit)
        s = s_fix + v * (alter + VORAUS_S)
        self.s = s if self.s is None else 0.7 * self.s + 0.3 * s if abs(self.s - s) < 30 else s
        # Kurs: Der GPS-Kurs hinkt in Kurven bis zu 40° hinterher. Nahe am Manöver
        # oder wenn er deutlich von der Route abweicht, gilt die Richtung des
        # Routenstücks (ohne Vorausschau – die verfälscht gerade das Abbiegen).
        kurs_route = self.route.punkt(self.s)[1]
        kurs = kurs_route
        gps = self.fix.get("heading")
        if gps is not None and v > 2 and self._bis_manoever(self.s) > 60:
            k = math.radians(gps)
            if abs((k - kurs_route + math.pi) % (2 * math.pi) - math.pi) < math.radians(10):
                kurs = k
        lg = lage_aus(self.route, self.s, kurs, v, self.land, Lage)
        lg.strassen_winkel = (kurs_route - kurs + math.pi) % (2 * math.pi) - math.pi
        return lg
