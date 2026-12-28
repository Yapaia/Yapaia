from yapaia import bild
from yapaia.kalibrierung import Kalibrierung
from yapaia.spur import Spurerkennung


def test_findet_neigung_aus_fluchtpunkt():
    echt, demo = bild.Kamera(neigung_grad=6.0), bild.DemoFahrt()
    k = bild.Kamera(neigung_grad=0.0)
    kal = Kalibrierung(k, glaetten=0.2, hoehe_auto=False)
    for g in range(100, 260, 2):
        kal.aktualisieren(demo.hintergrund(echt, g))
    assert abs(k.neigung_grad - 6.0) < 0.5
    assert abs(k.gier_grad) < 0.5


def test_findet_drehung():
    echt, demo = bild.Kamera(neigung_grad=6.0, gier_grad=4.0), bild.DemoFahrt()
    k = bild.Kamera(neigung_grad=6.0)
    kal = Kalibrierung(k, glaetten=0.2, hoehe_auto=False)
    for g in range(100, 260, 2):
        kal.aktualisieren(demo.hintergrund(echt, g))
    assert abs(k.gier_grad - 4.0) < 0.8


def test_sichtgrenze_verschiebt_nahbereich():
    kam, demo = bild.Kamera(), bild.DemoFahrt()
    erk = Spurerkennung(kam)
    erk.sicht_z = 14.0
    sl = erk.erkenne(demo.hintergrund(kam, 150))
    assert erk.nah_bis < erk.hb and sl.sicher
    assert abs(sl.breite_m - 3.6) < 0.2
