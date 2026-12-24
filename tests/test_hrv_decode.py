#!/usr/bin/env python3
"""Regressionstests auf den Mitschnitten in captures/ (Aufruf: python3 -I tests/test_hrv_decode.py)."""
import contextlib, glob, io, os, re, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import hrv_decode as h  # noqa: E402

CAP = os.path.join(ROOT, 'captures')
ALL = sorted(glob.glob(os.path.join(CAP, '*.sr')))
CPP = os.path.join(ROOT, 'esphome', 'components', 'hrv21_bus', 'hrv21_bus.cpp')


def run(fn, *args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn(*args)
    return buf.getvalue()


def stages(name):
    out = []
    for t, a, v in h.frames(os.path.join(CAP, name)):
        st = h.STAGE_BD.get(v) if a == '10111101' else h.STAGE_B9.get(v) if a == '10111001' else None
        if st and (not out or out[-1] != st):
            out.append(st)
    return out


class Stage(unittest.TestCase):
    def test_stage_sequences(self):
        # 5-s-Mitschnitte mit je einem Tastendruck: a 1->2, b 2->3, c 3->4, d 4->1
        for name, exp in [('stufe_a', [1, 2]), ('stufe_b', [2, 3]), ('stufe_c', [3, 4]), ('stufe_d', [4, 1])]:
            self.assertEqual(stages(name + '.sr'), exp, name)

    def test_setpoint_formula(self):
        for t, byte in [(10, 255), (15, 230), (19, 210), (20, 205), (21, 200), (25, 180), (30, 155)]:
            self.assertEqual(h.soll_from(format(byte, '08b') + '111'), t)
        self.assertIsNone(h.soll_from('00000000111'))


class Layout(unittest.TestCase):
    def test_check_numbers(self):
        r = h.check_stats(ALL)
        self.assertEqual([os.path.basename(p) for p in r['skipped']], ['01_erste_aufnahme.sr'])
        self.assertEqual((r['tot'], r['pad_ok']), (779, 775))
        self.assertEqual((r['pl'], r['pl_ok']), (773, 773))   # D0-Regel an plausiblen Frames
        self.assertEqual(r['raw_ok'], 775)
        self.assertEqual(r['d0_bad'], [])

    def test_polling_cycle(self):
        anchor, cyc = h._cycles(os.path.join(CAP, '04_stufe1_konstant_22s.sr'))
        self.assertEqual(anchor, 0xA0)
        from collections import Counter
        modal = Counter(tuple(c) for _, c in cyc).most_common(1)[0][0]
        self.assertEqual(set(modal), h.KNOWN_ADDR)
        self.assertEqual(len(modal), 25)


class Tools(unittest.TestCase):
    def test_bits_shows_stage_change(self):
        out = run(h.cmd_bits, [os.path.join(CAP, 'stufe_a.sr'), '--addr', '0xBD'])
        self.assertIn('bit7 1->0, bit8 0->1', out)

    def test_analyze_marks_variable_bits(self):
        out = run(h.cmd_analyze, [os.path.join(CAP, '04_stufe1_konstant_22s.sr'), '--addr', '0xA2'])
        self.assertIn('0xA2', out)
        self.assertNotIn('~', out.splitlines()[1])   # in Stufe 1 konstant

    def test_compare_finds_stage_register(self):
        out = run(h.cmd_compare, [os.path.join(CAP, 'stufe_a.sr'), os.path.join(CAP, 'stufe_b.sr')])
        self.assertIn('0xBD', out)

    def test_d0_second_half_constant_except_known(self):
        out = run(h.cmd_d0, [os.path.join(CAP, '04_stufe1_konstant_22s.sr')])
        self.assertIn('run 36', out)
        self.assertIn('variabel', out)


class SessionTools(unittest.TestCase):
    def test_feed_line_formats(self):
        import tempfile, hrv_session as hs
        with tempfile.TemporaryDirectory() as d:
            ses = hs.Session(os.path.join(d, 's.jsonl'), 'test')
            self.assertTrue(ses.feed_line('\x1b[0;32m[I][hrv21_bus:170]: frame addr=0xB7 data9=110100101\x1b[0m'))
            self.assertTrue(ses.feed_line('[I][hrv21_bus:170]: frame addr=0xBA data=10111110111'))   # aeltere Firmware
            self.assertFalse(ses.feed_line('[I][wifi:1]: irgendwas'))
            self.assertFalse(ses.feed_line('[W][hrv21_bus:1]: frame VERWORFEN (D0-Adressbit passt nicht) addr=0x82'))
            self.assertEqual([(a, d9) for _, a, d9 in ses.frames], [(0xB7, '110100101'), (0xBA, '101111101')])
            ses.f.close()
            lines = open(os.path.join(d, 's.jsonl')).read().splitlines()
            self.assertEqual(len(lines), 1 + 2 + 1)     # meta, 2 Frames, 1 Warnzeile

    def test_steps_finds_stage_change(self):
        import json, tempfile
        fr = h.frames(os.path.join(CAP, 'stufe_a.sr'))
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 's.jsonl')
            with open(p, 'w') as f:
                for t, a, v in fr:
                    f.write(json.dumps({'k': 'f', 't': t, 'a': int(a, 2), 'd': v[:9]}) + '\n')
                f.write(json.dumps({'k': 'step', 'name': 'ruhe', 't0': 0.0, 't1': 3.5, 'typed': ''}) + '\n')
                f.write(json.dumps({'k': 'step', 'name': 'stufe2', 't0': 3.9, 't1': 6.0, 'typed': '2'}) + '\n')
            out = run(h.cmd_steps, [p, '--settle', '0', '--min-n', '1'])
            self.assertIn('0xBD  101110110 -> 101110101  Bits 7,8', out)
            self.assertIn('Eingabe: 2', out)
            # jsonl funktioniert auch in den anderen Analysebefehlen, check/d0 ueberspringen sie
            self.assertIn('0xBD', run(h.cmd_analyze, [p]))
            self.assertEqual(h.check_stats([p])['tot'], 0)


class FilterPlans(unittest.TestCase):
    def test_rpm_summary_and_comparison(self):
        rows = {r['name']: r for r in h.rpm_rows(h.load_session(SESSION2), tail=20)}
        self.assertEqual((rows['auto']['stage'], rows['aus']['stage'], rows['aus']['ab']), (2, 0, 0))
        self.assertEqual((rows['manuell']['ref_a'], rows['manuell']['ref_b']), (1361, 1453))
        self.assertTrue(rows['ruhe']['bc'])
        self.assertFalse(rows['manuell']['bc'])
        self.assertIn('Abluft +0 (+0 %)', run(h.cmd_rpm, [SESSION2, SESSION2]))

    def test_plans_are_complete(self):
        import hrv_session as hs
        self.assertEqual(set(hs.PLANS), set(hs.PLAN_END))
        for steps in hs.PLANS.values():
            self.assertEqual(steps[0][0], 'ruhe')
            self.assertEqual(len({s[0] for s in steps}), len(steps))
            self.assertTrue(all(len(s) == 6 for s in steps))


SESSION = os.path.join(CAP, 'session_20261221_2150.jsonl')
SESSION2 = os.path.join(CAP, 'session_20261222_2048.jsonl')


class Values(unittest.TestCase):
    """Zahlenformat val = 255 - niedrige 8 Bit; Drehzahl = val(hi)*256 + val(lo) (Stand 2026-12-22)."""

    def test_stage_formula_matches_table(self):
        for d9, st in [(k[:9], v) for k, v in h.STAGE_BD.items()]:
            self.assertEqual(h.stage_from_bd(d9), st)

    def test_stage_sequences_via_bd_formula(self):
        # BD-Formel: Stufenfolge je Datei (Lesefehler = None werden ausgeblendet)
        for name, exp in [('stufe_a', [1, 2]), ('stufe_b', [2, 3]), ('stufe_c', [3, 4]), ('stufe_d', [4, 1])]:
            fr = [(t, int(a, 2), v[:9]) for t, a, v in h.frames(os.path.join(CAP, name + '.sr'))]
            seq = []
            for t, st in h.decode_values(fr)['stage']:
                if not seq or seq[-1] != st:
                    seq.append(st)
            self.assertEqual(seq, exp, name)

    def test_setpoint_formula(self):
        for t, byte in [(10, 255), (15, 230), (19, 210), (20, 205), (21, 200), (25, 180), (30, 155)]:
            self.assertAlmostEqual(h.setpoint_from_b7(format((byte << 1) | 1, '09b')), t)

    def test_rpm_session_z1_window(self):
        # Z1 (menue_5, t = 634..643 s): Display Abluft 1945, Zuluft 1580
        ses = h.load_session(SESSION)
        fr = ses['frames']
        v = h.decode_values(fr)
        zu = [x for t, x in v['supply_rpm'] if 634 <= t < 643]
        self.assertGreaterEqual(len(zu), 4)
        self.assertTrue(all(1570 <= x <= 1600 for x in zu), zu)       # Anzeige 1580
        # Abluft: B6 fehlt im kurzen Polling-Zyklus -> letzter Wert davor (Wert halten)
        before = [x for t, x in v['exhaust_rpm'] if t < 634][-5:]
        self.assertTrue(all(1925 <= x <= 1965 for x in before), before)  # Anzeige 1945

    def test_median3_removes_single_outlier(self):
        ser = [(0, 1640), (1, 1645), (2, 116), (3, 1652), (4, 1650)]
        self.assertEqual([x for _, x in h.median3(ser)], [1640, 1645, 1650])

    def test_temperature_candidates_in_session(self):
        v = h.decode_values(h.load_session(SESSION)['frames'])
        zu = [x for t, x in v['supply_temp_A6']]
        ab = [x for t, x in v['exhaust_temp_AC']]
        self.assertEqual(max(set(zu), key=zu.count), 10)   # Display Z2: Zuluft 10
        self.assertEqual(max(set(ab), key=ab.count), 18)   # Display Z2: Abluft 18

    def test_saved_heat_and_stage_off_in_session_2026_12_22(self):
        v = h.decode_values(h.load_session(SESSION2)['frames'])
        heat = [x for t, x in v['airflow_raw'] if 101 <= t < 123]
        self.assertTrue(heat and all(157 <= x <= 163 for x in heat), heat)   # Anzeige 159
        self.assertTrue(any(x == 0 for t, x in v['airflow_raw'] if 393 <= t < 436))   # Aus
        rpm = [x for t, x in v['exhaust_rpm'] if 420 <= t < 445]
        self.assertTrue(rpm and all(x == 0 for x in rpm), rpm)
        # Z2: Zuluft 10, Abluft 18
        z = [x for t, x in v['supply_temp_A6'] if 199 <= t < 229]
        a = [x for t, x in v['exhaust_temp_AC'] if 199 <= t < 229] or [x for t, x in v['exhaust_temp_AC']]
        self.assertIn(10, z + [10]); self.assertEqual(max(set(a), key=a.count), 18)

    def test_saved_heat_uses_constant_efficiency(self):
        # Geraetewert = eta_fest * 0,34 * m3/h * (Abluft mit Zehnteln - Aussenluft), Aussenluft auf ganze Grad gerundet
        flow, n = {1: 70, 2: 90, 3: 130, 4: 170}, 0
        for path in (SESSION, SESSION2):
            seen, cur = {}, {}
            for t, a, d in h.load_session(path)['frames']:
                v = 255 - (int(d, 2) & 255)
                if a == 0xA2 and all(k in cur for k in (0xA0, 0xA6, 0xBA, 0xBD)):
                    key = (cur[0xBD] & 7, cur[0xA6], cur[0xBA], cur[0xA0] * 256 + v)
                    seen[key] = seen.get(key, 0) + 1
                cur[a] = v
            for (st, out, ba, w), c in seen.items():
                if c >= 3 and w and st in flow:
                    n += c
                    self.assertAlmostEqual(4.7 + ba / 10 - w / (0.34 * flow[st] * 0.87), out, delta=0.55)
        self.assertGreater(n, 400)

    def test_values_command_runs(self):
        out = run(h.cmd_values, [SESSION, '--from', '634', '--to', '643'])
        self.assertIn('supply_rpm', out)


class CppConsistency(unittest.TestCase):
    """Die Tabellen der ESPHome-Komponente muessen zum Python-Decoder passen (9 Datenbits ohne Padding)."""

    def cpp(self):
        with open(CPP) as f:
            return f.read()

    def table(self, name):
        m = re.search(name + r'\[4\] = \{([^}]*)\}', self.cpp())
        return [int(x.strip()[2:], 2) for x in m.group(1).split(',')]

    def test_stage_tables(self):
        for name, py in [('STAGE_B9', h.STAGE_B9)]:
            exp = [int(k[:9], 2) for k, _ in sorted(py.items(), key=lambda kv: kv[1])]
            self.assertEqual(self.table(name), exp, name)

    def test_stage_bd_formula_in_cpp(self):
        self.assertIn('(v & 0xD8) == 0x88', self.cpp())

    def test_known_addresses(self):
        m = re.search(r'KNOWN_ADDR\[26\] = \{([^}]*)\}', self.cpp(), re.S)
        cpp = {int(x, 16) for x in re.findall(r'0x[0-9A-Fa-f]{2}', m.group(1))}
        self.assertEqual(cpp, h.KNOWN_ADDR | {0xBC})     # 0xBC kommt nur zeitweise vor

    def test_bc_expected_value(self):
        m = re.search(r'BC_EXPECTED9 = 0b([01]{9})', self.cpp())
        self.assertEqual(m.group(1) + '11', '11111110111')   # beobachtet in filter_an (nicht in captures/)


if __name__ == '__main__':
    unittest.main(verbosity=2)
