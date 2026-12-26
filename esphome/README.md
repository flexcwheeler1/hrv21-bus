# ESPHome-Komponente `hrv21_bus` (nur lesen)

Liest den Bedienteil-Bus der Buderus Logavent HRV21 mit einem ESP32 mit und liefert Werte für Home Assistant.

**Status: experimentell.** Die Komponente **kompiliert** (ESPHome 2026.12, ESP32, ESP-IDF), und läuft seit 2026-12-22 an einer HRV21 (Stufe, Sollwert, Drehzahlen plausibel). Die Frame-Erkennung für kurze Pausen ist am Gerät bestätigt (rund 26 Frames je Zyklus, `invalid=0`). Das Dekodieren ist eine Übersetzung des Python-Decoders in `tools/hrv_decode.py`, der an echten Mitschnitten geprüft wurde. Rückmeldungen und Logs sind willkommen.

## Was sie liefert

Zahlenformat: `val(Adresse) = 255 − (niedrige 8 der 9 Datenbits)`, 16-Bit-Zahlen aus Hi-/Lo-Register desselben Zyklus (siehe [../docs/protocol.md](../docs/protocol.md)).

| Entität | Quelle | Status |
|---|---|---|
| `stage` (Lüftungsstufe 1–4) | `val(0xBD) − 136` (0xB9 als Gegenprobe) | gesichert |
| `setpoint` (Zuluft-Soll, °C, 0,1 Schritte) | `10 + val(0xB7)/10` | gesichert |
| `exhaust_rpm`, `supply_rpm` | `val(0xB4)·256 + val(0xB6)`, `val(0xB0)·256 + val(0xB2)` | gesichert, 2 Displaypunkte (Z1). Median über 3 Werte, höchstens alle 30 s; nach 10 min ohne Update unbekannt |
| `outdoor_temp` (Außenluft) | `val(0xA6)` | hohe Konfidenz (Display Z2 „Frischluft“), ganze Grad. Hieß früher `supply_temp`; der alte Schlüssel geht weiter, misst aber dasselbe |
| `supply_air_temp` (Kandidat Zuluft) | `val(0xAA)` | mittlere bis hohe Konfidenz: vermutlich gemessen (träge, driftet bei Stillstand), ganze Grad. Z2 zeigt für die Zuluft `--` |
| `exhaust_temp` (Kandidat) | `val(0xAC)` | ganze Grad, Display Z2 und Standardanzeige passen |
| `airflow_raw` | `val(0xA0)·256 + val(0xA2)` | trotz des Namens sehr wahrscheinlich die **eingesparte Heizleistung in Watt**; der Name bleibt aus Kompatibilität |
| `exhaust_raw` | `0xBA` | Kandidat für die Abluft mit Zehnteln: `4,7 + (255 − roh mod 256)/10` °C |
| `filter_warning` (Filtermeldung) | ob `0xBC` im Zyklus ist | Meldung „Abluftfilter wechseln“, hohe Konfidenz (Gegenprobe Filterwechsel 2026-12-24). Das Gerät bewertet etwa 2 min nach jedem Stufenwechsel neu; dazwischen ist sie kurz aus |
| `supply_rpm_reference`, `exhaust_rpm_reference` | `val(0xA9)·256 + val(0xAB)`, `val(0xAD)·256 + val(0xAF)` | Bezugsdrehzahlen aus dem Filterabgleich P14 für die **aktuelle** Stufe (Stufe 4 zeigt die Werte von 3). Zuordnung Zuluft/Abluft: hohe Konfidenz. Nur bei Änderung veröffentlicht |

Mit `log_frames: true` wird **jeder Frame** (Adresse + 9 Datenbits, Padding ignoriert) ins Log geschrieben, im selben Format wie `tools/hrv_decode.py frames`. Das ist gedacht, um weitere Adressen zuzuordnen.

## Weitere Rohwerte (`raw`)

Mit `raw:` legst du beliebige Adressen als Sensoren an (9-Bit-Rohwert, nur bei Änderung veröffentlicht). Kein `throttle` verwenden: Es verschluckt die Korrektur nach einem Lesefehler und hält den Fehlwert fest. Gedacht zum Zuordnen weiterer Register über Verläufe im HA-Recorder (z. B. `0xA8`, `0xB8`, `0xBE`). Die früheren Umrechnungen aus `0xBA` und `0xB2`/`0xB6` mit eigenen Faktoren sind **widerlegt** und entfernt.

## Diagnose (alles optional, bewusst wenige Entitäten)

| Option | Inhalt |
|---|---|
| `diagnostics` (Textsensor) | alle Zähler in einer Zeile: `ok` (gültig dekodiert), `rejected` (D0-Adressbit passt nicht), `bit8` (Datenbit 8 = 0, verrutschter Frame, verworfen), `no_reply` (Rahmen auf D0, aber D1 ruhig), `invalid` (zu viele Flanken), `unknown_addr`, `overflow` (Flankenpuffer übergelaufen), `pad` (Padding ≠ `11`), `stage?` (unbekannter Wert bei 0xBD/0xB9), `bc?` (0xBC mit anderen Datenbits), `short`/`full` (Polling-Zyklen ohne/mit 0xB6), `b6gap` (längste Pause zwischen zwei 0xB6-Frames seit dem Start; so alt kann die Abluft-Drehzahl werden). Wird höchstens alle 30 s und nur bei Änderung veröffentlicht. |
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
- Ein Frame startet mit der steigenden D0-Flanke nach einer Pause von mindestens 4,5 Einheiten, oder nach genau 42 D0-Runs, falls die Pause kürzer war (bis herab zu 3 Einheiten). Basiseinheit U = 0,7075 ms.
- D1 wird bei 7,5 + 4·j Einheiten nach Frame-Start abgetastet (j = 0…18). Die ersten 8 Bit sind die Adresse, dann 9 Datenbits und 2 Padding-Bits (`11`).
- Details und Befunde: [../docs/protocol.md](../docs/protocol.md).

## Entprellung

Stufe, Sollwert, Temperaturen und Rohwerte werden erst veröffentlicht, wenn dieselbe Adresse **zweimal hintereinander denselben Wert** liefert. Das kostet einen Polling-Zyklus (ca. 2 s), bei Adressen, die im kurzen Zyklus fehlen, auch länger. Die Drehzahlen ändern sich ständig und behalten stattdessen ihren Median über 3.

## Grenzen

- Eine Prüfsumme wurde nicht gefunden. Als einzige Plausibilitätsprüfung wird das aus D0 gemessene Adressbit 0 gegen die dekodierte Adresse geprüft (`validate_d0`, Standard an); nicht passende Frames werden verworfen und im Diagnosesensor `frames_rejected` gezählt. Weicht das Padding von `11` ab, steigt `padding_anomalies`; der Frame wird trotzdem verwendet. Bei Störungen können vereinzelt falsche Werte erscheinen.
- Die D0-Prüfung läuft auch am ESP (im Betrieb unter 1 % verworfen). Kommt nach dem Flashen gar nichts an und `frames_rejected` steigt schnell, setze `validate_d0: false` und schick mir das Log.
- Senden wird nicht unterstützt.
- *(überholt)* ~~Temperaturen und Drehzahlen beruhen auf je einem Displaypunkt; `exhaust_raw` (0xBA) und `filter_warning` (0xBC) sind nicht zugeordnet.~~ Stand 2026-12-24: Drehzahlen an 2 Displaypunkten bestätigt, `0xBC` als Filtermeldung mit hoher Konfidenz; Temperaturen weiter ganze Grad, `0xBA` Kandidat.
- Umbenannte Entitäten (`HRV Filtermeldung`, `HRV Außenluft-Temperatur`) bekommen in Home Assistant eine neue Entitäts-ID; die alte bleibt als „nicht verfügbar“ stehen und kann gelöscht werden.
