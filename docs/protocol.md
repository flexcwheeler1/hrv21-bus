# Bedienteil-Bus Buderus Logavent HRV21 – Protokoll (Reverse Engineering)

*Nicht mit Buderus/Bosch/Junkers verbunden. Hobbyprojekt, keine Gewähr.*

Gemessen an einer **Buderus Logavent HRV21**. HRV21/31/41 haben eine gemeinsame Anleitung, und die Junkers **Aerastar Comfort LP 250** wird mit der HRV31 in einer gemeinsamen Zulassung geführt; die Doku gilt deshalb **vermutlich** auch dort, **nicht gemessen**.

Stand: 2026-12-21. **Alles hier ist aus Mitschnitten abgeleitet, nicht aus Herstellerdoku.** Sicher / vermutet ist jeweils markiert.

## Physik

- Anschluss X1 „Bedieneinheit, max. 12 V DC“ am Steuergerät, 4 Adern zum Bedienteil (Klemmen 1–4, Zuordnung nicht dokumentiert).
- Gemessen: Klemme 1 GND, Klemme 2 ca. 12 V (Versorgung), Klemme 3 und 4 Signal mit ca. 3 V (3,3‑V‑Logik; im Ruhezustand D0 low, D1 high). Zuordnung Klemme→Funktion bitte am eigenen Gerät prüfen.
- Zwei Signaladern → im Analyzer **CH1 = D0**, **CH2 = D1**. (Welche Ader welche ist, ist aus den Daten gesichert: D0 gibt den Takt/Rahmen vor, D1 trägt die Daten.)
- Analyzer-Eingänge vertragen nur ca. 5 V → **12‑V‑Adern nie an den Analyzer.**

## Zeitraster (sicher)

- Basiseinheit **U = 0,7075 ms** (≈ 1413 Hz). Alle Pulsbreiten sind Vielfache davon.
- Frame alle ≈ 86 ms (≈ 11,6 Frames/s), Dauer 83 U ≈ 58,7 ms, danach Pause (variiert, meist 22–64 U, vereinzelt nur 3–9 U).
- Kein UART: Standard-UART-Parameter (7/8 Bit, N/E/O, 1/2 Stop, normal/invertiert) passen weder auf D0 noch D1.

## Frameaufbau (sicher)

![Signalverlauf von D0 und D1 für einen Frame der Adresse 0xBD](img/frame.svg)

Nachgerechnet mit `python3 -I tools/hrv_decode.py check captures/*.sr` (siehe unten).

- **D1** (Ruhepegel high): Der D1-Burst beginnt **1 U nach D0‑Frame‑Start**. Danach 19 Bit‑Zellen à 4 U, ab Einheit 8 nach Frame‑Start ausgerichtet; Abtastung in der Zellmitte bei **t = 7,5 + 4·j U** (j = 0..18). Flanken driften später im Frame um bis zu 1 U, deshalb vor der Zellmitte abtasten (7,5 statt 8,5).
- Die 19 Bits sind **8 Bit Adresse (MSB zuerst) + 9 Bit Daten + 2 Padding-Bits**.
- **Padding = `11`** in 775 von 779 Frames (7 Dateien mit aktivem D1; `01_erste_aufnahme` wird übersprungen, weil D1 dort inaktiv war; zählt man sie mit, sind es 889 von 893; mit der alten Frame-Erkennung waren es 759 von 763). Die 4 Abweichungen sind **nicht erklärt** (Vermutung: Abtast-Drift oder gestörter Frame, nicht getestet). Eine davon hat zudem eine unbekannte Adresse (0x50).
- **Frühere Doku sprach von 11 Datenbits.** Das waren 9 Daten + 2 Padding-Bits. Die Wertetabellen unten sind weiter in der 11-Bit-Schreibweise angegeben (die letzten zwei Bits sind das Padding).
- **Prüfsumme: keine gefunden.** Belegt sind nur konstante Padding-Bits und negative lineare bzw. Paritätstests. Eine nichtlineare Prüfsumme innerhalb der 9 Datenbits ist damit **nicht ausgeschlossen**.

## D0 (sicher)

- D0 (Ruhepegel low): Frame-Start = Anstieg nach einer Pause ≥ 4,5 U **oder** genau 42 Runs nach dem letzten Start. Die Pause schwankt von **3 U** bis über 60 U, Low-Phasen im Frame dauern höchstens 3 U; eine feste Pausenschwelle allein reicht deshalb nicht. Danach 42 Runs (Hoch-/Tiefphasen) bis zum Frame-Ende; Header `11000110`, anschließend Slots à 4 U (`1110`).
- **D0 trägt genau ein variables Bit: das niedrigste Adressbit (gerade/ungerade).** Es steckt in zwei High-Pulsbreiten pro Frame (Run-Index ab Frame-Start, Run 0 = erster High-Run):
  - **Run 20:** 4 U bei gerader Adresse, 3 U bei ungerader.
  - **Run 36:** 2 U bei gerader Adresse, 3 U bei ungerader.
- Alle anderen D0-Runs sind konstant. Der letzte Run (Pause) schwankt und ist Rauschen.
- Prüfung: Bei den 773 plausiblen Frames (Padding `11`, Adresse unter den 25 bekannten) stimmt die Regel in **773 von 773**. Über alle 779 Frames sind es 775, die 4 Ausnahmen sind Störframes (unbekannte Adresse oder Padding ≠ `11`). „100 %“ gilt also nur für die gefilterten Frames.
- Das ist **nur ein Zusammenhang in den Pulsbreiten**. Es heißt nicht, dass es eine Parität ist, dass das Gerät antwortet oder dass der Bus bidirektional ist.

## Prüfkommando

```
python3 -I tools/hrv_decode.py check captures/*.sr
```

Zählt Padding-Bits und prüft die D0-Regel an Run 20 und 36. Exit-Code 1, wenn ein plausibler Frame die D0-Regel verletzt. Als Regressionstest nutzbar.

## Polling-Zyklus (sicher)

- Pro Frame wird eine andere Adresse gesendet; ein Durchlauf aller **25 Adressen** dauert ≈ 2,1 s und wiederholt sich.
- Adressen: `A0 A2 A4 A6 A7 A8 A9 AA AB AC AD AE AF B0 B1 B2 B4 B6 B7 B8 B9 BA BB BD BE`.
- `0xB2` und `0xB6` ändern sich auch ohne Bedienung. Bedeutung **offen** (der Wertebereich von 0xB6, etwa 310…334, passt nicht zu Sekunden oder Minuten).

## Lüftungsstufen (0xBD, 0xB9 sicher; übrige Zeilen nicht verifiziert)

Datenbits (9 Daten + 2 Padding, als 11 Stück geschrieben) bei Stufe 1 / 2 / 3 / 4:

| Adr. | Stufe 1 | Stufe 2 | Stufe 3 | Stufe 4 |
|---|---|---|---|---|
| 0xBD | 10111011011 | 10111010111 | 10111010011 | 10111001111 |
| 0xB9 | 11111000111 | 11110110111 | 11110010111 | 11101110111 |
| 0xA2 | 11000000111 | 10101110111 | 10001010111 | 11100110111 |
| 0xAB | 11010111011 | 10100111111 | 11011101011 | 11011101011 |
| 0xAF | 10101001011 | 10101000011 | 10000110011 | 10000110011 |
| 0xAD | 11111101011 | 11111101011 | 11111100111 | 11111100111 |
| 0xA9 | 11111101011 | 11111101011 | 11111100011 | 11111100011 |
| 0xA0 | 11111111111 | 11111111111 | 11111111111 | 11111111011 |

- **Nur `0xBD` und `0xB9`** sind gesichert (reproduziert in 3 Läufen); sie unterscheiden alle vier Stufen eindeutig. Die übrigen Zeilen (`0xA2`, `0xAB`, `0xAF`, `0xAD`, `0xA9`, `0xA0`) sind in den Mitschnitten beobachtet, aber **nicht verifiziert** und nicht gedeutet. `tools/hrv_decode.py stage` nutzt sie.
- Der neue Wert erscheint 1–2 s nach dem Tastendruck (Polling‑Zyklus).

## Sollwert (sicher, 7 Punkte exakt)

Adresse **0xB7**, erste 8 der 9 Datenbits (MSB zuerst) = **305 − 5·T**, T = Zuluft-Sollwert in °C (ganzzahlig, 10…30). Das 9. Datenbit und die 2 Padding-Bits waren immer `111`.

| T (°C) | 10 | 15 | 19 | 20 | 21 | 25 | 30 |
|---|---|---|---|---|---|---|---|
| Byte | 255 | 230 | 210 | 205 | 200 | 180 | 155 |

Gleichbedeutend: invertiertes Byte = 5·(T−10), also 0…100 für 10…30 °C (Anteil des Bereichs in Prozent). Der Wert erscheint 1–2 s nach der Tasteneingabe im Polling-Zyklus.

## Kandidaten (noch nicht gesichert)

- *(überholt, siehe „Zahlenformat und dekodierte Register“: 0xBA wird nicht mehr als Abluft geführt, Bedeutung offen)* **0xBA, 9 Datenbits** (Zahl 373…378 in den Mitschnitten): ändert sich langsam über Stunden um einzelne Schritte und ist von Stufe und Sollwert unabhängig. Passt zur **Ablufttemperatur (Ist)**; die Skala (0,1 °C pro Schritt?) ist offen. Messpunkte: Display 18,3 °C am 20.12. um 21:36 Uhr (`filter_an`: 375), laut Erinnerung ca. 18,7 °C bei den Sollwert-Aufnahmen (378). Mit weiteren Punkten klären (mindestens 3 Punkte für eine lineare Skala).
- ~~**Filterwarnung (Abluftfilter wechseln)**~~ *(überholt, siehe „Beobachtungen aus der ESP-Sitzung“: 0xBC fehlte bei aktiver Warnung)* Vermutlich an die **Adresse 0xBC** gebunden. In `filter_an` (Display zeigt Warnung, Stufe 1, Soll 19) erscheint 0xBC dreimal, einmal pro Polling-Zyklus, mit Daten `11111110111` (Bit 7 = 0). In **keiner** der 16 anderen Mitschnitte ohne Warnung kommt 0xBC vor; dort hat der Zyklus 25 Adressen, nicht 26. Hypothese: Bei aktiver Warnung kommt eine 26. Adresse in den Zyklus. **Bestätigung steht aus** (Gegenaufnahme `filter_aus` unter gleichen Bedingungen; ein einziger Mitschnitt mit Warnung).

## Noch offen

(Details zum Anschluss: [connecting.md](connecting.md).)

- Bedeutung der 9 Datenbits der meisten Adressen (Zahlenwert? Bitfeld?). Prüfsumme: keine gefunden, nicht ausgeschlossen.
- Ursache der 4 Frames mit Padding ≠ `11`.
- Temperaturen: zweiter Displaypunkt (Z2) für `0xA6` und `0xAC`. Drehzahlen: siehe „Zahlenformat und dekodierte Register“.
- Schreibrichtung: Kann man Stufe/Soll vom ESP aus **senden**? Dafür muss geklärt werden, wer den Takt (D0) treibt und wer D1. *Nicht untersucht*, Eingriff am Bus mit Vorsicht (12‑V‑Versorgung vom Gerät, Pegel 3,3 V).

## Beobachtungen aus der ESP-Sitzung vom 2026-12-21 (`captures/session_20261221_2150.jsonl`, ca. 13 min)

Frames stammen vom ESP (D0-Adressbit geprüft, ohne Padding). Einzelne Lesefehler sind möglich.

- **Kette Bus → ESP → HA funktioniert:** Sollwert +1 ergibt `0xB7` = `110011011` (byte 205 → 20 °C), zurück `110100101` (19 °C). Stufe 2 ändert `0xB9` auf `111101101`, `0xAB`/`0xAF` wie in der Tabelle oben.
- **Der Polling-Zyklus ist nicht konstant**, sondern wechselt zwischen Zuständen (Ursache offen): kurz (13–19 Adressen, nur 1–4 ungerade, u. a. in den ersten ca. 170 s und beim Seitenblättern in Z1), voll (25 Adressen) und voll + `0xBC` (26 Adressen). Die Aussage „immer 25 Adressen“ gilt also nur für den vollen Zustand.
- **`0xBC` kommt und geht in Blöcken** (sichtbar etwa 14–190 s und ab ca. 395 s, nicht in 190–395 s), mit fast immer denselben Datenbits `111111101`. Mit `0xBC` ändert sich zugleich `0xBE`: 175 (`101010000`) mit `0xBC`, 191 (`101000000`) ohne, an beiden beobachteten Übergängen (184/186 s und 402/404 s; vor 171 s kam kein `0xBE`-Frame). `0xBB` ist **nicht** gekoppelt *(korrigiert)*: Es wechselte nur einmal, 159 → 31 bei t = 529–531 s, mitten in einem `0xBC`-Block, Ursache offen. `0xBC` = 224 bei t = 171,9 s ist ein Lesefehler (Datenbit 8 = 0). Laut Nutzer (aus der Erinnerung, nicht protokolliert) waren rote LED und Meldung „Abluftfilter wechseln“ **auch in 190–395 s an**, als 0xBC fehlte. Damit ist „0xBC = Filterwarnung“ **nicht haltbar**: Es ist ein anderer, wechselnder Zustand, an den auch 0xBE gekoppelt ist. Was ihn umschaltet, ist offen (der Nutzer weiß nicht mehr, was kurz vor den Wechseln bei ca. 170 s und ca. 395 s am Gerät gemacht wurde). Die Filterwarnung selbst ist weiter keinem Register zugeordnet; der Test Aus/An steht aus.
- **`0xBF`** (3 Frames) und **`0x77`** (1 Frame) kamen nur einzeln vor, vermutlich Lesefehler.
- *(überholt, siehe „Zahlenformat und dekodierte Register“: richtig ist Hi-/Lo-Byte-Paarung `0xB4`/`0xB6` und `0xB0`/`0xB2`; die Skalen 4,2 und 4,4 waren falsch, die Ausreißer sind Byte-Überläufe)* ~~**`0xB2` und `0xB6` als Drehzahlen (Hypothese, 1 Wertepaar)**~~: Beide zeigen beim Stufenwechsel glatte Hoch- und Runterläufe (Sitzung, t = 250–330 s): `0xB2` fällt von ca. 483 auf 321 und steigt dann wieder auf ca. 458, `0xB6` fällt von ca. 484 auf 262 und steigt auf ca. 360. Im Ruhezustand (Stufe 1) liegen sie bei ≈ 458 (`0xB2`) und ≈ 355 (`0xB6`), das Verhältnis ≈ 1,27. Das Display (Z1) zeigte 1945 U/min Abluft und 1580 U/min Zuluft, Verhältnis ≈ 1,23. Daraus folgt grob **4,2 U/min je Zählschritt bei 0xB2** und ca. 4,4 bei 0xB6, aus nur einem Punkt (und mit einigen Sekunden Zeitversatz zwischen Display und Register). Zuordnung `0xB2` = Abluft, `0xB6` = Zuluft ist **nicht gesichert**. In `0xB6` kommen vereinzelt Ausreißer vor (z. B. 490/484/502 mitten in einem Hochlauf), vermutlich Lesefehler. Die frühere Vermutung „Uhrzeit/Zähler“ ist damit unwahrscheinlicher. Beide Adressen sind gerade, passend zur Richtungs-Hypothese (Wert vom Gerät).
- Z2 zeigte ganzzahlig „Abluft 18, Zuluft 10“; `0xBA` lag bei `377…380`. Das ist kein neuer Skalenpunkt. Eine **Zulufttemperatur von 10 °C** lässt sich keinem der 25 Register zuordnen (bei gleicher Skala wie 0xBA müsste ein Wert um 290 auftauchen, den es nicht gibt). Auch `Frischluft/Außen` (Display `---`) ist offen.
- Viele Register liegen konstant bei Werten nahe 511 (`0xA0`, `0xA4`, `0xA7`, `0xAE`, `0xB1`, `0xB0` = 505, `0xB4` = 504, `0xA9`/`0xAD` = 506): vermutlich ungenutzte oder neutrale Felder, **keine Deutung**.
- Nicht zugeordnet blieben die Anzeigen „Intensivlüftung 59 m“, Volumenströme L1–L4 (70/90/130/170 m³/h), Abluftverhältnis 0 %, Datum/Uhrzeit: In keinem Register ist ein dazu passender, sich ändernder Wert erkennbar. `0xB8` = 388 und `0xB7` (Sollwert) sind konstant.

## ~~Umrechnung in der ESPHome-Beispiel-YAML~~ (überholt)

*(überholt am 2026-12-22)* ~~Die frühere Beispiel-YAML rechnete `(0xBA − 192) · 0,1` °C und `0xB2 · 4,2` bzw. `0xB6 · 4,4` U/min.~~ Diese Faktoren und Zuordnungen sind **widerlegt**; die Beispiel-YAML verwendet jetzt das Zahlenformat unten.

## Zahlenformat und dekodierte Register (Stand 2026-12-22)

Nachgerechnet an `captures/` und der Sitzung `session_20261221_2150.jsonl` (Prüfung: `tests/test_hrv_decode.py`, Befehl `hrv_decode.py values`).

- **Wert eines Registers:** `val(Adresse) = 255 − (niedrige 8 der 9 Datenbits)`, also invertiert. **Datenbit 8 (MSB der 9 Datenbits) ist in 9106 von 9113 Frames 1**, Bedeutung offen (7 Ausnahmen, vermutlich Lesefehler). Am ESP wurde ein solcher Fall beobachtet: `0xA8` = 247 (`011110111`) statt 495 (`111101111`), also um ein Bit verrutscht. Die Komponente verwirft Frames mit Bit 8 = 0.
- **16-Bit-Zahlen** liegen auf zwei Adressen (Hi- und Lo-Byte), die im Polling-Zyklus **direkt hintereinander** kommen: `val(hi)·256 + val(lo)`. Hi und Lo dürfen nur aus **demselben Zyklus** kombiniert werden; sonst entstehen Sprünge um 256 beim Byte-Überlauf. Die früheren „Ausreißer“ in 0xB6 (z. B. 279 → 490) waren solche **Überläufe des Lo-Bytes**, keine Lesefehler.
- Die alte Sollwertformel (`305 − 5·T` auf den ersten 8 Datenbits) ist **identisch** zu `10 + val/10`: dieselben 7 Punkte, kein Widerspruch.

| Größe | Register | Formel | Beleg | Status |
|---|---|---|---|---|
| Lüftungsstufe 1–4 | `0xBD` | `val & 7`, 0 = aus, Wert 32 = Automatik | `stufe_a..d`, zwei Sitzungen | Stufe gesichert, Aus und Auto je 1 Sitzung |
| Zuluft-Sollwert | `0xB7` | `10 + val/10` °C | 7 Punkte, Sitzung (19 → 20 → 19) | gesichert |
| Abluft-Drehzahl | `0xB4` (hi), `0xB6` (lo) | `val(B4)·256 + val(B6)` | Display 1945, Bus 1935–1955 (B6 fehlt im kurzen Zyklus, davor gehalten); Stufen 1–4: ca. 1830 / 2050 / 2430 / 2770; Display 1665, Bus 1668 (24.12.) | gesichert, 2 Punkte |
| Zuluft-Drehzahl | `0xB0` (hi), `0xB2` (lo) | `val(B0)·256 + val(B2)` | Display 1580, Bus 1577–1592; Stufen 1–4: ca. 1570 / 1670 / 1995 / 2340; Display 1145, Bus 1155 (24.12.) | gesichert, 2 Punkte |
| Außenlufttemperatur („Frischluft“) | `0xA6` | `val` in °C | Display Z2 am 22.12.: Frischluft 10, Bus 10 | hohe Konfidenz |
| Ablufttemperatur (Kandidat) | `0xAC` | `val` in °C | Display Z2: 18, Bus 18 (21.12.). Standardanzeige 18,3 am 20.12., Bus 18; laut Anleitung S. 27 zeigt sie dort die Ablufttemperatur | 2 Ablesungen, aber beide bei 18 |
| Eingesparte Heizleistung (vom Gerät geschätzt) | `0xA0` (hi), `0xA2` (lo) | `val(A0)·256 + val(A2)` in W | proportional zu Luftmenge **und** Temperaturhub, siehe unten; früher als „Luftmengen-Vorgabe“ geführt | gesichert: Display 159, Bus 159 (22.12.) |
| Zulufttemperatur (Kandidat) | `0xA8` und `0xAA` | `val` in °C | eher gemessen als berechnet, siehe unten; driftet bei 20 min „aus“ (24.12.); Display Z2 zeigt für Zuluft `--` | mittlere bis hohe Konfidenz |
| Ablufttemperatur mit Zehnteln | `0xBA` | `4,7 + val/10` °C | ändert sich zeitgleich mit der Heizleistung, passt zu `0xAC` | Größe: hohe Konfidenz; Versatz 4,7: mittlere Konfidenz, **1 Displaypunkt** |
| Meldung „Abluftfilter wechseln“ (Kandidat) | `0xBC` | im Zyklus vorhanden | siehe Sitzungen vom 2026-12-22 und 2026-12-24 | hohe Konfidenz, Gegenprobe Filterwechsel vorhanden |

**Plausibilität am 2026-12-22, ca. 09:25 (ohne Ablesung am Display):** `0xAC` = 16 bei Raumtemperaturen von 16,5–18 °C nach der Nachtabsenkung (Vorabend: 18). `0xA6` = 8 bei ca. 5–6 °C außen. Das stützt beide Zuordnungen, ersetzt aber keinen zweiten Displaypunkt.

**`0xA6` ist vermutlich die angesaugte Außenluft vor dem Wärmetauscher** (mittlere bis hohe Konfidenz), obwohl in der Sitzung zu Z2 „Zuluft 10“ notiert wurde. Z2 hat laut Anleitung drei Zeilen: Frischluft, Ablufttemp., Zulufttemp.; „Frischluft“ wurde nicht notiert. Der Wert liegt nahe an der Außentemperatur und weit unter der Abluft. Hinter einem arbeitenden Wärmetauscher wäre er deutlich höher. Test: Verlauf von `0xA6` über einige Tage gegen einen Außenfühler legen. Einen Wirkungsgrad daraus nur als vorläufig ausgeben.

**`0xA0`/`0xA2` = eingesparte Heizleistung in Watt:** *(Korrigiert: Das Gerät nutzt nicht die Zuluft, sondern einen festen Wirkungsgrad, siehe „Sitzung vom 2026-12-22“.)* Der Wert folgt scheinbar `0,34 · Luftmenge · (Zuluft − Außenluft)`. Bei Stufenwechseln ändert er sich genau im Verhältnis der Luftmengen, zwischen den Tagen mit den Temperaturen.

| Zeitpunkt | Wert | Wert / (0,34 · m³/h) | `0xAA` − `0xA6` | `0xAC` − `0xA6` |
|---|---|---|---|---|
| 20.12., Stufen 1–4 | 126 / 162 / 234 / 306 | 5,3 K | 6 K | 6 K |
| 21.12., Stufen 1–3 | 174 / 224 / 323 | 7,3 K | 7 K | 8 K |
| 22.12., 09:24, Stufe 1 | 174 | 7,3 K | 8 K | 8 K |
| 22.12., 14:14, Stufe 1 | 117 | 4,9 K | 5 K | 5 K |

Der Wert 323 ist **kein Lesefehler**: Beim Zurückschalten von Stufe 2 auf 1 (Taste läuft 2 → 3 → 4 → 1) lagen die Stufen 3 und 4 je einen Polling-Zyklus an. Bei t = 280 s stehen `0xBD` = 139, `0xB9` = 26, `0xAB` = 69, `0xAF` = 243, `0xA9` = 7 und `0xAD` = 6, genau wie in `stufe_c.sr`; bei t = 281,9 s folgt `0xBD` = 140 (Stufe 4). Erwartet wären 174 · 130/70 = 323,1. `0xA0` = 1 ist dabei das normale Hi-Byte für Werte ab 256, wie bei 306 in `stufe_d.sr`.

Die Differenzen aus ganzen Grad haben bis zu ±1 K Fehler. Die Sitzung vom 21.12. spricht für `0xAA` (oder `0xA8`) als Zuluft und gegen `0xAC`. Der Faktor 0,34 ist angenommen, nicht gemessen. Test: Info-Seite „aktuell eingesparte Heizleistung“ (Taste Menü aus der Standardanzeige) mit dem Buswert vergleichen.

**`0xBA` als Abluft mit Zehnteln:** Die Standardanzeige zeigt die Abluft mit einer Nachkommastelle, `0xAC` liefert nur ganze Grad. Mit `4,7 + val/10` ergeben sich 18,3–18,5 am 20.12. (`0xAC` = 18), 17,9–18,2 am 21.12. (18), 16,5 am 22.12. um 09:24 (16) und 18,3 um 14:14 (18). Der letzte Wert lag im vorher angegebenen Erwartungsbereich. Die ältere Umrechnung `(roh − 192) · 0,1` hatte die falsche Richtung und bleibt widerlegt. Der Versatz 4,7 ist nur an einem Displaywert festgemacht.

**Kurzer Polling-Zyklus: Das Gerät fragt zeitweise schneller ab, und der alte Decoder verlor dabei Frames** (am ESP bestätigt, 2026-12-22). Dass Adressen fehlten, lag also vermutlich am Decoder, das schnellere Tempo am Gerät. Bis 2026-12-22 verlangte der Decoder eine Pause ≥ 8 U vor jedem Frame. Frames mit kürzerer Pause verschmolzen und gingen verloren. Belege:

- In den `.sr`-Mitschnitten kommen Pausen von 3, 6 und 7 U vor. Mit der korrigierten Erkennung sind 16 Frames mehr lesbar, alle 16 mit Padding `11` und passender D0-Regel.
- In der Sitzung ist die Lücke zwischen `0xBA` und `0xB4` im „kurzen“ Zyklus im Median 597 ms lang. Für die 8 fehlenden Adressen (`AD AF A9 AB B7 B9 B1 B6`) sind das 9 Schritte zu je ca. 66 ms: Die Zeit vergeht, nur die Frames fehlen.
- Zyklusdauer (Median): „kurz“ 1,88 s, voll mit `0xBC` 2,15 s, voll ohne `0xBC` 2,06 s. Ein echter Zyklus mit nur 13–16 Adressen müsste etwa 1,1–1,3 s dauern. Mit 26 Adressen gerechnet sind es 72 statt 83 ms je Adresse, die mittlere Pause sinkt von ca. 34 U auf ca. 19 U. Einzelne Pausen fallen damit unter die alte Schwelle von 8 U.
- Am ESP zählte `invalid` (zu viele Flanken) rund 2 Fälle je Zyklus, `no_reply` dagegen 0.
- **Vorher/nachher am ESP, beide Male mit `0xBC` im Zyklus:** alte Erkennung `short=781 full=8 invalid=1633 b6gap=582s`, neue `short=1 full=126 invalid=0 b6gap=1s` bei rund 26 Frames je Zyklus. Die Adressen fehlten also nie auf dem Bus.

Aussagen oben zu kurzen Zyklen und fehlenden Adressen sind damit **überholt**: Der Zyklus hat 25 Adressen, mit `0xBC` 26, nur das Tempo wechselt.

Kurze Zyklen traten fast nur zusammen mit `0xBC` auf (je nach Zählweise 128 von 133 oder 124 von 124). Der Grund ist **offen**. Die zusätzliche Adresse erklärt es nicht: Volle Zyklen mit `0xBC` sind länger, nicht dichter.

Zuvor als Hypothese geführt und damit **überholt**: `0xB2` = Abluft-Drehzahl (richtig: Lo-Byte der **Zuluft**-Drehzahl), `0xB6` = Zuluft (richtig: Lo-Byte der **Abluft**), Faktoren 4,2 und 4,4, `0xBA` mit der Umrechnung `(roh − 192) · 0,1`, `0xA0`/`0xA2` als Luftmengen-Vorgabe, `0xB2`/`0xB6` als Uhrzeit.

## Lesefehler mit Datenbit 8 = 1

Nicht jeder einzelne abweichende Frame ist ein Lesefehler: `0xA2` pendelt um 2 W (z. B. 178/180) und `0xBA` um 0,1 K, wenn der Wert an einer Rundungsgrenze liegt.

Einzelne Lesefehler bestehen die Bit-8-Prüfung. In der Sitzung vom 2026-12-21: `0xA0` = 161 (t = 88,3 s), `0xBB` = 9 (282,0 s), `0xAA` = 16 (633,9 s, auch ein echter kurzer Wechsel möglich), `0xB9` = 15 (688,4 s). Die Komponente fängt solche Einzelfälle ab: einfache Werte erst nach zwei gleichen Frames, 16-Bit-Paare über den Median aus drei Zyklen. Wer Mitschnitte selbst auswertet, muss das ebenfalls tun. Umgekehrt kann ein echter Zustand nur einen Zyklus dauern, deshalb vor dem Verwerfen die übrigen Register desselben Zyklus ansehen.

## Angaben aus der Anleitung

Quelle: Installations- und Wartungsanleitung Logavent HRV21 V2/31/41, 6 720 649 004 (2013/02), gedruckte Seitenzahlen.

- **Fühler:** Pt1000 für Zuluft (X4), Abluft (X5) und Außenluft (X6) sind ab Werk verdrahtet; Außentemperatur (X2) und Nachheizung (X3) sind Zubehör (S. 9, 11). Fehlen sie, zeigt Z3 vermutlich `---`.
- **Zuluft unter 6 °C:** Das Gerät schaltet mit Störung 11 ab (S. 36). Zusammen mit dem nächsten Punkt spricht das gegen `0xA6` als Zuluft.
- **Zuluft und Abluft** sollen höchstens 4,5 K auseinanderliegen, darüber schaltet ein Vorheizregister zu (S. 16). `0xA6` lag 8 K unter der Abluft.
- **Wärmebereitstellungsgrad** der HRV21 V2: höchstens 88 % (S. 11). Höhere Rechenwerte deuten auf Rundung (der Bus liefert ganze Grad) oder eine falsche Zuordnung.
- **Luftmengen** ab Werk: 70 / 90 / 130 / 170 m³/h, einstellbar in P12 (S. 11, 34).
- **Filtermeldung:** Sie beruht auf der **Drehzahl** der Gebläse. P14 (Filterabgleich) nimmt die Sollwerte für die Stufen 1 bis 3 auf (S. 34). Für eine eigene Überwachung sind deshalb die Drehzahlen `0xB0`/`0xB2` und `0xB4`/`0xB6` bei fester Stufe geeignet.
- **Sollwert (`0xB7`):** Aktiv erwärmt wird die Zuluft nur mit einem Nachheizregister (S. 31).

### Sitzung vom 2026-12-22 (heizleistung, z2, start, auto, manuell, aus, an)

`captures/session_20261222_2048.jsonl` (T480, abends), 5658 Frames, 480 s.

- **Eingesparte Heizleistung bestätigt:** Anzeige 159, Bus `0xA0`/`0xA2` = 159 im selben Zeitraum. Zuordnung gesichert (1 Displaypunkt mit exaktem Treffer, dazu Skalierung mit der Luftmenge).
- **`0xBD` ist ein Bitfeld:** `1 0 A 0 1 s s s`, `s` = Stufe 1–4, `A` (Wert 32) = Automatik. Auto lieferte 170 = 136 + 32 + 2. Stufe 2 belegen gleichzeitig `0xB9`, `0xAB`, `0xAF`, die Drehzahlen und die Heizleistung (155 · 90/70 = 199, gemessen 199). Auto-Bit: hohe Konfidenz, aber nur 1 Sitzung und 1 Stufe.
- **Aus:** `0xBD` = 0, Heizleistung 0, Drehzahlen laufen auf 0. `0xB9` bleibt auf dem letzten Stufenwert stehen und darf deshalb nicht als zweite Stufenquelle dienen.
- **Sollwert im Automatikbetrieb:** `0xB7` = 18,0 °C statt 19,0. Vermutlich gilt dort die Temperatur des Zeitprogramms (mittlere Konfidenz).
- **`0xBB` = Fachmannebene (hohe Konfidenz):** 159 im Normalbetrieb, 31 (Bit 7 = 0) ab der PIN-Eingabe, zurück auf 159 beim Verlassen (t = 179 und 252 s). Am 21.12. wechselte der Wert ebenso kurz vor den Fachmann-Seiten (t = 531 s).
- **Z2:** notiert `10 18 --`, in der Reihenfolge Frischluft, Abluft, Zuluft. Damit ist `0xA6` = Frischluft (Außenluft) durch das Display gestützt (hohe Konfidenz). Für Zuluft zeigte das Display `--`, also **keinen Wert** (vom Nutzer bestätigt). Was `0xA8`/`0xAA` (17) messen, ist damit wieder offen.
- **`0xBC` = Meldung „Abluftfilter wechseln“ (hohe Konfidenz, endgültiger Beleg durch Filterwechsel steht aus).** Mit `0xBC` stand die Meldung im Display (Ruhe, 36–75 s), am Ende ohne `0xBC` war sie weg. `0xBC` verschwand beim Wechsel auf Automatik, am 21.12. beim kurzen Ausschalten (t = 186 s: `0xBD` = 0, Heizleistung 0, Drehzahlen fallen) und kam dort bei t = 404 s wieder, **rund 120 s nach der letzten Stufenänderung** (zurück auf Stufe 1 bei t = 284 s). Am 22.12. war sie laut HA-Verlauf um 20:57 Uhr wieder da, 1 bis 2 Minuten nach dem Einschalten um 20:55:46. Beides passt zu einer Meldung, die nach etwa 2 Minuten gleichmäßigem Betrieb neu bewertet wird. Auch der Nutzer kennt die Displaymeldung so: Sie kommt nach ein paar Minuten zurück. `0xBE` wechselt mit (175 mit, 191 ohne; Bit 4). Reine Menübedienung löscht sie nicht: Am 22.12. blieb `0xBC` bei Menütaste, PIN-Eingabe und Fachmannebene durchgehend da. Dagegen spricht nur eine Erinnerung vom 21.12., nach der die Meldung auch ohne `0xBC` an war. Test: Verlauf von `0xBC` mit der Anzeige vergleichen, vor und nach dem Filterwechsel.
- **Verworfene Frames:** 31 von rund 5690 (0,5 %), alle zu Recht. Auch die fünf mit Padding `11` hatten falsche Werte: `0xB8` 120 statt 123, `0xAC` 1 statt 18, `0xB0` 0 zwischen 2 und 3, zweimal die nicht existierende Adresse `0xBF`.

### `0xA8`/`0xAA`: Zulufttemperatur, eher gemessen als berechnet

Geprüfte These: `0xAA` sei nur das Modell des Geräts, `Zuluft = Abluft − (1/η − 1) · W / (0,34 · m³/h)` mit η = 0,87. In den Mitschnitten passt das (17,5–18,0 °C am 20.12. bei Bus 18, 16,8–17,2 °C an den Folgeabenden bei Bus 17), im HA-Verlauf vom 22.12. (13,5 h, Stufe 1, 45 Sprünge) **nicht genau**:

- Gerundetes Modell und `0xAA` stimmen nur in 73 % der Zeit überein.
- An den zehn Sprunggruppen liegt `0xAA` beim Steigen im Mittel 0,1 K über dem Modell, beim Fallen 0,4 K. Es läuft also **nach**, wie ein träger Fühler. Ein reiner Rechenwert hätte dafür keinen Grund.

**Deutung (mittlere Konfidenz):** gemessene Zulufttemperatur in ganzen Grad. Laut Anleitung S. 11 gibt es ab Werk einen Zuluftfühler. Dagegen spricht, dass Z2 für die Zuluft `--` zeigte. Eine feste Verschiebung von +0,3 K macht das Modell zu 93 % passend, ist aber an denselben Daten angepasst.

Ein genauer Punkt vom 22.12., 17:20 Uhr: `0xAA` kippt 17/18, `0xA6` kippt 10/11, Abluft 18,2 °C. Daraus folgt (17,5 − 10,5) / (18,2 − 10,5) = **91 %** für die Zuluftseite, das Gerät selbst rechnet dort mit 85–88 %. Das gilt nur, wenn `0xAA` gemessen ist, und enthält die Abwärme des Gebläses. Fühlerfehler sind nicht berücksichtigt.

Test: Anlage 20 Minuten ausschalten. Ein echter Fühler driftet dann unabhängig von `0xA6` und `0xBA`. *(Durchgeführt am 2026-12-24: `0xA8`/`0xAA` driften 17 → 16, siehe Sitzungen vom 2026-12-24.)*

### `0xA9`/`0xAB` und `0xAD`/`0xAF`: vermutlich Bezugsdrehzahlen des Filterabgleichs

Als 16-Bit-Paare (`val(hi)·256 + val(lo)`) gelesen, hängen die Werte nur von der Stufe ab und sind über alle Mitschnitte gleich:

| Stufe | `A9:AB` | `AD:AF` | Abluft gemessen, ca. | Zuluft gemessen, ca. |
|---|---|---|---|---|
| 1 | 1361 | 1453 | 1830–1945 | 1570–1580 |
| 2 | 1456 | 1455 | 2050 | 1670 |
| 3 | 1861 | 1779 | 2430 | 1995 |
| 4 | 1861 | 1779 | 2770 | 2340 |

Der Filterabgleich P14 nimmt die Drehzahlen nur für LS1 bis LS3 auf, für LS4 gibt es keinen (Anleitung S. 34). Dazu passt, dass Stufe 4 die Werte von Stufe 3 zeigt. **Hypothese (mittlere bis hohe Konfidenz):** gespeicherte Bezugsdrehzahlen der beiden Gebläse. ~~Offen: welches Paar zu welchem Gebläse gehört~~ (vermutlich `A9:AB` = Zuluft, `AD:AF` = Abluft, siehe Sitzungen vom 2026-12-24). Offen: ab welcher Abweichung das Gerät meldet. Test: Werte nach einem vollständigen Filterabgleich vergleichen.

### Sitzungen vom 2026-12-24: Filterwechsel und abgebrochener Filterabgleich

Mitschnitte: `captures/session_20261224_1404_filter-vorher.jsonl` (alte Gerätefilter, ca. 35 min), `captures/session_20261224_1454_filter-nachher.jsonl` (neue Gerätefilter, ca. 13 min), `captures/session_stoerung67.jsonl` (nach abgebrochenem P14, nur 33 s). Beide Filterläufe ohne Lücken über 3 s. Auswertung: `hrv_decode.py rpm A.jsonl B.jsonl`.

**Drehzahlen vor und nach dem Wechsel der Gerätefilter (Fakt):**

| Stufe | Abluft vorher → nachher | Zuluft vorher → nachher |
|---|---|---|
| 1 | 1893 → 1668 (−12 %) | 1560 → 1148 (−26 %) |
| 2 | 1987 → 1760 (−11 %) | 1650 → 1262 (−24 %) |
| 3 | 2529 → 2289 (−9 %) | 2000 → 1561 (−22 %) |

- **Zweiter Displaypunkt für die Drehzahlen (Fakt):** Z1 zeigte `1665 1145` (Abluft, Zuluft), der Bus 1668 (`0xB4`/`0xB6`) und 1155 (`0xB0`/`0xB2`). Damit sind Formel und Zuordnung Abluft/Zuluft an zwei Punkten bestätigt.
- **Kegelfilter im Abluftventil:** im Schritt `aus` gewechselt (vom Nutzer bestätigt; der alte Filter war erst 7 Tage alt). Danach (`kegel_neu`, noch alte Gerätefilter) Abluft −154 (−8 %), Zuluft −43 (−3 %) gegenüber Stufe 1 vorher. Offen: Ein Teil davon kann auch an den 20 min Stillstand liegen. Die Meldung `0xBC` war nach dem Kegelwechsel weg (siehe unten).
- **`0xBC` (hohe Konfidenz, Gegenprobe jetzt vorhanden):** Vorher in Stufe 1–3 jeweils ca. 110–120 s nach dem Stufenwechsel da, am Display bestätigt. Nach dem Kegelschritt über 240 s weg, am Display ebenfalls weg. Nachher in Stufe 1 (240 s) und 2 nicht da, **in Stufe 3 aber kurz da** (t ≈ 600–613 s, ca. 120 s nach dem Wechsel auf Stufe 3). Ob die Meldung dabei im Display stand, wurde nicht abgefragt.
- **`0xA8`/`0xAA` in 20 min „aus“:** fallen langsam 17 → 16, `0xAC` 18 → 17, `0xA6` steigt 11 → 13 (Fühler im stehenden Gerät). Ein Rechenwert aus Luftmenge und Heizleistung hätte ohne Luftstrom keine Grundlage. **Deutung (mittlere bis hohe Konfidenz):** echte Fühler. Einzelne Ausreißer (0, 1, 8, 31) sind Lesefehler.
- **`A9:AB` und `AD:AF` vor und nach dem Filterwechsel unverändert** (Stufe 1–3: 1361/1453, 1456/1455, 1861/1779), passend zu gespeicherten Bezugswerten.

**Abgebrochener Filterabgleich P14 (Störung „Selbsttest 67“):** Danach in Stufe 1 `A9:AB` = **1159** (vorher 1361) und `AD:AF` = **1669** (vorher 1453). Die neuen Werte liegen fast genau auf den gemessenen Drehzahlen mit neuen Filtern (Zuluft 1148–1176, Abluft 1642–1668). **Hypothese (hohe Konfidenz):** `A9:AB` = Bezugsdrehzahl **Zuluft**, `AD:AF` = Bezugsdrehzahl **Abluft**, von P14 geschrieben. Offen: ob P14 auch Stufe 2 und 3 schon geschrieben hat (der Lauf war nur in Stufe 1), in welchem Schritt die Störung kam und was 67 bedeutet. Ein eigenes Register für die Störung ist in 33 s nicht erkennbar; `0xBC` fehlte, ist nach 33 s aber nicht aussagekräftig. Test: P14 vollständig mit `--plan filterabgleich` wiederholen.

### Registerbilanz (26 Adressen, Stand 2026-12-22 abends)

| Stand | Anzahl | Adressen |
|---|---|---|
| geklärt (gesichert oder hohe Konfidenz) | 14 (54 %) | `A0 A2 A6 AC B0 B2 B4 B6 B7 B9 BA BB BC BD` |
| teilweise geklärt | 7 (27 %) | `A9 AB AD AF` (siehe oben), `A8 AA` (vermutlich Zuluft), `BE` (wechselt mit `0xBC`, übrige Bits offen) |
| offen, mit Inhalt | 1 (4 %) | `B8` (konstant 123) |
| offen, immer 0 | 4 (15 %) | `A4 A7 AE B1` |

### Das Gerät rechnet die Heizleistung mit festem Wirkungsgrad

`W = 0,34 · m³/h · η · (Abluft mit Zehnteln − Außenluft)` mit **konstantem η ≈ 0,87–0,88** erklärt alle 548 geprüften Zeitpunkte aus beiden Sitzungen und den `.sr`-Dateien, die Außenluft jeweils auf ±0,5 K gerundet (Prüfung: `test_saved_heat_uses_constant_efficiency`). Der Wert ändert sich in Schritten von 2 W, zeitgleich mit 0,1 K in `0xBA` (0,34 · 70 · 0,1 · 0,88 = 2,1 W). Das Herstellermaximum ist 88 %. Konfidenz: hoch, dass η fest ist; mittel für den genauen Wert, weil er vom Versatz 4,7 in `0xBA` abhängt.

**Folge:** Aus `0xA0`/`0xA2` lässt sich **kein Wirkungsgrad messen**, die Rechnung liefert nur die Konstante des Geräts zurück. Die Leistung ist eine Schätzung des Geräts. Ein echter Wirkungsgrad braucht eine gemessene Zulufttemperatur. Zugleich stützt das `0xBA` als Abluft mit Zehnteln deutlich.

## Hypothesen (mittlere Konfidenz, nicht gesichert)

- **D0-Bit = Richtungs-Flag:** gerade Adresse = Wert vom Gerät, ungerade = Vorgabe vom Bedienteil. Dafür spricht, dass `0xB7` (Sollwert) und `0xBD`/`0xB9` (Stufe) ungerade sind. Ob das für alle ungeraden Adressen gilt, ist nicht geprüft. Dazu passt ein Tri-State-Puffer (HEF40098) im Bedienteil. Das ist eine Deutung, kein Beleg; ein Gegenbeispiel wurde nicht gesucht.
- 0xBA = Ablufttemperatur mit Zehnteln: am 2026-12-22 mit neuer Umrechnung wieder aufgenommen, siehe „Zahlenformat und dekodierte Register“.
- ~~0xBC = Filterwarnung~~ (siehe Beobachtungen: durch die Sitzung vom 2026-12-21 nicht gestützt, 0xBC fehlte bei aktiver Warnung).

Geplante Messungen: [experiments.md](experiments.md).
