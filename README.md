# hrv21-bus

Reverse Engineering des Bedienteil-(Fernbedienungs-)Busses der Lüftungsgeräte **Buderus Logavent HRV21 / HRV31 / HRV41** und **Junkers Aerastar Comfort** – mit dem Ziel, Werte in **Home Assistant / ESPHome** zu bekommen.

## Betroffene Geräte (Stichworte: HRV21, HRV31, HRV41, Aerastar Comfort, Junkers, Buderus, Logavent)

- **Buderus Logavent HRV21, HRV31, HRV41** (auch V2): Die drei haben eine **gemeinsame Bedienungsanleitung** (6 720 649 004). Die Doku hier gilt deshalb **vermutlich** für alle drei.
- **Junkers AERASTAR COMFORT LP 250**: wird zusammen mit der Buderus Logavent HRV 31 in einer gemeinsamen Zulassung geführt ([DIBt Z-51.3-241](https://www.dibt.de/pdf_storage/2011/Z-51.3-241%281.51.3-28!07%29.pdf), Fassung 2011) – also vermutlich dasselbe Gerät mit anderem Namensschild.
- **Gemessen ist nur eine HRV21.** Ob HRV31, HRV41 und Aerastar Comfort dasselbe Bedienteil-Protokoll sprechen, ist **nicht gemessen**. Besitzer dieser Geräte: Mitschnitte sind willkommen (siehe [CONTRIBUTING.md](CONTRIBUTING.md)); `python3 -I tools/hrv_decode.py check mitschnitt.sr` zeigt in Sekunden, ob Frameaufbau und Padding passen.
- Das Bedienteil heißt auch **Fernbedienung / Bedieneinheit** (Klemme X1 am Steuergerät).

*English in short: community reverse-engineering of the two-wire remote-control bus of the Buderus Logavent HRV21 / HRV31 / HRV41 and Junkers Aerastar Comfort (LP 250) heat-recovery ventilation units (tested on one HRV21 only; the three HRV models share one manual and the HRV31 shares an approval with the Aerastar Comfort LP 250, but the protocol was not measured on them). Frame format, fan-stage and setpoint decoding are known; temperatures, checksum (none found so far) and sending are open. Captures and decoder included, contributions of logic-analyzer captures welcome.*

> **Nicht verbunden mit Buderus, Bosch oder Junkers.** Alle Namen und Marken gehören ihren Inhabern. Dies ist ein privates Hobbyprojekt; der Hersteller hat kein Protokoll veröffentlicht.

## Sicherheit – bitte zuerst lesen

- Am Bedienteil-Anschluss liegen **ca. 12 V** an. Die Signalleitungen haben **3,3-V-Logikpegel**.
- **Die 12-V-Ader nie an Logic Analyzer oder ESP-GPIOs anschließen.** Typische Analyzer vertragen ca. 5 V, ein ESP32 höchstens 3,3 V.
- Arbeite am **spannungsfreien Gerät** (Netzstecker ziehen), wenn du Kabel anklemmst.
- Dieses Projekt **liest nur mit**. Wer Signale auf den Bus **sendet**, kann das Steuergerät stören – auf eigene Gefahr.
- Keine Gewähr. Du verlierst ggf. die Garantie. Elektrische Arbeiten am 230-V-Teil gehören in Fachhand.

## Stand

| Thema | Status |
|---|---|
| Physik und Pegel | gemessen |
| Zeitraster (U = 0,7075 ms) und Frame-Aufbau | **gesichert** |
| 8 Bit Adresse + 9 Bit Daten + 2 Padding-Bits (`11`), 25 Adressen im Polling-Zyklus | **gesichert** (775/779 Frames mit Padding `11`) |
| D0 trägt genau 1 variables Bit (Adress-LSB, Pulsbreiten an Run 20/36) | **gesichert** (773/773 plausible Frames), Deutung offen |
| Lüftungsstufe 1–4 (Adressen 0xBD, 0xB9) | **gesichert**, 3 Läufe |
| Sollwert (0xB7: 305 − 5·T) | **gesichert**, 7 Punkte |
| Drehzahlen (0xB4/B6, 0xB0/B2), Temperatur-Kandidaten (0xA6, 0xAC) | je **1 Displaypunkt**, plausibel |
| Bypass, Filterwarnung, 0xBC | offen |
| Eingesparte Heizleistung (0xA0/A2), Abluft mit Zehnteln (0xBA) | Kandidaten, gut gestützt |
| Prüfsumme | keine gefunden (nicht ausgeschlossen) |
| Senden (Stufe setzen) | nicht untersucht |

Details: [docs/protocol.md](docs/protocol.md) · Werkzeuge und Tests: [docs/tools.md](docs/tools.md) · Messplanung: [docs/experiments.md](docs/experiments.md).

## Vorschau

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/dashboard_dunkel.png">
  <img src="docs/img/dashboard_hell.png" alt="Dashboard Lüftung in Home Assistant mit Übersichtsgrafik, Verläufen, Wirkungsgrad und Filterkarten">
</picture>

*Gerendert in Home Assistant 2026.12.3 mit simulierten Beispielwerten, keine Messdaten.*

Package, Dashboard und Einbau: [homeassistant/](homeassistant/). Verdrahtung mit Schaltplan: [docs/connecting.md](docs/connecting.md).

## Schnellstart

```
python3 tools/hrv_decode.py stage captures/stufe_a.sr      # erkannte Stufe mit Zeit
python3 tools/hrv_decode.py table captures/04_stufe1_konstant_22s.sr
python3 tools/hrv_decode.py diff  captures/04_stufe1_konstant_22s.sr captures/stufe_c.sr
```

Nur Python 3, keine Zusatzpakete. Die `.sr`-Dateien lassen sich auch mit [PulseView](https://sigrok.org/wiki/PulseView) öffnen.

## Selbst mitmachen

- Du hast eine HRV21 (oder ein baugleiches Gerät)? Ein Mitschnitt mit einem 8‑€‑Logic‑Analyzer hilft: siehe [CONTRIBUTING.md](CONTRIBUTING.md).
- Anschluss am Gerät und ESP-Verdrahtung: [docs/connecting.md](docs/connecting.md).
- Home Assistant: [homeassistant/](homeassistant/) (Package, Dashboard und Übersichtsgrafik, vorläufig).
- ESPHome-Komponente: [esphome/](esphome/) (experimentell, läuft an einer HRV21).

## Lizenz

Code: MIT ([LICENSE](LICENSE)). Dokumentation und Mitschnitte: CC BY 4.0.
