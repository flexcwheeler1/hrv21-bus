# Hardware-Notizen: Bedienteil

Beobachtungen an einem Bedienteil (Fotos vom 20. und 21.12.2026). Alles, was hier steht, ist von der Platine abgelesen; Funktionen sind, wo gekennzeichnet, nur vermutet.

## Platine

![Bedienteil, Rückseite](img/bedienteil_rueckseite.jpg)

*Rückseite des Bedienteils mit angeklemmten Messleitungen. Seriennummer auf dem Etikett überdeckt, Metadaten entfernt.*

- Aufdruck auf der Leiterplatte: **„HERMES elektronik GmbH“**.
- Controller: 44-poliges QFP (vermutlich), Aufdruck **„HERMES 191178A“**. Ein Datenblatt dazu ist nicht bekannt.
- 16-poliger SOIC-Baustein neben dem Anschluss: **HEF40098BT** (NXP; mittlere bis hohe Konfidenz, vom Foto gelesen), sechs invertierende Puffer mit Tri-State-Ausgängen. *Vermutet*: Treiber für die Signalleitungen.
- **ST 24C02WP**: I²C-EEPROM, 2 kbit. *Vermutet*: Einstellungen und Zeitprogramme.
- **78M05G**: 5-V-Regler, die Logik des Bedienteils läuft also mit 5 V. Taster nie mit 3,3 V oder 5 V beschalten, nur potentialfrei überbrücken.
- **Batterie CR2430** für Uhr und Datum (Anleitung S. 40). Vor Lötarbeiten Stecker ziehen **und** Batterie entnehmen.
- TO-92-Bauteil am unteren rechten Rand, nicht identifiziert (möglicherweise Temperaturfühler, niedrige Konfidenz).
- Relais **Zettler AZ851-12** (12-V-Spule) auf der Platine; Funktion am Bus unklar (*vermutet*: gemeinsame Platine für mehrere Varianten).
- Etikett mit Teilenummer (teilweise lesbar, `…718-223-610`) und Datumscode `09-06-04`.
- Anschluss: 4-poliger Steckverbinder, Klemmen 1–4 (siehe `connecting.md`).

## Bedienoberfläche

- LCD, 4 Zeilen, 16-poliger paralleler Anschluss (*vermutet*: HD44780-kompatibel).
- Sechs Taster, eine rote und eine grüne LED. Von vorn (Anleitung S. 27): links ein/aus, +, −; rechts Ventilator, auto/man, menu.
- **Lötpunkte der drei rechten Taster:** auf der Rückseite (Stiftleiste des Displays oben) am **linken** Rand, von oben nach unten Ventilator, auto/man, menu (aus Fotos und Anleitung abgeleitet, vor dem Löten mit dem Messgerät prüfen). Je Taster vier Lötpunkte in zwei Spalten.
- **Gemessen:** offen liegen zwischen linker und rechter Spalte jeweils 5 V, das sind also die beiden Schaltkontakte. Beim Drücken müssen es rund 0 V sein.
- Standardanzeige (Beispiel): `21:44  So 20.12.26 / Manuellbetrieb / Lüfter Stufe 1 / Winter  18.3 °C`.
- Die rote LED leuchtet bei der Meldung „Abluftfilter wechseln“.

## Offene Fragen

- Wer treibt D0 und D1? (Steuergerät vs. Bedienteil.)
- Typ und Funktion des TO-92-Bauteils.
