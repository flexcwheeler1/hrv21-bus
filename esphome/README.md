# ESPHome-Komponente `hrv21_bus` (nur lesen)

Liest den Bedienteil-Bus der Buderus Logavent HRV21 mit einem ESP32 mit und liefert Werte für Home Assistant.

**Status: experimentell.** Die Komponente **kompiliert** (ESPHome 2026.12, ESP32, ESP-IDF), ist aber **noch nicht auf einem echten Bus getestet**. Das Dekodieren ist eine Übersetzung des Python-Decoders in `tools/hrv_decode.py`, der an echten Mitschnitten geprüft wurde. Rückmeldungen und Logs sind willkommen.

## Was sie liefert

| Entität | Quelle | Status |
|---|---|---|
| `stage` (Lüftungsstufe 1–4) | Adressen 0xBD / 0xB9 | gesichert (Mitschnitte) |
| `setpoint` (Zuluft-Soll, °C) | Adresse 0xB7 | gesichert (Mitschnitte) |
| `exhaust_raw` (Rohwert, 9 Bit) | Adresse 0xBA | Kandidat Ablufttemperatur, Skala offen |
| `filter_warning` | Adresse 0xBC im Zyklus | Hypothese, wenig Datenbasis |

Mit `log_frames: true` wird **jeder Frame** (Adresse + 9 Datenbits, Padding ignoriert) ins Log geschrieben, im selben Format wie `tools/hrv_decode.py frames`. Das ist gedacht, um weitere Adressen zuzuordnen.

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
