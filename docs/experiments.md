# Geplante Messungen

Reihenfolge ist Absicht. Neue Mitschnitte unter `captures/` ablegen (kurz, 5 s pro Aufnahme am Analyzer; mit dem ESP lassen sich längere Logs sammeln, `log_frames: true`) und in der README beschreiben. Danach `python3 -I tools/hrv_decode.py check captures/*.sr` laufen lassen.

## a) Seitenwechsel durch alle Anzeigeseiten

- Das Display schrittweise durch **alle** Anzeigeseiten schalten, auch die Fachmannebene (Z1/Z2; PIN nötig, siehe Anleitung).
- **Je Seite ein Capture, mindestens 30 s** (mit dem ESP: Log über diese Zeit).
- Dateiname und Notiz je Capture: Seite, angezeigter Wert, Uhrzeit.
- Auswertung: Adressliste je Seite mit einem Ruhe-Capture vergleichen (`hrv_decode.py diff RUHE SEITE`). Gesucht werden **neue Adressen oder geänderte Werte** gegenüber Ruhe.

## b) Zweiter Displaypunkt für die Temperaturen (0xA6, 0xAC)

- Seite Z2 fotografieren und **alle drei Zeilen** (Frischluft, Ablufttemp., Zulufttemp.) mit `val` von `0xA6`, `0xA8`, `0xAA` und `0xAC` zur selben Zeit vergleichen. Am besten, wenn Zuluft und Abluft am Display verschieden sind.
- Seite „aktuell eingesparte Heizleistung“ mit ablesen und mit 0,34 · Luftmenge · (Zuluft − Außenluft) vergleichen.
- `0xA6` über einige Tage gegen einen Außenfühler legen: Läuft er mit, ist es die angesaugte Außenluft.
- `0xBA`: Temperatur der Standardanzeige (mit Zehntel) und Rohwert gleichzeitig notieren, am besten bei deutlich anderer Temperatur als 18,3 °C. Prüft `4,7 + val/10`.
- `0xA0`/`0xA2`: Info-Seite „eingesparte Heizleistung“ und Buswert gleichzeitig notieren.

## b2) Kurzer Polling-Zyklus (erledigt am 2026-12-22, war ein Decoderfehler, siehe protocol.md)

- Nach dem Update der Frame-Erkennung (Pausen ab 3 U) mindestens 1 Stunde laufen lassen, dann `invalid`, `short`, `full` und `b6gap` ablesen. Erwartung: `invalid` und `short` nahe 0, `b6gap` wenige Sekunden. Bleibt `short` hoch, ist der kurze Zyklus doch ein Gerätezustand.

## c) Pegel von D1 messen (vor Dauerbetrieb am ESP)

- **Statischen High-Pegel von D1 mit dem Multimeter** messen, einmal **mit** und einmal **ohne** angeschlossenes Bedienteil.
- Ist der Pegel deutlich über **3,6 V**, vor den ESP32 einen Pegelwandler oder Spannungsteiler setzen. Der ESP32 verträgt höchstens 3,3 V an den GPIOs.
- Gleiches für D0 (Ruhepegel low, aber Pegel der Flanken kontrollieren).

## d) Optional, zuletzt: Bedienteil kurz abziehen

- **Erst nach a).** Bedienteil kurz abziehen und beobachten, welche **ungeraden** Adressen verschwinden (falls ein Mitschnitt/Log läuft).
- **Risiko unbekannt:** Das Gerät könnte eine Störmeldung auslösen oder in einen Notbetrieb gehen. Nur im spannungsfreien Zustand umstecken und nur, wenn die Anleitung nichts dagegen sagt. Bei Zweifel weglassen.

## Filterwechsel (geführt)

Beim Trennen vom Netz geht auch ein ESP aus, der an den 12 V der Anlage hängt. Deshalb zwei Sitzungen:

```
.venv/bin/python -I tools/hrv_session.py --plan filter-vorher    # alte Filter, ca. 35 min (davon 20 min „aus“, überspringbar)
# Anlage aus, vom Netz trennen, Gerätefilter wechseln, wieder einschalten
.venv/bin/python -I tools/hrv_session.py --plan filter-nachher   # neue Filter, ca. 10 min, vergleicht automatisch
```

Geklärt werden sollen: Drehzahlen vorher/nachher je Stufe, Anteil des Kegelfilters im Abluftventil, `0xBC` als Filtermeldung und (über die 20 Minuten „aus“) ob `0xA8`/`0xAA` ein echter Fühler ist.

Der Filterabgleich P14 ist laut Anleitung nur nötig, wenn die Meldung mit sauberen Filtern bleibt (S. 35) oder eine andere Filterklasse eingesetzt wurde (S. 40). Er überschreibt die gespeicherten Bezugswerte. Ablauf dafür: `--plan filterabgleich`, nur mit sauberen Filtern und geschlossenem Deckel. Vergleich von Hand: `hrv_decode.py rpm A.jsonl B.jsonl`.
