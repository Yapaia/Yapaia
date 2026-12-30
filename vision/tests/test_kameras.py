"""Einstellungen je Kamera/Kanal: Parser, ffmpeg-Aufruf, kameras.json, Beschreibung."""

from __future__ import annotations

import asyncio
import json

import pytest
from yapaia import protokoll, quellen
from yapaia.aufnahme import ffmpeg_befehl
from yapaia.config import Kanal, Options, kameras_laden, kameras_speichern
from yapaia.quellen import Geraet, Quelle
from yapaia.vision import Vision

# Auszug von `v4l2-ctl -d /dev/video0 --list-formats-ext` einer Logitech C510 (uvcvideo)
UVC = """ioctl: VIDIOC_ENUM_FMT
\tType: Video Capture

\t[0]: 'MJPG' (Motion-JPEG, compressed)
\t\tSize: Discrete 1280x720
\t\t\tInterval: Discrete 0.033s (30.000 fps)
\t\tSize: Discrete 800x600
\t\t\tInterval: Discrete 0.033s (30.000 fps)
\t\tSize: Discrete 640x480
\t\t\tInterval: Discrete 0.033s (30.000 fps)
\t[1]: 'YUYV' (YUYV 4:2:2)
\t\tSize: Discrete 640x480
\t\t\tInterval: Discrete 0.033s (30.000 fps)
"""

WEBCAM = Geraet("/dev/video0", "uvcvideo", "C510", ["Camera 1"], normen=False, groessen=["1280x720", "800x600", "640x480"])
GRABBER = Geraet("/dev/video1", "usbtv", "usbtv", ["Composite", "S-Video"], normen=True)


def _vision(gefunden, **kw) -> Vision:
    o = Options(**kw)
    o.kanaele = [Kanal(1, "Front"), Kanal(2, "Heck")]
    return Vision(o, gefunden=gefunden)


# ─── Parser ──────────────────────────────────────────────────────────────
def test_groessen_aus_uvc():
    assert quellen.groessen_aus(UVC) == ["1280x720", "800x600", "640x480"]


def test_groessen_stepwise_und_leer():
    assert quellen.groessen_aus("Size: Stepwise 160x120 - 1920x1080 with step 16/16") == ["1920x1080", "160x120"]
    assert quellen.groessen_aus("") == []


def test_aufloesungen_nach_geraet():
    assert quellen.aufloesungen(WEBCAM)[0] == "1280x720"
    assert quellen.aufloesungen(GRABBER, "PAL")[0] == "720x576"
    assert quellen.aufloesungen(GRABBER, "NTSC")[0] == "720x480"


# ─── ffmpeg je Kanal ─────────────────────────────────────────────────────
def test_ffmpeg_nimmt_werte_je_kanal():
    o = Options()
    k = Kanal(2, "Heck", aufloesung="640x480", bilder_pro_sekunde=12, norm="NTSC", entflechten=False)
    b = ffmpeg_befehl(o, Quelle("/dev/video1", 1), k, GRABBER, None)
    assert b[b.index("-standard") + 1] == "NTSC"
    assert b[b.index("-video_size") + 1] == "640x480"
    assert b[b.index("-vf") + 1] == "fps=12"
    # ein anderer Kanal ohne Einstellung behält die Vorgaben der Optionen
    b = ffmpeg_befehl(o, Quelle("/dev/video1", 0), Kanal(1, "Front"), GRABBER, None)
    assert b[b.index("-standard") + 1] == "PAL" and b[b.index("-video_size") + 1] == "720x576"
    assert b[b.index("-vf") + 1] == "yadif,fps=25"


def test_ffmpeg_webcam_ohne_yadif():
    k = Kanal(1, "Cam", aufloesung="1280x720", bilder_pro_sekunde=30)
    b = ffmpeg_befehl(Options(), Quelle("/dev/video0", 0), k, WEBCAM, None)
    assert b[b.index("-video_size") + 1] == "1280x720"
    assert b[b.index("-vf") + 1] == "fps=30" and "-standard" not in b


# ─── kameras.json ────────────────────────────────────────────────────────
def test_kameras_laden_und_speichern(tmp_path):
    datei = tmp_path / "kameras.json"
    datei.write_text(
        json.dumps(
            {
                "1": {"name": "Rückfahrkamera neu", "quelle": {"geraet": "/dev/video0", "eingang": 2}, "fps": 10, "norm": "NTSC"},
                "2": {"aufloesung": "kaputt", "fps": 99, "norm": "XYZ", "entflechten": False},
                "9": {"name": "gibt es nicht"},
            }
        )
    )
    o = Options()
    o.kanaele = [Kanal(1, "Front", "/dev/video5", 0), Kanal(2, "Heck")]
    gespeichert = kameras_laden(o, datei)
    k1, k2 = o.kanaele
    assert (k1.name, k1.geraet, k1.eingang, k1.bilder_pro_sekunde, k1.norm) == ("Rückfahrkamera neu", "/dev/video0", 2, 10, "NTSC")
    # Ungültiges wird übergangen, Gültiges daneben gilt
    assert (k2.aufloesung, k2.bilder_pro_sekunde, k2.norm, k2.entflechten) == (None, None, None, False)
    assert set(gespeichert) == {"1", "2"}
    assert o.fps_von(k1) == 10 and o.fps_von(k2) == o.bilder_pro_sekunde

    kameras_speichern(gespeichert, tmp_path / "neu" / "k.json")
    assert json.loads((tmp_path / "neu" / "k.json").read_text()) == gespeichert


def test_kameras_ohne_datei_oder_kaputt(tmp_path):
    o = Options()
    o.kanaele = [Kanal(1, "Front")]
    assert kameras_laden(o, tmp_path / "fehlt.json") == {}
    (tmp_path / "k.json").write_text("{kaputt")
    assert kameras_laden(o, tmp_path / "k.json") == {} and o.kanaele[0].name == "Front"


def test_einstellen_speichert_und_wirkt(tmp_path):
    datei = tmp_path / "kameras.json"

    async def ablauf():
        o = Options()
        o.kanaele = [Kanal(1, "Front"), Kanal(2, "Heck")]
        v = Vision(o, gefunden=[WEBCAM, GRABBER], kameras_datei=datei)
        assert v.zuordnung[1] == Quelle("/dev/video0", 0)
        await v.einstellen("1", "name", "Fahrerseite")
        await v.einstellen("1", "fps", 15)
        await v.einstellen("1", "aufloesung", "800x600")
        await v.einstellen("2", "quelle", v.quell_anzeige_von(Quelle("/dev/video1", 1)))
        await v.einstellen("2", "norm", "NTSC")
        with pytest.raises(ValueError):
            await v.einstellen("1", "norm", "PAL")  # Webcam: keine Normen
        with pytest.raises(ValueError):
            await v.einstellen("1", "fps", 99)
        with pytest.raises(ValueError):
            await v.einstellen("7", "fps", 5)
        assert v.zuordnung[2] == Quelle("/dev/video1", 1)
        gespeichert = json.loads(datei.read_text())
        assert gespeichert["1"] == {"name": "Fahrerseite", "fps": 15, "aufloesung": "800x600"}
        assert gespeichert["2"]["quelle"] == {"geraet": "/dev/video1", "eingang": 1} and gespeichert["2"]["norm"] == "NTSC"
        # nach Neustart wieder da
        o2 = Options()
        o2.kanaele = [Kanal(1, "Front"), Kanal(2, "Heck")]
        v2 = Vision(o2, gefunden=[WEBCAM, GRABBER], kameras_datei=datei)
        assert o2.kanaele[0].name == "Fahrerseite" and v2.zuordnung[2] == Quelle("/dev/video1", 1)
        assert o2.norm_von(o2.kanaele[1]) == "NTSC"

    asyncio.run(ablauf())


# ─── Beschreibung ────────────────────────────────────────────────────────
def _entitaeten(v: Vision, tmp_path) -> dict[str, dict]:
    ident = protokoll.Identitaet(tmp_path / "yapaia.json")
    return {e["schluessel"]: e for e in protokoll.beschreibung(ident, v)["entitaeten"]}


def test_beschreibung_norm_nur_bei_normen_geraeten(tmp_path):
    e = _entitaeten(_vision([WEBCAM, GRABBER]), tmp_path)
    for feld in ("name", "quelle", "aufloesung", "fps"):
        assert e[f"kamera_1_{feld}"]["kategorie"] == "config" and e[f"kamera_2_{feld}"]["kategorie"] == "config"
    assert "kamera_1_norm" not in e and "kamera_1_entflechten" not in e  # Kanal 1 = Webcam
    assert e["kamera_2_norm"]["plattform"] == "select" and e["kamera_2_norm"]["optionen"] == ["PAL", "NTSC", "SECAM"]
    assert e["kamera_2_entflechten"]["plattform"] == "switch"
    assert e["kamera_1_fps"]["plattform"] == "number" and (e["kamera_1_fps"]["min"], e["kamera_1_fps"]["max"]) == (1, 30)
    assert e["kamera_1_aufloesung"]["optionen_aus"] == "kamera_1_aufloesung_optionen"
    assert e["geraete"]["kategorie"] == "diagnostic"


def test_beschreibung_aktionen_und_zustand(tmp_path):
    v = _vision([WEBCAM, GRABBER])
    ident = protokoll.Identitaet(tmp_path / "yapaia.json")
    b = protokoll.beschreibung(ident, v)
    namen = {a["name"] for a in b["aktionen"]}
    assert "kanal_waehlen" in namen and "kamera_1_aufloesung" in namen and "kamera_2_norm" in namen
    assert "kamera_1_norm" not in namen
    # jede Einstellungs-Entität hat ihre Aktion
    for e in b["entitaeten"]:
        if e.get("kategorie") == "config":
            assert e["aktion"] in namen
    z = protokoll.zustand(v)
    assert z["kamera_1_aufloesung_optionen"][0] == "1280x720"
    assert z["kamera_2_aufloesung_optionen"][0] == "720x576" and z["kamera_2_norm"] == "PAL"
    assert z["kamera_1_quelle"] == "automatisch" and "kamera_1_norm" not in z
    assert z["geraete"] == 2 and z["geraete_liste"][0]["normen"] is False
    assert any("(/dev/video1) · S-Video" in q for q in z["quelle_optionen"])


UVC_FORMATE = """ioctl: VIDIOC_ENUM_FMT
\tType: Video Capture

\t[0]: 'YUYV' (YUYV 4:2:2)
\t\tSize: Discrete 640x480
\t\t\tInterval: Discrete 0.033s (30.000 fps)
\t\tSize: Discrete 1280x720
\t\t\tInterval: Discrete 0.100s (10.000 fps)
\t[1]: 'MJPG' (Motion-JPEG, compressed)
\t\tSize: Discrete 1280x720
\t\t\tInterval: Discrete 0.033s (30.000 fps)
\t\tSize: Discrete 800x600
\t\t\tInterval: Discrete 0.033s (30.000 fps)
"""


def test_mjpeg_groessen():
    from yapaia.quellen import mjpeg_groessen_aus
    assert mjpeg_groessen_aus(UVC_FORMATE) == ["1280x720", "800x600"]


def test_mjpeg_wird_durchgereicht():
    from yapaia.aufnahme import ffmpeg_befehl
    from yapaia.config import Kanal, Options
    from yapaia.quellen import Geraet, Quelle
    opts = Options(aufloesung="1280x720", bilder_pro_sekunde=15)
    g = Geraet(pfad="/dev/video0", treiber="uvcvideo", groessen=["1280x720", "800x600", "640x480"],
               mjpeg_groessen=["1280x720", "800x600"])
    b = ffmpeg_befehl(opts, Quelle("/dev/video0", 0), Kanal(1, "Front"), g, None)
    assert "-input_format" in b and b[b.index("-c:v") + 1] == "copy" and "-vf" not in b
    # Größe ohne MJPEG: wie bisher neu kodieren
    opts.aufloesung = "640x480"
    b = ffmpeg_befehl(opts, Quelle("/dev/video0", 0), Kanal(1, "Front"), g, None)
    assert b[b.index("-c:v") + 1] == "mjpeg"


def test_doppelter_neustart_hinterlaesst_genau_eine_schleife():
    """Zwei Neustarts kurz hintereinander: danach läuft genau EINE Aufnahme."""
    import asyncio
    from yapaia.aufnahme import Erfassung
    from yapaia.config import Kanal, Options
    from yapaia.quellen import Quelle

    async def lauf():
        e = Erfassung(Options(), "/dev/x", [(Kanal(1, "A"), Quelle("/dev/x", 0))], None, lambda: None)
        laufend = 0
        async def schleife():
            nonlocal laufend
            laufend += 1
            try:
                await asyncio.sleep(10)
            finally:
                laufend -= 1
        e._schleife = schleife
        e._sicherstellen()
        await asyncio.sleep(0)
        e._neu_starten()
        e._neu_starten()
        await asyncio.sleep(0.05)
        assert laufend == 1
        e._task.cancel()
    asyncio.run(lauf())


def test_waechter_startet_stumme_aufnahme_neu(monkeypatch):
    import asyncio, time
    from yapaia import aufnahme
    from yapaia.aufnahme import Erfassung
    from yapaia.config import Kanal, Options
    from yapaia.quellen import Quelle

    async def lauf():
        e = Erfassung(Options(), "/dev/x", [(Kanal(1, "A"), Quelle("/dev/x", 0))], None, lambda: None)
        starts = 0
        async def schleife():
            nonlocal starts
            starts += 1
            await asyncio.sleep(10)
        e._schleife = schleife
        e._sicherstellen()
        await asyncio.sleep(0)
        e._gestartet = time.monotonic() - 3 * aufnahme.STILLE_S   # lange kein Bild
        e._sicherstellen()
        await asyncio.sleep(0)
        assert starts == 2
        e._task.cancel()
    asyncio.run(lauf())
