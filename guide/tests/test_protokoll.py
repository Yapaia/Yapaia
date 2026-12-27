from yapaia import protokoll


def test_beschreibung(tmp_path):
    ident = protokoll.Identitaet(tmp_path / "yapaia.json")
    b = protokoll.beschreibung(ident)
    assert b["modul"] == "guide" and b["protokoll"] == 1
    schluessel = {e["schluessel"] for e in b["entitaeten"]}
    assert {"bild", "tempolimit", "tempolimit_fahrzeug", "wegweiser", "spur",
            "schildererkennung", "spurerkennung"} <= schluessel
    aktionen = {a["name"] for a in b["aktionen"]}
    for e in b["entitaeten"]:
        if "aktion" in e:
            assert e["aktion"] in aktionen


def test_texte_vollstaendig():
    from yapaia.texte import TEXTE
    assert set(TEXTE["de"]) == set(TEXTE["en"])


def test_addon_uebersetzungen_vollstaendig():
    from pathlib import Path
    import yaml
    ordner = Path(__file__).resolve().parents[1] / "yapaia_guide" / "translations"
    de = yaml.safe_load((ordner / "de.yaml").read_text())
    en = yaml.safe_load((ordner / "en.yaml").read_text())
    assert set(de["configuration"]) == set(en["configuration"])
    import yaml as _y
    cfg = _y.safe_load((ordner.parent / "config.yaml").read_text())
    assert set(cfg["options"]) == set(de["configuration"])


def test_ausgabe_groesse():
    from yapaia.config import Options
    assert Options().ausgabe_groesse == (1280, 720)
    assert Options(ausgabe_aufloesung="960x540").ausgabe_groesse == (960, 540)
    assert Options(ausgabe_aufloesung="1920x1080").ausgabe_groesse == (1280, 720)   # nie größer
