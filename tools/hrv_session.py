#!/usr/bin/env python3
"""Gefuehrte Aufzeichnung vom ESP (hrv21_bus, log_frames: true) fuer die Registerzuordnung.

  python3 -I tools/hrv_session.py [--host hrv21.local] [--name NAME] [--hold 15]
  python3 -I tools/hrv_session.py --replay captures/stufe_a.sr     # Test ohne ESP

Der ESP-API-Schluessel (api: encryption: key: in der ESPHome-YAML) wird aus der Umgebungsvariablen
HRV_API_KEY gelesen oder verdeckt abgefragt. Er wird nie gespeichert oder ausgegeben.
Nur lesend: das Skript abonniert das Log des ESP, es sendet nichts an den Bus.

Ablauf: Das Skript nennt je Schritt, was am Bedienteil zu tun ist. Wenn die Anzeige steht, ENTER druecken;
danach wird HOLD Sekunden aufgezeichnet. Angezeigte Zahlen nur eintippen, wo danach gefragt wird.
Ergebnis: captures/session_<name>.jsonl (Frames + Schritte), Auswertung mit
  python3 -I tools/hrv_decode.py steps captures/session_<name>.jsonl
"""
import argparse, asyncio, getpass, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hrv_decode as hd  # noqa: E402

ANSI = re.compile(r'\x1b\[[0-9;]*m')
FRAME9 = re.compile(r'frame addr=0x([0-9A-Fa-f]{2}) data9=([01]{9})')
FRAME11 = re.compile(r'frame addr=0x([0-9A-Fa-f]{2}) data=([01]{11})')   # aeltere Firmware
INTERESTING = re.compile(r'VERWORFEN|unbekannte|unbekannter|Pufferueberlauf|unerwarteten|Diagnose')

# (name, Anweisung, Eingabefrage oder None, Haltezeit-Faktor, wiederholbar, optional)
# Bedienung laut Anleitung 6 720 649 004: in Menues blaettert man mit + / -; "menu" oeffnet eine Seite zum
# Bearbeiten, das ZWEITE "menu" SPEICHERT. Auf Seiten daher nie "menu" druecken.
STEPS = [
    ('ruhe', 'Startseite, NICHTS druecken. Danach lesen: Ablufttemperatur, Bypassstellung, Uhrzeit.',
     'Abluft-Temperatur, Bypass, Uhrzeit (z. B. "18.3 zu 21:44"), oder ENTER', 1.3, False, False),
    ('untaetig', 'Startseite, ZWEI MINUTEN lang NICHTS druecken (Bedienteil im Ruhezustand beobachten).',
     'Ist die Display-Beleuchtung ausgegangen? (j/n)', 8.0, False, False),
    ('soll_plus', 'Auf der Startseite die Taste "+" EINMAL druecken (Zuluft-Sollwert +1 Grad).',
     'Angezeigter Sollwert (z. B. 20)', 1.0, False, False),
    ('soll_zurueck', 'Taste "-" EINMAL druecken (Sollwert wieder wie vorher).',
     'Angezeigter Sollwert (z. B. 19)', 1.0, False, False),
    ('stufe2', 'Lueftertaste EINMAL druecken (Stufe 2).', None, 1.0, False, False),
    ('stufe1', 'Lueftertaste noch DREIMAL druecken (3, 4, dann wieder Stufe 1).', None, 1.0, False, False),
    ('heizleistung', 'Taste "menu" EINMAL druecken: Seite "aktuell eingesparte Heizleistung".',
     'Angezeigter Wert', 1.0, False, False),
    ('menue', 'Mit "+" zur NAECHSTEN Seite (P1, P2, ...). NUR ANSEHEN: auf Seiten KEIN "menu" druecken '
              '(oeffnet das Bearbeiten, das zweite "menu" speichert).',
     'Seite und Zahlen kurz (z. B. "P3 22:15"), oder ENTER', 0.6, True, False),
    ('fachmann', 'Fachmannebene: auf P7 "menu", PIN 2287 (+ = Ziffer einstellen, menu = naechste Ziffer), '
                 'am Ende menu. Dann nur mit "+" blaettern (P9 ... P13). KEIN "menu" auf den Seiten, '
                 'in P9 bis P14 nichts aendern.',
     'Seite (z. B. P11) und Zahlen, oder ENTER', 0.6, True, False),
    ('z1', 'Weiter mit "+" bis Anzeige Z1 (Drehzahlen).',
     'Zahlen Z1 (z. B. 1450 1380)', 1.0, False, False),
    ('z2', 'Weiter mit "+": Anzeige Z2 (Temperaturen Frischluft/Abluft/Zuluft).',
     'Zahlen Z2 (z. B. 5.2 18.0 21.5)', 1.0, False, False),
    ('z3', 'Weiter mit "+": Anzeige Z3 (Temperaturen Aussen/Nachheizung).',
     'Zahlen Z3', 1.0, False, False),
    ('start', 'Zurueck zur Startseite (wie gewoehnt; P14 Filterabgleich NICHT oeffnen/bestaetigen).',
     None, 0.6, False, False),
    ('auto', 'Taste "auto/man" EINMAL druecken (wechselt die Betriebsart). '
             'Im Automatikbetrieb NICHT die Lueftertaste druecken (loest Intensivlueftung aus).',
     'Angezeigte Betriebsart, oder ENTER', 1.0, False, True),
    ('manuell', 'Taste "auto/man" noch EINMAL druecken (zurueck auf Manuell).',
     'Angezeigte Betriebsart, oder ENTER', 1.0, False, True),
    ('aus', 'ZULETZT: Taste "ein/aus" druecken (Anlage aus, gruene LED erlischt). Die Filterwarnung kann '
            'dabei verschwinden; das ist ein Test fuer 0xBC.',
     'Anzeige/rote LED nach dem Ausschalten', 1.0, False, True),
    ('an', 'Taste "ein/aus" noch einmal druecken (Anlage wieder an), ENTER erst, wenn die Anzeige wieder normal ist.',
     'Filterwarnung noch da? (j/n)', 1.3, False, True),
]


class Session:
    def __init__(self, path, host):
        self.f = open(path, 'w', buffering=1)
        self.t0 = time.monotonic()
        self.frames = []        # (t, adresse, d9)
        self.nlog = 0
        self.put({'k': 'meta', 'host': host, 'start': time.strftime('%Y-%m-%d %H:%M:%S'), 'tool': 'hrv_session.py'})

    def now(self):
        return time.monotonic() - self.t0

    def put(self, o):
        self.f.write(json.dumps(o, ensure_ascii=False, separators=(',', ':')) + '\n')

    def feed_line(self, text):
        """Eine Logzeile des ESP verarbeiten. Liefert True, wenn es ein Frame war."""
        text = ANSI.sub('', text)
        m = FRAME9.search(text)
        d9 = None
        if m:
            d9 = m.group(2)
        else:
            m = FRAME11.search(text)
            if m:
                d9 = m.group(2)[:9]
        t = self.now()
        if m:
            a = int(m.group(1), 16)
            self.frames.append((t, a, d9))
            self.put({'k': 'f', 't': round(t, 3), 'a': a, 'd': d9})
            return True
        if INTERESTING.search(text) and self.nlog < 500:
            self.nlog += 1
            self.put({'k': 'log', 't': round(t, 3), 'm': text.strip()[:200]})
        return False

    def count(self, t0, t1):
        return sum(1 for t, _, _ in self.frames if t0 <= t < t1)


async def ainput(prompt):
    return await asyncio.get_running_loop().run_in_executor(None, lambda: input(prompt))


async def source_esp(ses, host, port, key):
    import aioesphomeapi
    c = aioesphomeapi.APIClient(host, port, None, noise_psk=key or None)
    await c.connect(login=True)
    info = await c.device_info()
    print('Verbunden mit %s (ESPHome %s).' % (info.name, info.esphome_version))

    def on_log(msg):
        raw = msg.message
        ses.feed_line(raw.decode(errors='replace') if isinstance(raw, (bytes, bytearray)) else str(raw))

    c.subscribe_logs(on_log, log_level=aioesphomeapi.LogLevel.LOG_LEVEL_INFO)
    return c


async def source_replay(ses, path, speed):
    """Spielt Frames eines .sr-Mitschnitts in Echtzeit ab (Test ohne ESP)."""
    fr = [(t, int(a, 2), v[:9]) for t, a, v in hd.frames(path)]
    start = time.monotonic()

    async def run():
        i = 0
        while True:
            t, a, d = fr[i % len(fr)]
            base = (i // len(fr)) * (fr[-1][0] + 0.1)
            wait = (base + t) / speed - (time.monotonic() - start)
            if wait > 0:
                await asyncio.sleep(wait)
            ses.feed_line('[I][hrv21_bus:100]: frame addr=0x%02X data9=%s' % (a, d))
            i += 1
    return asyncio.create_task(run())


def show_changes(ses, ref_step, step, settle):
    ref = hd.window_modes(ses.frames, ref_step['t0'] + settle, ref_step['t1'])
    cur = hd.window_modes(ses.frames, step['t0'] + settle, step['t1'])
    d = hd.diff_modes(ref, cur, hd.noisy_addrs(ref))
    if not d:
        print('   Keine Aenderung gegenueber "%s".' % ref_step['name'])
    for a, old, new, bits in d[:8]:
        if new is None:
            print('   0x%02X fehlt' % a)
        elif old is None:
            print('   0x%02X NEU %s' % (a, new))
        else:
            print('   0x%02X %s -> %s (Bits %s)' % (a, old, new, ','.join(map(str, bits))))
    if len(d) > 8:
        print('   ... und %d weitere' % (len(d) - 8))


async def guided(ses, hold, settle, stop):
    done, ref_step = [], None
    total = len(STEPS)
    print('%d Schritte: %s' % (total, ', '.join(x[0] for x in STEPS)))
    for i, (name, instr, ask, factor, repeat, optional) in enumerate(STEPS, 1):
        n = 0
        while True:
            n += 1
            label = name if not repeat else '%s_%d' % (name, n)
            print('\n[%d/%d] %s%s\n   %s' % (i, total, label, '  (optional)' if optional else '', instr))
            ans = (await ainput('   ENTER = Anzeige steht%s, q = beenden > ' % (', s = ueberspringen' if optional else ''))).strip().lower()
            if ans == 'q':
                return done
            if ans == 's' and optional:
                ses.put({'k': 'step', 'name': label, 'skipped': True})
                break
            t0 = ses.now()
            secs = max(6.0, hold * factor)
            while ses.now() - t0 < secs:
                left = secs - (ses.now() - t0)
                print('\r   Aufzeichnung ... %2.0f s   Frames: %4d ' % (left, ses.count(t0, ses.now() + 1)), end='', flush=True)
                await asyncio.sleep(0.5)
            t1 = ses.now()
            nf = ses.count(t0, t1)
            print('\r   Aufzeichnung fertig: %d Frames in %.0f s.                 ' % (nf, t1 - t0))
            if nf < secs * 4:
                print('   WARNUNG: auffallend wenige Frames (erwartet ca. %d). ESP-Verbindung/Bus pruefen.' % (secs * 11))
            typed = ''
            if ask:
                typed = (await ainput('   %s > ' % ask)).strip()
            step = {'k': 'step', 'name': label, 't0': round(t0, 3), 't1': round(t1, 3), 'typed': typed}
            ses.put(step)
            done.append(step)
            if name == 'ruhe':
                ref_step = step
            elif ref_step:
                show_changes(ses, ref_step, step, settle)
            if not repeat:
                break
            more = (await ainput('   Weitere Seite? ENTER = ja, n = fertig > ')).strip().lower()
            if more == 'n':
                break
    return done


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--host', default='hrv21.local')
    ap.add_argument('--port', type=int, default=6053)
    ap.add_argument('--name', default=time.strftime('%Y%m%d_%H%M'))
    ap.add_argument('--hold', type=float, default=15.0, help='Sekunden Aufzeichnung je Schritt (Standard 15)')
    ap.add_argument('--settle', type=float, default=3.0, help='Sekunden nach Schrittbeginn fuer die Vorschau ignorieren')
    ap.add_argument('--out', default=os.environ.get('HRV_OUT', 'captures'))
    ap.add_argument('--only', help='nur diese Schritte, kommagetrennt (ruhe ist immer dabei), z. B. untaetig,heizleistung,auto,manuell,aus,an')
    ap.add_argument('--replay', help='.sr-Mitschnitt statt ESP abspielen (Test)')
    ap.add_argument('--speed', type=float, default=1.0, help='Abspielgeschwindigkeit fuer --replay')
    o = ap.parse_args()
    os.makedirs(o.out, exist_ok=True)
    path = os.path.join(o.out, 'session_%s.jsonl' % o.name)
    ses = Session(path, o.host if not o.replay else 'replay')
    client = task = None
    if o.replay:
        task = await source_replay(ses, o.replay, o.speed)
        print('Wiedergabe-Modus: %s' % o.replay)
    else:
        key = os.environ.get('HRV_API_KEY') or getpass.getpass('API-Schluessel (ESPHome api: encryption: key, Eingabe verdeckt, ENTER = keiner) > ')
        try:
            client = await source_esp(ses, o.host, o.port, key.strip())
        except Exception as e:   # Schluessel nie in die Meldung aufnehmen
            sys.exit('Verbindung zu %s fehlgeschlagen: %s' % (o.host, type(e).__name__ + ': ' + str(e).replace(key.strip(), '***') if key.strip() else str(e)))
    print('Aufzeichnung nach %s\nSitzung: nur lesen; am Bedienteil nichts Dauerhaftes veraendern.' % path)
    await asyncio.sleep(2)
    if not ses.frames:
        print('WARNUNG: noch keine Frames empfangen. Ist log_frames: true gesetzt und der Bus angeschlossen?')
    try:
        if o.only:
            want = set(o.only.split(',')) | {'ruhe'}
            unknown = want - {x[0] for x in STEPS}
            if unknown:
                sys.exit('Unbekannte Schritte: %s. Moeglich: %s' % (', '.join(sorted(unknown)), ', '.join(x[0] for x in STEPS)))
            STEPS[:] = [x for x in STEPS if x[0] in want]
        done = await guided(ses, o.hold, o.settle, None)
    finally:
        if task:
            task.cancel()
        if client:
            await client.disconnect()
        ses.f.close()
    print('\nFertig: %d Schritte, %d Frames -> %s' % (len(done), len(ses.frames), path))
    print('Auswertung: python3 -I tools/hrv_decode.py steps %s' % path)


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print('\nAbgebrochen; bisherige Daten sind gespeichert.')
