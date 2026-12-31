# Änderungen

## 0.3.0

Verbesserungen aus der ersten Testfahrt mit Kamera (31.12.2026):

- **Pfeile genauer an der Abzweigung:** Die Position wird um das Alter des
  GPS-Punkts und die Bildverzögerung vorausgerechnet. Nahe am Manöver und
  wenn der GPS-Kurs in Kurven nachhinkt, gilt die Richtung der Route.
- **Kalibrierung:** Vorgaben jetzt Neigung 15° und Höhe 2,0 m (wie auf der
  Fahrt gemessen). Im Stand (unter ca. 5 km/h) wird nicht mehr kalibriert,
  und die gelernte Neigung/Drehung bleibt über Neustarts erhalten.
- **Spurerkennung:** Kein Flackern mehr bei Spurwechseln (ein Gegenwechsel
  binnen 1,5 s nimmt den Wechsel zurück), breitere Spuren werden erkannt,
  durchgezogene Linien werden zuverlässiger als solche erkannt.
- Diagnose: längste Bildzeit der letzten Minute im Status, sehr lange Bilder
  im Protokoll.

## 0.2.2

- Nach einem Neustart (z. B. nach geänderten Optionen) gab es manchmal kein
  Bild, bis die Integration neu geladen wurde. Guide merkt sich jetzt die
  Partner (Vision, Go) und hat sofort wieder Bild und Navigation.

## 0.2.1

- **Weniger Verzögerung:** Guide verarbeitet jedes neue Kamerabild sofort,
  statt auf einen festen Takt zu warten.

## 0.2.0

- **Selbstkalibrierung:** Guide bestimmt Neigung und Drehung der Kamera laufend
  aus dem Fluchtpunkt der Fahrbahn. Eine nicht genau eingestellte oder etwas
  schief montierte Kamera wird ausgeglichen, Spurerkennung und Pfeile passen
  sich an. Abschaltbar (Option „Selbstkalibrierung“).
- **Sichtgrenze:** Motorhaube bzw. Armaturenbrett unten im Bild werden erkannt;
  die Spurerkennung sucht die Linien dann weiter vorn statt im verdeckten Teil.
- Neu als Attribute an „Bildquelle“: Neigung, Drehung, Höhe und Sichtgrenze –
  zum Prüfen der Montage.
- Experimentell: Kamerahöhe aus der Spurbreite schätzen (standardmäßig aus).

## 0.1.1

- Neue Option **Ausgabe-Auflösung**: Das Bild fürs Display kann kleiner sein
  als die Auflösung, in der erkannt wird, z. B. 960x540. Das spart Rechenzeit
  und Daten zum Display. Schilder werden weiter in voller Auflösung gelesen.

## 0.1.0

Erste Version von **Yapaia Guide**: Abbiegehinweise im Live-Kamerabild.

- Pfeilkette perspektivisch auf der Fahrbahn. Steht ein Spurwechsel an, zeigt
  eine Reihe „>>>>“ von der eigenen Spur zur richtigen. Dazu ein Wegweiser in
  landestypischer Farbe (DE blau/gelb, CH grün/blau …) sowie Entfernung und
  Spurleiste.
- Navigationsdaten von Yapaia Go (Route, Manöver mit Spuren und Wegweisern),
  das Bild von Yapaia Vision oder direkt von einer Kamera.
- Spurerkennung (eigene Spur, Spurwechsel) und Schildererkennung (Tempolimits),
  beide als Schalter in Home Assistant.
- Tempolimit zusammengeführt aus Schild, Karte (Go) und Fahrzeug-Tempolimit.
- Entitäten: Kamera „Navigationsbild“, Sensoren Tempolimit, Tempolimit
  Fahrzeug, Tempolimit Kamera, Wegweiser, Spur.
- Gerechnet wird nur, wenn jemand zuschaut oder während der Fahrt eine
  Erkennung läuft.
