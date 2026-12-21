# ESPHome-Komponente `hrv21_bus` (nur lesen)

Liest den Bedienteil-Bus der Buderus Logavent HRV21 mit einem ESP32 mit und liefert Werte für Home Assistant.

**Status: experimentell.** Die Komponente **kompiliert** (ESPHome 2026.12, ESP32, ESP-IDF), ist aber **noch nicht auf einem echten Bus getestet**. Das Dekodieren ist eine Übersetzung des Python-Decoders in `tools/hrv_decode.py`, der an echten Mitschnitten geprüft wurde. Rückmeldungen und Logs sind willkommen.

## Was sie liefert

| Entität | Quelle | Status |
|---|---|---|
| `stage` (Lüftungsstufe 1–4) | Adressen 0xBD / 0xB9 | gesichert (Mitschnitte) |
| `setpoint` (Zuluft-Soll, °C) | Adresse 0xB7 | gesichert (Mitschnitte) |
| `exhaust_raw` (Rohwert, 9 Bit) | Adresse 0xBA | Kandidat Ablufttemperatur. **Nur Rohwert**, keine Umrechnung, keine Einheit |
| `filter_warning` (**nicht zuverlässig**, siehe unten) | Adresse 0xBC im Zyklus **und** Datenbits wie beobachtet (`11111110111`) | **Widerlegt als Filterwarnung:** 0xBC kommt und geht in Blöcken, auch bei dauerhaft aktiver Warnung (Sitzung 2026-12-21). Der Sensor zeigt nur, ob 0xBC gerade im Zyklus ist. Nicht für Automationen nutzen. |

Mit `log_frames: true` wird **jeder Frame** (Adresse + 9 Datenbits, Padding ignoriert) ins Log geschrieben, im selben Format wie `tools/hrv_decode.py frames`. Das ist gedacht, um weitere Adressen zuzuordnen.

## Rohwert-Sensoren und Umrechnung (`raw`)

Mit `raw:` legst du beliebige Adressen als Sensoren an (9-Bit-Rohwert, nur bei Änderung veröffentlicht). Die Umrechnung steht **in der YAML** (`filters`), nicht im Code, und lässt sich ohne Neubau der Komponente anpassen. In `hrv21.yaml` sind drei Schätzungen vorbelegt:

| Sensor | Rechnung | Grundlage |
|---|---|---|
| Abluft (Schätzung) | `(0xBA − 192) · 0,1` °C | 375 ↔ 18,3 °C (Display), Skala 0,1 K je Schritt **angenommen** |
| Abluft-Drehzahl (Schätzung) | `0xB2 · 4,2` U/min | ein Wertepaar (≈ 460 ↔ 1945 U/min) |
| Zuluft-Drehzahl (Schätzung) | `0xB6 · 4,4` U/min (Median gegen Ausreißer) | ein Wertepaar (≈ 355 ↔ 1580 U/min) |

Das sind **Schätzungen aus je einem Messpunkt**, keine gesicherten Messwerte (Details und Gründe in [../docs/protocol.md](../docs/protocol.md)). Die Rohwerte der Adressen `0xAB`, `0xAF`, `0xA2`, `0xBB`, `0xBE` sind nur zum Zuordnen gedacht (Verlauf im HA-Recorder mit der Außentemperatur vergleichen).

## Diagnose (alles optional, bewusst wenige Entitäten)

| Option | Inhalt |
|---|---|
| `diagnostics` (Textsensor) | alle Zähler in einer Zeile: `ok` (gültig dekodiert), `rejected` (D0-Adressbit passt nicht), `invalid` (D1 ruhig, abgeschnitten oder zu viele Flanken), `unknown_addr`, `overflow` (Flankenpuffer übergelaufen), `pad` (Padding ≠ `11`), `stage?` (unbekannter Wert bei 0xBD/0xB9), `bc?` (0xBC mit anderen Datenbits). Wird höchstens alle 30 s und nur bei Änderung veröffentlicht. |
| `bus_active` (Binärsensor, Heartbeat) | an, solange Frames gültig dekodiert werden; aus, wenn `bus_timeout` (Standard 10 s) kein Frame kam. Nur bei Änderung veröffentlicht. |
| `frames_rejected`, `padding_anomalies` | dieselben Zähler einzeln als Sensoren (nur, falls du sie als Entität willst) |

Unbekannte Adressen und unbekannte Stufenwerte werden **gezählt** und je neuem Wert **einmal** ins Log geschrieben (höchstens 8 verschiedene), damit das Log nicht überläuft. Wurde der Flankenpuffer überschrieben, wird der laufende Frame verworfen und neu synchronisiert (auch dann, wenn der Überlauf erst während des Auslesens passiert). 32-Bit-Zeitstempel überlaufen nach 71,6 min; alle Zeitdifferenzen sind vorzeichenlos bzw. als `int32` gerechnet und davon unberührt.

## Verwendung

1. Verdrahten nach [../docs/connecting.md](../docs/connecting.md): GND, D0 → GPIO18, D1 → GPIO19, je 1 kΩ in Serie. **Nur lesen. Die 12-V-Ader nie an einen GPIO.**
2. [`hrv21.yaml`](hrv21.yaml) ins ESPHome-Dashboard (Home Assistant) kopieren. Die Komponente wird per `external_components` direkt von GitHub geladen. Benötigte Secrets: `wifi_ssid`, `wifi_password`.
3. Beim ersten Mal per USB flashen, später drahtlos.
4. Im Log sollten Zeilen wie `frame addr=0xB7 data9=…` erscheinen. Ändere Stufe oder Sollwert am Bedienteil und beobachte `stage` und `setpoint`.

Zum Testen ohne GitHub: Den Ordner `components/hrv21_bus/` neben die YAML legen und die `local`-Variante in `external_components` einkommentieren.

## So funktioniert es

- Zwei GPIO-Interrupts (beide Flanken) schreiben Zeitstempel (µs) in einen Ringpuffer.
- Eine Pause von mindestens 8 Einheiten (5,66 ms) auf D0, gefolgt von einer steigenden Flanke, startet einen Frame. Basiseinheit U = 0,7075 ms.
- D1 wird bei 7,5 + 4·j Einheiten nach Frame-Start abgetastet (j = 0…18). Die ersten 8 Bit sind die Adresse, dann 9 Datenbits und 2 Padding-Bits (`11`).
- Details und Befunde: [../docs/protocol.md](../docs/protocol.md).

## Grenzen

- Eine Prüfsumme wurde nicht gefunden. Als einzige Plausibilitätsprüfung wird das aus D0 gemessene Adressbit 0 gegen die dekodierte Adresse geprüft (`validate_d0`, Standard an); nicht passende Frames werden verworfen und im Diagnosesensor `frames_rejected` gezählt. Weicht das Padding von `11` ab, steigt `padding_anomalies`; der Frame wird trotzdem verwendet. Bei Störungen können vereinzelt falsche Werte erscheinen.
- Die D0-Prüfung ist nur an Mitschnitten, nicht am ESP getestet. Kommt nach dem Flashen gar nichts an und `frames_rejected` steigt schnell, setze `validate_d0: false` und schick mir das Log.
- Senden wird nicht unterstützt.
- Die Zuordnung von `exhaust_raw` und `filter_warning` ist nicht gesichert.
