from yapaia.tempo import TempoZusammen


def test_ohne_schild_gilt_karte():
    t = TempoZusammen()
    e = t.ergebnis(100, 80)
    assert (e.wert, e.fahrzeug, e.quelle) == (100, 80, "karte")


def test_schild_gilt_vor_karte_und_fahrzeug_minimum():
    t = TempoZusammen()
    t.schild(60, karte=100)
    e = t.ergebnis(100, 80)
    assert (e.wert, e.fahrzeug, e.quelle, e.abweichung) == (60, 60, "kamera", True)


def test_schild_verfaellt_nach_strecke():
    t = TempoZusammen(gilt_m=500)
    t.schild(60, karte=100)
    t.fahren(400, 100)
    assert t.ergebnis(100, None).wert == 60
    t.fahren(200, 100)
    assert t.ergebnis(100, None).quelle == "karte"


def test_neuer_kartenabschnitt_beendet_schild():
    t = TempoZusammen()
    t.schild(80, karte=100)
    t.fahren(50, 100)
    t.fahren(300, 120)            # Karte meldet neuen Abschnitt
    assert t.ergebnis(120, None).wert == 120


def test_kartenwechsel_direkt_am_schild_zaehlt_nicht():
    t = TempoZusammen()
    t.fahren(10, 100)
    t.schild(80, karte=100)
    t.fahren(50, 80)              # Karte zieht am Schild nach
    assert t.ergebnis(80, None).wert == 80
