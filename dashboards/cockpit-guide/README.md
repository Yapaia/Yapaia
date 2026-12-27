# Cockpit Guide

[Cockpit Sport](../cockpit-sport/) (Karte, Radio, Anweisung, Anpassen usw.)
plus ein **Kamerafenster** mit dem Navigationsbild von Yapaia Guide: die
Frontkamera mit eingeblendeten Pfeilen, Wegweisern und Spuren, links über der
Karte, die rechts sichtbar bleibt.

## Braucht

- Alles von Cockpit Sport (vor allem **Yapaia Go**).
- **Yapaia Guide** (Add-on) mit der Kamera `camera.yapaia_guide_bild`.

## Kamerafenster

- Links unter der oberen Leiste, etwa 58 % breit, 16:9.
- X unten rechts schließt es (oben links steht das Tempolimit von Guide), der Knopf mit dem Straßen-Symbol in der oberen
  Leiste blendet es wieder ein (je Gerät gespeichert).
- Unter *Anpassen* lässt es sich verschieben und in der Größe ändern.
- `kamera_nur_navigation: true` in der `dashboard.yaml` zeigt es nur während
  einer Navigation.
- Der Strom läuft nur, solange das Fenster sichtbar ist.

## Einrichten

Wie bei Cockpit Sport: `python3 dashboards/deploy.py --dashboard cockpit-guide`
legt das Dashboard an, oder den Inhalt von [`dashboard.yaml`](dashboard.yaml)
von Hand in den Raw-Konfigurationseditor eines neuen Dashboards setzen.
