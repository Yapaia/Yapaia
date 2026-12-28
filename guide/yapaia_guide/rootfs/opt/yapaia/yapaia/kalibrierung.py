"""Selbstkalibrierung der Kamera über den Fluchtpunkt der Fahrbahn.

Spurlinien und Fahrbahnränder laufen in der Ferne in EINEM Punkt zusammen –
dem Fluchtpunkt. Seine Lage im Bild verrät, wie die Kamera steht:

    Neigung  n = atan((cy − v) / f)          (Fluchtpunkt über der Bildmitte = nach unten geneigt)
    Drehung  g = −atan((u − cx) · cos n / f) (Fluchtpunkt links = Kamera nach rechts gedreht)

Dazu die Höhe: Die Spurerkennung misst die Spurbreite in Metern. Sie ist zur
angenommenen Höhe proportional, und Fahrspuren sind etwa 3,5 m breit – daraus
folgt die echte Kamerahöhe.

Alles wird über die Zeit geglättet; ein einzelnes Bild (Kurve, Kuppe, Lkw)
ändert wenig. So vertragen Spurerkennung und Pfeile eine nicht genau
eingestellte oder etwas bewegliche Kamera.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

SPURBREITE_M = 3.5


@dataclass
class Fluchtpunkt:
    u: float
    v: float
    stimmen: int          # wie viele Linienpaare dafür sprechen


class Kalibrierung:
    def __init__(self, kam, glaetten: float = 0.05, hoehe_auto: bool = True) -> None:
        self.kam = kam
        self.glaetten = glaetten
        self.hoehe_auto = hoehe_auto
        self.punkt: tuple[float, float] | None = None      # geglätteter Fluchtpunkt
        self.letzter: Fluchtpunkt | None = None
        self.bilder = 0
        self.sicht_z: float | None = None                  # Sichtgrenze in m (Haube/Armaturenbrett)
        self._kanten: list[float] = []

    # -- Fluchtpunkt in einem Bild ---------------------------------------
    def fluchtpunkt(self, bild: np.ndarray) -> Fluchtpunkt | None:
        h, w = bild.shape[:2]
        s = 640 / w                                     # klein rechnen: schnell genug
        klein = cv2.resize(bild, (640, int(h * s)), interpolation=cv2.INTER_AREA)
        grau = cv2.cvtColor(klein, cv2.COLOR_BGR2GRAY)
        kh = grau.shape[0]
        oben = int(kh * 0.35)                           # Himmel/Bäume weglassen
        kanten = cv2.Canny(cv2.GaussianBlur(grau[oben:], (5, 5), 0), 60, 160)
        linien = cv2.HoughLinesP(kanten, 1, np.pi / 180, 40, minLineLength=int(kh * 0.08), maxLineGap=12)
        if linien is None:
            return None
        links, rechts = [], []
        for x1, y1, x2, y2 in np.asarray(linien).reshape(-1, 4):   # (N,1,4) oder (N,4), je nach OpenCV
            if x1 == x2:
                continue
            winkel = math.degrees(math.atan2(y2 - y1, x2 - x1))
            if 18 < abs(winkel) < 75:                  # schräg: Spurlinien, keine Horizontalen/Masten
                seg = (x1 / s, (y1 + oben) / s, x2 / s, (y2 + oben) / s)
                # Bildkoordinaten: y nach unten. Linke Linien steigen nach rechts an (Winkel < 0)
                (links if winkel < 0 else rechts).append(seg)
        schnitte = []
        for a in links[:40]:
            for b in rechts[:40]:
                p = _schnitt(a, b)
                if p and -0.5 * w < p[0] < 1.5 * w and -0.5 * h < p[1] < 0.8 * h:
                    schnitte.append(p)
        if len(schnitte) < 3:
            return None
        arr = np.array(schnitte)
        u, v = np.median(arr[:, 0]), np.median(arr[:, 1])
        nah = arr[np.hypot(arr[:, 0] - u, arr[:, 1] - v) < 0.06 * w]
        if len(nah) < 3:
            return None
        return Fluchtpunkt(float(np.median(nah[:, 0])), float(np.median(nah[:, 1])), len(nah))

    # -- Sichtgrenze: Motorhaube / Armaturenbrett ------------------------
    def haubenkante(self, bild: np.ndarray) -> float | None:
        """Bildzeile (volle Auflösung) der obersten durchgehenden waagerechten
        Kante unterhalb der Fahrbahn – dort beginnt Haube oder Armaturenbrett."""
        h, w = bild.shape[:2]
        s = 320 / w
        grau = cv2.cvtColor(cv2.resize(bild, (320, int(h * s)), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        dy = np.abs(cv2.Sobel(cv2.GaussianBlur(grau, (5, 5), 0), cv2.CV_32F, 0, 1, ksize=3))
        kh = grau.shape[0]
        start = int((self.punkt[1] * s if self.punkt else kh * 0.4) + kh * 0.08)
        anteil = (dy > 40).mean(axis=1)
        for r in range(max(start, 0), kh - 2):
            if anteil[r] > 0.55 and grau[r + 2:r + 12].mean() < grau[max(0, r - 12):r - 2].mean() * 0.8:
                return r / s
        return None

    def _zeile_zu_z(self, y: float) -> float | None:
        kam = self.kam
        winkel = math.radians(kam.neigung_grad) + math.atan((y - kam.hoehe / 2) / kam.f)
        return kam.hoehe_m / math.tan(winkel) if winkel > 0.01 else None

    # -- laufend anpassen ---------------------------------------------------
    def aktualisieren(self, bild: np.ndarray, spurbreite_m: float | None = None) -> bool:
        """Ein Bild auswerten; True, wenn sich das Kameramodell merklich geändert hat."""
        self.bilder += 1
        fp = self.fluchtpunkt(bild)
        self.letzter = fp
        kam = self.kam
        vorher = (kam.neigung_grad, kam.gier_grad, kam.hoehe_m)
        if fp is not None:
            if self.punkt is None:
                self.punkt = (fp.u, fp.v)
            else:
                a = self.glaetten
                self.punkt = (self.punkt[0] + a * (fp.u - self.punkt[0]), self.punkt[1] + a * (fp.v - self.punkt[1]))
            u, v = self.punkt
            cx, cy = kam.breite / 2, kam.hoehe / 2
            n = math.atan((cy - v) / kam.f)
            g = -math.atan((u - cx) * math.cos(n) / kam.f)
            kam.neigung_grad = float(np.clip(math.degrees(n), -15, 30))
            kam.gier_grad = float(np.clip(math.degrees(g), -20, 20))
        if self.hoehe_auto and spurbreite_m and 2.0 < spurbreite_m < 8.0:
            soll = kam.hoehe_m * SPURBREITE_M / spurbreite_m
            kam.hoehe_m = float(np.clip(kam.hoehe_m + 0.02 * (soll - kam.hoehe_m), 0.8, 4.0))
        if self.bilder % 5 == 1:                           # Sichtgrenze gelegentlich messen
            y = self.haubenkante(bild)
            if y is not None:
                self._kanten = (self._kanten + [y])[-15:]
            if len(self._kanten) >= 3:
                z = self._zeile_zu_z(float(np.median(self._kanten)))
                self.sicht_z = None if z is None else float(z + 1.0)
        nachher = (kam.neigung_grad, kam.gier_grad, kam.hoehe_m)
        return abs(nachher[0] - vorher[0]) > 0.2 or abs(nachher[1] - vorher[1]) > 0.2 or abs(nachher[2] - vorher[2]) > 0.03


def _schnitt(a, b):
    x1, y1, x2, y2 = a
    x3, y3, x4, y4 = b
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(d) < 1e-6:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
