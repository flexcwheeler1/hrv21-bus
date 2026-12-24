#!/usr/bin/env python3
"""Testet den echten C++-Code der ESPHome-Komponente am Rechner (Aufruf: python3 -I tests/test_cpp_component.py).

Kompiliert hrv21_bus.cpp gegen einen kleinen ESPHome-Ersatz (tests/cpp_stub) und spielt Mitschnitte ein.
Braucht einen C++-Compiler (c++; auf dem Mac: xcode-select --install). Ersetzt keinen Test auf dem ESP."""
import collections, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import hrv_decode as h  # noqa: E402

CAP = os.path.join(ROOT, 'captures')
STUB = os.path.join(ROOT, 'tests', 'cpp_stub')
COMP = os.path.join(ROOT, 'esphome', 'components', 'hrv21_bus')
CXX = shutil.which('c++') or shutil.which('g++') or shutil.which('clang++')


def frame_lines(frames):
    return ''.join('F %d %d %d\n' % (t * 1e6, a, int(d, 2)) for t, a, d in frames)


def edge_lines(path):
    """Echte Flanken eines .sr-Mitschnitts, damit auch der Bit-Decoder der Komponente getestet wird."""
    sr, data = h.load_sr(path)
    ev = []
    for ch in (0, 1):
        for m in re.finditer(rb'\x00+|\x01+', h.channel(data, ch)):
            if m.start():
                ev.append((m.start(), ch, m.group()[0]))
    return ''.join('E %d %d %d\n' % (s / sr * 1e6, ch, lv) for s, ch, lv in sorted(ev))


def squeeze_pauses(text, units=3, keep=10):
    """Verkuerzt die Pausen zwischen Frames auf `units` U; jede `keep`-te bleibt, zum Synchronisieren."""
    u = h.UNIT_S * 1e6
    out, shift, fall, n = [], 0.0, None, 0
    for line in text.splitlines():
        _, t, pin, lv = line.split()
        t, pin, lv = int(t), int(pin), int(lv)
        if pin == 0:
            if lv and fall is not None and t - fall > 4.5 * u:
                n += 1
                if n % keep:
                    shift += t - fall - units * u
            fall = None if lv else t
        out.append((t - shift, pin, lv))
    return ''.join('E %d %d %d\n' % e for e in out)


@unittest.skipUnless(CXX, 'kein C++-Compiler gefunden')
class Component(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = os.path.join(cls.tmp.name, 'replay')
        subprocess.run([CXX, '-std=c++17', '-I', STUB, '-I', COMP, os.path.join(STUB, 'replay.cpp'),
                        os.path.join(COMP, 'hrv21_bus.cpp'), '-o', cls.exe], check=True)
        ses = h.load_session(os.path.join(CAP, 'session_20261221_2150.jsonl'))
        cls.ses = cls.replay(frame_lines(ses['frames']))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def replay(cls, text):
        out = subprocess.run([cls.exe], input=text, capture_output=True, text=True, check=True).stdout
        res = collections.defaultdict(list)
        for line in out.splitlines():
            name, t, v = line.split('\t')
            res[name].append(v if name == 'diag' else float(v))
        return res

    def diag(self, res):
        return dict(kv.split('=') for kv in res['diag'][-1].split())

    def test_temperatures_without_read_errors(self):
        self.assertEqual(self.ses['exhaust_temp'], [18])
        self.assertEqual(self.ses['supply_temp'], [9, 10])

    def test_stage_and_setpoint(self):
        self.assertEqual(self.ses['setpoint'], [19, 20, 19])
        self.assertEqual((self.ses['stage'][0], self.ses['stage'][-1]), (1, 1))
        self.assertIn(2, self.ses['stage'])

    def test_off_and_auto_mode(self):
        # Sitzung 22.12.: Manuell 1, Auto (Stufe 2), Manuell 1, aus, an. 0xB9 bleibt bei "aus" auf Stufe 1.
        ses = h.load_session(os.path.join(CAP, 'session_20261222_2048.jsonl'))
        res = self.replay(frame_lines(ses['frames']))
        self.assertEqual(res['stage'], [1, 2, 1, 0, 1])
        self.assertEqual(res['auto'], [0, 1, 0])

    def test_implausible_power_is_dropped(self):
        # 0xA0 = 161 kam am 22.12. mehrfach bis HA durch (41 kW): zwei Fehler in drei Zyklen schlagen den Median
        d9 = lambda v: format(0x100 | (255 - v), '09b')
        fr, t = [], 1.0
        for hi in (0, 0, 0, 161, 161, 161, 0, 0, 1):
            fr += [(t, 0xA2, d9(163)), (t + 0.08, 0xA0, d9(hi))]
            t += 2
        self.assertEqual(self.replay(frame_lines(fr))['airflow_raw'], [163])

    def test_supply_air_temp(self):
        self.assertTrue(self.ses['supply_air_temp'])
        self.assertTrue(all(15 <= v <= 19 for v in self.ses['supply_air_temp']))

    def test_rpm_reference(self):
        # Sitzung 21.12. (Stufe 1 und 2): Bezugswerte aus P14, A9:AB = Zuluft, AD:AF = Abluft
        self.assertEqual(self.ses['supply_rpm_ref'][0], 1361)
        self.assertEqual(self.ses['exhaust_rpm_ref'][0], 1453)
        self.assertIn(1456, self.ses['supply_rpm_ref'])
        self.assertIn(1455, self.ses['exhaust_rpm_ref'])

    def test_filter_warning_follows_bc(self):
        # Sitzung 22.12.: Meldung da, verschwindet bei Auto und beim Ausschalten, kommt wieder
        ses = h.load_session(os.path.join(CAP, 'session_20261222_2048.jsonl'))
        res = self.replay(frame_lines(ses['frames']))
        self.assertEqual(res['filter'][0], 1)
        self.assertIn(0, res['filter'])

    def test_rpm_range(self):
        self.assertTrue(all(800 < v < 2500 for v in self.ses['supply_rpm'] + self.ses['exhaust_rpm']))
        self.assertTrue(1550 < self.ses['supply_rpm'][-1] < 1620)

    def test_diagnostics(self):
        d = self.diag(self.ses)
        self.assertEqual(d['bit8'], '6')
        self.assertEqual(d['unknown_addr'], '3')        # nur 0xBF, 0xBC gilt jetzt als bekannt
        self.assertEqual(d['b6gap'], '43s')
        self.assertGreater(int(d['short']), 50)
        self.assertGreater(int(d['full']), 200)
        self.assertLess(len(self.ses['diag'][-1]), 240)

    def test_bit_slip_is_dropped(self):
        ok, slip = '111101111', '011110111'             # 0xA8: 495 richtig, 247 verrutscht
        fr = [(i * 2.0, 0xA8, d) for i, d in enumerate([ok, ok, slip, slip, ok], 1)]
        self.assertEqual(self.replay(frame_lines(fr))['raw_A8'], [495])

    def test_real_edges_match_python_decoder(self):
        res = self.replay(edge_lines(os.path.join(CAP, '04_stufe1_konstant_22s.sr')))
        self.assertEqual(res['stage'], [1])
        self.assertEqual(res['setpoint'], [19])
        self.assertEqual(res['exhaust_temp'], [18])
        self.assertTrue(all(1960 < v < 2000 for v in res['exhaust_rpm']) and res['exhaust_rpm'])
        self.assertGreater(int(self.diag(res)['ok']), 240)

    def test_frames_with_short_pauses(self):
        edges = edge_lines(os.path.join(CAP, '04_stufe1_konstant_22s.sr'))
        normal, dense = self.diag(self.replay(edges)), self.diag(self.replay(squeeze_pauses(edges)))
        self.assertEqual(normal['invalid'], '0')
        self.assertGreaterEqual(int(dense['ok']), int(normal['ok']) - 10)     # bis zur ersten langen Pause
        self.assertEqual(dense['invalid'], '0')
        self.assertGreaterEqual(int(dense['full']), int(normal['full']) - 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
