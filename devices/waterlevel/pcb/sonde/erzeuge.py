#!/usr/bin/env python3
"""Erzeugt die 50-cm-Sonde des Wasserstandssensors (KiCad 7–10, pcbnew-API).

Aufruf (KiCad muss installiert sein):
    python3 erzeuge.py                 -> sonde.kicad_pcb
    ./fertigung.sh                     -> Gerber, Bohrdaten, Vorschau

Aufbau (alle Maße in mm), abgeleitet aus der ausgemessenen Testplatine v2
(Messung 02.01.2027, siehe ../testplatine/README.md):
- Kopf (trocken, 30 x 38): XIAO ESP32S3, R1 (Messbahn) und R2 (Leerkanal) je
  470 Ω bedrahtet stehend direkt am Pin, Stiftleiste J1 für 5 V/GND, zwei M3-Löcher.
- Finger: 14 mm breit, Messbahn 0,2 mm mittig (GPIO1/D0), GND-Streifen links und
  rechts auf Vorder- und Rückseite (1,5 mm Abstand), unter der Messbahn kein
  Kupfer, im Nassbereich keine Durchkontaktierungen, Kupfer endet 3 mm vor der
  Unterkante. Skala (cm) und Schnittmarken alle 5 cm auf der Rückseite.
- Leerkanal (GPIO7/D8): endet im Kopf, misst nur Grundkapazität/Drift.
"""
import os
import pcbnew

HIER = os.path.dirname(os.path.abspath(__file__))
FP_LIB = "/usr/share/kicad/footprints"

# ---------------------------------------------------------------- Parameter
KOPF_B, KOPF_H = 30.0, 38.0     # Kopf (trocken)
FINGER_B = 14.0                 # wie Testplatine (GND-Streifen je ~5 mm)
MESSLAENGE = 500.0              # nutzbare Messlänge (Skala 0 … 50 cm)
UNTEN_FREI = 3.0                # Kupfer endet so weit vor der Unterkante
UEBERGANG = 3.0                 # Kopf-Unterkante bis Beginn der vollen Messbahn
HOEHE = KOPF_H + UEBERGANG + MESSLAENGE + UNTEN_FREI
RAND_CU = 0.6
SPALT = 1.5
MESSBAHN = 0.20
ZULEITUNG = 0.18                # Espressif: Zuleitung <= 0,18 mm
WIDERSTAND = "470"

FX0 = (KOPF_B - FINGER_B) / 2   # linke Fingerkante
XM = KOPF_B / 2                 # Mitte (Messbahn)
MESS_OBEN = KOPF_H + UEBERGANG
MESS_UNTEN = HOEHE - UNTEN_FREI # = Skala 0

mm = pcbnew.FromMM


def P(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


board = pcbnew.BOARD()
ds = board.GetDesignSettings()
ds.SetCopperLayerCount(2)
ds.m_TrackMinWidth = mm(0.127)
ds.m_MinClearance = mm(0.2)
ds.m_CopperEdgeClearance = mm(0.5)
nc = ds.m_NetSettings.GetDefaultNetclass() if hasattr(ds.m_NetSettings, "GetDefaultNetclass") \
    else ds.m_NetSettings.m_DefaultNetClass
nc.SetClearance(mm(0.3))
nc.SetTrackWidth(mm(ZULEITUNG))

nets = {}


def net(name):
    if name not in nets:
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
        nets[name] = n
    return nets[name]


def spur(a, b, breite, lage, netz):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(P(*a))
    t.SetEnd(P(*b))
    t.SetWidth(mm(breite))
    t.SetLayer(lage)
    t.SetNet(net(netz))
    board.Add(t)


def flaeche(x0, y0, x1, y1, lage, netz, schraffur=False, prioritaet=0):
    z = pcbnew.ZONE(board)
    z.SetAssignedPriority(prioritaet) if hasattr(z, "SetAssignedPriority") else z.SetPriority(prioritaet)
    z.SetLayer(lage)
    z.SetNet(net(netz))
    ol = z.Outline()
    ol.NewOutline()
    for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        ol.Append(mm(x), mm(y))
    z.SetMinThickness(mm(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    if schraffur:
        z.SetLocalClearance(mm(1.0))
        z.SetFillMode(pcbnew.ZONE_FILL_MODE_HATCH_PATTERN)
        z.SetHatchThickness(mm(0.3))
        z.SetHatchGap(mm(1.5))
    board.Add(z)
    return z


def via(x, y, netz):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(P(x, y))
    v.SetWidth(mm(0.6))
    v.SetDrill(mm(0.3))
    v.SetNet(net(netz))
    board.Add(v)


def linie(a, b, lage, breite=0.15):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(P(*a))
    s.SetEnd(P(*b))
    s.SetLayer(lage)
    s.SetWidth(mm(breite))
    board.Add(s)


def text(t, x, y, groesse=1.0, lage=pcbnew.F_SilkS, drehung=0):
    tx = pcbnew.PCB_TEXT(board)
    tx.SetText(t)
    tx.SetPosition(P(x, y))
    tx.SetLayer(lage)
    tx.SetTextSize(P(groesse, groesse))
    tx.SetTextThickness(mm(groesse * 0.15))
    if drehung:
        tx.SetTextAngle(pcbnew.EDA_ANGLE(drehung, pcbnew.DEGREES_T))
    if lage == pcbnew.B_SilkS:
        tx.SetMirrored(True)
    board.Add(tx)


def bauteil(lib, name, ref, x, y, drehung=0, wert=""):
    fp = pcbnew.FootprintLoad(os.path.join(FP_LIB, lib + ".pretty"), name)
    fp.SetReference(ref)
    fp.SetValue(wert or name)
    fp.SetPosition(P(x, y))
    if drehung:
        fp.SetOrientationDegrees(drehung)
    fp.Value().SetVisible(False)
    board.Add(fp)
    return fp


def pad_mm(p):
    return pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)


# ---------------------------------------------------------------- Umriss
umriss = [(0, 0), (KOPF_B, 0), (KOPF_B, KOPF_H), (FX0 + FINGER_B, KOPF_H),
          (FX0 + FINGER_B, HOEHE), (FX0, HOEHE), (FX0, KOPF_H), (0, KOPF_H)]
for a, b in zip(umriss, umriss[1:] + umriss[:1]):
    linie(a, b, pcbnew.Edge_Cuts, 0.1)

# ---------------------------------------------------------------- XIAO ESP32S3
# Stiftleisten 2x7, Raster 2,54, Reihenabstand 15,24 (Seeeds KiCad-Bibliothek),
# Belegung aus arduino-esp32 variants/XIAO_ESP32S3/pins_arduino.h (wie Testplatine).
# Um 90° gedreht: USB-C zeigt nach oben über die Kopfkante, Reihe D0..D6 rechts.
XIAO_X, XIAO_Y = 15.0, 11.5
REIHE = 7.62
XIAO_PINS = {
    1: ("D0", 1), 2: ("D1", 2), 3: ("D2", 3), 4: ("D3", 4), 5: ("D4", 5),
    6: ("D5", 6), 7: ("D6", 43), 8: ("D7", 44), 9: ("D8", 7), 10: ("D9", 8),
    11: ("D10", 9), 12: ("3V3", None), 13: ("GND", None), 14: ("5V", None),
}


def xiao_pos(nr):
    # Pins 1..7 rechte Reihe von oben nach unten, 14..8 linke Reihe von oben nach unten
    if nr <= 7:
        return XIAO_X + REIHE, XIAO_Y - REIHE + (nr - 1) * 2.54
    return XIAO_X - REIHE, XIAO_Y - REIHE + (14 - nr) * 2.54


u1 = pcbnew.FOOTPRINT(board)
u1.SetReference("U1")
u1.SetValue("XIAO ESP32S3")
u1.SetPosition(P(XIAO_X, XIAO_Y))
u1.Reference().SetVisible(False)
u1.Value().SetVisible(False)
board.Add(u1)
PIN_NETZ = {1: "S_PIN", 9: "R_PIN", 13: "GND", 14: "+5V"}
for nr, (name, gpio) in XIAO_PINS.items():
    pad = pcbnew.PAD(u1)
    pad.SetNumber(str(nr))
    pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
    pad.SetShape(pcbnew.PAD_SHAPE_RECT if nr == 1 else pcbnew.PAD_SHAPE_CIRCLE)
    pad.SetSize(P(1.7, 1.7))
    pad.SetDrillSize(P(1.0, 1.0))
    pad.SetLayerSet(pad.PTHMask())
    u1.Add(pad)
    x_, y_ = xiao_pos(nr)
    if hasattr(pad, "SetPos0"):
        pad.SetPos0(P(x_ - XIAO_X, y_ - XIAO_Y))
    elif hasattr(pad, "SetFPRelativePosition"):
        pad.SetFPRelativePosition(P(x_ - XIAO_X, y_ - XIAO_Y))
    pad.SetPosition(P(x_, y_))
    if nr in PIN_NETZ:
        pad.SetNet(net(PIN_NETZ[nr]))
# Umriss des Moduls (17,8 x 21) und USB-Markierung
mx0, mx1 = XIAO_X - 8.9, XIAO_X + 8.9
my0, my1 = XIAO_Y - 10.55, XIAO_Y + 10.425
for a_, b_ in [((mx0, my0), (mx1, my0)), ((mx1, my0), (mx1, my1)),
               ((mx1, my1), (mx0, my1)), ((mx0, my1), (mx0, my0))]:
    linie(a_, b_, pcbnew.F_SilkS, 0.15)
text("USB", XIAO_X, my0 + 1.6, 0.9)
text("XIAO ESP32S3", XIAO_X, XIAO_Y, 0.9, drehung=90)
text("D0", xiao_pos(1)[0] - 2.2, xiao_pos(1)[1], 0.8)
text("5V", xiao_pos(14)[0] + 2.2, xiao_pos(14)[1], 0.8)

# ---------------------------------------------------------------- Widerstände
# stehend, Raster 2,54; (x, y) = Pad unter dem Körper (Kreis im Bestückungsdruck)


def widerstand(ref, x, y, pin_netz, bahn_netz, drehung=90):
    r = bauteil("Resistor_THT", "R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical",
                ref, x, y, drehung=drehung, wert=WIDERSTAND)
    r.Reference().SetVisible(False)
    key = (lambda p: p.GetPosition().y) if drehung == 90 else (lambda p: p.GetPosition().x)
    pads = sorted(r.Pads(), key=key)
    pads[0].SetNet(net(pin_netz))
    pads[1].SetNet(net(bahn_netz))
    return pad_mm(pads[0]), pad_mm(pads[1])


# R1 direkt neben D0 (Espressif: Serienwiderstand nah am Pin), dann Messbahn-Zuleitung
x_d0, y_d0 = xiao_pos(1)
r1_pin, r1_bahn = widerstand("R1", 25.5, y_d0 + 2.54, "S_PIN", "S")
spur((x_d0, y_d0), r1_pin, ZULEITUNG, pcbnew.F_Cu, "S_PIN")
spur(r1_bahn, (r1_bahn[0], 30.0), ZULEITUNG, pcbnew.F_Cu, "S")
spur((r1_bahn[0], 30.0), (XM, 30.0), ZULEITUNG, pcbnew.F_Cu, "S")
spur((XM, 30.0), (XM, MESS_OBEN), ZULEITUNG, pcbnew.F_Cu, "S")
spur((XM, MESS_OBEN), (XM, MESS_UNTEN), MESSBAHN, pcbnew.F_Cu, "S")
text("R1", 28.2, r1_pin[1] + 1.27, 0.8, drehung=90)

# R2 direkt neben D8 (Leerkanal), kurzer Stummel im Kopf
x_d8, y_d8 = xiao_pos(9)
r2_pin, r2_bahn = widerstand("R2", 4.5, y_d8 + 2.54, "R_PIN", "R")
spur((x_d8, y_d8), r2_pin, ZULEITUNG, pcbnew.F_Cu, "R_PIN")
spur(r2_bahn, (r2_bahn[0], 30.0), ZULEITUNG, pcbnew.F_Cu, "R")
spur((r2_bahn[0], 30.0), (8.0, 30.0), ZULEITUNG, pcbnew.F_Cu, "R")
text("R2", 1.8, r2_pin[1] + 1.27, 0.8, drehung=90)
text("leer", 5.0, 31.8, 0.8)

# J1: 5 V / GND zum Anlöten einer Versorgung (z. B. 12->5-V-Wandler) statt USB
j1 = bauteil("Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical", "J1",
             10.0, 26.0, drehung=90)
j1.Reference().SetVisible(False)
jp = sorted(j1.Pads(), key=lambda p: p.GetPosition().x)
jp[0].SetNet(net("+5V"))
jp[1].SetNet(net("GND"))
text("5V", 10.0, 28.0, 0.8)
text("GND", 12.9, 28.0, 0.8)
# 5V: XIAO Pin 14 -> unter dem Modul senkrecht nach unten -> J1 (Rückseite)
x5, y5 = xiao_pos(14)
p5 = pad_mm(jp[0])
spur((x5, y5), (p5[0], y5), 0.5, pcbnew.B_Cu, "+5V")
spur((p5[0], y5), p5, 0.5, pcbnew.B_Cu, "+5V")

# GND im Kopf: Rückseite schraffiert (verbindet XIAO-GND, J1 und die Streifen)
flaeche(0.5, 2.0, KOPF_B - 0.5, KOPF_H - 0.5, pcbnew.B_Cu, "GND", schraffur=True)

# ---------------------------------------------------------------- Finger
innen = MESSBAHN / 2 + SPALT
for a, b in ((FX0 + RAND_CU, XM - innen), (XM + innen, FX0 + FINGER_B - RAND_CU)):
    flaeche(a, KOPF_H - 2.0, b, MESS_UNTEN, pcbnew.F_Cu, "GND", prioritaet=1)
    flaeche(a, KOPF_H - 2.0, b, MESS_UNTEN, pcbnew.B_Cu, "GND", prioritaet=1)
    via((a + b) / 2, KOPF_H - 1.0, "GND")          # nur im trockenen Kopf

# Skala auf der Rückseite: Strich je cm, Zahl je 5 cm, Schnittmarke je 5 cm
for k in range(0, int(MESSLAENGE / 10) + 1):
    y = MESS_UNTEN - k * 10
    lang = 3.0 if k % 5 == 0 else 1.5
    linie((FX0 + FINGER_B - 0.3 - lang, y), (FX0 + FINGER_B - 0.3, y), pcbnew.B_SilkS, 0.15)
    if k % 5 == 0 and k:
        text(f"{k}", FX0 + 4.0, y, 1.0, pcbnew.B_SilkS)
        # Schnittmarke über die ganze Breite (Vorderseite, dünn): hier kürzen
        linie((FX0 + 0.3, y + 0.4), (FX0 + 1.8, y + 0.4), pcbnew.F_SilkS, 0.15)
        linie((FX0 + FINGER_B - 1.8, y + 0.4), (FX0 + FINGER_B - 0.3, y + 0.4), pcbnew.F_SilkS, 0.15)

# Befestigungslöcher M3 (nicht mit GND verbunden)
bauteil("MountingHole", "MountingHole_3.2mm_M3", "H1", 3.6, KOPF_H - 3.6)
bauteil("MountingHole", "MountingHole_3.2mm_M3", "H2", KOPF_B - 3.6, KOPF_H - 3.6)

text("Yapaia Wasserstand", XM, KOPF_H + 8.0, 1.0, drehung=90)
text("Sonde 50 cm v1", XM - 3.5, KOPF_H + 40.0, 1.0, drehung=90)
text("Skala: cm ab Bahnende", FX0 + 7.0, KOPF_H + 30.0, 0.8, pcbnew.B_SilkS, drehung=90)
text(f"R1/R2 {WIDERSTAND} Ohm", XM, KOPF_H - 3.0, 0.8, pcbnew.B_SilkS)

# ---------------------------------------------------------------- speichern, Zonen füllen
ziel = os.path.join(HIER, "sonde.kicad_pcb")
board.Save(ziel)
board = pcbnew.LoadBoard(ziel)
board.BuildConnectivity()
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
board.Save(ziel)
print(f"gespeichert: {ziel}  ({KOPF_B:.0f} x {HOEHE:.0f} mm)")
