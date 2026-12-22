# hrv21-bus

Reverse Engineering des Bedienteil-Busses der Buderus Logavent HRV21, ESP32-Mitleser für Home Assistant. Doku auf Deutsch.

## Regeln

- Am Bus **nur lesen**. Kein Code, der auf D0 oder D1 sendet.
- Push nach `main` nur nach ausdrücklichem OK. Sonst Branch und Pull Request.
- Keine Schlüssel, WLAN-Daten, IPs oder `secrets.yaml` ins Repo. Das Repo ist öffentlich: keine Namen, Raum- oder Anwesenheitsangaben aus dem Haushalt.
- Mitschnitte in `captures/` nie verändern.
- Fakt, Hypothese und Offenes trennen, Hypothesen mit Konfidenz. Widerlegtes als überholt markieren, nicht löschen.
- Neue Registerdeutung erst an `captures/` nachrechnen, dann dokumentieren.

## Tests

```
python3 -I tests/test_hrv_decode.py
python3 -I tests/test_cpp_component.py
```

Bei Änderungen an der Komponente zusätzlich `esphome compile`.

## Einstieg

- `docs/protocol.md`: Abschnitt „Zahlenformat und dekodierte Register“ ist der aktuelle Stand.
- `docs/experiments.md`: geplante Messungen. `docs/tools.md`: Werkzeuge und Mac-Einrichtung.
- `hrv_session.py` startet der Nutzer selbst (interaktiv, fragt den API-Schlüssel ab).
