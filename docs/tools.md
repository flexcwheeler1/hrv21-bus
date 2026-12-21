# Analysewerkzeuge (`tools/hrv_decode.py`)

Alle Befehle lesen `.sr`-Dateien direkt (nur Python 3, kein sigrok nötig). Aufruf: `python3 -I tools/hrv_decode.py BEFEHL ...`.
Stoerframes (Padding ≠ `11` oder Adresse nicht unter den 25 bekannten) werden bei den Analysen standardmäßig weggelassen; `--all` nimmt sie mit.

| Befehl | Zweck |
|---|---|
| `check D...` | Regressionstest: Padding-Bits und D0-Regel, Exit 1 bei Verletzung |
| `analyze D... [--addr 0xB7]` | je Adresse: Anzahl, Zahl verschiedener Werte, **Bitmaske** der 9 Datenbits und 2 Padding-Bits (`0`/`1` = konstant, `~` = variabel), häufigster Wert |
| `compare A B [C...]` | Mehrheitswert je Adresse und Datei; zeigt nur Adressen mit Unterschieden und die **geänderten Bitpositionen** gegenüber der ersten Datei |
| `bits D [--addr 0xB7] [--stable N]` | zeitliche Änderungen einzelner Datenbits (`t=… 0xBD … bit7 1->0, bit8 0->1`). `--stable 2` unterdrückt einzelne Störframes, braucht aber längere Mitschnitte |
| `cycle D...` | zerlegt die Adressfolge an einer Ankeradresse (kleinste häufige bekannte Adresse); meldet je Durchlauf **fehlende** und **zusätzliche** Adressen gegenüber der häufigsten Folge und gegenüber den 25 bekannten. Bei Mitschnitten mit Störframes erscheinen einzelne Adressen als „fehlt“ |
| `d0 D... [--from 21] [--all]` | D0-Pulsbreiten je Run-Index (Run 0 = High nach der Pause), Standard ab Run 21 (zweite Frame-Hälfte). Konstante Runs werden als solche gemeldet, variable mit Breitenverteilung und dem Anteil, den das Adress-LSB erklärt |
| `steps S.jsonl [--ref ruhe] [--settle 3]` | Auswertung einer Sitzung von `hrv_session.py` ([session.md](session.md)): je Schritt geänderte Adressen/Bits gegenüber der Referenz |
| `table`, `stage`, `info`, `frames`, `diff A B` | wie bisher |

## Tests

```
python3 -I tests/test_hrv_decode.py
```

Prüft auf den Mitschnitten in `captures/`: Stufenfolgen (`stufe_a..d`), Sollwertformel, Padding- und D0-Zahlen (763 / 759 / 757), Polling-Zyklus (25 Adressen), die neuen Analysebefehle und dass die Tabellen der ESPHome-Komponente (`STAGE_BD`, `STAGE_B9`, bekannte Adressen, 0xBC-Datenbits) zum Python-Decoder passen.
Die ESPHome-Komponente selbst wird nur **kompiliert**, nicht auf Hardware getestet. Die Sollwert-Mitschnitte (`p*`, `s*`) und `filter_an` liegen noch nicht im Repo, deshalb sind Sollwert und 0xBC nur über die Formel bzw. die Konstanten abgesichert.
