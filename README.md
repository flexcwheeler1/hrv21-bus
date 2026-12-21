# hrv21-bus

Reverse Engineering des Bedienteil-Busses von Lüftungsgeräten **Buderus Logavent HRV21** – mit dem Ziel, Werte in **Home Assistant / ESPHome** zu bekommen.

> **Getestet nur an einer HRV21.** Die Anleitung (6 720 649 004) gilt auch für die Varianten **V2, HRV31 und HRV41**. Ob diese Geräte dieselbe Bedienteil-Elektronik und dasselbe Protokoll nutzen, ist **unbekannt**. Besitzer dieser Modelle: Mitschnitte sind willkommen (siehe [CONTRIBUTING.md](CONTRIBUTING.md)).

*English in short: community reverse-engineering of the two-wire remote-control bus of the Buderus Logavent HRV21 heat-recovery ventilation unit (tested on one HRV21 only; HRV31/HRV41/V2 share the manual, but it is unknown whether they share the protocol). Frame format, fan-stage and setpoint decoding are known; temperatures, checksum (none found so far) and sending are open. Captures and decoder included, contributions of logic-analyzer captures welcome.*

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
| 8 Bit Adresse + 9 Bit Daten + 2 Padding-Bits (`11`), 25 Adressen im Polling-Zyklus | **gesichert** (759/763 Frames mit Padding `11`) |
| D0 trägt genau 1 variables Bit (Adress-LSB, Pulsbreiten an Run 20/36) | **gesichert** (757/757 plausible Frames), Deutung offen |
| Lüftungsstufe 1–4 (Adressen 0xBD, 0xB9) | **gesichert**, 3 Läufe |
| Sollwert (0xB7: 305 − 5·T) | **gesichert**, 7 Punkte |
| Temperaturen (0xBA Kandidat), Drehzahlen, Bypass, Filterwarnung | offen |
| Prüfsumme | keine gefunden (nicht ausgeschlossen) |
| Senden (Stufe setzen) | nicht untersucht |

Details: [docs/protocol.md](docs/protocol.md).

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
- ESPHome-Entwurf: [esphome/](esphome/) (ungetestet, siehe dortige README).

## Lizenz

Code: MIT ([LICENSE](LICENSE)). Dokumentation und Mitschnitte: CC BY 4.0.
