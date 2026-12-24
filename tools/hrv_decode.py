#!/usr/bin/env python3
"""Decoder fuer den Bedienteil-Bus der Buderus Logavent HRV21 (reverse engineered).

Liest sigrok-Sessions (.sr, 8 Kanaele, D0 = Takt/Master, D1 = Daten) direkt,
ohne sigrok oder numpy. Nur Python 3.8+.

  hrv_decode.py table  DATEI   Werte pro Adresse (haeufigste 3 Werte)
  hrv_decode.py stage  DATEI   Lueftungsstufe aus 0xBD/0xB9 ableiten, mit Zeitverlauf
  hrv_decode.py info   DATEI   Stufe, Sollwert (0xB7) und Rohwert 0xBA (Abluft? Kandidat)
  hrv_decode.py frames DATEI   alle Frames: Zeit, Adresse, Daten
  hrv_decode.py diff A B       Adressen mit unterschiedlichen Werten (Mehrheitswert)
  hrv_decode.py check D...     Regressionstest: Padding-Bits und D0-Pulsbreiten (Exit 1 bei Abweichung)
  hrv_decode.py analyze D... [--addr 0xB7]   Datenbits je Adresse: konstant/variabel, Werte, Haeufigkeit
  hrv_decode.py compare A B [C...]           Mehrheitswert je Adresse und Datei, geaenderte Bits markiert
  hrv_decode.py bits D [--addr 0xB7] [--stable 1]   zeitliche Aenderungen einzelner Datenbits
  hrv_decode.py cycle D...                   Polling-Zyklus: fehlende/zusaetzliche Adressen je Durchlauf
  hrv_decode.py d0 D... [--from 21] [--all]  D0-Pulsbreiten je Run (Standard: 2. Frame-Haelfte)
  hrv_decode.py values D [--from T --to T]   dekodierte Werte (Sollwert, Stufe, Drehzahlen, Temperatur-Kandidaten, Heizleistung-Kandidat roh)
  hrv_decode.py steps S.jsonl [--ref ruhe]   Sitzung von hrv_session.py: je Schritt geaenderte Adressen/Bits
  hrv_decode.py rpm A.jsonl [B.jsonl]        Drehzahlen je Schritt, B verglichen mit A (Filterwechsel)
  (analyze/compare/bits/cycle lesen auch .jsonl-Sitzungen; check/d0 brauchen D0-Daten und ueberspringen sie)

Protokoll siehe ../PROTOKOLL.md. Bitzeit-Einheit U = 0,7075 ms.
"""
import argparse, os, re, sys, zipfile
from collections import Counter, defaultdict

UNIT_S = 0.0007075          # 1 Einheit in Sekunden (1413 Hz)
NB = 19                     # Bits pro Frame: 8 Adresse + 9 Daten + 2 Padding (siehe docs/protocol.md)
SAMPLE_OFF = 7.5            # Abtastpunkt in Einheiten nach Frame-Start (Slot-Mitte)

# Stufen-Lookup (Daten-Bits, 11 Stk.), aus den Mitschnitten stufe_a..d
STAGE_BD = {'10111011011': 1, '10111010111': 2, '10111010011': 3, '10111001111': 4}
STAGE_B9 = {'11111000111': 1, '11110110111': 2, '11110010111': 3, '11101110111': 4}


def load_sr(path):
    """Liefert (samplerate_hz, bytes) fuer Kanal-Bytes eines .sr-Files."""
    z = zipfile.ZipFile(path)
    meta = z.read('metadata').decode()
    m = re.search(r'samplerate=([\d.]+)\s*(k|M|G)?Hz', meta)
    mult = {None: 1, 'k': 1e3, 'M': 1e6, 'G': 1e9}[m.group(2)]
    sr = float(m.group(1)) * mult
    chunks = sorted((n for n in z.namelist() if n.startswith('logic-1-')),
                    key=lambda n: int(n.rsplit('-', 1)[1]))
    return sr, b''.join(z.read(n) for n in chunks)


def channel(data, ch):
    return data.translate(bytes(((i >> ch) & 1) for i in range(256)))


KNOWN_ADDR = {0xA0, 0xA2, 0xA4, 0xA6, 0xA7, 0xA8, 0xA9, 0xAA, 0xAB, 0xAC, 0xAD, 0xAE, 0xAF,
              0xB0, 0xB1, 0xB2, 0xB4, 0xB6, 0xB7, 0xB8, 0xB9, 0xBA, 0xBB, 0xBD, 0xBE}
D0_RUN_A, D0_RUN_B = 20, 36   # D0-Runs (Index ab Frame-Start, Run 0 = High nach Pause) mit Adress-LSB


def frames(path, off=SAMPLE_OFF):
    """Liste (t_sekunden, adresse_bits[8], daten_bits[11]). Die 11 Datenbits = 9 Daten + 2 Padding."""
    return [(t, a, v) for t, a, v, _ in frames_ext(path, off)]


def frames_ext(path, off=SAMPLE_OFF):
    """Wie frames(), zusaetzlich je Frame die ersten 42 D0-Run-Laengen in Einheiten U (gerundet).
    .jsonl-Sitzungen (hrv_session.py) enthalten keine D0-Daten (Laenge-Liste leer, Padding als '11' angenommen)."""
    if path.endswith('.jsonl'):
        ses = load_session(path)
        return [(t, format(a, '08b'), d9 + '11', []) for t, a, d9 in ses['frames']]
    sr, d = load_sr(path)
    U = UNIT_S * sr
    b0, b1 = channel(d, 0), channel(d, 1)
    runs = [(b0[m.start()], m.end() - m.start(), m.start())
            for m in re.finditer(rb'\x00+|\x01+', b0)]
    # Frame-Start: nach einer Pause >= 4,5 U, oder genau 42 Runs nach dem letzten Start (Pause nur 3 U)
    kidx = []
    for k, (v, l, t) in enumerate(runs[:-1]):
        if v == 0 and (l >= 4.5 * U or (kidx and k + 1 - kidx[-1] == 42 and runs[k + 1][2] - runs[kidx[-1]][2] >= 80 * U)):
            kidx.append(k + 1)
    out = []
    n = len(d)
    for k in kidx:
        s = runs[k][2]
        if s + U * (off + 4 * NB) >= n:
            break
        bits = ''.join(str(b1[int(s + U * (off + 4 * j))]) for j in range(NB))
        rl = [round(runs[i][1] / U) for i in range(k, min(k + 42, len(runs)))]
        out.append((s / sr, bits[:8], bits[8:], rl))
    return out


def load_session(path):
    """Liest eine Sitzungsdatei (JSONL). Frames (t, adresse, 9 Datenbits) und Schritte."""
    import json
    ses = {'meta': {}, 'frames': [], 'steps': []}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            o = json.loads(line)
            k = o.get('k')
            if k == 'f':
                ses['frames'].append((o['t'], o['a'], o['d']))
            elif k == 'step':
                ses['steps'].append(o)
            elif k == 'meta':
                ses['meta'].update(o)
    return ses


def window_modes(frames, t0, t1, min_n=2):
    """Je Adresse (Mehrheitswert, Anzahl, Anteil, verschiedene Werte) fuer Frames mit t0 <= t < t1.
    Adressen mit weniger als min_n Frames im Fenster (einzelne Fehlframes) werden weggelassen."""
    g = defaultdict(list)
    for t, a, d in frames:
        if t0 <= t < t1:
            g[a].append(d)
    out = {}
    for a, vals in g.items():
        if len(vals) < min_n:
            continue
        c = Counter(vals)
        v, n = c.most_common(1)[0]
        out[a] = (v, len(vals), n / len(vals), len(c))
    return out


def noisy_addrs(modes):
    """Adressen, die auch in Ruhe staendig wechseln (z. B. 0xB2/0xB6): nicht als Aenderung werten."""
    return {a for a, (v, n, share, k) in modes.items() if n >= 4 and (k >= 3 or share < 0.7)}


def diff_modes(ref, cur, noisy=()):
    """Liste (adresse, alt, neu, bitpositionen) fuer geaenderte, neue und fehlende Adressen."""
    out = []
    for a in sorted(set(ref) | set(cur)):
        if a in noisy:
            continue
        r, c = ref.get(a), cur.get(a)
        if r and c and r[0] != c[0]:
            out.append((a, r[0], c[0], [k for k in range(9) if r[0][k] != c[0][k]]))
        elif r and not c:
            out.append((a, r[0], None, []))
        elif c and not r:
            out.append((a, None, c[0], []))
    return out


def cmd_steps(argv):
    ap = argparse.ArgumentParser(prog='steps')
    ap.add_argument('file')
    ap.add_argument('--ref', default='ruhe', help='Name des Referenzschritts (Standard: ruhe)')
    ap.add_argument('--settle', type=float, default=3.0, help='Sekunden nach Schrittbeginn ignorieren (Anzeige/Zyklus)')
    ap.add_argument('--min-n', type=int, default=2, help='Adressen mit weniger Frames im Fenster ignorieren (Standard 2)')
    o = ap.parse_args(argv)
    ses = load_session(o.file)
    steps = [s for s in ses['steps'] if not s.get('skipped')]
    ref = next((s for s in steps if s['name'] == o.ref), None)
    if ref is None:
        sys.exit('Referenzschritt "%s" nicht gefunden. Vorhanden: %s' % (o.ref, ', '.join(s['name'] for s in steps)))
    rmodes = window_modes(ses['frames'], ref['t0'] + o.settle, ref['t1'], o.min_n)
    noisy = noisy_addrs(rmodes)
    print('Referenz "%s": %d Adressen, unruhig (ignoriert): %s' % (
        ref['name'], len(rmodes), ' '.join('0x%02X' % a for a in sorted(noisy)) or '-'))
    for s in steps:
        if s is ref:
            continue
        cmodes = window_modes(ses['frames'], s['t0'] + o.settle, s['t1'], o.min_n)
        d = diff_modes(rmodes, cmodes, noisy)
        print('\n== %s  (%d Adressen)%s' % (s['name'], len(cmodes), ('   Eingabe: ' + s['typed']) if s.get('typed') else ''))
        if not d:
            print('   keine Aenderung gegenueber "%s"' % ref['name'])
        for a, old, new, bits in d:
            if new is None:
                print('   0x%02X  fehlt (vorher %s)' % (a, old))
            elif old is None:
                print('   0x%02X  NEU   %s' % (a, new))
            else:
                print('   0x%02X  %s -> %s  Bits %s' % (a, old, new, ','.join(map(str, bits))))


# ---------------------------------------------------------------- Zahlenformat (Stand 2026-12-22)
# val(Adresse) = 255 - (niedrige 8 der 9 Datenbits); Datenbit 8 (MSB) ist praktisch immer 1, Bedeutung offen.
# Stufe = val(0xBD) - 136; Sollwert = 10 + val(0xB7)/10; 16-Bit-Zahlen = val(hi)*256 + val(lo).

def val(d9):
    return 255 - (int(d9[-8:], 2))


def stage_from_bd(d9):
    """0 = aus, 1..4 = Stufe (Bit 5 = Automatik wird ignoriert), None = Lesefehler."""
    v = val(d9)
    if v == 0:
        return 0
    return v & 7 if (v & 0xD8) == 0x88 and 1 <= (v & 7) <= 4 else None


def setpoint_from_b7(d9):
    v = val(d9)
    return 10 + v / 10 if v <= 200 else None


def pair_series(frames, hi, lo, maxdt=0.5):
    """16-Bit-Zahl val(hi)*256+val(lo) nur aus Frames desselben Polling-Zyklus (Abstand < maxdt s).
    frames: (t, adresse(int), 9 Datenbits). Liefert [(t, wert)]."""
    out, last = [], {}
    for t, a, d in frames:
        if a not in (hi, lo):
            continue
        last[a] = (t, val(d))
        if hi in last and lo in last and abs(last[hi][0] - last[lo][0]) < maxdt:
            out.append((t, last[hi][1] * 256 + last[lo][1]))
            last.clear()
    return out


def median3(series):
    """Gleitender Median ueber 3 Werte (wie die ESPHome-Komponente), erst ab dem dritten Wert."""
    out = []
    for i in range(2, len(series)):
        w = sorted(v for _, v in series[i - 2:i + 1])
        out.append((series[i][0], w[1]))
    return out


def decode_values(frames):
    """frames (t, adresse, d9) -> dict Name -> [(t, wert)]."""
    res = {
        'stage': [(t, stage_from_bd(d)) for t, a, d in frames if a == 0xBD],
        'setpoint': [(t, setpoint_from_b7(d)) for t, a, d in frames if a == 0xB7],
        'supply_temp_A6': [(t, val(d)) for t, a, d in frames if a == 0xA6],
        'exhaust_temp_AC': [(t, val(d)) for t, a, d in frames if a == 0xAC],
        'exhaust_rpm': pair_series(frames, 0xB4, 0xB6),
        'supply_rpm': pair_series(frames, 0xB0, 0xB2),
        'airflow_raw': pair_series(frames, 0xA0, 0xA2),
    }
    return {k: [(t, v) for t, v in x if v is not None] for k, x in res.items()}


def rpm_rows(ses, tail=45.0):
    """Je Schritt: Mediane der letzten `tail` Sekunden (Geblaese brauchen nach einem Stufenwechsel ca. 40 s)."""
    from statistics import median
    good = [f for f in ses['frames'] if f[2][0] == '1']
    rows = []
    for st in ses['steps']:
        if st.get('skipped'):
            continue
        fr = [f for f in good if max(st['t0'], st['t1'] - tail) <= f[0] < st['t1']]
        med = lambda x: round(median(v for _, v in x)) if x else None
        v = decode_values(fr)
        rows.append({'name': st['name'], 'typed': st.get('typed', ''), 'stage': med(v['stage']),
                     'ab': med([x for x in v['exhaust_rpm'] if x[1] <= 5000]),
                     'zu': med([x for x in v['supply_rpm'] if x[1] <= 5000]),
                     'ref_a': med(pair_series(fr, 0xA9, 0xAB)), 'ref_b': med(pair_series(fr, 0xAD, 0xAF)),
                     'bc': any(a == 0xBC for _, a, _ in fr), 'zu_t': med([(t, val(d)) for t, a, d in fr if a == 0xAA]),
                     'au_t': med(v['supply_temp_A6'])})
    return rows


def cmd_rpm(argv):
    """rpm DATEI [DATEI ...]: Drehzahlen, Bezugswerte und Filtermeldung je Schritt; erste Datei = Vergleichsbasis."""
    base, s = {}, lambda x: '-' if x is None else str(x)
    for i, p in enumerate(argv):
        print('\n' + os.path.basename(p))
        print('%-16s %5s %7s %7s %7s %7s %6s  %s' % ('Schritt', 'Stufe', 'Abluft', 'Zuluft', 'A9:AB', 'AD:AF', '0xBC', 'gegenueber erster Messung dieser Stufe'))
        for r in rpm_rows(load_session(p)):
            diff = ''
            ok = r['stage'] and r['ab'] and r['zu']
            if ok and i == 0 and r['stage'] not in base:
                base[r['stage']] = r      # erster Schritt je Stufe ist die Vergleichsbasis
            elif ok and r['stage'] in base:
                b = base[r['stage']]
                diff = 'Abluft %+d (%+.0f %%), Zuluft %+d (%+.0f %%)' % (
                    r['ab'] - b['ab'], 100 * (r['ab'] / b['ab'] - 1), r['zu'] - b['zu'], 100 * (r['zu'] / b['zu'] - 1))
            print('%-16s %5s %7s %7s %7s %7s %6s  %s' % (r['name'], s(r['stage']), s(r['ab']), s(r['zu']), s(r['ref_a']),
                                                        s(r['ref_b']), 'ja' if r['bc'] else 'nein', diff))


def cmd_values(argv):
    ap = argparse.ArgumentParser(prog='values')
    ap.add_argument('file')
    ap.add_argument('--from', dest='t0', type=float, default=0.0)
    ap.add_argument('--to', dest='t1', type=float, default=1e9)
    o = ap.parse_args(argv)
    if o.file.endswith('.jsonl'):
        fr = load_session(o.file)['frames']
    else:
        fr = [(t, a, v[:9]) for t, a, v, _ in _plain(o.file)]
    fr = [x for x in fr if o.t0 <= x[0] < o.t1]
    for name, ser in decode_values(fr).items():
        if not ser:
            print('%-16s keine Daten' % name)
            continue
        vs = [v for _, v in ser]
        c = Counter(vs).most_common(1)[0]
        print('%-16s n=%4d  min %-8s median %-8s max %-8s haeufigster Wert %s (%dx)' % (
            name, len(vs), min(vs), sorted(vs)[len(vs) // 2], max(vs), c[0], c[1]))


def table(path):
    g = defaultdict(list)
    for t, a, v in frames(path):
        g[a].append((t, v))
    return g


def mode(vals):
    return Counter(v for _, v in vals).most_common(1)[0][0]


def cmd_table(path):
    for a, v in sorted(table(path).items(), key=lambda kv: int(kv[0], 2)):
        print(a, '0x%02X' % int(a, 2), len(v), Counter(x for _, x in v).most_common(3))


def cmd_stage(path):
    last = None
    for t, a, v in frames(path):
        st = STAGE_BD.get(v) if a == '10111101' else STAGE_B9.get(v) if a == '10111001' else None
        if st and st != last:
            print('t=%6.2f s  Stufe %d   (%s 0x%02X)' % (t, st, 'BD' if a == '10111101' else 'B9', int(a, 2)))
            last = st


def soll_from(v):
    """0xB7: erste 8 Datenbits = 305 - 5*T (T in Grad C, 10..30). Gesichert (7 Punkte)."""
    b = int(v[:8], 2)
    t = (305 - b) / 5
    return t if 10 <= t <= 30 and t == int(t) else None


def cmd_info(path):
    last = {}
    for t, a, v in frames(path):
        key = None
        if a == '10110111':
            s = soll_from(v)
            key = ('Soll', s if s is not None else '? ' + v)
        elif a == '10111010':          # 0xBA, 9 Bit Wert (Kandidat: Abluft-Temperatur, Skala offen)
            key = ('BA9', int(v[:9], 2))
        elif a == '10111101':
            key = ('Stufe', STAGE_BD.get(v, '? ' + v))
        if key and last.get(key[0]) != key[1]:
            print('t=%6.2f s  %s = %s' % (t, key[0], key[1]))
            last[key[0]] = key[1]


def cmd_frames(path):
    for t, a, v in frames(path):
        print('%8.3f  0x%02X  %s' % (t, int(a, 2), v))


def check_stats(paths):
    """Zaehlt Padding-Bits und prueft die D0-Regel (siehe cmd_check). Liefert ein dict, gibt nichts aus."""
    r = dict(tot=0, pad_ok=0, pl=0, pl_ok=0, raw_ok=0, pad_bad=[], d0_bad=[], skipped=[])
    for path in paths:
        fr = frames_ext(path)
        if path.endswith('.jsonl') or not fr or all(a == '11111111' for _, a, _, _ in fr):
            r['skipped'].append(path)
            continue
        for t, a, v, rl in fr:
            r['tot'] += 1
            pad = v[9:] == '11'
            r['pad_ok'] += pad
            if not pad:
                r['pad_bad'].append((path, t, int(a, 2), v))
            lsb = int(a[-1])
            exp = (4, 2) if lsb == 0 else (3, 3)
            hit = len(rl) > D0_RUN_B and (rl[D0_RUN_A], rl[D0_RUN_B]) == exp
            r['raw_ok'] += hit
            if pad and int(a, 2) in KNOWN_ADDR:
                r['pl'] += 1
                r['pl_ok'] += hit
                if not hit:
                    r['d0_bad'].append((path, t, int(a, 2), rl[D0_RUN_A:D0_RUN_A + 1] + rl[D0_RUN_B:D0_RUN_B + 1]))
    return r


def cmd_check(paths):
    """Prueft (a) Padding = '11' (Datenbits 10..11) und (b) D0-Pulsbreiten an Run 20/36 gegen Adressbit 0.

    D0-Regel (Hypothese aus Messung): gerade Adresse -> Run20=4 U, Run36=2 U; ungerade -> 3 U / 3 U.
    Gewertet werden nur plausible Frames (Padding '11' und Adresse unter den 25 bekannten);
    Stoerframes werden getrennt gezaehlt. Dateien ohne aktives D1 (alle Adressen 0xFF) werden uebersprungen.
    Exit 1, wenn ein plausibler Frame die D0-Regel verletzt."""
    r = check_stats(paths)
    for p in r['skipped']:
        print('%s: uebersprungen (D1 inaktiv oder keine D0-Daten)' % p)
    print('Frames gewertet: %d' % r['tot'])
    print('Padding "11":    %d / %d' % (r['pad_ok'], r['tot']))
    for p, t, a, v in r['pad_bad']:
        print('  Abweichung %s t=%.3f s 0x%02X Daten=%s' % (p, t, a, v))
    print('D0-Regel, alle Frames:        %d / %d' % (r['raw_ok'], r['tot']))
    print('D0-Regel, plausible Frames:   %d / %d  (Padding 11, bekannte Adresse)' % (r['pl_ok'], r['pl']))
    for p, t, a, x in r['d0_bad']:
        print('  Verletzung %s t=%.3f s 0x%02X Run20/36=%s' % (p, t, a, x))
    sys.exit(1 if r['d0_bad'] else 0)


# ---------------------------------------------------------------- Analysewerkzeuge

def _addr(txt):
    return int(txt, 0)


def _plain(path, include_odd=False):
    """Frames einer Datei; Stoerframes (Padding != 11 oder unbekannte Adresse) werden weggelassen,
    ausser include_odd. D1-inaktive Dateien liefern eine leere Liste."""
    out = []
    ses = path.endswith('.jsonl')   # ESP-Sitzung: Frames sind schon D0-geprueft, auch Adressen wie 0xBC behalten
    for t, a, v, rl in frames_ext(path):
        ai = int(a, 2)
        if ai == 0xFF and v == '1' * 11:
            continue
        if include_odd or ses or (v[9:] == '11' and ai in KNOWN_ADDR):
            out.append((t, ai, v, rl))
    return out


def _bitmask(vals):
    """Je Bitposition 0..10: '0'/'1' konstant, '~' variabel."""
    out = []
    for i in range(11):
        col = {v[i] for v in vals}
        out.append(col.pop() if len(col) == 1 else '~')
    return ''.join(out[:9]) + '|' + ''.join(out[9:])


def cmd_analyze(argv):
    ap = argparse.ArgumentParser(prog='analyze')
    ap.add_argument('files', nargs='+')
    ap.add_argument('--addr', type=_addr)
    ap.add_argument('--all', action='store_true', help='auch Stoerframes')
    o = ap.parse_args(argv)
    g = defaultdict(list)
    for f in o.files:
        for t, a, v, _ in _plain(f, o.all):
            g[a].append(v)
    print('Adr   n     Werte  Datenbits(9)|Pad  haeufigster Wert (Anteil)   [~ = variabel]')
    for a in sorted(g):
        if o.addr is not None and a != o.addr:
            continue
        vals = g[a]
        c = Counter(vals)
        v0, n0 = c.most_common(1)[0]
        print('0x%02X %5d %6d  %s  %s|%s (%3d%%)' % (a, len(vals), len(c), _bitmask(vals), v0[:9], v0[9:], 100 * n0 // len(vals)))


def cmd_compare(argv):
    ap = argparse.ArgumentParser(prog='compare')
    ap.add_argument('files', nargs='+')
    o = ap.parse_args(argv)
    if len(o.files) < 2:
        ap.error('mindestens zwei Dateien')
    tabs = []
    for f in o.files:
        g = defaultdict(list)
        for t, a, v, _ in _plain(f):
            g[a].append(v)
        tabs.append({a: Counter(v).most_common(1)[0][0] for a, v in g.items()})
    for i, f in enumerate(o.files):
        print('[%d] %s' % (i, f))
    print('Adr   ' + '  '.join('%-11s' % ('[%d]' % i) for i in range(len(tabs))) + '  Aenderung ggue. [0] (Bitpositionen 0..8, MSB zuerst)')
    for a in sorted(set().union(*tabs)):
        cells, notes = [], []
        ref = tabs[0].get(a)
        for i, t in enumerate(tabs):
            v = t.get(a)
            cells.append('%-11s' % (v[:9] + '  ' if v else '--'))
            if i and ref and v and v != ref:
                bits = [str(k) for k in range(9) if v[k] != ref[k]]
                notes.append('[%d]: %s' % (i, ','.join(bits) or 'nur Padding'))
            elif i and (ref is None) != (v is None):
                notes.append('[%d]: %s' % (i, 'fehlt in [0]' if ref is None else 'fehlt'))
        if notes or ref is None:
            print('0x%02X  %s  %s' % (a, '  '.join(cells), '; '.join(notes)))
    print('(nur Adressen mit Unterschieden oder fehlenden Werten)')


def cmd_bits(argv):
    ap = argparse.ArgumentParser(prog='bits')
    ap.add_argument('file')
    ap.add_argument('--addr', type=_addr)
    ap.add_argument('--stable', type=int, default=1, help='Wert muss so oft hintereinander auftreten (Standard 1; 2 unterdrueckt einzelne Stoerframes, braucht aber lange Mitschnitte)')
    o = ap.parse_args(argv)
    cur, cand, cnt = {}, {}, {}
    for t, a, v, _ in _plain(o.file):
        if o.addr is not None and a != o.addr:
            continue
        if a not in cur:
            cur[a] = v
            print('t=%7.3f s  0x%02X  Start      %s|%s' % (t, a, v[:9], v[9:]))
            continue
        if v == cur[a]:
            cand.pop(a, None)
            continue
        if cand.get(a) == v:
            cnt[a] += 1
        else:
            cand[a], cnt[a] = v, 1
        if cnt[a] >= o.stable:
            old = cur[a]
            ch = ['bit%d %s->%s' % (k, old[k], v[k]) for k in range(11) if old[k] != v[k]]
            print('t=%7.3f s  0x%02X  %s|%s  %s' % (t, a, v[:9], v[9:], ', '.join(ch)))
            cur[a] = v
            cand.pop(a, None)


def _cycles(path):
    """Zerlegt die Adressfolge (alle Frames, auch Stoerframes) an einer festen Ankeradresse. Liefert (anker, [(t, [adressen])...])."""
    seq = [(t, a) for t, a, v, _ in _plain(path, include_odd=True)]
    if not seq:
        return None, []
    cnt = Counter(a for _, a in seq)
    top = max(cnt.values())
    anchor = min(a for a, n in cnt.items() if n >= 0.8 * top and a in KNOWN_ADDR) if any(
        n >= 0.8 * top and a in KNOWN_ADDR for a, n in cnt.items()) else cnt.most_common(1)[0][0]
    idx = [i for i, (_, a) in enumerate(seq) if a == anchor]
    cyc = [(seq[i][0], [a for _, a in seq[i:j]]) for i, j in zip(idx, idx[1:])]
    return anchor, cyc


def cmd_cycle(argv):
    ap = argparse.ArgumentParser(prog='cycle')
    ap.add_argument('files', nargs='+')
    o = ap.parse_args(argv)
    for f in o.files:
        anchor, cyc = _cycles(f)
        if not cyc:
            print('%s: kein vollstaendiger Zyklus' % f)
            continue
        modal = Counter(tuple(c) for _, c in cyc).most_common(1)[0][0]
        print('%s: %d Zyklen ab 0x%02X, haeufigste Folge %d Adressen (%d x)' % (
            f, len(cyc), anchor, len(modal), Counter(tuple(c) for _, c in cyc)[modal]))
        miss_known = sorted(KNOWN_ADDR - set(modal))
        extra_known = sorted(set(modal) - KNOWN_ADDR)
        if miss_known:
            print('  in haeufigster Folge fehlend (ggue. den 25 bekannten): ' + ' '.join('0x%02X' % a for a in miss_known))
        if extra_known:
            print('  in haeufigster Folge zusaetzlich: ' + ' '.join('0x%02X' % a for a in extra_known))
        for t, c in cyc:
            if tuple(c) != modal:
                miss = [a for a in modal if a not in c]
                extra = [a for a in c if a not in modal]
                print('  t=%7.3f s  %d Adressen  fehlt: %s  zusaetzlich: %s' % (
                    t, len(c), ' '.join('0x%02X' % a for a in miss) or '-', ' '.join('0x%02X' % a for a in extra) or '-'))


def cmd_d0(argv):
    ap = argparse.ArgumentParser(prog='d0')
    ap.add_argument('files', nargs='+')
    ap.add_argument('--from', dest='first', type=int, default=21, help='erster Run-Index (Standard 21 = 2. Haelfte)')
    ap.add_argument('--all', action='store_true', help='auch Stoerframes')
    o = ap.parse_args(argv)
    fr = []
    for f in o.files:
        fr += _plain(f, o.all)
    print('%d Frames; Run-Index ab Frame-Start (Run 0 = High), Breiten in U' % len(fr))
    for k in range(o.first, 42):
        c = Counter(rl[k] for _, _, _, rl in fr if len(rl) > k)
        n = sum(c.values())
        if not n:
            continue
        kind = 'High' if k % 2 == 0 else 'Low '
        if len(c) == 1:
            print('run %2d %s konstant %d U' % (k, kind, next(iter(c))))
            continue
        # Zusammenhang mit Adress-LSB: je Breite der Anteil gerade/ungerade
        det = sum(max(Counter(a & 1 for _, a, _, rl in fr if len(rl) > k and rl[k] == w).values()) for w in c)
        print('run %2d %s variabel  %s   Adress-LSB bestimmt Breite in %d/%d' % (
            k, kind, ' '.join('%dU:%d' % (w, c[w]) for w in sorted(c)), det, n))


def cmd_diff(pa, pb):
    ta, tb = table(pa), table(pb)
    for a in sorted(set(ta) | set(tb), key=lambda x: int(x, 2)):
        if a in ta and a in tb and len(ta[a]) > 2 and len(tb[a]) > 2:
            ma, mb = mode(ta[a]), mode(tb[a])
            if ma != mb:
                print('0x%02X  %s  ->  %s' % (int(a, 2), ma, mb))


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    c = sys.argv[1]
    if c == 'table': cmd_table(sys.argv[2])
    elif c == 'stage': cmd_stage(sys.argv[2])
    elif c == 'info': cmd_info(sys.argv[2])
    elif c == 'frames': cmd_frames(sys.argv[2])
    elif c == 'diff': cmd_diff(sys.argv[2], sys.argv[3])
    elif c == 'check': cmd_check(sys.argv[2:])
    elif c == 'analyze': cmd_analyze(sys.argv[2:])
    elif c == 'compare': cmd_compare(sys.argv[2:])
    elif c == 'bits': cmd_bits(sys.argv[2:])
    elif c == 'cycle': cmd_cycle(sys.argv[2:])
    elif c == 'd0': cmd_d0(sys.argv[2:])
    elif c == 'steps': cmd_steps(sys.argv[2:])
    elif c == 'values': cmd_values(sys.argv[2:])
    elif c == 'rpm': cmd_rpm(sys.argv[2:])
    else: print(__doc__); sys.exit(1)
