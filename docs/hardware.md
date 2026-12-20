# Hardware-Notizen: Bedienteil

Beobachtungen an einem Bedienteil (Fotos vom 20.12.2026). Alles, was hier steht, ist von der Platine abgelesen; Funktionen sind, wo gekennzeichnet, nur vermutet.

## Platine

![Bedienteil, Rückseite](img/bedienteil_rueckseite.jpg)

*Rückseite des Bedienteils mit angeklemmten Messleitungen. Seriennummer auf dem Etikett überdeckt, Metadaten entfernt.*

- Aufdruck auf der Leiterplatte: **„HERMES elektronik GmbH“**.
- Controller: 44-poliges QFP (vermutlich), Aufdruck **„HERMES 191178A“**. Ein Datenblatt dazu ist nicht bekannt.
- 16-poliger SOIC-Baustein neben dem Anschluss (Typ auf dem Foto nicht lesbar; *vermutet*: Treiber oder Schieberegister).
- Relais **Zettler AZ851-12** (12-V-Spule) auf der Platine; Funktion am Bus unklar (*vermutet*: gemeinsame Platine für mehrere Varianten).
- Etikett mit Teilenummer (teilweise lesbar, `…718-223-610`) und Datumscode `09-06-04`.
- Anschluss: 4-poliger Steckverbinder, Klemmen 1–4 (siehe `connecting.md`).

## Bedienoberfläche

- LCD, 4 Zeilen, 16-poliger paralleler Anschluss (*vermutet*: HD44780-kompatibel).
- Sechs Taster (je drei oben und unten), eine rote und eine grüne LED.
- Standardanzeige (Beispiel): `21:44  So 20.12.26 / Manuellbetrieb / Lüfter Stufe 1 / Winter  18.3 °C`.
- Die rote LED leuchtet bei der Meldung „Abluftfilter wechseln“.

## Offene Fragen

- Wer treibt D0 und D1? (Steuergerät vs. Bedienteil.)
- Typ des 16-poligen ICs am Anschluss.
