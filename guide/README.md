# Yapaia Guide

Abbiegehinweise, Wegweiser und die richtige Spur im Live-Bild der Frontkamera,
dazu Spur- und Schildererkennung und ein zusammengeführtes Tempolimit.
Add-on in [`yapaia_guide/`](yapaia_guide/), Bedienung in
[`yapaia_guide/DOCS.md`](yapaia_guide/DOCS.md).

| Datei (`rootfs/opt/yapaia/yapaia/`) | Inhalt |
|---|---|
| `guide.py` | Kern: Bild holen, erkennen, zusammenführen, zeichnen; rechnet nur bei Bedarf |
| `bild.py` | Kameramodell, Zeichnen (Pfeilkette, Wegweiser, Leiste), Ländertabelle der Schilderfarben, Demo-Fahrt |
| `go.py` | Navigationsdaten aus Go (`/api/v1/navigation/state`, `/position`, `/routes/{id}`) |
| `spur.py` | Spurerkennung (Vogelperspektive, Linien, Spurwechsel) |
| `schilder.py` | Schildererkennung (Tempolimits) |
| `kalibrierung.py` | Selbstkalibrierung über den Fluchtpunkt (Neigung, Drehung), Sichtgrenze (Haube/Armaturenbrett) |
| `tempo.py` | Tempolimit aus Schild, Karte und Fahrzeug zusammenführen |
| `hadaten.py` | Werte anderer Module aus HA (Land, Tempolimit Karte/Fahrzeug von Go) |
| `kamera.py` | Bildquelle (Vision-MJPEG mit Token, URL, V4L2) |
| `protokoll.py`, `web.py`, `ha.py` | Yapaia-Protokoll, Web/Strom, Discovery |

Entstanden aus dem Prototyp in Yapaia/DraftIdeas (`guide/`).

Tests: `cd guide && pytest -q tests`
