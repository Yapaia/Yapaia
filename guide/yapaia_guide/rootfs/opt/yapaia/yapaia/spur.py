"""Spurerkennung (ADAS-Grundlage) für den Guide-Prototyp – klassisch, ohne KI.

Ablauf je Bild:
  1. Vogelperspektive: die Fahrbahn vor dem Fahrzeug (±6 m, 6–36 m) wird mit
     dem Kameramodell entzerrt (Homographie Fahrbahn -> Bild).
  2. Markierungen: schmale helle Streifen (Top-Hat quer zur Fahrtrichtung).
  3. Linien: Spaltenhistogramm im Nahbereich -> nächste Linie links/rechts.
     Art: durchgezogen / gestrichelt aus dem Anteil belegter Zeilen.
  4. Spur: Versatz in der Spur, Spurbreite; Spurwechsel = eine Linie wandert
     unter der Fahrzeugmitte durch. Spurnummer: durchgezogene linke Linie ->
     ganz links, durchgezogene rechte -> ganz rechts, sonst mitzählen.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import cv2
import numpy as np

MPP_X, MPP_Z = 0.05, 0.10          # Meter pro Pixel in der Vogelperspektive
X_MAX, Z_MIN, Z_MAX = 6.0, 6.0, 36.0
NAH_BIS = 20.0                     # Histogramm nur im Nahbereich (Kurven)
PENDEL_S = 1.5                     # Spurwechsel-Beruhigung (s)


@dataclass
class Spurlage:
    links_m: float | None = None        # Abstand linke Linie (m, negativ)
    rechts_m: float | None = None       # Abstand rechte Linie (m, positiv)
    links_art: str | None = None        # "durchgezogen" | "gestrichelt"
    rechts_art: str | None = None
    breite_m: float = 3.6
    versatz_m: float = 0.0              # Fahrzeug relativ zur Spurmitte (+ rechts)
    sicher: bool = False
    wechsel: int = 0                    # in diesem Bild: +1 nach rechts, −1 nach links
    roh_breite_m: float | None = None   # Abstand der beiden Linien, auch wenn unplausibel (Höhenschätzung)


class Spurerkennung:
    def __init__(self, kam):
        self.wb = int(2 * X_MAX / MPP_X)
        self.hb = int((Z_MAX - Z_MIN) / MPP_Z)
        self.kam = kam
        self.modell_neu()
        self.kern = cv2.getStructuringElement(cv2.MORPH_RECT, (int(0.6 / MPP_X) | 1, 1))
        self.nah_ab = int((Z_MAX - NAH_BIS) / MPP_Z)       # BEV-Zeile, ab der „nah“ beginnt
        self.nah_bis = self.hb                              # … und wo er endet (Sichtgrenze)
        # Sichtgrenze: näher als das (m) verdecken Motorhaube/Armaturenbrett die
        # Fahrbahn (aus kalibrierung.py). None = alles ab Z_MIN sichtbar.
        self.sicht_z: float | None = None
        self.vorher: Spurlage | None = None
        self.linien_vorher: list[float] = []
        self._letzter_wechsel: tuple[int, float] = (0, 0.0)
        self.spur_index: int | None = None
        self.bev = None
        self.maske = None

    def modell_neu(self) -> None:
        """Draufsicht aus dem (ggf. neu kalibrierten) Kameramodell berechnen."""
        ecken_bev = np.float32([[0, 0], [self.wb, 0], [self.wb, self.hb], [0, self.hb]])
        boden = np.array([[-X_MAX, 0, Z_MAX], [X_MAX, 0, Z_MAX], [X_MAX, 0, Z_MIN], [-X_MAX, 0, Z_MIN]], float)
        uv, _ = self.kam.projiziere(boden)
        self.H = cv2.getPerspectiveTransform(ecken_bev, uv.astype(np.float32))   # BEV -> Bild

    def _x(self, spalte: float) -> float:
        return (spalte - self.wb / 2) * MPP_X

    def erkenne(self, bild: np.ndarray) -> Spurlage:
        self.steigungen: dict[float, float] = {}
        bev = cv2.warpPerspective(bild, self.H, (self.wb, self.hb), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
        grau = bev.max(axis=2)                            # weiß und gelb hell
        hut = cv2.morphologyEx(grau, cv2.MORPH_TOPHAT, self.kern)
        schwelle = max(25.0, float(hut.mean() + 3 * hut.std()))
        maske = (hut > schwelle).astype(np.uint8)
        self.bev, self.maske = bev, maske

        # Sichtgrenze: verdeckte Zeilen leeren, den Nahbereich dahinter verschieben
        z_nah = max(Z_MIN, self.sicht_z or Z_MIN)
        self.nah_bis = min(self.hb, int((Z_MAX - z_nah) / MPP_Z))
        self.nah_ab = max(0, int((Z_MAX - min(Z_MAX, z_nah + (NAH_BIS - Z_MIN))) / MPP_Z))
        maske[self.nah_bis:] = 0
        hist = maske[self.nah_ab:self.nah_bis].sum(axis=0).astype(np.float32)
        hist = cv2.GaussianBlur(hist[None, :], (9, 1), 0)[0]
        zeilen = max(1, self.nah_bis - self.nah_ab)
        spitzen = [i for i in range(2, self.wb - 2)
                   if hist[i] > 0.12 * zeilen and hist[i] == hist[i - 2:i + 3].max()]
        gruppen: list[list[float]] = []
        for i in spitzen:                                  # eine Linie = Spitzen < 0,8 m
            x = self._x(i)
            if gruppen and x - gruppen[-1][-1] < 0.8:
                gruppen[-1].append(x)
            else:
                gruppen.append([x])
        xs = [self._am_fahrzeug(maske, float(np.mean(g))) for g in gruppen]

        lage = Spurlage()
        links = [x for x in xs if -5.0 < x < 0]
        rechts = [x for x in xs if 0 <= x < 5.0]
        lage.links_m = max(links) if links else None
        lage.rechts_m = min(rechts) if rechts else None
        breite_vorher = self.vorher.breite_m if self.vorher else 3.6
        if lage.links_m is not None and lage.rechts_m is not None:
            b = lage.rechts_m - lage.links_m
            lage.roh_breite_m = b
            if 2.5 < b < 5.0:
                lage.breite_m = b
                lage.sicher = True
            else:
                lage.breite_m = breite_vorher
        else:
            lage.breite_m = breite_vorher
        if lage.links_m is not None and lage.rechts_m is not None and lage.sicher:
            lage.versatz_m = -(lage.links_m + lage.rechts_m) / 2
        elif lage.links_m is not None:
            lage.versatz_m = -(lage.links_m + lage.breite_m / 2)
        elif lage.rechts_m is not None:
            lage.versatz_m = lage.breite_m / 2 - lage.rechts_m
        lage.links_art = self._art(maske, lage.links_m)
        lage.rechts_art = self._art(maske, lage.rechts_m)

        # Spurwechsel: eine Linie wird von Bild zu Bild verfolgt; wechselt sie
        # unter der Fahrzeugmitte die Seite, hat das Fahrzeug die Spur gewechselt
        # (Linie von rechts nach links = Fahrzeug nach rechts).
        v = self.vorher
        for xp in self.linien_vorher:
            if abs(xp) > 1.2:
                continue
            nah = [xc for xc in xs if abs(xc - xp) < 0.5]
            if not nah:
                continue
            xc = min(nah, key=lambda q: abs(q - xp))
            if xp > 0 >= xc:
                lage.wechsel = +1
            elif xp < 0 <= xc:
                lage.wechsel = -1
        self.linien_vorher = xs
        if not lage.sicher and v is not None:              # unsicher: Versatz halten
            lage.versatz_m = v.versatz_m if lage.links_m is None and lage.rechts_m is None else lage.versatz_m
        lage.wechsel = self._beruhigen(lage.wechsel)
        if lage.wechsel and self.spur_index is not None:
            self.spur_index += lage.wechsel
        self.vorher = lage
        return lage

    def _am_fahrzeug(self, maske, x: float) -> float:
        """Gerade durch die Pixel einer Linie (Nahbereich) bis zum Fahrzeug (z=0)
        verlängern – steht das Fahrzeug schräg, liegt die Linie dort woanders."""
        sp = int(x / MPP_X + self.wb / 2)
        b = int(0.6 / MPP_X)
        ys, xs = np.nonzero(maske[self.nah_ab:self.nah_bis, max(0, sp - b):sp + b + 1])
        if len(xs) < 15:
            return x
        z = Z_MAX - (ys + self.nah_ab) * MPP_Z
        xm = (xs + max(0, sp - b) - self.wb / 2) * MPP_X
        steigung, achse = np.polyfit(z, xm, 1)
        if abs(steigung) >= 0.3:
            return x
        self.steigungen[round(float(achse), 3)] = float(steigung)
        return float(achse)

    def _beruhigen(self, wechsel: int) -> int:
        """Spurwechsel gegen Flackern (Testfahrt: 116 rohe Wechsel, davon 103 als
        +1/−1-Paare binnen einer Sekunde). Ein Gegenwechsel kurz nach einem
        Wechsel nimmt diesen zurück; derselbe Wechsel kurz danach zählt nicht."""
        if not wechsel:
            return 0
        jetzt = time.monotonic()
        letzter, zeit = self._letzter_wechsel
        if letzter and jetzt - zeit < PENDEL_S:
            if wechsel == -letzter:                      # Pendeln: zurücknehmen
                self._letzter_wechsel = (0, 0.0)
                return wechsel                           # hebt den vorigen auf
            return 0                                     # doppelt gezählt
        self._letzter_wechsel = (wechsel, jetzt)
        return wechsel

    def _art(self, maske, x: float | None) -> str | None:
        """Linienart nur im sichtbaren Nahbereich und entlang der gemessenen
        Neigung der Linie (in Kurven läuft sie sonst aus dem Band → „gestrichelt“)."""
        if x is None:
            return None
        k = getattr(self, "steigungen", {}).get(round(x, 3), 0.0)
        zeilen = range(self.nah_ab, self.nah_bis)
        if not zeilen:
            return None
        treffer = 0
        for r in zeilen:
            z = Z_MAX - r * MPP_Z
            sp = int((x + k * z) / MPP_X + self.wb / 2)
            if 3 <= sp < self.wb - 3 and maske[r, sp - 3:sp + 4].any():
                treffer += 1
        anteil = treffer / len(zeilen)
        if anteil > 0.7:
            return "durchgezogen"
        return "gestrichelt" if anteil > 0.12 else None

    def spurnummer(self, spuren: list[dict], zielspur_da: bool = True) -> int | None:
        """Eigene Spur als Index in Gos Spurliste (0 = ganz links)."""
        v = self.vorher
        if v is None or not spuren:
            return self.spur_index
        gerade = [i for i, s in enumerate(spuren) if s["richtungen"] == ["geradeaus"]] or list(range(len(spuren)))
        if v.links_art == "durchgezogen":
            self.spur_index = 0
        elif v.rechts_art == "durchgezogen" and v.rechts_m is not None and v.rechts_m < 2.5:
            # ganz rechts unter den Spuren, die es gerade gibt: entweder die rechte
            # Geradeaus-Spur (Ausfahrspur noch nicht da) oder die letzte Spur.
            kandidaten = {max(gerade), len(spuren) - 1} if zielspur_da else {max(gerade)}
            bezug = self.spur_index if self.spur_index is not None else max(gerade)
            self.spur_index = min(kandidaten, key=lambda k: (abs(k - bezug), -k))
        if self.spur_index is None:
            self.spur_index = max(gerade)
        self.spur_index = int(np.clip(self.spur_index, 0, len(spuren) - 1))
        return self.spur_index

    def zeichne(self, bild, kam, farbe=(80, 220, 120)):
        """Erkannte Linien dünn ins Bild (zur Kontrolle)."""
        v = self.vorher
        if v is None:
            return
        for x, art in ((v.links_m, v.links_art), (v.rechts_m, v.rechts_art)):
            if x is None:
                continue
            k = getattr(self, "steigungen", {}).get(round(x, 3), 0.0)
            pts = np.array([[x + k * z, 0.02, z] for z in np.arange(Z_MIN, NAH_BIS + 10, 1.0)])
            uv, ok = kam.projiziere(pts)
            uv = uv[ok].astype(np.int32)
            if len(uv) > 1:
                cv2.polylines(bild, [uv], False, farbe, 3 if art == "durchgezogen" else 2, cv2.LINE_AA)

    def einsatz(self, bild, groesse=(160, 240)):
        """Vogelperspektive + Maske als kleines Kontrollbild oben rechts."""
        if self.bev is None:
            return
        klein = cv2.resize(self.bev, groesse)
        m = cv2.resize(self.maske * 255, groesse, interpolation=cv2.INTER_NEAREST)
        klein[m > 0] = (80, 220, 120)
        h, w = klein.shape[:2]
        bild[10:10 + h, bild.shape[1] - w - 10:bild.shape[1] - 10] = klein
