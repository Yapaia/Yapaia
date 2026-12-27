# Änderungen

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
