# Mitmachen

Am wertvollsten sind **Mitschnitte** von echten Geräten, jeweils mit genauer Beschreibung, was am Gerät geändert wurde.

## Was du brauchst

- einen 8-Kanal-Logic-Analyzer (Saleae-Klon, ca. 8 €) mit [sigrok](https://sigrok.org/) / PulseView, oder einen ESP mit dem Logger (siehe `esphome/`)
- Anschluss siehe [docs/connecting.md](docs/connecting.md) – **12-V-Ader nie an den Analyzer**

## Mitschnitt aufnehmen

```
sigrok-cli -d fx2lafw --config samplerate=1M --time 5s -o mein_mitschnitt.sr
```

Samplerate 1 MHz, Kanal CH1 = D0, CH2 = D1. Bei Billig-Klonen brechen Aufnahmen oft nach 5–7 s ab; dann **kurze Mitschnitte mit genau einer Änderung** machen (z. B. eine Tastenbetätigung etwa 2 s nach dem Start).

## Schnelltest bei einem anderen Modell

```
python3 -I tools/hrv_decode.py check mein_mitschnitt.sr
```

Zeigt, ob Frameaufbau (Padding-Bits `11`) und die D0-Regel auch bei deinem Gerät passen. Das Ergebnis bitte ins Issue schreiben, auch wenn es **nicht** passt.

## Was ich zu jedem Mitschnitt brauche (Issue „Neuer Mitschnitt“)

- Gerät: HRV21 / HRV31 / HRV41 / Junkers Aerastar Comfort (LP 250 o. ä.) / andere, **genaue Typbezeichnung vom Typenschild**, Baujahr, Softwarestand, falls bekannt
- Welche Taste / welche Einstellung wurde geändert, **von was auf was**, ungefähre Zeit
- Angezeigte Werte im Display (Soll- und Ablufttemperatur, Uhrzeit, Bypass, Betriebsart)
- Besonderheiten (Heizregister, Erdwärmetauscher, Filterwarnung)

Keine personenbezogenen Daten in Dateinamen oder Beschreibung.

## Nicht hochladen

- Urheberrechtlich geschützte Herstellerunterlagen (Anleitungen als PDF)
- Korrespondenz mit dem Hersteller

## Code

Pull Requests sind willkommen. Besonders gesucht: ESPHome-Komponente (C++), Bedeutung der Datenbits, Prüfsumme.
