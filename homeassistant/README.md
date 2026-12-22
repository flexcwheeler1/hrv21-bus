# Home Assistant: HRV21-Bus-Leser (Package und Dashboard)

Lizenz: MIT (wie das übrige Repo, gilt auch für das SVG).

Dieser Ordner ergänzt die ESPHome-Komponente `hrv21_bus` ([../esphome/README.md](../esphome/README.md)) um ein Home-Assistant-Package und ein Lüftungs-Dashboard.
**Status: vorläufig.** Gesichert sind nur Lüftungsstufe und Zuluft-Sollwert (siehe [../docs/protocol.md](../docs/protocol.md)). Die Temperaturregister sind Kandidaten.

## Inhalt

| Datei | Zweck |
|---|---|
| `packages/hrv21.yaml` | Eingangsschicht (Alias-Sensoren), Luftmenge je Stufe, Filter (Betriebsstunden **und** Drehzahl gegenüber Sollwert) |
| `packages/hrv21_whrg.yaml` | Wärmerückgewinnung: 24-h-Mittel, Wirkungsgrad, rückgewonnene Leistung und Energie (vorläufig), Anzeige-Sensor für die Grafik |
| `dashboards/hrv21.yaml` | Dashboard "Lüftung" nur mit Kernkarten (keine HACS-Karten) |
| `www/hrv21/waermetauscher.svg` | Übersichtsgrafik mit Kreuz-Gegenstrom-Wärmetauscher |

## Einbau

1. **Packages** aktivieren (falls noch nicht), in `configuration.yaml`:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
   Beide Dateien aus `packages/` in den Ordner `packages/` legen.
2. **Grafik:** `www/hrv21/waermetauscher.svg` nach `<config>/www/hrv21/` kopieren. Gab es `www/` vorher nicht, ist einmalig ein Neustart nötig. Erreichbar ist sie als `/local/hrv21/waermetauscher.svg`.
3. **Dashboard:** `dashboards/hrv21.yaml` als YAML-Dashboard einbinden:
   ```yaml
   lovelace:
     dashboards:
       lovelace-lueftung:
         mode: yaml
         title: Lüftung
         icon: mdi:fan
         filename: dashboards/hrv21.yaml
   ```
   Oder die Karten aus der Datei in eine bestehende Ansicht kopieren.
4. `ha core check`, dann **Home Assistant neu starten.** `statistics`, `integration` und `utility_meter` sind YAML-Platforms und laden nur beim Start, ein "Neu laden" genügt nicht.

## Entitäten der ESPHome-Beispiel-YAML

Mit [../esphome/hrv21.yaml](../esphome/hrv21.yaml) (Gerätename `hrv21`) entstehen diese IDs. Sie sind die Quellen für den Alias-Block:

| Bedeutung | Entität | Register |
|---|---|---|
| Lüftungsstufe | `sensor.hrv21_hrv_luftungsstufe` | 0xBD (gesichert) |
| Zuluft-Soll | `sensor.hrv21_hrv_zuluft_soll` | 0xB7 (gesichert) |
| Außenluft (vermutlich) | `sensor.hrv21_hrv_zuluft_temperatur_kandidat` | 0xA6 |
| Abluft (Kandidat) | `sensor.hrv21_hrv_abluft_temperatur_kandidat` | 0xAC |
| Zuluft (Kandidat) | `sensor.hrv21_hrv_reg_aa_roh` (Rohwert, 255 − Rohwert mod 256) | 0xAA |
| Zuluft-/Abluft-Drehzahl | `sensor.hrv21_hrv_zuluft_drehzahl`, `sensor.hrv21_hrv_abluft_drehzahl` | 0xB0/B2, 0xB4/B6 |

## Alle anpassbaren Stellen

1. **Quell-Entitäten** (7 Zeilen): nur im Block "Eingangsschicht" in `packages/hrv21.yaml` (Spalte `state:`/`availability:`). Ist das ESPHome-Gerät in HA einem **Bereich** zugeordnet, stellt HA den Bereichsnamen oft voran (`sensor.<bereich>_hrv21_hrv_…`). Dann dort die IDs ersetzen.
2. **Dashboard, Block "Experimentell"** (`dashboards/hrv21.yaml`, letzte Karte): nennt die ESPHome-Entitäten direkt. Gleiche Ersetzung wie in 1.
3. **Luftmengen je Stufe:** Standard 70 / 90 / 130 / 170 m³/h (Werkseinstellung HRV21 V2, Anleitung 6 720 649 004, S. 16), wirksam, solange der Regler auf 0 steht. **Am Gerät unter P12 prüfen** und bei Abweichung die Werte eintragen.
4. **Filterintervall:** Regler 0 = Platzhalter 3000 h. **Herstellerwert prüfen** und eintragen.
5. **Drehzahl-Filterwächter:** Das Gerät erkennt Verschmutzung an der Drehzahl (Menü P14). Die Taste "Filter getauscht" löscht die Referenz. Danach bei **Stufe 1** die Taste "Drehzahl-Referenz übernehmen" drücken. Ohne gespeicherte Referenz zeigt das Dashboard den Filter grau mit "Filter prüfen". Die Sensoren "Drehzahl Abweichung" und "Filter verschmutzt (Drehzahl)" warnen ab Warnschwelle (Regler 0 = Standard **+15 %**, Startwert, noch nicht geprüft).
6. **Entity-IDs der Alias-, Statistik- und Energiesensoren** entstehen aus den Namen (Umlaute werden ae/oe/ue-los zu a/o/u, ß zu ss). Wer Namen ändert, muss die IDs in `hrv21_whrg.yaml` und im Dashboard nachziehen.
7. **Grafik:** Pfad `/local/hrv21/waermetauscher.svg?v=2` im Dashboard. Alle Werte der Grafik kommen aus **einem** Sensor, `sensor.hrv21_anzeige_ubersicht` (Attribute ohne Nachkommastellen, „–“ statt „Nicht verfügbar“); beim Antippen öffnet sich der jeweilige Rohsensor. Nach jeder Änderung am SVG `v=` erhöhen. Die Schrift der Werte ist `clamp(12px, 1.7vw, 20px)`, die Positionen stehen als Prozentwerte je Element.
8. **Dashboard-Einbindung:** Dateiname, Titel und Icon im `lovelace:`-Eintrag.

## Wärmerückgewinnung: Vorsicht

- Die Zuordnung der drei Temperaturregister ist am Display (Seite Z2) **nicht bestätigt**.
- Der Bus liefert nur **ganze Grad**. Deshalb arbeitet der Wirkungsgrad mit 24-h-Mitteln (`average_step`, `keep_last_sample`) und ist erst nach etwa einem Tag aussagekräftig. Er ist nur gültig, wenn Abluft − Außenluft ≥ 8 K gilt, darunter zeigt die Grafik „–“.
- **Herstellermaximum des Wärmetauschers: 88 %.** Werte darüber deuten auf Rundung oder auf eine falsche Zuordnung hin. Die Grafik zeigt dann „≥ 88 %“, der Sensor behält den Rohwert (Attribut `ueber_herstellermaximum_88`). Zeigen Zuluft und Abluft denselben Wert, ist die Zahl aussagelos.
- Rückgewonnene Leistung: `0,34 · Luftmenge · (Zuluft − Außenluft)`, nie negativ. Die Energie ist das Integral (Methode links, `max_sub_interval` 5 min).

## Hinweise

- Das Filter-Zählen per `history_stats` taugt hier nicht, weil der Recorder nur wenige Tage behält. Deshalb zählt eine Automation alle 5 Minuten Betriebsstunden hoch. Ausfallzeiten von Home Assistant werden nicht mitgezählt.
- **Geprüft:** Beide Packages starten in Home Assistant 2026.12.3 mit simulierten ESP-Sensoren. Alle Entity-IDs existieren, Anzeige-Sensor, Wirkungsgrad, Drehzahl-Referenz und Filterwarnung arbeiten wie erwartet. Die Grafik ist in Handybreite hell und dunkel gerendert. Die Logik läuft mit eigenen IDs in einer echten Installation.
- **Nicht geprüft:** das ganze Dashboard mit Kernkarten im Browser. Andere Home-Assistant-Versionen sind ungeprüft.
