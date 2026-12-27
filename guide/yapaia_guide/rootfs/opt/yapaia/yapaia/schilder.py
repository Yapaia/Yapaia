"""Verkehrszeichen-Erkennung für den Guide-Prototyp – klassisch, ohne KI.

Stufe 1: Tempolimits (Zeichen 274: roter Ring, schwarze Zahl auf weiß).
  1. Rote Bildanteile (HSV, zwei Farbbereiche) im oberen/seitlichen Bildteil.
  2. Konturen, die rund genug sind und einen hellen Innenraum haben.
  3. Innenraum normieren, Ziffern als dunkle Flecken trennen, jede Ziffer per
     Schablonenvergleich lesen (Schablonen aus mehreren Schriften gerendert).
  4. Bestätigung: gleicher Wert in mindestens 3 der letzten 6 Prüfungen.
"""
from __future__ import annotations

import os
import time
from collections import deque
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

GUELTIG = {5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130}
_DV = next((p for p in ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu") if os.path.isdir(p)),
           "/usr/share/fonts/truetype/dejavu")
SCHRIFTEN = [f"{_DV}/DejaVuSans-Bold.ttf", f"{_DV}/DejaVuSansCondensed-Bold.ttf",
             os.path.join(os.environ.get("YAPAIA_APP", "/opt/yapaia"),
                          "integration/yapaia/design/www/schriften/inter-normal-latin.woff2")]
ZG = (20, 32)                                   # Ziffer normiert (b, h)


def _schablonen() -> list[tuple[int, np.ndarray]]:
    aus = []
    for pfad in SCHRIFTEN:
        try:
            f = ImageFont.truetype(pfad, 64)
            try:
                f.set_variation_by_axes([800])
            except Exception:
                pass
        except OSError:
            continue
        for z in range(10):
            img = Image.new("L", (64, 80), 0)
            ImageDraw.Draw(img).text((8, 0), str(z), font=f, fill=255)
            a = np.array(img)
            ys, xs = np.nonzero(a)
            if len(xs):
                aus.append((z, cv2.resize(a[ys.min():ys.max() + 1, xs.min():xs.max() + 1], ZG)))
    return aus


@dataclass
class Schild:
    typ: str                                    # "tempolimit"
    wert: int
    sicherheit: float
    seit: float = field(default_factory=time.time)


class Schilderkennung:
    def __init__(self):
        self.schablonen = _schablonen()
        self.verlauf: deque = deque(maxlen=6)
        self.aktuell: Schild | None = None
        self.kandidaten: list = []              # zur Kontrolle: (x, y, r, wert)

    def erkenne(self, bild: np.ndarray) -> Schild | None:
        """Prüft ein Bild; gibt ein neu bestätigtes Schild zurück (sonst None)."""
        h, w = bild.shape[:2]
        oben = int(h * 0.75)                     # Schilder stehen nicht unten im Bild
        klein = cv2.resize(bild[:oben], (w // 2, oben // 2), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(klein, cv2.COLOR_BGR2HSV)
        rot = cv2.inRange(hsv, (0, 90, 60), (10, 255, 255)) | cv2.inRange(hsv, (165, 90, 60), (180, 255, 255))
        rot = cv2.morphologyEx(rot, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        konturen, _ = cv2.findContours(rot, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        bester = None
        self.kandidaten = []
        for k in konturen:
            (cx, cy), r = cv2.minEnclosingCircle(k)
            if not 5 <= r <= 80:
                continue
            flaeche = cv2.contourArea(cv2.convexHull(k))
            if flaeche < 0.6 * np.pi * r * r:    # nicht rund genug
                continue
            # zurück in volle Auflösung, Innenraum (ohne Ring) ausschneiden
            X, Y, R = cx * 2, cy * 2, r * 2
            ri = R * 0.9
            x0, y0, x1, y1 = int(X - ri), int(Y - ri), int(X + ri), int(Y + ri)
            if x0 < 0 or y0 < 0 or x1 > w or y1 > h or R < 8:
                continue
            innen = cv2.cvtColor(bild[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
            # alles außerhalb des weißen Innenkreises (Ring, Hintergrund) weiß machen
            kreis = np.zeros_like(innen)
            cv2.circle(kreis, (innen.shape[1] // 2, innen.shape[0] // 2), int(R * 0.74), 255, -1)
            if innen[kreis > 0].mean() < 110:    # kein weißer Innenraum
                continue
            innen = np.where(kreis > 0, innen, 255).astype(np.uint8)
            wert, sicher = self._lies(innen)
            self.kandidaten.append((int(X), int(Y), int(R), wert))
            if wert in GUELTIG and (bester is None or sicher > bester[1]):
                bester = (wert, sicher)
        self.verlauf.append(bester[0] if bester else None)
        werte = [v for v in self.verlauf if v is not None]
        if werte:
            wert = max(set(werte), key=werte.count)
            if werte.count(wert) >= 3 and (self.aktuell is None or self.aktuell.wert != wert):
                self.aktuell = Schild("tempolimit", wert, werte.count(wert) / len(self.verlauf))
                return self.aktuell
        return None

    def _lies(self, innen: np.ndarray) -> tuple[int | None, float]:
        groesse = cv2.resize(innen, (64, 64))
        _, bin_ = cv2.threshold(groesse, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        n, _, stats, _ = cv2.connectedComponentsWithStats(bin_)
        # Ziffern: höher als breit, nicht winzig, etwa gleich hoch und auf einer Linie
        teile = [s for s in stats[1:] if s[3] >= 12 and s[3] >= 1.05 * s[2] and s[4] >= 30]
        if teile:
            hmax = max(t[3] for t in teile)
            mitte = np.median([t[1] + t[3] / 2 for t in teile if t[3] >= 0.75 * hmax])
            teile = [t for t in teile if t[3] >= 0.75 * hmax and abs(t[1] + t[3] / 2 - mitte) < 6]
        if not 1 <= len(teile) <= 3:
            return None, 0.0
        teile.sort(key=lambda s: s[0])
        ziffern, guete = [], []
        for x, y, bw, bh, _ in teile:
            z = cv2.resize(bin_[y:y + bh, x:x + bw], ZG)
            beste = max(self.schablonen, key=lambda t: float(cv2.matchTemplate(z, t[1], cv2.TM_CCOEFF_NORMED)[0, 0]))
            g = float(cv2.matchTemplate(z, beste[1], cv2.TM_CCOEFF_NORMED)[0, 0])
            ziffern.append(str(beste[0]))
            guete.append(g)
        if min(guete) < 0.45:
            return None, 0.0
        return int("".join(ziffern)), float(np.mean(guete))

    def zeichne(self, bild):
        """Kandidaten zur Kontrolle markieren."""
        for x, y, r, wert in self.kandidaten:
            cv2.circle(bild, (x, y), r + 4, (80, 220, 120), 2, cv2.LINE_AA)
            if wert:
                cv2.putText(bild, str(wert), (x - r, y - r - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (80, 220, 120), 2)


def schild_sprite(wert: int, px: int = 96) -> np.ndarray:
    """Tempolimit-Schild als RGBA zum Einblenden (links oben, wie im Vorbild)."""
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, px - 3, px - 3), fill=(255, 255, 255, 255), outline=(200, 20, 30, 255), width=max(4, px // 9))
    pfad = next((p for p in SCHRIFTEN[:2] if os.path.exists(p)), SCHRIFTEN[0])
    f = ImageFont.truetype(pfad, int(px * (0.36 if wert >= 100 else 0.5)))
    l, o, r, u = f.getbbox(str(wert))
    d.text(((px - (r - l)) / 2 - l, (px - (u - o)) / 2 - o), str(wert), font=f, fill=(0, 0, 0, 255))
    return np.array(img)
