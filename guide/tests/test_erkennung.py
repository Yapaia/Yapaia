"""Erkennungen auf der gezeichneten Demo-Fahrt (Schilder, Spurwechsel)."""
from yapaia import bild
from yapaia.schilder import Schilderkennung
from yapaia.spur import Spurerkennung
from yapaia.guide import spur_einrechnen


def test_tempolimits_der_demo_werden_gelesen():
    kam, demo, sk = bild.Kamera(), bild.DemoFahrt(), Schilderkennung()
    gelesen = []
    for g in range(0, 400, 2):
        neu = sk.erkenne(demo.hintergrund(kam, g))
        if neu:
            gelesen.append(neu.wert)
    assert gelesen == [120, 100, 80]


def test_genau_ein_spurwechsel_zur_ausfahrspur():
    kam, demo = bild.Kamera(), bild.DemoFahrt()
    erk = Spurerkennung(kam)
    wechsel, spur = [], None
    for g in range(150, 400):
        lage = demo.lage(g)
        sl = erk.erkenne(demo.hintergrund(kam, g))
        spur_einrechnen(lage, erk, sl)
        if sl.wechsel:
            wechsel.append((g, sl.wechsel))
        spur = lage.aktuelle_spur
    assert len(wechsel) == 1 and wechsel[0][1] == 1
    assert 312 <= wechsel[0][0] <= 328        # dort wird die Linie überfahren
    assert spur == 3                          # Ausfahrspur


def test_pendelnder_spurwechsel_wird_zurueckgenommen():
    from yapaia.spur import Spurerkennung
    erk = Spurerkennung(bild.Kamera())
    assert erk._beruhigen(+1) == +1
    assert erk._beruhigen(-1) == -1          # hebt den vorigen auf (Pendeln)
    assert erk._beruhigen(+1) == +1          # neuer, echter Wechsel
    assert erk._beruhigen(+1) == 0           # doppelt gezählt


def test_fix_alter():
    import time
    from datetime import datetime, timezone
    from yapaia.go import _fix_alter
    ts = datetime.fromtimestamp(time.time() - 0.6, timezone.utc).isoformat().replace("+00:00", "Z")
    assert 0.5 < _fix_alter({"ts": ts}, 9.0) < 0.8
    assert _fix_alter({}, 0.4) == 0.4
