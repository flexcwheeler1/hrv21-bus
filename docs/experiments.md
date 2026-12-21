# Geplante Messungen

Reihenfolge ist Absicht. Neue Mitschnitte unter `captures/` ablegen (kurz, 5 s pro Aufnahme am Analyzer; mit dem ESP lassen sich längere Logs sammeln, `log_frames: true`) und in der README beschreiben. Danach `python3 -I tools/hrv_decode.py check captures/*.sr` laufen lassen.

## a) Seitenwechsel durch alle Anzeigeseiten

- Das Display schrittweise durch **alle** Anzeigeseiten schalten, auch die Fachmannebene (Z1/Z2; PIN nötig, siehe Anleitung).
- **Je Seite ein Capture, mindestens 30 s** (mit dem ESP: Log über diese Zeit).
- Dateiname und Notiz je Capture: Seite, angezeigter Wert, Uhrzeit.
- Auswertung: Adressliste je Seite mit einem Ruhe-Capture vergleichen (`hrv_decode.py diff RUHE SEITE`). Gesucht werden **neue Adressen oder geänderte Werte** gegenüber Ruhe.

## b) Zweiter und dritter Skalenpunkt für 0xBA

- Bisher 1 gesicherter Punkt (375 ↔ 18,3 °C). Für eine lineare Skala sind **mindestens 3 Punkte** nötig.
- Mitschnitt jeweils bei **deutlich anderer** Anzeigetemperatur (z. B. morgens und mittags, Abluft bei geöffnetem Fenster nur, wenn das für die Anlage unkritisch ist) mit Notiz des angezeigten Werts und der Uhrzeit.

## c) Pegel von D1 messen (vor Dauerbetrieb am ESP)

- **Statischen High-Pegel von D1 mit dem Multimeter** messen, einmal **mit** und einmal **ohne** angeschlossenes Bedienteil.
- Ist der Pegel deutlich über **3,6 V**, vor den ESP32 einen Pegelwandler oder Spannungsteiler setzen. Der ESP32 verträgt höchstens 3,3 V an den GPIOs.
- Gleiches für D0 (Ruhepegel low, aber Pegel der Flanken kontrollieren).

## d) Optional, zuletzt: Bedienteil kurz abziehen

- **Erst nach a).** Bedienteil kurz abziehen und beobachten, welche **ungeraden** Adressen verschwinden (falls ein Mitschnitt/Log läuft).
- **Risiko unbekannt:** Das Gerät könnte eine Störmeldung auslösen oder in einen Notbetrieb gehen. Nur im spannungsfreien Zustand umstecken und nur, wenn die Anleitung nichts dagegen sagt. Bei Zweifel weglassen.
