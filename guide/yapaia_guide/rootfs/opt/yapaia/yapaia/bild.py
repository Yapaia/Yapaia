"""Das Guide-Bild: Kameramodell, Lage, Zeichnen (Pfeilkette, Wegweiser, Leiste).

Alles rechnet das Add-on; die Anzeige bekommt ein fertiges MJPEG-Bild.
Farben, Radius und Schrift kommen aus dem Design-Schema der Integration
(Protokoll §8a), Wegweiser-Farben aus der Ländertabelle `SCHILDER`.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import cv2
import numpy as np

# --- Design ---------------------------------------------------------------
# Farben, Radius und Schrift aus den Design-Schemata (Yapaia/yapaia design/schemata,
# Protokoll §8a). Im Modul kommt das gewählte Schema von der Integration.
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import os

SCHRIFTEN = [Path(os.environ.get("YAPAIA_APP", "/opt/yapaia")) / "integration/yapaia/design/www/schriften",
             Path("/homeassistant/custom_components/yapaia/design/www/schriften")]
ERSATZ_SCHRIFT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
if not Path(ERSATZ_SCHRIFT).exists():
    ERSATZ_SCHRIFT = "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"
TEXTE = {"de": {"m": "m", "km": "km"}, "en": {"m": "m", "km": "km"}}


def _hex(farbe: str) -> tuple[int, int, int]:
    farbe = farbe.lstrip("#")
    return tuple(int(farbe[i:i + 2], 16) for i in (0, 2, 4))  # RGB


class Design:
    def __init__(self, daten: dict | None = None):
        """`daten` = das Schema (`schema` aus §8a); ohne: neutrale Vorgaben."""
        daten = daten or {}
        name = daten.get("id", "standard")
        f = daten.get("farben", {})
        self.name = daten.get("name", name)
        self.akzent = _hex(f.get("akzent", "#2f80ed"))
        self.akzent_text = _hex(f.get("akzent_text", "#ffffff"))
        self.flaeche = _hex(f.get("flaeche", "#14161b"))
        self.text = _hex(f.get("text", "#f2f3f5"))
        self.text_gedaempft = _hex(f.get("text_gedaempft", "#a9adb8"))
        self.radius = int(daten.get("form", {}).get("radius", 10))
        s = daten.get("schrift", {})
        self.schrift_anzeige = s.get("anzeige", {"familie": "Inter", "gewicht": 700})
        self.schrift_zahlen = s.get("zahlen", self.schrift_anzeige)
        self._fonts: dict = {}

    def bgr(self, rgb):
        return (rgb[2], rgb[1], rgb[0])

    def font(self, art: dict, px: int) -> ImageFont.FreeTypeFont:
        key = (art.get("familie"), art.get("gewicht"), px)
        if key not in self._fonts:
            datei = (art.get("familie") or "").lower().replace(" ", "-") + "-normal-latin.woff2"
            pfad = next((str(o / datei) for o in SCHRIFTEN if (o / datei).exists()), None)
            try:
                fnt = ImageFont.truetype(pfad or ERSATZ_SCHRIFT, px)
                if pfad:
                    try:
                        fnt.set_variation_by_axes([max(art.get("gewicht", 700), 600)])
                    except Exception:
                        pass
            except OSError:
                fnt = ImageFont.truetype(ERSATZ_SCHRIFT, px)
            self._fonts[key] = fnt
        return self._fonts[key]


DESIGN = Design()


def design_setzen(schema: dict | None) -> None:
    """Neues Design-Schema übernehmen (von der Integration)."""
    global DESIGN
    DESIGN = Design(schema)
    _CACHE.clear()


def vorbereiten(rgba: np.ndarray):
    """Sprite auf den sichtbaren Teil zuschneiden und fürs schnelle Überblenden vorrechnen."""
    ys, xs = np.nonzero(rgba[:, :, 3])
    if not len(xs):
        return None
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    s = rgba[y0:y1, x0:x1]
    a = s[:, :, 3:4].astype(np.uint16)
    vorn = s[:, :, 2::-1].astype(np.uint16) * a           # BGR, mit Alpha multipliziert
    return int(x0), int(y0), vorn, (255 - a)


def einblenden(bild: np.ndarray, sprite, x: int, y: int):
    """Vorbereitetes Sprite (siehe `vorbereiten`) auf das BGR-Bild legen."""
    if sprite is None:
        return
    dx, dy, vorn, rest = sprite
    x, y = x + dx, y + dy
    h, w = vorn.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(bild.shape[1], x + w), min(bild.shape[0], y + h)
    if x1 <= x0 or y1 <= y0:
        return
    sl = (slice(y0 - y, y1 - y), slice(x0 - x, x1 - x))
    ziel = bild[y0:y1, x0:x1]
    ziel[:] = ((ziel.astype(np.uint16) * rest[sl] + vorn[sl]) // 255).astype(np.uint8)


# Wegweiser-Farben je Land und Straßentyp (Hintergrund, Schrift) – echte
# Schilderfarben, deshalb NICHT aus dem Design-Schema. "andere" = Haupt-/Bundesstraßen.
# Quelle: nationale Wegweisungsrichtlinien; zu prüfende Länder sind markiert.
SCHILDER = {
    "DE": {"autobahn": ("#1F4E9C", "#FFFFFF"), "andere": ("#F5C400", "#000000")},
    "CH": {"autobahn": ("#1E7A3C", "#FFFFFF"), "andere": ("#1F4E9C", "#FFFFFF")},
    "IT": {"autobahn": ("#1E7A3C", "#FFFFFF"), "andere": ("#1F4E9C", "#FFFFFF")},
    "FR": {"autobahn": ("#1F4E9C", "#FFFFFF"), "andere": ("#1E7A3C", "#FFFFFF")},
    "GB": {"autobahn": ("#1F4E9C", "#FFFFFF"), "andere": ("#1E7A3C", "#F5C400")},
    "NL": {"autobahn": ("#1F4E9C", "#FFFFFF"), "andere": ("#1F4E9C", "#FFFFFF")},
    "AT": {"autobahn": ("#1F4E9C", "#FFFFFF"), "andere": ("#1F4E9C", "#FFFFFF")},  # zu prüfen
}
SCHILDER_STANDARD = {"autobahn": ("#1F4E9C", "#FFFFFF"), "andere": ("#FFFFFF", "#000000")}


def schildfarben(land: str, klasse: str) -> tuple[tuple, tuple]:
    tafel = SCHILDER.get((land or "").upper(), SCHILDER_STANDARD)
    hg, schrift = tafel.get(klasse, tafel["andere"])
    return _hex(hg), _hex(schrift)


_CACHE: dict = {}


def zwischengespeichert(key, bauen):
    if key not in _CACHE:
        if len(_CACHE) > 400:
            _CACHE.clear()
        _CACHE[key] = bauen()
    return _CACHE[key]


# --- Kameramodell ---------------------------------------------------------
@dataclass
class Kamera:
    """Lochkamera hinter der Windschutzscheibe.

    Fahrzeugkoordinaten: x rechts, z vorwärts (Meter, auf der Fahrbahn).
    """
    breite: int = 1280
    hoehe: int = 720
    fov_h_grad: float = 60.0   # C510 ca. 60°
    hoehe_m: float = 2.1       # Kamerahöhe über der Fahrbahn (Ducato, Spiegelhöhe)
    neigung_grad: float = 6.0  # nach unten geneigt
    versatz_x_m: float = 0.0   # seitlich zur Fahrzeugmitte
    gier_grad: float = 0.0     # Kamera nach rechts gedreht (Selbstkalibrierung, kalibrierung.py)

    @property
    def f(self) -> float:
        return (self.breite / 2) / math.tan(math.radians(self.fov_h_grad / 2))

    def projiziere(self, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Punkte (N,3: x rechts, y oben über Fahrbahn, z vorwärts) -> Pixel (N,2), sichtbar (N)."""
        x0 = pts[:, 0] - self.versatz_x_m
        y = self.hoehe_m - pts[:, 1]          # nach unten positiv, relativ zur Kamera
        z0 = pts[:, 2]
        g = math.radians(self.gier_grad)       # Drehung um die Hochachse
        x = x0 * math.cos(g) - z0 * math.sin(g)
        z = x0 * math.sin(g) + z0 * math.cos(g)
        n = math.radians(self.neigung_grad)
        yc = y * math.cos(n) - z * math.sin(n)
        zc = y * math.sin(n) + z * math.cos(n)
        sichtbar = zc > 0.5
        zc = np.where(sichtbar, zc, 0.5)
        u = self.breite / 2 + self.f * x / zc
        v = self.hoehe / 2 + self.f * yc / zc
        return np.stack([u, v], axis=1), sichtbar


# --- Route im Fahrzeugsystem ----------------------------------------------
@dataclass
class Lage:
    """Was das Overlay pro Bild braucht – später aus Go."""
    pfad: np.ndarray                 # (N,2) Route vor dem Fahrzeug: x rechts, z vorwärts
    manoever_s: float                # Abstand bis zum Manöver entlang des Pfads (m)
    manoever_typ: str = "ausfahrt_rechts"
    tafel: str = ""                  # Wegweiser-Text (Go: maneuver.sign)
    # Farbe der Tafel: Land (ISO, Go: Land aus Ländergrenzen) und Straßentyp.
    # Regel: führt das Ziel auf eine Autobahn -> "autobahn", sonst der Typ der
    # Straße, auf der das Schild steht.
    land: str = "DE"
    tafel_klasse: str = "autobahn"
    richtung: str = "rechts"          # Abbiegerichtung: links | rechts | gerade
    spuren: list[dict] = field(default_factory=list)  # [{"richtungen": [...], "empfohlen": bool}]
    tempo_kmh: float = 0.0
    aktuelle_spur: int | None = None  # Index in `spuren`, in der das Fahrzeug fährt
    # Seitlicher Abstand zur Zielspur quer zur Straße (m, + rechts); 0 = schon richtig.
    # Go: aus `lanes` (empfohlene minus eigene Spur) × Spurbreite.
    spurwechsel_m: float = 0.0
    # Richtung der Straße relativ zur Fahrzeugachse (rad, + rechts)
    strassen_winkel: float = 0.0
    # Entfernung, ab der es die Zielspur gibt (m); 0 = schon da
    zielspur_ab_m: float = 0.0


def glatt(t):
    """Smoothstep 0..1 – weicher Spurwechsel."""
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


class DemoFahrt:
    """Gerade Autobahn, drei Spuren, rechts kommt eine Ausfahrspur dazu.

    Weltkoordinaten: x rechts, z vorwärts; x=0 ist die Mitte der rechten
    Fahrspur. Ablauf (z in m):
      250–290  Ausfahrspur öffnet sich rechts (x = 1 Spur)
      300–340  Fahrzeug wechselt auf die Ausfahrspur
      400      Ausfahrt: die Ausfahrspur biegt nach rechts ab
    Die empfohlene Route führt, sobald die Ausfahrspur da ist, vom
    Fahrzeug aus hinüber – und wandert mit, wenn das Fahrzeug wechselt.
    """
    S = 3.6                  # Spurbreite
    SPUR_AUF, SPUR_VOLL = 250.0, 290.0
    WECHSEL_AB, WECHSEL_BIS = 300.0, 340.0
    AUSFAHRT_BEI = 400.0
    ZYKLUS = 460.0
    SCHILDER = [(120.0, 120), (230.0, 100), (370.0, 80)]   # (z, km/h) rechts am Rand

    def __init__(self, tempo_kmh: float = 80.0, land: str = "DE", klasse: str = "autobahn"):
        self.tempo = tempo_kmh / 3.6
        self.start = time.monotonic()
        self.land, self.klasse = land, klasse

    # Fahrzeug -------------------------------------------------------------
    def fahrzeug_x(self, z):
        return self.S * glatt((z - self.WECHSEL_AB) / (self.WECHSEL_BIS - self.WECHSEL_AB))

    def fahrzeug(self, g: float) -> tuple[float, float]:
        """Seitliche Lage und Gierwinkel (rad) des Fahrzeugs bei gefahrener Strecke g."""
        x = float(self.fahrzeug_x(g))
        dx = float(self.fahrzeug_x(g + 0.5) - self.fahrzeug_x(g - 0.5))
        return x, math.atan2(dx, 1.0)

    # Strecke --------------------------------------------------------------
    def rampe(self, t):
        """Seitlicher Versatz der Ausfahrt t Meter nach dem Abzweig."""
        t = np.asarray(t, float)
        k = 0.0018
        return np.where(t > 120, k * 120 ** 2 + 2 * k * 120 * (t - 120), k * np.maximum(t, 0) ** 2)

    def route_welt(self, g: float) -> np.ndarray:
        """Empfohlene Route ab dem Fahrzeug, in Weltkoordinaten."""
        xv, _ = self.fahrzeug(g)
        pkt = []
        z_ab = max(g + 12, self.SPUR_VOLL - 15)          # wechseln, sobald die Spur da ist
        lang = max(35.0, self.tempo * 2.0)
        for z in np.arange(g, self.AUSFAHRT_BEI, 2.0):
            if g + 300 < self.SPUR_AUF:                    # Ausfahrspur noch weit weg
                x = xv
            else:
                x = xv + (self.S - xv) * glatt((z - z_ab) / lang)
            pkt.append((x, z))
        t = np.arange(0, 220, 2.0)
        pkt += list(zip(self.S + self.rampe(t), self.AUSFAHRT_BEI + t))
        return np.array(pkt, float)

    def in_fahrzeug(self, xz: np.ndarray, g: float) -> np.ndarray:
        """Welt -> Fahrzeug (x rechts, z vorwärts)."""
        xv, gier = self.fahrzeug(g)
        d = xz - np.array([xv, g])
        c, s = math.cos(gier), math.sin(gier)
        return np.stack([d[:, 0] * c - d[:, 1] * s, d[:, 0] * s + d[:, 1] * c], axis=1)

    def lage(self, gefahren_m: float | None = None) -> Lage:
        if gefahren_m is None:
            gefahren_m = ((time.monotonic() - self.start) * self.tempo) % self.ZYKLUS
        g = gefahren_m
        pfad = self.in_fahrzeug(self.route_welt(g), g)
        xv, _ = self.fahrzeug(g)
        return Lage(
            pfad=pfad,
            manoever_s=max(0.0, self.AUSFAHRT_BEI - g),
            tafel="Heidelberg",
            spuren=[
                {"richtungen": ["geradeaus"], "empfohlen": False},
                {"richtungen": ["geradeaus"], "empfohlen": False},
                {"richtungen": ["geradeaus"], "empfohlen": False},
                {"richtungen": ["rechts"], "empfohlen": True},
            ],
            tempo_kmh=self.tempo * 3.6,
            aktuelle_spur=3 if xv > self.S / 2 else 2,
            spurwechsel_m=(self.S - xv) if g < self.AUSFAHRT_BEI else 0.0,
            strassen_winkel=-self.fahrzeug(g)[1],
            zielspur_ab_m=max(0.0, self.SPUR_VOLL - g),
            land=self.land,
            tafel_klasse=self.klasse,
        )

    def hintergrund(self, kam: Kamera, g: float) -> np.ndarray:
        """Synthetische Fahrbahn als Kamerabild-Ersatz (im Fahrzeugsystem gezeichnet)."""
        b = np.zeros((kam.hoehe, kam.breite, 3), np.uint8)
        b[:] = (90, 70, 50)
        horizont = int(kam.hoehe / 2 - kam.f * math.tan(math.radians(kam.neigung_grad)))
        b[horizont:] = (60, 90, 60)
        S = self.S
        weiss, asphalt = (230, 230, 230), (70, 70, 70)

        def poly(xz):
            v = self.in_fahrzeug(np.array(xz, float), g)
            v = v[v[:, 1] > 0.8]
            if len(v) < 3:
                return None
            uv, _ = kam.projiziere(np.stack([v[:, 0], np.zeros(len(v)), v[:, 1]], axis=1))
            return uv.astype(np.int32)

        def flaeche(links, rechts, farbe):
            p = poly(list(links) + list(rechts)[::-1])
            if p is not None:
                cv2.fillPoly(b, [p], farbe, cv2.LINE_AA)

        def linie(xs, zs, breite=0.12):
            flaeche(zip(xs - breite, zs), zip(xs + breite, zs), weiss)

        zs = np.arange(max(0, g - 2), g + 600, 3.0)
        aussen_l = np.full_like(zs, -2.5 * S)
        # rechter Rand: öffnet sich für die Ausfahrspur, danach Ausfahrt
        offen = np.clip((zs - self.SPUR_AUF) / (self.SPUR_VOLL - self.SPUR_AUF), 0, 1)
        rand_r = 0.5 * S + S * offen
        rand_r = np.where(zs > self.AUSFAHRT_BEI + 30, 0.5 * S, rand_r)
        flaeche(zip(aussen_l, zs), zip(rand_r, zs), asphalt)
        t = np.arange(0, 220, 3.0)
        rx = S + self.rampe(t)
        rz = self.AUSFAHRT_BEI + t
        flaeche(zip(rx - 0.5 * S, rz), zip(rx + 0.5 * S, rz), asphalt)
        linie(aussen_l, zs)
        linie(rx + 0.5 * S, rz)
        linie(rx[8:] - 0.5 * S, rz[8:])
        zr = zs[(zs < self.SPUR_AUF) | (zs > self.AUSFAHRT_BEI + 25)]
        linie(np.full_like(zr, 0.5 * S), zr)
        zr = zs[(zs >= self.SPUR_AUF) & (zs <= self.AUSFAHRT_BEI + 30)]
        linie(rand_r[(zs >= self.SPUR_AUF) & (zs <= self.AUSFAHRT_BEI + 30)], zr)
        # Tempolimit-Schilder rechts am Rand (2,2 m hoch, 0,75 m groß)
        from .schilder import schild_sprite
        for z_s, wert in self.SCHILDER:
            v = self.in_fahrzeug(np.array([[1.5 * S + 2.5, z_s]]), g)[0]
            if v[1] < 4:
                continue
            uv, ok = kam.projiziere(np.array([[v[0], 2.2, v[1]], [v[0] + 0.75, 2.2, v[1]]]))
            px = int(abs(uv[1, 0] - uv[0, 0]))
            if ok.all() and 6 <= px <= 300:
                sp = cv2.resize(schild_sprite(wert, 128), (px, px), interpolation=cv2.INTER_AREA)
                x0, y0 = int(uv[0, 0] - px / 2), int(uv[0, 1] - px / 2)
                if 0 <= x0 and 0 <= y0 and x0 + px < kam.breite and y0 + px < kam.hoehe:
                    a = sp[:, :, 3:4] / 255.0
                    ziel = b[y0:y0 + px, x0:x0 + px]
                    ziel[:] = (ziel * (1 - a) + sp[:, :, 2::-1] * a).astype(np.uint8)
        # gestrichelte Linien, die mitwandern
        for spur_x, strich, luecke, z_von, z_bis, breite in (
            (-1.5 * S, 6, 12, 0, 1e9, 0.08), (-0.5 * S, 6, 12, 0, 1e9, 0.08),
            (0.5 * S, 3, 3, self.SPUR_AUF, self.AUSFAHRT_BEI + 25, 0.2),   # breiter Strich zur Ausfahrspur
        ):
            for z0 in np.arange(g - (g % (strich + luecke)), g + 300, strich + luecke):
                if z_von <= z0 <= z_bis:
                    flaeche([(spur_x - breite, z0), (spur_x - breite, z0 + strich)],
                            [(spur_x + breite, z0), (spur_x + breite, z0 + strich)], weiss)
        return b
def hintergrund_pfad(kam: Kamera, lage: Lage) -> np.ndarray:
    """Fahrbahn entlang der echten Route als Kamerabild-Ersatz (Go-Betrieb ohne Kamera)."""
    b = np.zeros((kam.hoehe, kam.breite, 3), np.uint8)
    b[:] = (90, 70, 50)
    horizont = int(kam.hoehe / 2 - kam.f * math.tan(math.radians(kam.neigung_grad)))
    b[horizont:] = (60, 90, 60)
    pfad = lage.pfad[lage.pfad[:, 1] > -5]
    if len(pfad) < 2:
        return b
    n = max(2, len(lage.spuren))
    eigene = lage.aktuelle_spur if lage.aktuelle_spur is not None else n - 1
    d = np.gradient(pfad, axis=0)
    d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6)[:, None]
    rechts = np.stack([d[:, 1], -d[:, 0]], axis=1)
    S = 3.6

    def band(a, c, farbe):
        l, r = pfad + rechts * a, pfad + rechts * c
        pts = np.concatenate([l, r[::-1]])
        pts = pts[pts[:, 1] > 0.8]
        if len(pts) > 2:
            uv, _ = kam.projiziere(np.stack([pts[:, 0], np.zeros(len(pts)), pts[:, 1]], axis=1))
            cv2.fillPoly(b, [uv.astype(np.int32)], farbe, cv2.LINE_AA)

    links_rand, rechts_rand = -(eigene + 0.5) * S, (n - eigene - 0.5) * S
    band(links_rand, rechts_rand, (70, 70, 70))
    band(links_rand, links_rand + 0.15, (230, 230, 230))
    band(rechts_rand - 0.15, rechts_rand, (230, 230, 230))
    return b


# --- Zeichnen ---------------------------------------------------------------
def entlang(pfad: np.ndarray, s: float) -> tuple[np.ndarray, np.ndarray]:
    """Punkt und Richtung (Einheitsvektor) bei Bogenlänge s entlang des Pfads."""
    d = np.diff(pfad, axis=0)
    l = np.hypot(d[:, 0], d[:, 1])
    kum = np.concatenate([[0], np.cumsum(l)])
    s = float(np.clip(s, 0, kum[-1] - 1e-6))
    i = int(np.searchsorted(kum, s, side="right") - 1)
    i = min(i, len(d) - 1)
    t = (s - kum[i]) / max(l[i], 1e-6)
    return pfad[i] + t * d[i], d[i] / max(l[i], 1e-6)


def bogenlaenge_bis_vorn(pfad: np.ndarray) -> float:
    """Bogenlänge, an der der Pfad z=0 (Fahrzeugfront) erreicht."""
    d = np.diff(pfad, axis=0)
    kum = np.concatenate([[0], np.cumsum(np.hypot(d[:, 0], d[:, 1]))])
    i = int(np.argmax(pfad[:, 1] >= 0))
    return float(kum[i])


_BOXEN: list = []


def _chevron(overlay, m, richtung, groesse):
    """Ein Chevron (>) im Bild: Mitte m, Spitze in `richtung`."""
    quer = np.array([-richtung[1], richtung[0]])
    a, w, t = 0.45 * groesse, 0.6 * groesse, 0.38 * groesse
    spitze = m + richtung * a
    fl, fr = m - richtung * a + quer * w, m - richtung * a - quer * w
    poly = np.array([fl, spitze, fr, fr + richtung * t, spitze - richtung * t, fl + richtung * t], np.int32)
    _BOXEN.append(cv2.boundingRect(poly))
    cv2.fillPoly(overlay, [poly], DESIGN.bgr(DESIGN.akzent), cv2.LINE_AA)
    hell = tuple(min(255, int(c * 0.4 + 255 * 0.6)) for c in DESIGN.bgr(DESIGN.akzent))
    cv2.polylines(overlay, [poly], True, hell, max(2, int(groesse / 22)), cv2.LINE_AA)


def _bildrichtung(kam: Kamera, p, r, hoehe=0.5):
    """Bildpunkt von p und Einheitsrichtung im Bild für die Weltrichtung r."""
    uv, sicht = kam.projiziere(np.array([[p[0], hoehe, p[1]], [p[0] + r[0], hoehe, p[1] + r[1]]]))
    d = uv[1] - uv[0]
    return uv[0], d / max(np.hypot(*d), 1e-6), bool(sicht.all())


def zeichne_pfeilkette(bild, kam: Kamera, lage: Lage, overlay):
    """Pfeilkette wie im Vorbild – zwei Formen:

    1. Spurwechsel nötig (Route liegt am Manöver seitlich versetzt): eine
       waagerechte Reihe >>>> von der eigenen Spur hinüber zur Zielspur, dort,
       wo die Route hinüberführt. Beim Wechseln wird sie kürzer.
    2. In der richtigen Spur: eine Kette entlang der Route bis ins Manöver.
    Alles liegt in Fahrbahnkoordinaten und wandert deshalb mit dem Bild.
    """
    if lage.manoever_s > 320:
        return
    pfad = lage.pfad
    s0 = bogenlaenge_bis_vorn(pfad)
    manoever = s0 + lage.manoever_s
    versatz = lage.spurwechsel_m
    if abs(versatz) > 0.6:
        # Reihe quer zur Straße, in einer Tiefe, die mit dem Tempo wächst
        z = max(lage.tempo_kmh / 3.6 * 1.0, 16.0, lage.zielspur_ab_m + 4)
        if z > 160:
            return
        z = float(min(z, max(16.0, lage.manoever_s)))
        seite = 1.0 if versatz > 0 else -1.0
        c, si = math.cos(lage.strassen_winkel), math.sin(lage.strassen_winkel)
        vor, quer = np.array([si, c]), np.array([c, -si])      # Straße vorwärts / rechts
        groesse = float(np.clip(kam.f * 1.5 / z, 12, 120))
        for q in np.arange(0.4 * seite, versatz + 0.2 * seite, 0.9 * seite):
            m, richtung, ok = _bildrichtung(kam, vor * z + quer * q, quer * seite)
            if ok:
                _chevron(overlay, m, richtung, groesse)
        return
    # in der richtigen Spur: Kette nach vorn, folgt der Ausfahrt
    for s in np.arange(max(s0 + 10, manoever - 45), manoever + 30, 7.0)[::-1]:
        p, r = entlang(pfad, s)
        m, richtung, ok = _bildrichtung(kam, p, r)
        if ok:
            _chevron(overlay, m, richtung, float(np.clip(kam.f * 1.1 / max(p[1], 1), 8, 110)))


def _tafel_sprite(text: str, px: int, land: str, klasse: str, richtung: str = "rechts") -> np.ndarray:
    """Wegweiser-Tafel als RGBA: landestypische Farbe, Form und Schrift aus dem Design-Schema."""
    d = DESIGN
    hg, vg = schildfarben(land, klasse)
    fnt = d.font(d.schrift_anzeige, px)
    l, o, r, u = fnt.getbbox(text)
    tw, th = r - l, u - o
    pfeil = int(px * 1.0)
    rand = int(px * 0.55)
    w, h = tw + pfeil + rand * 3, int(px * 1.9)
    sch = int(px * 0.35)
    img = Image.new("RGBA", (w + 2 * sch, h + 2 * sch), (0, 0, 0, 0))
    schatten = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(schatten).rounded_rectangle((sch, sch + sch // 2, sch + w, sch + h + sch // 2),
                                               radius=d.radius * px // 30 + 4, fill=(0, 0, 0, 120))
    img = Image.alpha_composite(img, schatten.filter(ImageFilter.GaussianBlur(sch / 2)))
    dr = ImageDraw.Draw(img)
    rad = d.radius * px // 30 + 4
    dr.rounded_rectangle((sch, sch, sch + w, sch + h), radius=rad, fill=(*hg, 235))
    hell = tuple(min(255, int(c * 0.5 + 127)) for c in hg) if sum(hg) < 600 else (60, 60, 60)
    dr.rounded_rectangle((sch, sch, sch + w, sch + h), radius=rad, outline=(*hell, 255), width=max(1, px // 18))
    dr.text((sch + rand - l, sch + (h - th) // 2 - o), text, font=fnt, fill=(*vg, 255))
    # Abbiegepfeil in Manöverrichtung
    ax, ay = sch + w - rand - pfeil, sch + h // 2
    st = max(2, px // 8)
    mx = ax + pfeil * 0.5
    {"links": _pfeil_links, "gerade": _pfeil_gerade}.get(richtung, _pfeil_rechts)(
        dr, mx + (pfeil * 0.15 if richtung == "links" else -pfeil * 0.15 if richtung == "rechts" else 0),
        ay + pfeil * 0.1, pfeil, (*vg, 255), st)
    return np.array(img)


def zeichne_tafel(bild, kam: Kamera, lage: Lage):
    """Wegweiser-Tafel über dem Manöverpunkt; wächst beim Näherkommen, klebt dann oben."""
    if not lage.tafel or lage.manoever_s > 400:
        return
    s0 = bogenlaenge_bis_vorn(lage.pfad)
    p, _ = entlang(lage.pfad, s0 + lage.manoever_s)
    uv, sicht = kam.projiziere(np.array([[p[0], 4.5, max(p[1], 1)]]))
    if not sicht[0] or lage.manoever_s < 40:
        skala, cx, cy = 1.0, kam.breite * 0.38, kam.hoehe * 0.13      # oben festkleben
    else:
        skala = float(np.clip(40.0 / max(lage.manoever_s, 1), 0.35, 1.0))
        cx, cy = uv[0]
    px = int(round(44 * skala / 2) * 2)                                # Stufen -> Cache trifft
    sprite = zwischengespeichert(("tafel", lage.tafel, px, DESIGN.name, lage.land, lage.tafel_klasse, lage.richtung),
                                 lambda: vorbereiten(_tafel_sprite(lage.tafel, px, lage.land, lage.tafel_klasse, lage.richtung)))
    if sprite is None:
        return
    h, w = sprite[2].shape[:2]
    x = int(np.clip(cx - w / 2, 4, kam.breite - w - 4)) - sprite[0]
    y = int(np.clip(cy - h / 2, 4, kam.hoehe - h - 4)) - sprite[1]
    einblenden(bild, sprite, x, y)


def _pfeil_rechts(dr, x, y, g, farbe, st):
    dr.line([(x, y + g * 0.5), (x, y), (x + g * 0.4, y - g * 0.4)], fill=farbe, width=st, joint="curve")
    dr.polygon([(x + g * 0.62, y - g * 0.62), (x + g * 0.18, y - g * 0.52), (x + g * 0.52, y - g * 0.18)], fill=farbe)


def _pfeil_links(dr, x, y, g, farbe, st):
    dr.line([(x, y + g * 0.5), (x, y), (x - g * 0.4, y - g * 0.4)], fill=farbe, width=st, joint="curve")
    dr.polygon([(x - g * 0.62, y - g * 0.62), (x - g * 0.18, y - g * 0.52), (x - g * 0.52, y - g * 0.18)], fill=farbe)


def _pfeil_gerade(dr, x, y, g, farbe, st):
    dr.line([(x, y + g * 0.5), (x, y - g * 0.25)], fill=farbe, width=st)
    dr.polygon([(x, y - g * 0.6), (x - g * 0.22, y - g * 0.2), (x + g * 0.22, y - g * 0.2)], fill=farbe)


def _leiste_sprite(text: str, spuren: tuple, aktuell, breite: int, richtung: str = "rechts") -> np.ndarray:
    """Untere Leiste: Manöver + Entfernung links, Spurleiste mittig – halbtransparente Pillen."""
    d = DESIGN
    hoehe = 92
    img = Image.new("RGBA", (breite, hoehe), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    fnt = d.font(d.schrift_zahlen, 34)
    l, o, r, u = fnt.getbbox(text)
    pw = (r - l) + 90
    dr.rounded_rectangle((16, 14, 16 + pw, hoehe - 14), radius=d.radius + 6, fill=(*d.flaeche, 170))
    {"links": _pfeil_links, "gerade": _pfeil_gerade}.get(richtung, _pfeil_rechts)(dr, 44, hoehe // 2 + 4, 30, (*d.text, 255), 5)
    dr.text((76 - l, (hoehe - (u - o)) // 2 - o), text, font=fnt, fill=(*d.text, 255))
    if spuren:
        bw = 40
        sw = len(spuren) * bw + 24
        x0 = breite // 2 - sw // 2
        dr.rounded_rectangle((x0, 10, x0 + sw, hoehe - 10), radius=d.radius + 6, fill=(*d.flaeche, 170))
        for i, (art, empfohlen) in enumerate(spuren):
            xa = x0 + 12 + i * bw
            if empfohlen:
                dr.rounded_rectangle((xa + 3, 18, xa + bw - 3, hoehe - 26), radius=6, fill=(*d.akzent, 255))
            farbe = (*(d.akzent_text if empfohlen else d.text_gedaempft), 255)
            mx, my = xa + bw // 2, hoehe // 2 - 4
            if art == "rechts":
                _pfeil_rechts(dr, mx - 5, my + 4, 26, farbe, 4)
            elif art == "links":
                _pfeil_links(dr, mx + 5, my + 4, 26, farbe, 4)
            else:
                _pfeil_gerade(dr, mx, my + 4, 26, farbe, 4)
            if i:
                dr.line([(xa, 22), (xa, hoehe - 30)], fill=(*d.text_gedaempft, 120), width=1)
            if aktuell == i:
                dr.polygon([(mx, hoehe - 22), (mx - 7, hoehe - 12), (mx + 7, hoehe - 12)], fill=(*d.text, 255))
    return np.array(img)


def zeichne_unten(bild, kam: Kamera, lage: Lage, sprache: str = "de"):
    t = TEXTE.get(sprache, TEXTE["de"])
    dist = lage.manoever_s
    text = f"{dist / 1000:.1f} {t['km']}" if dist >= 1000 else f"{int(round(dist / 10) * 10)} {t['m']}"
    spuren = tuple((s["richtungen"][0], bool(s["empfohlen"])) for s in lage.spuren)
    key = ("leiste", text, spuren, lage.aktuelle_spur, kam.breite, DESIGN.name, lage.richtung)
    sprite = zwischengespeichert(key, lambda: vorbereiten(_leiste_sprite(text, spuren, lage.aktuelle_spur, kam.breite, lage.richtung)))
    einblenden(bild, sprite, 0, kam.hoehe - 92)


def rendere(bild: np.ndarray, kam: Kamera, lage: Lage) -> np.ndarray:
    _BOXEN.clear()
    overlay = np.zeros_like(bild)
    zeichne_pfeilkette(bild, kam, lage, overlay)
    if _BOXEN:
        # nur im Bereich der Chevrons rechnen (plus Rand fürs Leuchten)
        r = 28
        x0 = max(0, min(b[0] for b in _BOXEN) - r)
        y0 = max(0, min(b[1] for b in _BOXEN) - r)
        x1 = min(bild.shape[1], max(b[0] + b[2] for b in _BOXEN) + r)
        y1 = min(bild.shape[0], max(b[1] + b[3] for b in _BOXEN) + r)
        ov, bi = overlay[y0:y1, x0:x1], bild[y0:y1, x0:x1]
        h, w = ov.shape[:2]
        klein = cv2.resize(ov, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
        glow = cv2.resize(cv2.GaussianBlur(klein, (0, 0), 2.5), (w, h))
        cv2.add(bi, glow, dst=bi)                                       # Leuchten
        maske = cv2.cvtColor(ov, cv2.COLOR_BGR2GRAY) > 0
        misch = cv2.addWeighted(bi, 0.2, ov, 0.8, 0)
        np.copyto(bi, misch, where=maske[:, :, None])
    zeichne_tafel(bild, kam, lage)
    zeichne_unten(bild, kam, lage)
    return bild


