# SPDX-License-Identifier: GPL-2.0-only
"""Run the ten-second GPU comparison against synthetic driver counters."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/pad-gpu'
FIRST = 'busy_us 3500000 low_busy_us 400 submits 123 bursts 3 low_submits 4 ms_at_mhz 0:300 342:2000 967:900 1100:600'
LAST = 'busy_us 6063000 low_busy_us 500 submits 750 bursts 7 low_submits 6 ms_at_mhz 0:1300 342:3000 967:5900 1100:3600'


def histogram(name, a, b, c, d, e, longest=0):
    return (f"{name}: {a} under 50 us, {b} under 200, {c} under 1000, {d} under 5000, "
            f"{e} longer; longest since the last look {longest} us\n")


def rings(*counts):
    return ("wired 2 MiB\nclocks: paired 12 times\nsurfaces' pages: PRIVATE\n"
            + histogram("ring switches", *counts) +
            "submissions: PRIVATE\nPRIVATE[123] 4 MiB, jobs 4 unfinished 0\n")


class GpuSample(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.command('uname', 'echo Darwin')
        self.command('sysctl', '''[ "$*" = "-n machdep.sm8750_gpu_busy" ] || exit 1
echo read >> calls
echo PRIVATE >&2
if [ -e waited ]; then cat last; else cat first; fi''')
        self.command('sleep', '''echo wait "$*" >> calls
case "$*" in
    5) [ ! -e waited ] ;;
    10) [ ! -e waited ] && touch waited ;;
    *) exit 1 ;;
esac''')

    def command(self, name, body):
        path = self.root / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o755)

    def sample(self, last=LAST, first=FIRST, code=0, args=()):
        (self.root / 'calls').unlink(missing_ok=True)
        (self.root / 'waited').unlink(missing_ok=True)
        (self.root / 'first').write_text(first)
        (self.root / 'last').write_text(last)
        run = subprocess.run([SCRIPT, *args], cwd=self.root, text=True, capture_output=True,
                             env={'PATH': f'{self.root}:/usr/bin:/bin'})
        self.assertEqual(run.returncode, code, run.stderr + run.stdout)
        self.assertNotIn('PRIVATE', run.stdout + run.stderr)
        if code:
            self.assertEqual(run.stdout, '')
        lines = run.stdout.splitlines()
        values = dict(line.split('=') for line in lines)
        self.assertEqual(len(lines), len(values), 'duplicate metric name')
        return values

    def compare(self, *samples, code=0):
        files = []
        for i, fields in enumerate(samples):
            path = self.root / f'PRIVATE_{i}'
            path.write_text(''.join(f'{k}={v}\n' for k, v in fields.items()))
            files.append(path)
        result = subprocess.run([sys.executable, SCRIPT.with_name('gpu-compare.py'), *files],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn('PRIVATE', result.stdout + result.stderr)
        if code:
            self.assertEqual(result.stdout, '')
        else:
            return json.loads(result.stdout)

    def test_compare_motion_uses_accounted_time_and_reports_baseline_drift(self):
        # Synthetic rates from #1170, with a separate, deliberately different recovery interval.
        def window(ms, busy, submits):
            return self.sample(FIRST.replace('3500000', str(3500000 + busy))
                               .replace('123', str(123 + submits)).replace('342:2000', f'342:{2000 + ms}'))
        result = self.compare(window(10000, 3770000, 2302), window(50000, 910000, 541),
                              window(5000, 1800000, 1100))
        self.assertAlmostEqual(result['a1']['busy_pct'], 37.70)
        self.assertAlmostEqual(result['b']['busy_pct'], 1.82)
        self.assertAlmostEqual(result['b']['submits_per_s'], 10.82)
        self.assertAlmostEqual(result['a2']['submits_per_s'], 220)
        self.assertAlmostEqual(result['b_vs_a1_pct']['submits_per_s'], -95.30, places=2)
        self.assertAlmostEqual(result['b_vs_a1_pct']['busy_us_per_submit'], 2.71, places=1)
        self.assertAlmostEqual(result['a2_vs_a1_pct']['busy_pct'], -4.51, places=2)
        self.assertIsNone(result['a2_vs_a1_pct']['bursts_per_s'])

    def test_compare_touch_floor_separates_higher_votes_and_sleep(self):
        first = FIRST.replace('967:900', '734:0 967:900')

        def window(sleep, low, floor, high):
            return self.sample(first=first, last=first.split('ms_at_mhz')[0] +
                               f'ms_at_mhz 0:{300 + sleep} 342:{2000 + low} 734:{floor} 967:{900 + high} 1100:600')

        result = self.compare(window(2000, 1000, 6000, 1000), window(1000, 500, 1000, 2500),
                              window(10000, 0, 0, 0))
        self.assertEqual(result['a1']['vote_734_mhz_pct'], 60)
        self.assertEqual(result['a1']['vote_734_awake_pct'], 75)
        self.assertEqual(result['b']['vote_734_mhz_pct'], 20)
        self.assertEqual(result['b']['vote_734_awake_pct'], 25)
        self.assertEqual(result['b']['vote_ge_734_mhz_pct'], 70)
        self.assertEqual(result['b_vs_a1_pct']['vote_ge_734_mhz_pct'], 0)
        self.assertAlmostEqual(result['b_vs_a1_pct']['vote_734_mhz_pct'], -200 / 3)
        self.assertEqual(result['a2']['vote_734_mhz_pct'], 0)
        self.assertIsNone(result['a2']['vote_734_awake_pct'])
        self.assertIsNone(result['a2_vs_a1_pct']['vote_734_awake_pct'])

    def test_compare_missing_touch_floor_is_not_zero_residence(self):
        data = self.sample()
        result = self.compare(data, data, data)
        self.assertIsNone(result['a1']['vote_734_mhz_pct'])
        self.assertIsNone(result['a1']['vote_734_awake_pct'])
        self.assertIsNone(result['b_vs_a1_pct']['vote_734_mhz_pct'])
        self.assertEqual(result['b']['vote_ge_734_mhz_pct'], 80)

    def test_compare_unrounded_busy_and_no_submissions(self):
        tiny = self.sample(FIRST.replace('3500000', '3500001').replace('342:2000', '342:12000'))
        self.assertEqual(tiny['gpu_busy_pct'], '0.00')
        idle = self.sample(FIRST.replace('0:300', '0:10300'))
        result = self.compare(tiny, idle, self.sample())
        self.assertEqual(result['a1']['busy_pct'], 0.00001)
        self.assertIsNone(result['a1']['busy_us_per_submit'])
        self.assertEqual(result['b_vs_a1_pct']['busy_pct'], -100)
        self.assertIsNone(result['a2_vs_a1_pct']['submits_per_s'])
        self.assertIsNone(result['a2_vs_a1_pct']['busy_us_per_submit'])

    def test_compare_rejects_partial_duplicate_or_incompatible_reports(self):
        data = self.sample()
        other = data.copy()
        other['gpu_vote_900_mhz_ms'] = other.pop('gpu_vote_967_mhz_ms')
        for invalid in (other, {k: v for k, v in data.items() if k != 'gpu_busy_us'},
                        dict(data, gpu_awake_ms=9999), dict(data, gpu_submits=2**32),
                        dict(data, gpu_accounted_ms=0), dict(data, gpu_busy_us=10000001),
                        dict(data, gpu_busy_us='3\ngpu_busy_us=2'), dict(data, gpu_submits='PRIVATE')):
            with self.subTest(invalid=invalid):
                self.compare(data, invalid, data, code=2)
        path = self.root / 'PRIVATE_0'
        run = subprocess.run([sys.executable, SCRIPT.with_name('gpu-compare.py'), path, path, path],
                             text=True, capture_output=True)
        self.assertEqual((run.returncode, run.stdout), (2, ''))
        self.assertNotIn('PRIVATE', run.stderr)

    def test_interval_separates_busy_time_sleep_and_votes(self):
        self.assertEqual(self.sample(), dict(
            gpu_accounted_ms='10000', gpu_busy_us='2563000', gpu_busy_pct='25.63', gpu_asleep_pct='10.00',
            gpu_awake_ms='9000', gpu_awake_busy_pct='28.48',
            gpu_low_busy_us='100', gpu_low_submits='2',
            gpu_bursts='4', gpu_busy_us_per_submit='4087.72',
            gpu_submits='627', gpu_submits_per_s='62.70', gpu_vote_ge_967_mhz_pct='80.00',
            gpu_awake_vote_mhz='941.89', gpu_vote_342_mhz_ms='1000',
            gpu_vote_967_mhz_ms='5000', gpu_vote_1100_mhz_ms='3000'))

    def test_video_busy_time_is_independent_of_submission_rate(self):
        # Synthetic 10 s intervals inspired by TurnipMetal #56, not device samples.
        for rate, busy, pct, per_submit in ((271, 8050000, '80.50', '2970.48'),
                                            (279, 2680000, '26.80', '960.57')):
            with self.subTest(rate=rate):
                last = LAST.replace('6063000', str(3500000 + busy)).replace('750', str(123 + 10 * rate))
                got = self.sample(last)
                self.assertEqual(got['gpu_submits_per_s'], f'{rate}.00')
                self.assertEqual(got['gpu_busy_us'], str(busy))
                self.assertEqual(got['gpu_busy_pct'], pct)
                self.assertEqual(got['gpu_busy_us_per_submit'], per_submit)

    def test_busy_time_survives_rounding_with_no_new_submits(self):
        last = FIRST.replace('3500000', '3500001').replace('342:2000', '342:12000')
        got = self.sample(last)
        self.assertEqual(got['gpu_busy_us'], '1')
        self.assertEqual(got['gpu_busy_pct'], '0.00')
        self.assertEqual(got['gpu_busy_us_per_submit'], 'unknown')

    def test_bin1_preserves_two_independent_1050_mhz_levels(self):
        # ErhaiGpuInputs.h bin 1 has two different GMU indices at the same frequency.
        levels = (0, 160, 222, 342, 389, 443, 525, 607, 660, 734, 832, 900, 967, 1050, 1050)
        prefix = FIRST.split('ms_at_mhz')[0] + 'ms_at_mhz '
        def report(counts):
            return prefix + ' '.join(f'{mhz}:{ms}' for mhz, ms in zip(levels, counts))
        first = report([0]*13 + [200, 900])
        last = report([0]*12 + [1000, 4200, 5900])
        got = self.sample(last, first)
        self.assertEqual(got['gpu_vote_1050_mhz_ms'], '9000')
        self.assertEqual(got['gpu_accounted_ms'], '10000')
        self.assertEqual(got['gpu_awake_vote_mhz'], '1041.70')
        self.assertEqual(got['gpu_vote_ge_967_mhz_pct'], '100.00')
        # The combined total grows even though one individual counter reset.
        self.sample(report([0]*13 + [199, 10900]), first, code=2)

    def test_rates_follow_accounted_time_not_sleep_command(self):
        got = self.sample(FIRST.replace('123 bursts', '133 bursts').replace('342:2000', '342:4000'))
        self.assertEqual(got['gpu_submits_per_s'], '5.00')
        self.assertEqual(got['gpu_vote_ge_967_mhz_pct'], '0.00')

    def test_zero_or_descending_active_frequencies_are_rejected(self):
        for bad in ('0:', '160:'):
            self.sample(LAST.replace('967:', bad), FIRST.replace('967:', bad), code=2)

    def test_idle_waits_before_both_samples_without_polling(self):
        standard = self.sample()
        self.assertEqual((self.root / 'calls').read_text().splitlines(), ['read', 'wait 10', 'read'])
        self.assertEqual(self.sample(args=('--idle',)), standard)
        self.assertEqual((self.root / 'calls').read_text().splitlines(), ['wait 5', 'read', 'wait 10', 'read'])
        self.command('uname', 'echo Linux')
        self.sample(args=('--idle',), code=2)
        self.assertFalse((self.root / 'calls').exists())

    def test_all_asleep_has_no_active_average(self):
        got = self.sample(FIRST.replace('0:300 ', '0:10300 '))
        self.assertEqual(got['gpu_asleep_pct'], '100.00')
        self.assertEqual(got['gpu_awake_ms'], '0')
        self.assertEqual(got['gpu_awake_busy_pct'], 'unknown')
        self.assertEqual(got['gpu_awake_vote_mhz'], 'unknown')
        self.assertEqual(got['gpu_busy_pct'], '0.00')
        self.assertEqual(got['gpu_bursts'], '0')
        self.assertEqual(got['gpu_busy_us_per_submit'], 'unknown')

    def test_awake_busy_respects_independent_counter_windows(self):
        last = FIRST.replace('342:2000', '342:2001').replace('0:300 ', '0:10300 ')
        for busy, expected in ((0, '0.00'), (1000, '100.00'), (1001, 'unknown')):
            with self.subTest(busy=busy):
                got = self.sample(last.replace('3500000', str(3500000 + busy)), args=('--idle',))
                self.assertEqual(got['gpu_awake_ms'], '1')
                self.assertEqual(got['gpu_awake_busy_pct'], expected)

    def test_submit_counters_are_unsigned_32_bit(self):
        for field in ('submits 750', 'bursts 7', 'low_submits 6'):
            self.sample(LAST.replace(field, field.split()[0] + ' 4294967296'), code=2)
        self.assertEqual(self.sample(LAST.replace('750', '4294967295'))['gpu_submits'], '4294967172')

    def test_reset_missing_level_changed_table_and_bad_data(self):
        for last in (FIRST, 'none', LAST.replace('750', '0'), LAST.replace('bursts 7', 'bursts 2'), LAST.replace('3600', '1'),
                     LAST.replace('967:', '960:'), LAST.replace('967:', '342:'),
                     LAST.replace('6063000', '16063000'), LAST.rsplit(' ', 1)[0],
                     LAST.replace('low_submits', 'PRIVATE'), LAST + '\nPRIVATE',
                     LAST.replace('5900', 'PRIVATE'), LAST.replace('5900', '-1')):
            with self.subTest(last=last):
                self.sample(last, code=2)

    def test_no_sample_or_wrong_platform_never_waits(self):
        self.sample(first='none', code=2)
        self.assertFalse((self.root / 'waited').exists())
        self.sample(args=('--write',), code=2)
        self.command('uname', 'echo Linux')
        self.sample(code=2)
        self.assertFalse((self.root / 'waited').exists())

    def ring_sample(self, first, last, code=0, option='--rings'):
        self.command('sysctl', '''[ "$*" = "-n machdep.sm8750_gpu_memory" ] || exit 1
echo read >> calls
echo PRIVATE >&2
if [ -e waited ]; then cat last; else cat first; fi''')
        return self.sample(last, first, code, (option,))

    @staticmethod
    def memory(wired, surfaces, counts):
        return (f'wired {wired} MiB of 4096, surfaces {surfaces} wired 2 12 MiB, tables 4095 KiB, '
                'writes to unbound pages: none yet, faults 0\n' +
                histogram("surfaces' pages", *counts) + histogram("ring switches", 1, 1, 1, 1, 1) +
                "PRIVATE[123] 4 MiB, jobs 4 unfinished 0\n")

    def test_memory_gauges_can_shrink_while_page_requests_grow(self):
        a = self.memory(512, 27, (10, 20, 30, 40, 50))
        b = self.memory(256, 24, (11, 22, 33, 44, 55)).replace('none yet', 'a fault each')
        got = self.ring_sample(a, b, option='--memory')
        expected = dict(gpu_surface_page_requests='15', gpu_surface_page_lt_50_us='1',
                        gpu_surface_page_50_199_us='2', gpu_surface_page_200_999_us='3',
                        gpu_surface_page_1000_4999_us='4', gpu_surface_page_ge_5000_us='5')
        for field, start, end in [('wired_mib', 512, 256), ('budget_mib', 4096, 4096),
                                  ('surfaces', 27, 24), ('wired_surfaces', 2, 2),
                                  ('surface_mib', 12, 12), ('tables_kib', 4095, 4095)]:
            expected[f'gpu_{field}_start'] = str(start)
            expected[f'gpu_{field}_end'] = str(end)
        self.assertEqual(got, expected)
        self.assertEqual((self.root / 'calls').read_text().splitlines(), ['read', 'wait 10', 'read'])

    def test_memory_discards_lost_truncated_and_reset_reports(self):
        a = self.memory(512, 27, (10, 20, 30, 40, 50))
        for bad in (a + a, a.splitlines()[0], a.replace('faults 0', 'faults 0, LOST'),
                    a.replace('4096,', '8192,'), a.replace('512 MiB', '11 MiB'),
                    a.replace('27 wired', '1 wired'), a.replace('4095 KiB', 'PRIVATE KiB'),
                    a.replace('20 under', '19 under'), a.replace('50 longer', '4294967296 longer'),
                    a.replace('surfaces', 'PRIVATE'), a.replace('512 MiB', '4097 MiB')):
            with self.subTest(bad=bad):
                self.ring_sample(a, bad, 2, '--memory')

    def test_ring_bins_are_disjoint_and_longest_resets_on_read(self):
        first = rings(11, 22, 33, 44, 55, 20000)
        result = self.ring_sample(first, rings(12, 2222, 533, 294, 104, 6000))
        self.assertEqual(result, dict(gpu_ring_switches='3000', gpu_ring_lt_50_us='1',
                                      gpu_ring_50_199_us='2200', gpu_ring_200_999_us='500',
                                      gpu_ring_1000_4999_us='250', gpu_ring_ge_5000_us='49'))
        self.assertEqual((self.root / 'calls').read_text().splitlines(), ['read', 'wait 10', 'read'])
        self.assertEqual(set(self.ring_sample(first, first).values()), {'0'})

    def test_ring_reset_wrap_or_ambiguous_report_discards_whole_interval(self):
        first = rings(1, 2, 3, 4, 5)
        for bad in ('none', first+first, first.replace('under 200,', 'under 201,'),
                    first.split(' longer')[0], rings(100, 2, 3, 4, 4), rings(1, -2, 3, 4, 5),
                    rings(1, 2, 3, 4, 2**32), rings(1, 2, 3, 'PRIVATE', 5)):
            with self.subTest(bad=bad):
                self.ring_sample(first, bad, code=2)
        self.ring_sample('none', first, code=2)
        self.assertFalse((self.root / 'waited').exists())
        self.ring_sample(rings(2**32-1, 0, 0, 0, 0), rings(0, 1, 2, 3, 4), code=2)

    def test_ring_read_failure_does_not_publish_partial_data(self):
        self.command('sysctl', 'cat first; echo PRIVATE >&2; [ ! -e waited ]')
        self.sample(first=rings(1, 2, 3, 4, 5), args=('--rings',), code=2)
        self.assertTrue((self.root / 'waited').exists())
        self.sample(args=('--idle', '--rings'), code=2)
        self.assertFalse((self.root / 'calls').exists())


if __name__ == '__main__':
    unittest.main()
