# Sonde 50 cm (v1)

Die eigentliche Tanksonde, abgeleitet aus der ausgemessenen
[Testplatine v2](../testplatine/README.md#ergebnis-der-messung-02012027).
Erzeugt per Skript: `./fertigung.sh` (ruft `erzeuge.py`, braucht KiCad 7–10).

![Vorschau](vorschau.png)

*Links vorne, rechts hinten (gespiegelt); je Kopf (0–80 mm) und Ende (505–544 mm).*

## Aufbau

| | |
|---|---|
| Größe | 30 × 544 mm gesamt: Kopf 30 × 38 mm, Finger 14 mm breit |
| Messlänge | 500 mm, Skala hinten in cm ab Bahnende (Strich je cm, Zahl je 5 cm) |
| Messbahn | 0,2 mm, mittig, vorne, nur Lötstopplack, darunter kein Kupfer |
| GND | Streifen links/rechts, vorne und hinten, 1,5 mm Abstand zur Messbahn, Durchkontaktierungen nur im trockenen Kopf |
| Unterkante | Kupfer endet 3 mm vorher |
| Kopf | XIAO ESP32S3, R1/R2 direkt am Pin, J1 (5 V/GND), 2 × M3 |

Kürzen geht: Die kleinen Marken vorne alle 5 cm zeigen, wo man sägen kann –
Messlänge wird kürzer, Rest bleibt gleich (Sägekante danach versiegeln).

## Pins

| XIAO | GPIO | Netz | Zweck |
|---|---|---|---|
| D0 | 1 | R1 → Messbahn | Touch-Messung (`waterlevel.yaml`) |
| D8 | 7 | R2 → Stummel im Kopf | Leerkanal: Drift/Temperatur (optional) |
| 5V | – | J1 Pin 1 | Versorgung, wenn nicht über USB-C |
| GND | – | J1 Pin 2, alle GND-Flächen | |

Pinbelegung wie Testplatine (arduino-esp32 `variants/XIAO_ESP32S3/pins_arduino.h`).

## Stückliste (alles bedrahtet)

| Teil | Wert |
|---|---|
| U1 | Seeed XIAO ESP32S3 mit 2 × 7 Stiftleisten |
| R1, R2 | 470 Ω, 0207, stehend |
| J1 | Stiftleiste 1 × 2, 2,54 mm (oder Kabel direkt anlöten) |

## Bestellen (JLCPCB)

ZIP `fertigung/sonde-gerber.zip` unverändert hochladen.

| Option | Wert |
|---|---|
| Lagen / Dicke | 2 / 1,6 mm |
| Größe | 30 × 544 mm (wird erkannt) – **Preis prüfen**, über 100 mm deutlich teurer; Länge liegt unter der Obergrenze des Fertigers, im Formular kontrollieren |
| Lötstopplack | **grün** (wie Testplatine, andere Farbe = andere Kalibrierung) |
| Oberfläche | HASL lead free |
| Via Covering | Tented |
| PCB Assembly | aus |

## Bestücken und Inbetriebnahme

1. R1, R2 stehend einlöten, dann XIAO (USB-C zeigt über die Kopfkante).
2. `waterlevel.yaml` flashen (`measurement_duration: 0.2ms`).
3. Trocken Rohwert notieren (erwartet ~0,3 Mio.), im Tank leer/voll
   kalibrieren (`Rohwert leer`/`Rohwert voll`).
4. Kopf bleibt trocken; Sägekanten und Kopf ggf. mit Lack/Schrumpfschlauch schützen.

## Geprüft / offen

- DRC (KiCad 10): sauber, nur die zwei gewollten offenen Bahnenden (Messbahn, Leerkanal).
- Vorschau aus den exportierten SVGs angesehen.
- **Nicht** geprüft: Gerber mit unabhängigem Viewer (gerbv fehlt auf dem Mini-PC),
  echte Platine, Lötstopplack unter Dauer-Unterwasser.
