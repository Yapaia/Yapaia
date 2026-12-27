# Yapaia Guide

Blendet die nächste Abbiegung, den Wegweiser und die richtige Spur ins
Live-Bild einer Frontkamera ein, ähnlich dem AR-Navi moderner Autos. Alles
rechnet das Add-on. Die Anzeige bekommt ein fertiges Videobild und kann
deshalb auch ein altes Tablet sein.

## Voraussetzungen

- **Yapaia Go** für die Navigation (Route, Abbiegungen, Spuren, Wegweiser,
  Land, Tempolimit der Karte).
- Eine **Frontkamera**: über **Yapaia Vision** (Option `kamera: auto`) oder
  direkt (`/dev/video0` bzw. eine MJPEG-URL).
- Die **Yapaia-Integration**. Das Add-on bringt sie mit und meldet sich dort
  als Gerät „Yapaia Guide“.

## Kamera einbauen und einstellen

Hinter der Windschutzscheibe, etwa auf Höhe des Innenspiegels und im
Wischbereich, damit die Sicht immer frei ist. Danach `kamera_hoehe_m`,
`kamera_neigung_grad` und `kamera_bildwinkel_grad` eintragen. Stimmen die
Werte, liegen die Pfeile genau auf der Fahrbahn.

## In Home Assistant

| Entität | Inhalt |
|---|---|
| `camera.yapaia_guide_bild` | das Navigationsbild (für Dashboards, auch auf anderen Displays) |
| `sensor.yapaia_guide_tempolimit` | Tempolimit, zusammengeführt aus Schild und Karte. Attribute: Quelle, Kamera-, Kartenwert, Abweichung |
| `sensor.yapaia_guide_tempolimit_fahrzeug` | was fürs Fahrzeug gilt (zusätzlich Gos Fahrzeug-Tempolimit) |
| `sensor.yapaia_guide_tempolimit_kamera` | zuletzt erkanntes Schild |
| `sensor.yapaia_guide_wegweiser` | Ziel des nächsten Wegweisers. Attribute: Ausfahrt, Richtung, Klasse, Land, Entfernung, Spuren |
| `sensor.yapaia_guide_spur` | eigene Spur (1 = links). Attribute: Versatz, Spurbreite, Linienarten |
| `switch.yapaia_guide_schildererkennung`, `switch.yapaia_guide_spurerkennung` | Erkennungen an/aus |

**Tempolimit:** Ein erkanntes Schild gilt, bis `kamera_tempolimit_m` gefahren
sind oder die Karte danach einen neuen Abschnitt meldet. Sonst gilt die
Karte. Fürs Fahrzeug zählt zusätzlich das Fahrzeug-Tempolimit von Go,
z. B. 80 km/h über 3,5 t.

## Grenzen

Spur- und Schildererkennung arbeiten klassisch, ohne KI. Abgefahrene
Markierungen, Nässe, Nacht und Gegenlicht machen sie unsicher. Eine Kamera
mit gutem Nacht- und Gegenlichtbild (WDR/HDR) hilft am meisten.
