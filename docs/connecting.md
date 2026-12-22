# Anschluss: Kontakte und ESP-Verdrahtung

> Erst lesen: [Sicherheit in der README](../README.md#sicherheit--bitte-zuerst-lesen). **Gerät spannungsfrei machen**, bevor du klemmst.

## Anschluss am Gerät

Das Bedienteil hängt am Steuergerät an **X1 „Bedieneinheit, max. 12 V DC“** mit den Klemmen 1–4 (Anleitung Abschnitt 6.2). Die Anleitung nennt die Belegung nicht; **bei der Autorin/dem Autor gemessen** (bitte an deinem Gerät prüfen!):

| Klemme | Funktion | Pegel gegen GND |
|---|---|---|
| 1 | GND | 0 V |
| 2 | +12 V Versorgung des Bedienteils | ca. 12 V |
| 3 | Signal **D0** (Takt/Rahmen) | ca. 3 V, Ruhepegel low |
| 4 | Signal **D1** (Daten) | ca. 3 V, Ruhepegel high |

Messen: Multimeter, Bedienteil angeschlossen, Gerät eingeschaltet. Eine Ader mit ca. 12 V ist die Versorgung, die zwei weiteren gegen GND ca. 3 V sind die Signale.

## Kontakte herstellen, ohne etwas zu beschädigen

Drei Möglichkeiten, von einfach bis sauber:

1. **Hinterseite anstechen (Backprobing):** Eine feine Nähnadel seitlich durch die Isolation der Ader in den Leiter stechen und daran die Messleitung klemmen. Kontakte im Stecker bleiben unberührt. Nach der Messung die Stelle mit Isolierband sichern.
2. **Draht in die Buchse:** nur wenn die Buchse großzügig ist. Draht (0,4–0,6 mm) nicht mit Gewalt einführen, sonst weitet er die Federkontakte, und das Bedienteil hat später Wackelkontakte.
3. **T-Stück mit Gegenstecker:** Wenn du den Steckertyp (JST XH/PH, Molex, Wago o. ä.) identifizierst, bau dir eine Zwischenstrecke aus Stecker, Buchse und Litze, an die du alles anlötest. Das ist die haltbarste Lösung und auch die für den Dauerbetrieb mit ESP.

**Isoliere die 12-V-Ader** und klebe die Messdrähte so fest, dass nichts auf Nachbarpins rutschen kann.

## Logic Analyzer (nur für Mitschnitte)

| Analyzer | Gerät |
|---|---|
| GND | Klemme 1 (GND) |
| CH1 (D0) | Klemme 3 |
| CH2 (D1) | Klemme 4 |
| CLK, CH3–CH8 | frei lassen |

Die **12-V-Ader (Klemme 2) bleibt unbeschaltet.**

Hinweis: Billige Saleae-Klone brechen manchmal nach 5–7 s ab (`Device only sent N samples`). Dann kurze Mitschnitte machen, siehe CONTRIBUTING.

## ESP32 (Mitlesen im Dauerbetrieb)

**Nur lesen, nichts senden.** Der ESP hört parallel zum Bedienteil mit.

```
 Steuergerät X1                    ESP32 (USB-Netzteil)
 ┌───────────┐
 │ 1  GND    ├────────────────────── GND
 │ 2  +12 V  │   (NICHT anschließen)
 │ 3  D0     ├──[ 1 kΩ ]──────────── GPIO 18   (frei wählbar)
 │ 4  D1     ├──[ 1 kΩ ]──────────── GPIO 19   (frei wählbar)
 └───────────┘
```

- **Gemeinsame Masse** ist Pflicht (Klemme 1 ↔ GND des ESP).
- **1-kΩ-Widerstände** in beide Signalleitungen als Strombegrenzung zum Schutz der GPIOs **und des Busses**: Ist der ESP stromlos oder ein Pin versehentlich als Ausgang geschaltet, begrenzen sie den Strom auf wenige mA. Zum Lesen sind sie nicht nötig, an einer HRV21 läuft es bisher auch ohne (kurz erprobt, kein Langzeittest). Empfohlen bleiben sie.
- **Pegel prüfen:** Ein ESP32 verträgt höchstens 3,3 V. Miss die Signalpegel am Gerät, bevor du den ESP anschließt. Liegt der High-Pegel über 3,3 V, brauchst du einen Spannungsteiler oder Pegelwandler.
- **Stromversorgung des ESP:** Zum Testen ein **USB-Netzteil** (nur GND und die Signalleitungen vom Bus). Für den Dauerbetrieb aus den 12 V des Bus siehe den nächsten Abschnitt.
- Kein Protokollbaustein nötig: Der Bus ist **kein RS-485/UART**, sondern 3,3-V-Logik; der ESP liest direkt.

## ESPHome

Siehe [../esphome/README.md](../esphome/README.md).

## ESP aus den 12 V des Bus versorgen

**Nie 12 V direkt an den ESP oder an den VIN-/5V-Pin eines DevKits anlegen.** Auf vielen DevKits sitzt dort ein Linearregler (AMS1117), der die Differenz verheizt: (12 − 3,3) V · ca. 0,1 A sind im Mittel **rund 0,9 W**, in WLAN-Spitzen kurz mehrere Watt. Für das kleine Bauteil ist das im Dauerbetrieb sehr heiß. Andere Platinen haben Regler oder Kondensatoren, die 12 V gar nicht vertragen. Dass es zunächst läuft, sagt deshalb wenig über den Dauerbetrieb.

**Ausnahme: Platinen mit Hohlsteckerbuchse und eigenem Spannungsregler.** Ist die Buchse laut Hersteller für 12 V ausgelegt (z. B. „bis 16 V“), dürfen die 12 V dort hinein, ein zusätzlicher Step-down entfällt. So läuft es an einer HRV21 (bisher kurz erprobt).

- Polung der Buchse prüfen, meist Plus innen.
- Sicherung in der 12-V-Leitung trotzdem vorsehen.
- Nach etwa 30 Minuten Betrieb die Temperatur des Reglers prüfen. Die Angabe „bis 16 V“ sagt nichts über die Erwärmung: Ein Schaltregler (mit Spule daneben) bleibt kühl, ein Linearregler kann bei 12 V sehr heiß werden.
- Die Ausnahme gilt nur für die Buchse, **nicht** für den 5V/VIN-Pin derselben Platine.

Aufbau für DevKits ohne eine solche Buchse:

![Schaltplan: 12 V über Sicherung und Step-down auf 5 V, D0 und D1 über je 1 kΩ an GPIO 18 und 19](img/verdrahtung.svg)

- **Step-down-Wandler** 12 V → 5 V, mindestens 1 A, möglichst ein fertiges Modul mit Spule und Eingangs-/Ausgangskondensator. Den Ausgang **vor dem Anschluss des ESP** mit dem Multimeter auf 5,0 V prüfen.
- **Sicherung oder PTC** (z. B. 500 mA) in die 12-V-Leitung, damit ein Kurzschluss das Steuergerät nicht belastet.
- **Elko am Ausgang** (470 bis 1000 µF), weil der ESP32 beim WLAN-Senden kurze Stromspitzen von 300 bis 500 mA zieht.
- **USB und 5V-Pin nicht gleichzeitig** speisen, ohne zu wissen, ob die Platine eine Entkopplungsdiode hat. Zum Flashen die 12 V trennen.
- **Strombelastbarkeit der Bus-12 V ist unbekannt.** Vor dem Dauerbetrieb messen: Bedienteil-Stromaufnahme (Multimeter im mA-Bereich in der 12-V-Ader) und ob die Spannung bei zusätzlicher Last stabil bleibt (z. B. 100-Ω-Widerstand mit mindestens 2 W zwischen +12 V und GND: bei ca. 120 mA sollte die Spannung kaum einbrechen). Ein ESP32 braucht im Mittel 80 bis 120 mA bei 5 V, also ca. 40 bis 60 mA an 12 V, mit WLAN-Spitzen mehr.
- **Rauschen:** Ein Schaltregler kann auf der gemeinsamen Masse stören. Wenn die Daten auffällig fehlerhaft ankommen, zuerst mit USB-Versorgung gegenprüfen.
