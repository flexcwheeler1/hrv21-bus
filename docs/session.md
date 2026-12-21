# Gefuehrte Aufzeichnung am Geraet (`tools/hrv_session.py`)

Zeichnet die Frames des ESP (`hrv21_bus`, `log_frames: true`) waehrend du dich durch die Menues klickst auf, ohne Notizzettel. **Nur lesend**, am Bus wird nichts gesendet.

## Vorbereitung

1. Der ESP laeuft und ist im selben WLAN wie der Laptop (`hrv21.local`).
2. Der **API-Schluessel** steht in der ESPHome-YAML des Geraets unter `api: encryption: key:` (im HA-Dashboard „Edit“). Das Skript fragt ihn verdeckt ab; alternativ `export HRV_API_KEY=...`. Er wird weder gespeichert noch ausgegeben.
3. Das Python-Paket `aioesphomeapi` muss installiert sein (kommt mit ESPHome).

## Ablauf

```
python3 -I tools/hrv_session.py
```

Je Schritt steht da, was am Bedienteil zu tun ist. Wenn die Anzeige steht: **ENTER**. Dann zeichnet das Skript 15 s auf (Menueseiten kuerzer). Zahlen tippst du nur dort ein, wo danach gefragt wird (z. B. die Temperaturen von Z2). Nach jedem Schritt zeigt es sofort, welche Adressen sich gegenueber „ruhe“ geaendert haben.

Schritte: `ruhe`, `soll_plus`/`soll_zurueck` (Sollwert +1/-1, bekannte Kontrolle der ganzen Kette), `stufe2`, `stufe1`, `heizleistung` (Seite „aktuell eingesparte Heizleistung“), `menue_N` (Seiten P1 ... mit `+` blaettern), `fachmann_N` (PIN 2287, nur ansehen), `z1` (Drehzahlen), `z2`/`z3` (Temperaturen), `start`, optional `auto`/`manuell` und ganz am Ende `aus`/`an` (Ein/Aus-Taste; die Filterwarnung kann dabei verschwinden, das ist ein Test fuer 0xBC). Gesamtdauer etwa 8 bis 10 Minuten.

**Bedienung laut Anleitung:** In den Menues blaettert man mit `+` und `-`. `menu` oeffnet eine Seite zum Bearbeiten, das **zweite** `menu` **speichert**. Auf den Seiten daher nie `menu` druecken. Nicht anfassen: P14 Filterabgleich (Kalibrierung des Filterwechsel-Sollwerts).

**Nichts aendern**, besonders nicht in P9 bis P14 (Konfiguration der Anlage). Im Automatikbetrieb nicht die Lueftertaste druecken. Betriebsart Sommer/Sommer Abluft (P2) ist bewusst **nicht** im Ablauf, weil das Einstellungen speichert.

Nur bestimmte Schritte (`ruhe` ist immer dabei):

```
python3 -I tools/hrv_session.py --only untaetig,heizleistung,auto,manuell,aus,an
```

Schrittnamen: `ruhe`, `untaetig` (2 min nichts druecken), `soll_plus`, `soll_zurueck`, `stufe2`, `stufe1`, `heizleistung`, `menue`, `fachmann`, `z1`, `z2`, `z3`, `start`, `auto`, `manuell`, `aus`, `an`.

## Auswertung

```
python3 -I tools/hrv_decode.py steps captures/session_NAME.jsonl
```

Zeigt je Schritt die Adressen und Bits, die sich gegenueber `ruhe` geaendert haben, plus deine Eingaben. Adressen, die schon in Ruhe staendig wechseln (z. B. 0xB2, 0xB6), werden ignoriert. Weitere Befehle (`analyze`, `compare`, `bits`, `cycle`) lesen die Sitzungsdatei ebenfalls; `check` und `d0` brauchen D0-Daten und ueberspringen sie.

## Grenzen

- Die Frames im ESP-Log sind **bereits geprueft** (D0-Adressbit) und enthalten kein Padding. Abtastfehler am ESP koennen einzelne falsche Werte liefern; eine Aenderung gilt erst, wenn sie sich wiederholen laesst.
- Zeit ist die Empfangszeit am Laptop (WLAN, einige 10 ms Streuung). Die Anzeige reagiert 1 bis 2 Polling-Zyklen (bis ca. 4 s) nach der Bedienung, `steps` ignoriert deshalb die ersten 3 s je Schritt (`--settle`).
- Zur Probe ohne ESP: `python3 -I tools/hrv_session.py --replay captures/05_stufe_1-2-3_17s.sr`.
