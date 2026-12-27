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
