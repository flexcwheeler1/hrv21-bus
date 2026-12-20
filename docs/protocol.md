# Bedienteil-Bus Buderus Logavent HRV21 – Protokoll (Reverse Engineering)

*Nicht mit Buderus/Bosch/Junkers verbunden. Hobbyprojekt, keine Gewähr.*

Stand: 2026-12-20. **Alles hier ist aus Mitschnitten abgeleitet, nicht aus Herstellerdoku.** Sicher / vermutet ist jeweils markiert.

## Physik

- Anschluss X1 „Bedieneinheit, max. 12 V DC“ am Steuergerät, 4 Adern zum Bedienteil (Klemmen 1–4, Zuordnung nicht dokumentiert).
- Gemessen: Klemme 1 GND, Klemme 2 ca. 12 V (Versorgung), Klemme 3 und 4 Signal mit ca. 3 V (3,3‑V‑Logik; im Ruhezustand D0 low, D1 high). Zuordnung Klemme→Funktion bitte am eigenen Gerät prüfen.
- Zwei Signaladern → im Analyzer **CH1 = D0**, **CH2 = D1**. (Welche Ader welche ist, ist aus den Daten gesichert: D0 gibt den Takt/Rahmen vor, D1 trägt die Daten.)
- Analyzer-Eingänge vertragen nur ca. 5 V → **12‑V‑Adern nie an den Analyzer.**

## Zeitraster (sicher)

- Basiseinheit **U = 0,7075 ms** (≈ 1413 Hz). Alle Pulsbreiten sind Vielfache davon.
- Frame alle ≈ 86 ms (≈ 11,6 Frames/s), Dauer 83 U ≈ 58,7 ms, danach Pause (variiert, 22–63 U).
- Kein UART: Standard-UART-Parameter (7/8 Bit, N/E/O, 1/2 Stop, normal/invertiert) passen weder auf D0 noch D1.

## Frame (sicher bis auf Bedeutung der Bits)

- **D0** (Ruhepegel low): Frame-Start = Anstieg nach einer Pause ≥ 8 U. Header `11000110`, danach ca. 20 Slots à 4 U (`1110`). In der zweiten Frame-Hälfte verschiebt sich die fallende Flanke je nach Frame um 1 U (Pulsbreite 3 U oder 4 U) → D0 trägt hier selbst ein paar Datenbits (noch nicht ausgewertet).
- **D1** (Ruhepegel high): Der D1-Burst beginnt **1 U nach D0‑Frame‑Start**. Danach 19 Bit‑Zellen à 4 U. Die Zellen sind **ab Einheit 8 nach Frame‑Start** ausgerichtet; Abtastung in der Zellmitte bei **t = 7,5 + 4·j U** (j = 0..18). Flanken driften später im Frame um bis zu 1 U – Abtastpunkt vor der Zellmitte wählen (7,5 statt 8,5).
- Die 19 Bits: **8 Bit Adresse (MSB zuerst) + 11 Bit Daten**. Ob die letzten Bits eine Prüfsumme sind, ist **offen**.

## Polling-Zyklus (sicher)

- Pro Frame wird eine andere Adresse gesendet; ein Durchlauf aller **25 Adressen** dauert ≈ 2,1 s und wiederholt sich.
- Adressen: `A0 A2 A4 A6 A7 A8 A9 AA AB AC AD AE AF B0 B1 B2 B4 B6 B7 B8 B9 BA BB BD BE`.
- **Gerade Adressen** wirken wie Rückmeldungen vom Gerät (Werte laufen langsam hoch, z. B. 0xB4 beim Gebläse‑Hochlauf), **ungerade** wie Vorgaben vom Bedienteil (Stufe) – *Vermutung*, mit Ausnahmen.
- `0xB2` und `0xB6` ändern sich bei jedem Zyklus auch ohne Bedienung (Uhrzeit/Messwerte?) – *offen*.

## Lüftungsstufen (sicher, reproduziert in 3 Läufen)

Daten‑Bits (11 Stück) bei Stufe 1 / 2 / 3 / 4:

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

- `0xBD` und `0xB9` unterscheiden alle vier Stufen eindeutig. `tools/hrv_decode.py stage` nutzt sie.
- Der neue Wert erscheint 1–2 s nach dem Tastendruck (Polling‑Zyklus).
- `0xA0`: Nur in Stufe 4 ein Bit auf 0 → möglicherweise „Intensivlüftung aktiv“ (*Vermutung*).

## Sollwert (sicher, 7 Punkte exakt)

Adresse **0xB7**, erste 8 Datenbits (MSB zuerst) = **305 − 5·T**, T = Zuluft-Sollwert in °C (ganzzahlig, 10…30). Die letzten 3 Datenbits waren immer `111`.

| T (°C) | 10 | 15 | 19 | 20 | 21 | 25 | 30 |
|---|---|---|---|---|---|---|---|
| Byte | 255 | 230 | 210 | 205 | 200 | 180 | 155 |

Gleichbedeutend: invertiertes Byte = 5·(T−10), also 0…100 für 10…30 °C (Anteil des Bereichs in Prozent). Der Wert erscheint 1–2 s nach der Tasteneingabe im Polling-Zyklus.

## Kandidaten (noch nicht gesichert)

- **0xBA, erste 9 Datenbits** (Zahl 373…378 in den Mitschnitten): ändert sich langsam über Stunden um einzelne Schritte und ist von Stufe und Sollwert unabhängig. Passt zur **Ablufttemperatur (Ist)**; die Skala (0,1 °C pro Schritt?) ist offen. Messpunkte: Display 18,3 °C am 20.12. um 21:36 Uhr (`filter_an`: 375), laut Erinnerung ca. 18,7 °C bei den Sollwert-Aufnahmen (378). Mit weiteren Punkten klären.
- **0xA2** (gerade Adresse): ändert sich mit der Stufe (Drehzahl-Rückmeldung?) und weiteren Zuständen; **nicht** als Filterwarnung bestätigt.
- **Filterwarnung (Abluftfilter wechseln):** Vermutlich an die **Adresse 0xBC** gebunden. In `filter_an` (Display zeigt Warnung, Stufe 1, Soll 19) erscheint 0xBC dreimal, einmal pro Polling-Zyklus, mit Daten `11111110111` (Bit 7 = 0). In **keiner** der 16 anderen Mitschnitte ohne Warnung kommt 0xBC vor; dort hat der Zyklus 25 Adressen, nicht 26. Hypothese: Bei aktiver Warnung kommt eine 26. Adresse in den Zyklus. **Bestätigung steht aus** (Gegenaufnahme `filter_aus` unter gleichen Bedingungen; ein einziger Mitschnitt mit Warnung).

## Noch offen

(Details zum Anschluss: [connecting.md](connecting.md).)

- Bedeutung der 11 Datenbits (Zahlenwert? Bitfeld? Prüfsumme?).
- Temperaturen (Ab‑/Zuluft, Außen) und Drehzahlen (Menü Z1/Z2 an der Fachmannebene, PIN nötig): welche Adressen?
- Daten auf D0 in der Frame‑Hälfte 2.
- Schreibrichtung: Kann man Stufe/Soll vom ESP aus **senden**? Dafür muss geklärt werden, wer den Takt (D0) treibt und wer D1. *Nicht untersucht*, Eingriff am Bus mit Vorsicht (12‑V‑Versorgung vom Gerät, Pegel 3,3 V).
