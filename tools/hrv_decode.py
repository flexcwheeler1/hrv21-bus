#!/usr/bin/env python3
"""Decoder fuer den Bedienteil-Bus der Buderus Logavent HRV21 (reverse engineered).

Liest sigrok-Sessions (.sr, 8 Kanaele, D0 = Takt/Master, D1 = Daten) direkt,
ohne sigrok oder numpy. Nur Python 3.8+.

  hrv_decode.py table  DATEI   Werte pro Adresse (haeufigste 3 Werte)
  hrv_decode.py stage  DATEI   Lueftungsstufe aus 0xBD/0xB9 ableiten, mit Zeitverlauf
  hrv_decode.py info   DATEI   Stufe, Sollwert (0xB7) und Rohwert 0xBA (Abluft? Kandidat)
  hrv_decode.py frames DATEI   alle Frames: Zeit, Adresse, Daten
  hrv_decode.py diff A B       Adressen mit unterschiedlichen Werten (Mehrheitswert)

Protokoll siehe ../PROTOKOLL.md. Bitzeit-Einheit U = 0,7075 ms.
"""
import re, sys, zipfile
from collections import Counter, defaultdict

UNIT_S = 0.0007075          # 1 Einheit in Sekunden (1413 Hz)
NB = 19                     # Bits pro Frame: 8 Adresse + 11 Daten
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


def frames(path, off=SAMPLE_OFF):
    """Liste (t_sekunden, adresse_bits[8], daten_bits[11])."""
    sr, d = load_sr(path)
    U = UNIT_S * sr
    b0, b1 = channel(d, 0), channel(d, 1)
    runs = [(b0[m.start()], m.end() - m.start(), m.start())
            for m in re.finditer(rb'\x00+|\x01+', b0)]
    starts = [runs[k + 1][2] for k, (v, l, t) in enumerate(runs)
              if v == 0 and l >= 8 * U and k + 1 < len(runs)]
    out = []
    n = len(d)
    for s in starts:
        if s + U * (off + 4 * NB) >= n:
            break
        bits = ''.join(str(b1[int(s + U * (off + 4 * j))]) for j in range(NB))
        out.append((s / sr, bits[:8], bits[8:]))
    return out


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
    else: print(__doc__); sys.exit(1)
