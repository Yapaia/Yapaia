# Änderungen

## 0.5.2

- Nach dem Umstellen von Einstellungen (z. B. Bildrate) konnte die Aufnahme
  hängen bleiben: Vision meldete „läuft“, lieferte aber kein Bild mehr.
  Behoben; zusätzlich startet ein Wächter die Aufnahme neu, wenn trotz
  Zuschauern 20 s lang kein Bild kommt.

## 0.5.1

**Weniger Verzögerung bei USB-Kameras:**
- Liefert die Kamera schon MJPEG (z. B. Logitech C510 in 1280x720), reicht
  Vision die Bilder unverändert durch, statt sie zu dekodieren und neu zu
  kodieren. Das spart Zeit und Rechenleistung.
- Bei wenig Licht bleibt die Bildrate fest: Die Kamera verlängert nicht mehr
  automatisch die Belichtung, was die Bildrate senkt und das Bild verzögert.
- ffmpeg puffert weniger und gibt jedes Bild sofort weiter.

## 0.5.0

**Jede Kamera hat ihre eigenen Einstellungen in Home Assistant.** Im Gerät
Yapaia Vision erscheinen je Kanal unter „Konfiguration“: Name, Quelle (Gerät ·
Eingang), Auflösung, Bildrate und – nur bei analogen Grabbern – Fernsehnorm und
Entflechten. So lassen sich auch ganz verschiedene Kameras gemischt betreiben
(z. B. ein PAL-Grabber und eine USB-Webcam wie die Logitech C510). Die
Auflösungen kommen aus dem, was das Gerät kann. Änderungen gelten sofort und
bleiben gespeichert; die Add-on-Optionen sind nur noch die Vorgabe. Neu: Sensor
„Geräte“ (Diagnose) mit den Fähigkeiten der gefundenen Geräte. Webcams werden
nicht mehr entflochten (sie liefern ganze Bilder). Bringt Integration-Fixture
und Protokoll-Beschreibung mit neuen Aktionen `kamera_<n>_…`.

## 0.4.1

Auch die Meldungen des Add-ons (Hinweise, Kanal- und Firmware-Fehler)
kommen jetzt in der Sprache von Home Assistant.

## 0.4.0

**Die Vision-Oberfläche spricht die Sprache von Home Assistant** (Deutsch,
sonst Englisch). Die Integration meldet die HA-Sprache (Protokoll §8b);
ohne Integration gilt die Sprache des Browsers. Meldungen des Add-ons
(Hinweise, Firmware) sind noch deutsch.

## 0.3.0

**Die Vision-Oberfläche folgt dem Yapaia-Design-Schema** (Gerät „Yapaia
Design“ bzw. Auswahl „Design“ am Gerät Yapaia Vision); Standard ist das
Gesamt-Schema. Ohne die Integration wie bisher. Bringt die Integration 0.7.2 mit.

## 0.2.4

- Live-Bild auf der Seite jetzt auch in der Companion-App auf dem iPad: Die
  Seite holt fortlaufend Einzelbilder statt eines Stroms.

## 0.2.3

- **Live-Bild auf der Seite von Vision blieb schwarz.** Der Ingress von Home
  Assistant reicht beim MJPEG-Strom die `boundary` nicht weiter; die Seite
  zerlegt den Strom jetzt selbst. Die Kameras in Home Assistant waren nicht
  betroffen.

## 0.2.2

- **Erstes Bild mit falschen Farben:** Nach dem Start der Aufnahme braucht
  der Grabber einen Moment, bis die Farbe eingerastet ist. Diese ersten Bilder
  (eine halbe Sekunde) gibt Vision nicht mehr heraus.
- Am EasyCAP002 mit Rückfahrkamera geprüft. Viele Rückfahrkameras senden
  **NTSC** – dann unter *Fernsehnorm* NTSC und als Auflösung `720x480`
  einstellen (mit PAL fehlt unten ein Stück und es erscheint ein grüner Balken).

## 0.2.1

- **Stick ohne USB-Konfiguration** (gesehen unter Proxmox: „can't set config
  #1, error -32“): Vision setzt sie jetzt selbst per USB-Reset, statt mit
  „Failed to claim device interface“ zu scheitern.
- **Firmware aus `SmiUsbGrabber3C.sys`** (DC60) geht jetzt auch für den
  EasyCAP002: Er meldet sich damit als `1c88:003c`, behält aber seine vier
  Eingänge.

## 0.2.0

**EasyCAP002 „4CH USB DVR“ (Somagic SMI2021CBE).** Für diesen Chip hat Linux
keinen Treiber – Vision bringt jetzt die Programme von easycap-somagic-linux
mit, die den Stick direkt über USB ansprechen. Alle vier Eingänge, einer zur
Zeit (umschalten wie gehabt).

- Der Stick braucht beim Einstecken eine **Firmware** aus seinem
  Windows-Treiber. Die darf Yapaia nicht mitliefern: Auf der Seite von Vision
  die Datei `SmiUsbGrabber3F.sys` bzw. `SmiUsbGrabber3E.sys` von der CD zum
  Stick hochladen (auch `Setup.exe` geht) oder nach `/share/yapaia-vision/`
  legen. Vision merkt sie sich und lädt sie bei jedem Start.
- **Proxmox:** den Stick nach USB-Anschluss durchreichen, nicht nach Kennung –
  mit der Firmware meldet er sich unter neuer Kennung neu an.

## 0.1.0

Erste Fassung.

- Analoge Kameras über einen USB-Video-Grabber (z. B. EasyCAP 4CH USB DVR)
  als Kameras in Home Assistant: `camera.yapaia_vision_kamera_1` …,
  Standbild und Live-Bild.
- Teilen sich die Kanäle einen Grabber, läuft der gewählte live; umschalten
  über `select.yapaia_vision_kanal`, die Aktion `yapaia.vision_kanal_waehlen`
  oder die Seite des Add-ons.
- **Testbild** ohne Hardware: jeder Kanal zeigt seinen Namen und die Uhrzeit.
