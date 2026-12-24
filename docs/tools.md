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
python3 -I tests/test_hrv_decode.py       # Python-Decoder
python3 -I tests/test_cpp_component.py    # C++-Code der ESPHome-Komponente, braucht einen C++-Compiler
```

Prüft auf den Mitschnitten in `captures/`: Stufenfolgen (`stufe_a..d`), Sollwertformel, Padding- und D0-Zahlen (779 / 775 / 773), Polling-Zyklus (25 Adressen), die neuen Analysebefehle und dass die Tabellen der ESPHome-Komponente (`STAGE_BD`, `STAGE_B9`, bekannte Adressen, 0xBC-Datenbits) zum Python-Decoder passen.
`test_cpp_component.py` übersetzt `hrv21_bus.cpp` gegen einen kleinen ESPHome-Ersatz (`tests/cpp_stub/`) und spielt die Sitzung sowie echte Flanken aus `04_stufe1_konstant_22s.sr` ein. Das ersetzt weder `esphome compile` noch den Test auf dem ESP. Die Sollwert-Mitschnitte (`p*`, `s*`) und `filter_an` liegen noch nicht im Repo, deshalb sind Sollwert und 0xBC nur über die Formel bzw. die Konstanten abgesichert.

## Einrichten auf dem Mac

```
brew install git gh python
gh auth login
gh repo clone flexcwheeler1/hrv21-bus && cd hrv21-bus
/opt/homebrew/bin/python3 -m venv .venv   # Homebrew-Python; erlaubt kein pip install ins System, daher venv
.venv/bin/pip install aioesphomeapi
.venv/bin/python -I tests/test_hrv_decode.py
.venv/bin/python -I tools/hrv_session.py --only untaetig
```

`hrv_session.py` selbst im Terminal starten, nicht über einen KI-Assistenten: Es wartet auf Eingaben und fragt den API-Schlüssel verdeckt ab. Findet der Mac `hrv21.local` nicht, `--host IP-ADRESSE` anhängen. macOS fragt eventuell nach dem Zugriff auf das lokale Netzwerk.

Das venv nicht mit dem Apple-Python (`/usr/bin/python3`, 3.9) anlegen: Dafür installiert pip nur ein altes `aioesphomeapi` (35.x), und die Verbindung endet nach 30 s mit `TimeoutAPIError: Timeout waiting for HelloResponse, ConnectResponse`. Mit Homebrew-Python und aktuellem `aioesphomeapi` (46.x) geht es. Bricht die WLAN-Verbindung des ESP ab, baut `hrv_session.py` sie nicht neu auf: Kommen in einem Schritt keine Frames mehr, abbrechen und neu starten.
