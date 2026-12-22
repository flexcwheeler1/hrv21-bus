# Home Assistant: HRV21-Bus-Leser (Package und Dashboard)

Lizenz: MIT (wie das übrige Repo, gilt auch für das SVG).

Dieser Ordner ergänzt die ESPHome-Komponente `hrv21_bus` ([../esphome/README.md](../esphome/README.md)) um ein Home-Assistant-Package und ein Lüftungs-Dashboard.
**Status: vorläufig.** Gesichert sind nur Lüftungsstufe und Zuluft-Sollwert (siehe [../docs/protocol.md](../docs/protocol.md)). Die Temperaturregister sind Kandidaten.

## So sieht es aus

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/img/dashboard_dunkel.png">
  <img src="../docs/img/dashboard_hell.png" alt="Dashboard Lüftung in Home Assistant mit Übersichtsgrafik, Verläufen, Wirkungsgrad und Filterkarten">
</picture>

*Gerendert in Home Assistant 2026.12.3 mit simulierten Beispielwerten, keine Messdaten.*

Auf dem Handy:

<img src="../docs/img/dashboard_handy.png" width="300" alt="Dashboard auf dem Handy, oben die Übersichtsgrafik">

> **Der angezeigte Wirkungsgrad ist keine Messung.** Das Gerät rechnet die eingesparte Heizleistung sehr wahrscheinlich mit einem festen Wirkungsgrad von rund 88 %. Die Rechnung hier gibt deshalb nur diese Konstante zurück. Details: [docs/protocol.md](../docs/protocol.md). Die Karte soll entfallen.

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
| Eingesparte Heizleistung (Gerät, W) | `sensor.hrv21_hrv_luftmenge_vorgabe_roh` (früher „Luftmenge Vorgabe (roh)“) | 0xA0/A2 (sehr wahrscheinlich, ungeprüft) |
| Abluft genau (vorläufig) | `sensor.hrv21_hrv_reg_ba_roh_bedeutung_offen`: 4,7 + (255 − Rohwert mod 256) / 10 | 0xBA (Kandidat) |
| Zuluft-/Abluft-Drehzahl | `sensor.hrv21_hrv_zuluft_drehzahl`, `sensor.hrv21_hrv_abluft_drehzahl` | 0xB0/B2, 0xB4/B6 |

## Alle anpassbaren Stellen

1. **Quell-Entitäten** (7 Zeilen): nur im Block "Eingangsschicht" in `packages/hrv21.yaml` (Spalte `state:`/`availability:`). Ist das ESPHome-Gerät in HA einem **Bereich** zugeordnet, stellt HA den Bereichsnamen oft voran (`sensor.<bereich>_hrv21_hrv_…`). Dann dort die IDs ersetzen.
2. **Dashboard, Block "Experimentell"** (`dashboards/hrv21.yaml`, letzte Karte): nennt die ESPHome-Entitäten direkt. Gleiche Ersetzung wie in 1.
3. **Luftmengen je Stufe:** Standard 70 / 90 / 130 / 170 m³/h (Werkseinstellung HRV21 V2, Anleitung 6 720 649 004, S. 16), wirksam, solange der Regler auf 0 steht. **Am Gerät unter P12 prüfen** und bei Abweichung die Werte eintragen.
4. **Filterintervall:** Regler 0 = Platzhalter 3000 h. **Herstellerwert prüfen** und eintragen.
5. **Drehzahl-Filterwächter:** Das Gerät erkennt Verschmutzung an der Drehzahl (Menü P14). Die Taste "Filter getauscht" löscht die Referenz. Danach bei **Stufe 1** die Taste "Drehzahl-Referenz übernehmen" drücken. Ohne gespeicherte Referenz zeigt das Dashboard den Filter grau mit "Filter prüfen". Die Sensoren "Drehzahl Abweichung" und "Filter verschmutzt (Drehzahl)" warnen ab Warnschwelle (Regler 0 = Standard **+15 %**, Startwert, noch nicht geprüft).
6. **Entity-IDs der Alias-, Statistik- und Energiesensoren** entstehen aus den Namen (Umlaute werden ae/oe/ue-los zu a/o/u, ß zu ss). Wer Namen ändert, muss die IDs in `hrv21_whrg.yaml` und im Dashboard nachziehen.
7. **Grafik:** Pfad `/local/hrv21/waermetauscher.svg?v=3` im Dashboard. Alle Werte der Grafik kommen aus **einem** Sensor, `sensor.hrv21_anzeige_ubersicht` (Attribute ohne Nachkommastellen, „–“ statt „Nicht verfügbar“); beim Antippen öffnet sich der jeweilige Rohsensor. Nach jeder Änderung am SVG `v=` erhöhen. Die Schrift der Werte ist fest (11 bis 15 px), passend für Karten ab ca. 300 px Breite. Größen in `vw` richten sich nach dem Fenster statt nach der Karte und schneiden in mehrspaltigen Ansichten Werte ab. Die Positionen stehen als Prozentwerte je Element.
8. **Dashboard-Einbindung:** Dateiname, Titel und Icon im `lovelace:`-Eintrag.

## Wärmerückgewinnung: Vorsicht

- Die Zuordnung der drei Temperaturregister ist am Display (Seite Z2) **nicht bestätigt**.
- Die Außenluft kommt nur in **ganzen Grad**, die Abluft vorläufig mit Zehnteln (0xBA). Deshalb arbeitet der Wirkungsgrad mit 24-h-Mitteln (`average_step`, `keep_last_sample`) und ist erst nach etwa einem Tag aussagekräftig. Er ist nur gültig, wenn das 24-h-Mittel von Abluft − Außenluft mindestens 5 K beträgt, darunter zeigt die Grafik „–“.
- **Herstellermaximum des Wärmetauschers: 88 %.** Werte darüber deuten auf Rundung oder auf eine falsche Zuordnung hin. Die Grafik zeigt dann „≥ 88 %“, der Sensor behält den Rohwert (Attribut `ueber_herstellermaximum_88`). Zeigen Zuluft und Abluft denselben Wert, ist die Zahl aussagelos.
- Rückgewonnene Leistung: direkt der Gerätewert (Register A0/A2, vermutlich eingesparte Heizleistung in W). Die Energie ist das Integral (Methode links, `max_sub_interval` 5 min).
- Wirkungsgrad = Mittel(Temperaturanhebung) / Mittel(Abluft genau − Außenluft) · 100, beide über 24 h, mit Temperaturanhebung = Leistung / (0,34 · Luftmenge). Luftmenge und Leistung müssen aus demselben Moment stammen: nach einem Stufenwechsel ist die Temperaturanhebung 60 s lang ungültig.

## Hinweise

- Das Filter-Zählen per `history_stats` taugt hier nicht, weil der Recorder nur wenige Tage behält. Deshalb zählt eine Automation alle 5 Minuten Betriebsstunden hoch. Ausfallzeiten von Home Assistant werden nicht mitgezählt.
- **Geprüft:** Beide Packages starten in Home Assistant 2026.12.3 mit simulierten ESP-Sensoren. Alle Entity-IDs der Packages im Dashboard existieren, die direkt genannten ESP-Sensoren sind nur mit den Namen in `esphome/hrv21.yaml` abgeglichen. Leistung, Temperaturanhebung und Wirkungsgrad liefern die erwarteten Werte (117 W, 70 m³/h, 5,3 K → 92,8 %); nach einem Stufenwechsel setzt der Wirkungsgrad kurz aus (im Test rund 90 s) und kommt dann wieder. Das ganze Dashboard ist im Browser gerendert (PC hell und dunkel, Handy hell). Die Logik läuft mit eigenen IDs in einer echten Installation.
- **Nicht geprüft:** andere Home-Assistant-Versionen.
