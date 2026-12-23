# Fahransicht: Kamerabild mit Abbiegehinweisen (Plan)

**Stand 2026-12-23: Planung, noch nichts umgesetzt.**

Vor dem Abbiegen zeigt Yapaia das Livebild einer Frontkamera mit Schild, Pfeilen,
Entfernung und Fahrspuren. Vorbild ist die AR-Navigation in aktuellen
Mercedes-Modellen, das Aussehen folgt aber den eigenen
[Design-Schemata](../../docs/design-schemata.md).

## Beobachtung am Vorbild

- Schild und Pfeilkette sitzen am Abzweigpunkt und wachsen beim Näherkommen
  (gesehen bei 30, 20 und 10 m).
- Die Pfeile folgen nicht genau der Straße, sie schweben davor. Das verlangt viel
  weniger Genauigkeit als ein Band auf der Fahrbahn.
- Entfernung und Spurhinweis stehen fest am unteren Bildrand, die Karte daneben.
- Die Ansicht lässt sich schließen und stummschalten.

## Aufbau

Die Fahransicht ist eine **eigenständige Webseite aus Yapaia Vision**. Das Overlay
zeichnet der Browser über das Kamerabild. Dieselbe Seite läuft

- als Vollbild auf einem zweiten Display,
- als Overlay in Yapaia Go,
- als Karte oder Popup in Home Assistant.

Abbiegung, Schild, Spuren und Position kommen von Go. Welchen Weg die Daten nehmen,
ist offen: Vision nutzt sie nur, wenn der Partner die passende **Fähigkeit** meldet
([Protokoll §8](../../docs/integration-protokoll.md)). Diese Fähigkeit ist neu und
muss in [`faehigkeiten.md`](../../docs/faehigkeiten.md) festgelegt werden. Ohne Go
zeigt die Seite nur das Kamerabild.

**Einstellbar:** immer an oder nur vor dem Abbiegen, Abstand zum Einblenden, welche
Elemente erscheinen, welche Kamera.

## Was es schon gibt

| Baustein | Wo |
|---|---|
| Schildertexte (`sign`) und Fahrspuren (`lanes`) je Manöver | Go, `routing/mapResponse.ts` |
| Entfernung zum Manöver, Position auf der Route | Go, `nav/state` |
| Weiterrechnen entlang der Route bei GPS-Ausfall | Go, `navigation/deadreckoning.ts` |
| Geglättete Bewegung im Browser | Go, `web/src/position/smoothing.ts` |
| USB-Webcams (`uvcvideo`) und Livebild als MJPEG | Vision, `aufnahme.py`, `web.py` |

## Hardware

| Teil | Stand |
|---|---|
| Rechner | Mini-PC mit N100 |
| Bildschirm | Android-Radio Eonon, 10 Zoll; ein zweites Display ist möglich |
| GPS | VK-162 (USB), vorhanden |
| Kamera zum Testen | Logitech, vermutlich C200 (640 × 480), vorhanden |
| Kamera für den Betrieb | Vorschlag: innomaker U20CAM-1080P-WDR, 1080p, 121° diagonal, 120 dB HDR (Herstellerangaben), rund 30 € |

Die Kamera ist eine nackte Platine, Gehäuse und Scheibenhalter kommen aus dem
3D-Drucker. Sie sitzt oben hinter der Frontscheibe, im Wischbereich und ohne die
Sicht des Fahrers zu verdecken.

## Stufen

### 0. Machbarkeit (ohne Neukauf)

- Logitech in Vision einbinden und das Livebild auf dem Eonon-Radio ansehen.
- **Weiter, wenn** das Bild mit einem einfachen Overlay flüssig läuft. Verzögerung
  messen: eine laufende Stoppuhr filmen und mit der Anzeige vergleichen.
- Läuft es nicht flüssig: H.264 statt MJPEG, kleinere Auflösung oder zweites Display.

### 1. Kamerabild mit festem Overlay

- Ansicht öffnet sich vor dem Abbiegen und schließt sich danach von selbst.
- Schild, Pfeil, Entfernung und Spuren an festen Stellen. Keine Kalibrierung nötig.
- In Vision: Auflösung, Bildrate und Entflechten **je Kanal** (heute gelten sie für
  alle Kameras) und bei Webcams MJPEG anfordern, damit 1080p volle Bildrate liefert.

### 2. AR: Hinweise am Abzweigpunkt

- Schild und Pfeile hängen am Abzweigpunkt und wachsen mit.
- Einmalige Kalibrierung: Einbauhöhe, Neigung, Blickrichtung, Verzerrung des Objektivs.
- Position aus der Route statt aus dem rohen GPS, damit seitliche Fehler wegfallen.
- Zwischen zwei GPS-Werten weiterrechnen und die Bildverzögerung ausgleichen.
- GPS schneller auslesen (siehe unten).

### 3. Extras

- Warnung vor niedrigen Brücken passend zur Fahrzeughöhe
- Markierung am Ziel
- Band auf der Fahrbahn

### 4. Bilderkennung (später)

Erst angehen, wenn Stufe 2 zuverlässig läuft.

- **Spurerkennung:** Horizont und Blickrichtung laufend nachführen, Pfeile auf die
  richtige Spur setzen.
- **Schildererkennung:** Tempolimits mit den Kartendaten abgleichen, vor allem in
  Baustellen.
- Zu klären: Rechenleistung des N100 neben Routing und Suche, passende Modelle und
  deren Lizenz, Zuverlässigkeit bei Nacht und Regen.
- Reine Anzeige, kein Assistenzsystem: Der Fahrer verlässt sich nicht darauf.

## GPS

Bei 80 km/h fährt das Fahrzeug 22 m je Sekunde, ein Wert pro Sekunde ist für Stufe 2
knapp. Der VK-162 wird mit u-blox-7-Chip und bis zu 10 Hz angeboten, ab Werk sind 1 Hz
üblich. Welcher Chip im vorhandenen Gerät steckt, ist noch zu prüfen.

- Zielwert zum Start: **5 Hz**. Go veröffentlicht `pos/update` mit 1 Hz und sieht laut
  [API-Beschreibung](../../go/docs/03-api-spec.md) bis 5 Hz vor.
- `gpsd` kann die Rate beim Start auf 1 Hz zurücksetzen. Nach dem Umstellen prüfen,
  was wirklich ankommt.

## Risiken

- **Eonon-Radio:** Ob es Video und Overlay flüssig schafft, ist unbekannt (Stufe 0).
- **Kurven, Kuppen, Gefälle:** Dort verrutschen die Hinweise am ehesten. Bei
  unsicherer Position fällt die Ansicht auf Stufe 1 zurück.
- **Nacht und Gegenlicht:** Die Angaben des Kameraherstellers sind ungeprüft.

## Grundsätze

- Nur live anzeigen, **nichts aufzeichnen**. Testaufnahmen für die Entwicklung sind
  die Ausnahme und werden danach gelöscht.
- Keine Bedienung während der Fahrt nötig.
- Texte deutsch und englisch ([Sprachen](../../docs/sprachen.md)).

## Offene Fragen

1. Genaues Modell der Logitech-Kamera (`lsusb`; die C200 meldet sich als `046d:0802`)
2. Chip im VK-162 und erreichbare Rate
3. Datenweg von Go zu Vision und Name der Fähigkeit
4. Zweites Display: ja oder nein, und welches
