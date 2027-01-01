# SPDX-License-Identifier: GPL-2.0-only
"""Only synthetic registry snapshots. Use Apple's plutil on a macOS runner."""
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/pad-thermal'


class Thermal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.command('uname', 'echo Darwin')
        self.command('ioreg', '''[ "$1 $2 $3 $5 $6" = "-a -r -c -d 1" ] || exit 1
cat "$4.plist"''')
        self.command('sysctl', '''[ "$*" = "-n machdep.sm8750_sleep" ] || exit 1
echo "on; state 3; suspends 22 (aborted 0), last 123 ms by usb, total 1234 ms; wakes: power-key 0 lid 1 usb 21 timer 0; PRIVATE"''')
        if sys.platform != 'darwin':
            plutil = self.root / 'plutil'
            plutil.write_text(f'#!{sys.executable} -S\n' + '''
import plistlib, sys
if sys.argv[1] == '-type':
    _, _, path, stdin = sys.argv
    assert stdin == '-'
    obj = plistlib.loads(sys.stdin.buffer.read())
    for key in path.split('.'):
        obj = obj[int(key) if isinstance(obj, list) else key]
    sys.exit(0)
_, extract, path, fmt, expect, kind, output, dest, stdin = sys.argv
assert (extract, fmt, expect, output, dest, stdin) == ('-extract', 'raw', '-expect', '-o', '-', '-')
obj = plistlib.loads(sys.stdin.buffer.read())
for key in path.split('.'):
    obj = obj[int(key) if isinstance(obj, list) else key]
if type(obj) is not {'bool': bool, 'integer': int}[kind]:
    sys.exit(1)
print(str(obj).lower())
''')
            plutil.chmod(0o755)

    def command(self, name, body):
        path = self.root / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o755)

    def service(self, name, fields):
        raw = plistlib.dumps([dict(fields, Serial='PRIVATE')])
        (self.root / (name + '.plist')).write_bytes(raw)

    def sample(self, *args, code=0):
        result = subprocess.run([SCRIPT, *args], cwd=self.root, text=True, capture_output=True,
                                env={'PATH': f'{self.root}:/usr/bin:/bin'})
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertNotIn('PRIVATE', result.stdout + result.stderr)
        return dict(line.split('=', 1) for line in result.stdout.splitlines())

    def test_cpu_groups_keep_paths_private_and_do_not_imply_throttling(self):
        self.service('Sm8750Thermal', {'thermal-state': 0, 'hottest-cpu-deci-c': 1050})
        self.command('ps', '''[ "$*" = "-A -ww -o pcpu= -o rss= -o comm=" ] || exit 1
echo PRIVATE >&2
cat <<'EOF'
  195.7 54288 /Applications/PRIVATE App/Contents/MacOS/ToDesk
  10.1 4496 ToDesk
  14.2 75632 /System/Library/PRIVATE/WindowServer
  0.0 0 kernel_task
  3.0 54288 ToDesk Helper
  5.0 256 /PRIVATE/NotToDesk
EOF''')
        got = self.sample('--cpu')
        self.assertEqual((got['todesk_processes'], got['todesk_cpu_pct']), ('2', '205.8'))
        self.assertEqual((got['windowserver_cpu_pct'], got['kernel_cpu_pct']), ('14.2', '0.0'))
        self.assertEqual((got['other_processes'], got['other_cpu_pct']), ('2', '8.0'))
        self.assertEqual((got['vtdecoder_processes'], got['vtdecoder_cpu_pct']), ('0', 'unknown'))
        self.assertEqual((got['cpu_c'], got['thermal_state']), ('105.00', '0'))
        self.assertEqual(got['mtlcompiler_max_rss_kib'], 'unknown')

    def test_cpu_other_max_separates_concentrated_and_distributed_load(self):
        self.service('Sm8750Thermal', {'hottest-cpu-deci-c': 570})
        for loads, peak in ((('80.0', '4.0'), '80.0'), (('42.0', '42.0'), '42.0')):
            with self.subTest(loads=loads):
                self.command('ps', f"""echo called >> ps_calls
echo '130.0 1943 WindowServer'
echo '{loads[0]} 4321 /PRIVATE App/Player'
echo '{loads[1]} 4321 /PRIVATE App/Player'""")
                got = self.sample('--cpu')
                self.assertEqual(got['other_cpu_pct'], '84.0')
                self.assertEqual(got['other_max_cpu_pct'], peak)
        self.assertEqual((self.root / 'ps_calls').read_text().splitlines(), ['called', 'called'])

    def test_cpu_other_max_distinguishes_missing_idle_and_multicore(self):
        self.service('Sm8750Thermal', {'hottest-cpu-deci-c': 570})
        for line, peak in (('32 120 loginwindow', 'unknown'), ('0 44 PRIVATE', '0.0'),
                           ('207.5 55 PRIVATE', '207.5')):
            with self.subTest(line=line):
                self.command('ps', f'echo "{line}"')
                self.assertEqual(self.sample('--cpu')['other_max_cpu_pct'], peak)

    def test_metal_compilers_and_loginwindow_are_separate_from_compositing(self):
        self.service('Sm8750Thermal', {'hottest-cpu-deci-c': 570})
        self.command('ps', '''echo called >> ps_calls
cat <<'EOF'
  2.1 100 /System/Library/PRIVATE/WindowServer
  92.5 2207740 /PRIVATE Compiler/Contents/MacOS/MTLCompilerService
  10.8 999999 MTLCompilerService
  98.8 19000 /PRIVATE/loginwindow
  0.0 9999999 MTLCompilerService Helper
  3.1 9999999 /PRIVATE/NotMTLCompilerService
EOF''')
        got = self.sample('--cpu')
        self.assertEqual((self.root / 'ps_calls').read_text().splitlines(), ['called'])
        self.assertEqual((got['mtlcompiler_processes'], got['mtlcompiler_cpu_pct']), ('2', '103.3'))
        self.assertEqual(got['mtlcompiler_max_rss_kib'], '2207740')
        self.assertEqual((got['loginwindow_processes'], got['loginwindow_cpu_pct']), ('1', '98.8'))
        self.assertEqual((got['windowserver_cpu_pct'], got['other_cpu_pct']), ('2.1', '3.1'))
        self.command('ps', 'echo "0.0 0 MTLCompilerService"')
        self.assertEqual(self.sample('--cpu')['mtlcompiler_max_rss_kib'], '0')

    def test_brightness_services_are_separate_from_compositor_and_other_load(self):
        self.service('Sm8750Thermal', {'thermal-state': 0, 'cpu0-temp-deci-c': 621})
        self.command('ps', '''echo called >> ps_calls
cat <<'EOF'
  17.3 1024 /usr/libexec/corebrightnessd
   5.1 1024 /PRIVATE/PerfPowerServices
   2.5 1024 PerfPowerServices
   8.2 1024 /System/Library/CoreServices/ControlCenter.app/Contents/MacOS/ControlCenter
   0.0 1024 logd
  13.1 1024 WindowServer
   0.7 1024 /PRIVATE/corebrightnessd Helper
   2.8 1024 /PRIVATE/NotControlCenter
EOF''')
        got = self.sample('--cpu')
        self.assertEqual((self.root / 'ps_calls').read_text().splitlines(), ['called'])
        self.assertEqual((got['corebrightnessd_cpu_pct'], got['controlcenter_cpu_pct']), ('17.3', '8.2'))
        self.assertEqual((got['perfpower_processes'], got['perfpower_cpu_pct']), ('2', '7.6'))
        self.assertEqual((got['logd_cpu_pct'], got['windowserver_cpu_pct']), ('0.0', '13.1'))
        self.assertEqual((got['other_cpu_pct'], got['other_max_cpu_pct']), ('3.5', '2.8'))
        self.command('ps', 'echo "1.0 100 WindowServer"')
        got = self.sample('--cpu')
        for name in ('corebrightnessd', 'perfpower', 'controlcenter', 'logd'):
            self.assertEqual((got[name + '_processes'], got[name + '_cpu_pct']), ('0', 'unknown'))

    def test_bad_rss_cannot_publish_partial_compiler_totals(self):
        self.service('Sm8750Thermal', {'hottest-cpu-deci-c': 570})
        for rss in ('?', '-1', '1.5', '9007199254740992', ''):
            with self.subTest(rss=rss):
                self.command('ps', f'echo "40 200 MTLCompilerService"; echo "0 {rss} PRIVATE"')
                got = self.sample('--cpu', code=2)
                self.assertEqual(got['cpu_c'], '57.00')
                self.assertFalse(any(k.endswith(('_cpu_pct', '_processes', '_rss_kib')) for k in got))

    def test_cpu_rejects_partial_samples_but_preserves_temperature(self):
        self.service('Sm8750Thermal', {'hottest-cpu-deci-c': 570})
        for script in ('exit 0', 'echo "32 123 ToDesk"; echo PRIVATE >&2; exit 1',
                       'echo "4.5 88 WindowServer"; echo "n/a PRIVATE"', 'echo "801 122 ToDesk"'):
            with self.subTest(script=script):
                self.command('ps', script)
                got = self.sample('--cpu', code=2)
                self.assertEqual(got['cpu_c'], '57.00')
                self.assertFalse(any(key.endswith(('_processes', '_cpu_pct')) for key in got))

    def test_cpu_mode_preserves_critical_trip_exit(self):
        self.service('Sm8750Thermal', {'thermal-state': 3, 'hottest-cpu-deci-c': 1250})
        self.command('ps', 'echo "39.1 100 /PRIVATE/VTDecoderXPCService"')
        got = self.sample('--cpu', code=2)
        self.assertEqual((got['vtdecoder_cpu_pct'], got['cpu_c']), ('39.1', 'unknown'))

    @unittest.skipUnless(sys.platform == 'darwin', 'native macOS ps format')
    def test_cpu_accepts_native_ps_without_printing_process_details(self):
        self.service('Sm8750Thermal', {'hottest-cpu-deci-c': 570})
        got = self.sample('--cpu')
        self.assertGreater(int(got['other_processes']), 0)

    def test_power_and_temperature_units_and_wake_counters(self):
        self.service('Sm8750Thermal', {
            'hottest-cpu-deci-c': 980, 'gpu-temp-deci-c': 802, 'skin-mC': 55000,
            'xo-mC': 42650, 'thermal-state': 0, 'low-power-mode': False,
            'cpu0-current-khz': 900000, 'cpu1-current-khz': 4320000,
            'cpu0-ceiling-khz': 2400000, 'cpu1-ceiling-khz': 4320000})
        self.service('Sm8750Policy', {'sm8750-policy-lpm': 0, 'sm8750-policy-gpu-khz': 0})
        self.service('AppleSmartBattery', {
            'Temperature': 3500, 'IsCharging': False, 'AppleRawExternalConnected': True,
            'ExternalConnected': False, 'BatteryData': {'Temperature': 1000},
            'PowerTelemetryData': {'SystemLoad': 18800, 'SystemPowerIn': 5000}})
        self.assertEqual(self.sample(), dict(
            cpu_c='98.00', gpu_c='80.20', skin_c='55.00', xo_c='42.65', thermal_state='0',
            thermal_warning_level='unknown',
            cpu0_c='unknown', cpu1_c='unknown', cpu_thermal_limit_pct='unknown',
            cpu0_cooling_state='unknown', cpu1_cooling_state='unknown',
            gpu_cooling_state='unknown', gpu_thermal_limit_mhz='unknown',
            thermal_lpm='0', cpu0_mhz='900.000', cpu1_mhz='4320.000',
            cpu0_ceiling_mhz='2400.000', cpu1_ceiling_mhz='4320.000', policy_lpm='0',
            gpu_policy_limit_mhz='0.000', battery_c='35.00', system_w='18.800',
            external='1', charging='0', suspends='22', usb_wakes='21', sleep_aborted='0',
            sleep_cancelled='unknown', sleep_total_ms='1234', lpm_agreement='off'))

    def test_thermal_warning_is_read_independently_of_pressure_and_limit(self):
        for state, warning in ((0, 0), (1, 5), (2, 5), (2, 0), (3, 10), (3, 0)):
            with self.subTest(state=state, warning=warning):
                self.service('Sm8750Thermal', {'thermal-state': state, 'thermal-warning-level': warning,
                                               'cpu-speed-limit': 71, 'cpu0-temp-deci-c': 850})
                got = self.sample(code=2 if state == 3 else 0)
                self.assertEqual(got['thermal_warning_level'], str(warning))
                self.assertEqual(got['thermal_state'], str(state))
                self.assertEqual(got['cpu_thermal_limit_pct'], '71')
                self.assertEqual(got['cpu0_c'], 'unknown' if state == 3 else '85.00')

    def test_thermal_warning_rejects_invalid_or_missing_property(self):
        for value in (None, True, 'PRIVATE', -1, 2**32):
            data = {'thermal-state': 1, 'skin-mC': 32000}
            if value is not None:
                data['thermal-warning-level'] = value
            self.service('Sm8750Thermal', data)
            self.assertEqual(self.sample()['thermal_warning_level'], 'unknown')

    def test_hot_readings_do_not_determine_throttling(self):
        # Same temperatures as #1022, synthetic controls. XO and hysteresis can
        # affect cooling independently of the instantaneous peak temperatures.
        fields = {'hottest-cpu-deci-c': 1060, 'cpu0-temp-deci-c': 950,
                  'cpu1-temp-deci-c': 1060, 'gpu-temp-deci-c': 1040, 'skin-mC': 70000,
                  'thermal-state': 0, 'cpu-speed-limit': 100, 'cpu0-cooling-state': 0,
                  'cpu1-cooling-state': 0, 'gpu-cooling-state': 0, 'gpu-ceiling-khz': 0}
        self.service('Sm8750Policy', {'sm8750-policy-gpu-khz': 342000})
        self.service('AppleSmartBattery', {'Temperature': 4600, 'PowerTelemetryData': {'SystemLoad': 18000}})
        self.service('Sm8750Thermal', fields)
        got = self.sample()
        self.assertEqual([got[k] for k in ('cpu0_c', 'cpu1_c', 'cpu_c', 'gpu_c', 'skin_c', 'battery_c', 'system_w')],
                         ['95.00', '106.00', '106.00', '104.00', '70.00', '46.00', '18.000'])
        self.assertEqual((got['gpu_thermal_limit_mhz'], got['gpu_policy_limit_mhz']), ('0.000', '342.000'))
        self.assertEqual((got['cpu_thermal_limit_pct'], got['gpu_cooling_state']), ('100', '0'))
        fields.update({'thermal-state': 1, 'cpu-speed-limit': 83, 'cpu1-cooling-state': 2,
                       'gpu-cooling-state': 5, 'gpu-ceiling-khz': 734000})
        self.service('Sm8750Thermal', fields)
        got = self.sample()
        self.assertEqual((got['cpu0_cooling_state'], got['cpu1_cooling_state'], got['gpu_cooling_state']),
                         ('0', '2', '5'))
        self.assertEqual((got['cpu_thermal_limit_pct'], got['gpu_thermal_limit_mhz'], got['gpu_policy_limit_mhz']),
                         ('83', '734.000', '342.000'))

    def test_critical_trip_is_not_a_measured_cpu_peak(self):
        self.service('Sm8750Thermal', {'thermal-state': 3, 'hottest-cpu-deci-c': 1250, 'cpu-speed-limit': 11,
                                      'gpu-temp-deci-c': 780, 'skin-mC': 41000, 'xo-mC': 40000,
                                      'cpu1-temp-deci-c': 850, 'cpu1-current-khz': 900000,
                                      'gpu-ceiling-khz': 0, 'gpu-cooling-state': 0, 'cpu0-cooling-state': 0})
        self.service('AppleSmartBattery', {'Temperature': 3900})
        got = self.sample(code=2)
        self.assertEqual((got['thermal_state'], got['cpu_thermal_limit_pct'], got['battery_c']), ('3', '11', '39.00'))
        for key in ('cpu_c', 'gpu_c', 'skin_c', 'xo_c', 'cpu1_c', 'cpu1_mhz',
                    'gpu_thermal_limit_mhz', 'gpu_cooling_state', 'cpu0_cooling_state'):
            self.assertEqual(got[key], 'unknown')

    def test_invalid_cooling_data_is_not_an_inactive_limit(self):
        self.service('Sm8750Thermal', {'cpu0-temp-deci-c': 2**32-15, 'thermal-state': 4,
                                      'gpu-ceiling-khz': -1, 'cpu-speed-limit': 101,
                                      'gpu-cooling-state': 2**32, 'cpu1-cooling-state': 'PRIVATE'})
        got = self.sample()
        self.assertEqual(got['cpu0_c'], '-1.50')
        for key in ('thermal_state', 'gpu_thermal_limit_mhz', 'cpu_thermal_limit_pct',
                    'gpu_cooling_state', 'cpu1_cooling_state'):
            self.assertEqual(got[key], 'unknown')

    def test_missing_fields_and_disagreement(self):
        self.service('Sm8750Thermal', {
            'skin-mC': 2**32 - 1250, 'xo-mC': -500, 'low-power-mode': False,
            'gpu-temp-deci-c': 'PRIVATE', 'hottest-cpu-deci-c': '123'})
        self.service('Sm8750Policy', {'sm8750-policy-lpm': 1, 'sm8750-policy-gpu-khz': 342000})
        self.command('sysctl', 'echo "suspends 0 (aborted 0); wakes: usb PRIVATE; usb 42"')
        got = self.sample()
        self.assertEqual(got['skin_c'], '-1.25')
        self.assertEqual(got['xo_c'], '-0.50')
        self.assertEqual(got['gpu_policy_limit_mhz'], '342.000')
        self.assertEqual(got['lpm_agreement'], 'mismatch')
        self.assertEqual(got['suspends'], '0')
        for key in ('battery_c', 'system_w', 'charging', 'cpu_c', 'gpu_c', 'usb_wakes'):
            self.assertEqual(got[key], 'unknown')

    def test_lpm_on_and_zero_counts(self):
        self.service('Sm8750Thermal', {'low-power-mode': True, 'skin-mC': 31000})
        self.service('Sm8750Policy', {'sm8750-policy-lpm': 1})
        self.command('sysctl', 'echo "on; suspends 0 (aborted 0); wakes: usb 0"')
        got = self.sample()
        self.assertEqual(got['lpm_agreement'], 'on')
        self.assertEqual(got['usb_wakes'], '0')

    def test_no_thermal_driver_is_inconclusive(self):
        self.service('AppleSmartBattery', {'Temperature': 3050})
        self.command('sysctl', 'echo PRIVATE >&2; exit 1')
        got = self.sample(code=2)
        for key in ('skin_c', 'thermal_state', 'lpm_agreement', 'suspends', 'usb_wakes'):
            self.assertEqual(got[key], 'unknown')

    def test_charge_separates_rating_contract_and_input(self):
        self.service('ErhaiPower', {
            'PMICChannelUp': True, 'TelemetryValid': True, 'ExternalOnline': 1,
            'AdapterContractKnown': True, 'ContractMillivolts': 9000, 'ContractMilliamps': 3000,
            'UCSIStatusUptimeMS': 5600, 'LastRefreshUptimeMS': 5789, 'UCSIError': 2**32 - 110,
            'ChargeCpuAssertion': True, 'ChargeModel': {'Held': False, 'Path': 2, 'UCSIQuarantined': False, 'InputSuspended': False}})
        self.service('AppleSmartBattery', {
            'AppleRawExternalConnected': True, 'AdapterDetails': {'Watts': 5, 'Name': 'PRIVATE'},
            'PowerTelemetryData': {'SystemVoltageIn': 8900, 'SystemCurrentIn': 1400,
                                   'SystemPowerIn': 12460, 'SystemLoad': 99999}})
        got = self.sample('--charge')
        self.assertEqual((got['charge_cpu_assertion'], got['held']), ('1', '0'))
        self.assertEqual((got['adapter_w'], got['input_w'], got['input_mv'], got['input_ma']),
                         ('5', '12.460', '8900', '1400'))
        self.assertEqual((got['contract_mv'], got['contract_ma'], got['path']), ('9000', '3000', '2'))
        self.assertEqual((got['ucsi_age_at_refresh_ms'], got['ucsi_error'], got['ucsi_quarantined']),
                         ('189', '-110', '0'))

    def test_charge_rejects_stale_contract_and_unavailable_input(self):
        self.service('ErhaiPower', {
            'PMICChannelUp': True, 'ChargerServiceReady': False,
            'TelemetryValid': False, 'AdapterContractKnown': False,
            'ContractMillivolts': 9000, 'ContractMilliamps': 2000, 'UCSIError': -5,
            'UCSIStatusUptimeMS': 1001, 'LastRefreshUptimeMS': 1000,
            'ChargeCpuAssertion': False, 'ChargeModel': {'Held': True, 'UCSIQuarantined': True, 'Path': 'PRIVATE'}})
        self.service('AppleSmartBattery', {'AppleRawExternalConnected': True,
            'PowerTelemetryData': {'SystemVoltageIn': 5000, 'SystemCurrentIn': 1000, 'SystemPowerIn': 5000}})
        got = self.sample('--charge')
        for key in ('contract_mv', 'contract_ma', 'ucsi_age_at_refresh_ms', 'path', 'input_w'):
            self.assertEqual(got[key], 'unknown')
        self.assertEqual((got['channel_up'], got['charger_service_ready']), ('1', '0'))
        self.assertEqual((got['charge_cpu_assertion'], got['held']), ('0', '1'))
        self.assertEqual((got['ucsi_error'], got['ucsi_quarantined']), ('-5', '1'))

    def test_charge_type9_separates_contract_probe_and_last_session(self):
        self.service('ErhaiPower', {
            'PMICChannelUp': True, 'ChargerServiceReady': True, 'ChargeCpuAssertion': False,
            'USBAdapterType': 9, 'USBInputLimitRaw': 500000,
            'ChargeModel': {'Path': 0, 'PathReason': 8, 'InputLimitUA': -1, 'BackoffMS': 0,
                            'SvoocBackoffMS': 27100, 'SvoocEvidence': False, 'BrickIdTried': True,
                            'SvoocReserved': False, 'PumpOpenTimeouts': 0, 'PumpCloseTimeouts': 2},
            'LastCharge': {'Path': 2, 'PathReason': 8, 'PeakMW': 25556, 'DurationMS': 348389}})
        got = self.sample('--charge')
        self.assertEqual((got['channel_up'], got['charger_service_ready'], got['charge_cpu_assertion']),
                         ('1', '1', '0'))
        self.assertEqual((got['usb_adapter_type'], got['usb_input_limit_raw'], got['input_w']),
                         ('9', '500000', 'unknown'))
        self.assertEqual((got['path'], got['path_reason'], got['contract_backoff_ms'],
                          got['svooc_backoff_ms']), ('0', '8', '0', '27100'))
        self.assertEqual((got['brick_id_tried'], got['svooc_evidence'], got['svooc_reserved']), ('1', '0', '0'))
        self.assertEqual((got['pump_open_timeouts'], got['pump_close_timeouts']), ('0', '2'))
        self.assertEqual((got['last_path'], got['last_path_reason'], got['last_peak_mw'],
                          got['last_duration_ms']), ('2', '8', '25556', '348389'))

    def test_charge_legacy_probe_and_invalid_fields_stay_unknown(self):
        for raw in (-1, 2**32 - 1, 2**64 - 1):
            with self.subTest(raw=raw):
                self.service('ErhaiPower', {'PMICChannelUp': True, 'USBInputLimitRaw': raw,
                    'ChargeModel': {'Path': 0, 'PathReason': 9, 'BackoffMS': 0, 'InputLimitUA': 2000000,
                                    'SvoocEvidence': 1, 'SvoocReserved': 'PRIVATE', 'PumpOpenTimeouts': -1}})
                got = self.sample('--charge')
                self.assertEqual((got['path_reason'], got['contract_backoff_ms']), ('9', '0'))
                for key in ('usb_input_limit_raw', 'svooc_backoff_ms', 'svooc_evidence', 'brick_id_tried',
                            'charger_service_ready',
                            'svooc_reserved', 'pump_open_timeouts', 'last_path', 'last_peak_mw'):
                    self.assertEqual(got[key], 'unknown', key)

    def test_charge_missing_or_zero_current(self):
        self.assertTrue(all(v == 'unknown' for v in self.sample('--charge', code=2).values()))
        self.service('ErhaiPower', {'PMICChannelUp': True, 'TelemetryValid': True})
        self.service('AppleSmartBattery', {'AppleRawExternalConnected': True,
            'PowerTelemetryData': {'SystemVoltageIn': 5000, 'SystemCurrentIn': 0, 'SystemPowerIn': 0}})
        got = self.sample('--charge')
        self.assertEqual(got['input_w'], 'unknown')
        self.assertEqual(got['charge_cpu_assertion'], 'unknown')

    native = 'uuid=PRIVATE sent=22541 penframes=1598 penbad=0 penlost=0 reloads=11'
    panel = {'external': False, 'DPTimingModeId': 1001}
    external = {'external': True, 'NativeGopDisplayRole': 'external', 'DPTimingModeId': 1000}

    def brightness(self, first, last, *, code=0):
        self.command('ioreg', '''echo "$4" >> calls
if [ -f second ]; then cat "last-$4.plist"; else cat "first-$4.plist"; fi''')
        self.command('sleep', '[ "$1" = 10 ] && touch second')
        for name in ('second', 'calls'):
            (self.root / name).unlink(missing_ok=True)
        for group, services in [('first', first), ('last', last)]:
            for name, items in services.items():
                (self.root / f'{group}-{name}.plist').write_bytes(plistlib.dumps(items))
        return self.sample('--brightness', code=code)

    def test_brightness_separates_swaps_requests_samples_and_frames(self):
        key = 'erhai-swap-brightness-count'
        panel = dict(self.panel, **{key: 400})
        external = dict(self.external, **{key: 6000})
        first = {'NativeGopDisplay': [external, panel],
                 'Sm8750Sensors': [{'sm8750-sensors-light-valid-samples': 80, 'sm8750-sensors-seq': 10}],
                 'ErhaiBacklight': [{'erhai-backlight-request': 2**32 + 5}],
                 'Sm8750Dpu': [{'sm8750-dpu-frames': 2, 'sm8750-dpu-flips': 14}]}
        last = {'NativeGopDisplay': [dict(panel, **{key: 1680}), external],
                'Sm8750Sensors': [{'sm8750-sensors-light-valid-samples': 180, 'sm8750-sensors-seq': 410}],
                'ErhaiBacklight': [{'erhai-backlight-request': 2**32 + 27}],
                'Sm8750Dpu': [{'sm8750-dpu-frames': 1402, 'sm8750-dpu-flips': 14}]}
        self.assertEqual(self.brightness(first, last), dict(brightness_swaps_delta='1280',
                         backlight_request_delta='22', light_samples_delta='100',
                         dpu_frames_delta='1400', dpu_flips_delta='0'))
        self.assertEqual(sorted((self.root / 'calls').read_text().splitlines()), sorted(list(first) * 2))

    def test_brightness_preserves_idle_without_inventing_missing_counts(self):
        panel = dict(self.panel, **{'erhai-swap-brightness-count': 0})
        first = {'NativeGopDisplay': [panel], 'Sm8750Sensors': [{'sm8750-sensors-light-valid-samples': 5}],
                 'ErhaiBacklight': [{'erhai-backlight-request': 2**53}],
                 'Sm8750Dpu': [{'sm8750-dpu-frames': 2**32, 'sm8750-dpu-flips': True}]}
        last = dict(first, Sm8750Sensors=[{'sm8750-sensors-light-valid-samples': 4}])
        self.assertEqual(self.brightness(first, last), dict(brightness_swaps_delta='0',
                         backlight_request_delta='unknown', light_samples_delta='unknown',
                         dpu_frames_delta='unknown', dpu_flips_delta='unknown'))

    def test_brightness_rejects_unidentified_panel_and_counter_reset(self):
        key = 'erhai-swap-brightness-count'
        panel = dict(self.panel, **{key: 9})
        for displays in ([self.external], [panel, panel], [panel, self.external, panel],
                         [dict(self.external, external=False, **{key: 11})], [self.panel],
                         [dict(panel, **{key: 8})], [dict(panel, **{key: 2**32})],
                         [dict(panel, **{key: 'PRIVATE'})]):
            with self.subTest(displays=displays):
                self.assertEqual(self.brightness({'NativeGopDisplay': [panel]},
                                                {'NativeGopDisplay': displays}, code=2), {})

    def pen(self, before, after, displays, updated=None, *, code=0):
        self.command('sysctl', '''[ "$*" = "-n machdep.erhai_touch_native" ] || exit 1
if [ -f second ]; then cat end; else cat start; fi''')
        self.command('sleep', '[ "$1" = 10 ] && touch second && cp updated.plist NativeGopDisplay.plist')
        (self.root / 'second').unlink(missing_ok=True)
        (self.root / 'start').write_text(before)
        (self.root / 'end').write_text(after)
        (self.root / 'NativeGopDisplay.plist').write_bytes(plistlib.dumps(displays))
        (self.root / 'updated.plist').write_bytes(plistlib.dumps(displays if updated is None else updated))
        return self.sample('--pen', code=code)

    def test_pen_separates_survey_panel_and_external_from_input(self):
        self.service('Sm8750Dpu', {'sm8750-dpu-refresh-mhz': 119877})
        self.service('ErhaiTouchHID', {'ErhaiPenInUse': True, 'ErhaiPenType': 5, 'ErhaiPenScanError': False})
        last = self.native.replace('22541', '28798')
        got = self.pen(self.native, last, [self.external, self.panel], [self.panel, self.external])
        self.assertEqual(got, dict(boot_survey_millihz='119877', panel_nominal_hz_before='144',
            panel_nominal_hz_after='144', pen_in_use_before='1', pen_in_use_after='1',
            pen_type_before='5', pen_type_after='5', pen_scan_error_before='0', pen_scan_error_after='0',
            sent_delta='6257', penframes_delta='0', penbad_delta='0', penlost_delta='0', reloads_delta='0'))

    def test_pen_mode_change_and_traffic(self):
        last = self.native.replace('1598', '1611').replace('reloads=11', 'reloads=12')
        got = self.pen(self.native, last, [dict(self.panel, DPTimingModeId=1002)],
                       [dict(self.panel, DPTimingModeId=1000)])
        self.assertEqual((got['panel_nominal_hz_before'], got['panel_nominal_hz_after']), ('90', '120'))
        self.assertEqual((got['penframes_delta'], got['reloads_delta']), ('13', '1'))
        self.assertEqual((got['boot_survey_millihz'], got['pen_in_use_after']), ('unknown', 'unknown'))

    def test_pen_refuses_ambiguous_and_external_modes(self):
        got = self.pen(self.native, self.native, [self.panel, self.panel], [dict(self.external, external=False)])
        self.assertEqual((got['panel_nominal_hz_before'], got['panel_nominal_hz_after']), ('unknown', 'unknown'))
        got = self.pen(self.native, self.native, [self.external], [dict(self.panel, DPTimingModeId=1003)])
        self.assertEqual((got['panel_nominal_hz_before'], got['panel_nominal_hz_after']), ('unknown', 'unknown'))

    def test_pen_rejects_missing_duplicate_malformed_or_reset_counters(self):
        for value in ('1597', 'PRIVATE', '1598 penframes=1598', '9007199254740992', '-1', '1.5'):
            self.assertEqual(self.pen(self.native, self.native.replace('1598', value), [], code=2), {})
        self.assertEqual(self.pen('sent=0', self.native, [], code=2), {})
        self.assertFalse((self.root / 'second').exists())

    def bluetooth(self, before, after, *, code=0):
        for name in ('calls', 'seen'):
            (self.root / name).unlink(missing_ok=True)
        self.command('ioreg', '''[ "$4" = Sm8750Bluetooth ] || exit 1
echo read >> calls
if [ -f seen ]; then cat last.plist; else touch seen; cat first.plist; fi''')
        self.command('sleep', 'echo "wait $1" >> calls')
        self.service('first', before)
        self.service('last', after)
        return self.sample('--bluetooth', code=code)

    bt = {'sm8750-bt-h4-rx-bytes': 2**32 - 3, 'sm8750-bt-h4-tx-bytes': 27,
          'sm8750-bt-irq-count': 801, 'sm8750-bt-h4-backpressure': 8, 'sm8750-bt-h4-resyncs': 1}

    def test_bluetooth_interval_preserves_zero_irq_and_large_byte_counts(self):
        last = dict(self.bt, **{'sm8750-bt-h4-rx-bytes': 2**32 + 125,
                                'sm8750-bt-h4-tx-bytes': 40, 'sm8750-bt-h4-backpressure': 9})
        self.assertEqual(self.bluetooth(self.bt, last), dict(
            bt_rx_bytes='128', bt_tx_bytes='13', bt_irqs='0', bt_backpressure='1', bt_resyncs='0'))
        self.assertEqual((self.root / 'calls').read_text().splitlines(), ['read', 'wait 10', 'read'])
        self.assertEqual(set(self.bluetooth(last, last).values()), {'0'})

    def test_bluetooth_no_partial_report_after_reset_or_missing_data(self):
        for value in (0, -1, 'PRIVATE', True, 2**53):
            last = dict(self.bt, **{'sm8750-bt-h4-resyncs': value})
            self.assertEqual(self.bluetooth(self.bt, last, code=2), {})
        self.assertEqual(self.bluetooth({}, self.bt, code=2), {})
        self.assertEqual((self.root / 'calls').read_text(), 'read\n')

    def standby(self, before, after, *, code=0, key='\n'):
        self.command('sysctl', '''[ "$*" = "-n machdep.sm8750_sleep" ] || exit 1
echo PRIVATE >&2
echo read >> calls
if [ -f seen ]; then cat after; else touch seen; cat before; fi''')
        self.command('ioreg', 'touch polled; exit 1')
        for name in ('seen', 'calls'):
            (self.root / name).unlink(missing_ok=True)
        (self.root / 'before').write_text(before)
        (self.root / 'after').write_text(after)
        result = subprocess.run([SCRIPT, '--standby'], cwd=self.root, text=True, input=key,
                                env={'PATH': f'{self.root}:/usr/bin:/bin'}, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertNotIn('PRIVATE', result.stdout + result.stderr)
        self.assertFalse((self.root / 'polled').exists())
        if code:
            self.assertEqual(result.stdout, '')
        else:
            self.assertEqual((self.root / 'calls').read_text().splitlines(), ['read', 'read'])
        return dict(line.split('=') for line in result.stdout.splitlines())

    # XNU k27 0062/0064, including the separate cancellation diagnostic.
    base = ('on; state 3, poll 100 ms, wake mask 0x13, max 0 s; '
            'suspends 5 (aborted 1), last 123 ms by usb, total 890 ms; '
            'wakes: power-key 1 lid 0 usb 2 volume-down 0 timer 0 irq 0 keyboard 0 cancelled 1; '
            'driver cancels 1 (3 refused); LLCC island reserved; '
            'rpmh aosd 5 entries 1.999 s, cxsd 2 entries 0.009 s, ddr  1 entries 0.000 s; smem PRIVATE')

    def test_cancel_and_abort_are_attempts_without_time_asleep(self):
        for reason, old, new in [('cancelled', 'cancelled 1', 'cancelled 2'),
                                 ('aborted', 'aborted 1', 'aborted 2')]:
            after = self.base.replace('suspends 5', 'suspends 6').replace(old, new)
            got = self.standby(self.base, after.replace('123 ms by usb', f'0 ms by {reason}'))
            self.assertEqual(got['sleep_attempts'], '1')
            self.assertEqual(got['sleep_' + reason], '1')
            self.assertEqual(got['sleep_ms'], '0')
            self.assertEqual(got['usb_wakes'], '0')

    def test_sleep_wake_sources_and_rpmh_time_are_independent(self):
        after = (self.base.replace('suspends 5', 'suspends 9').replace('total 890', 'total 600890')
                 .replace('usb 2', 'usb 4').replace('timer 0', 'timer 1').replace('irq 0', 'irq 1')
                 .replace('1.999 s', '600.001 s').replace('0.009 s', '590.009 s')
                 .replace('ddr  1 entries 0.000', 'ddr. 2 entries 599.002'))
        self.assertEqual(self.standby(self.base, after), dict(
            sleep_attempts='4', sleep_aborted='0', sleep_cancelled='0', sleep_ms='600000',
            power_key_wakes='0', lid_wakes='0', usb_wakes='2', volume_down_wakes='0',
            timer_wakes='1', irq_wakes='1', keyboard_wakes='0',
            aosd_ms='598002', cxsd_ms='590000', ddr_ms='599002',
            aosd_entries='0', cxsd_entries='0', ddr_entries='1',
            llcc_reads='unknown', llcc_reserved='unknown', driver_cancel_refused='0'))

    def test_rpmh_reset_invalidates_only_the_affected_pair(self):
        for old, new in [('5 entries 1.999', '4 entries 2.500'),
                         ('5 entries 1.999', '6 entries 0.001'),
                         ('5 entries', '4294967296 entries'),
                         ('5 entries', '5 entries 1.999 s, aosd 5 entries')]:
            with self.subTest(new=new):
                got = self.standby(self.base, self.base.replace(old, new))
                self.assertEqual((got['aosd_entries'], got['aosd_ms']), ('unknown', 'unknown'))
                self.assertEqual((got['cxsd_entries'], got['cxsd_ms']), ('0', '0'))
                self.assertEqual(got['sleep_attempts'], '0')

    def test_live_llcc_reads_and_refusals_are_not_wakes(self):
        def live(reads, reserved):
            return self.base.replace('LLCC island reserved',
                f'LLCC island not reserved (live: {reads} reads, {reserved} reserved, last 0/0xff; boot not reserved) [early]')
        got = self.standby(live(8, 7), live(11, 8).replace('3 refused', '5 refused'))
        self.assertEqual((got['llcc_reads'], got['llcc_reserved']), ('3', '1'))
        self.assertEqual(got['driver_cancel_refused'], '2')
        self.assertEqual((got['sleep_cancelled'], got['sleep_attempts']), ('0', '0'))
        for after in (live(7, 7), live(9, 6), live(9, 9), live(9, 10), self.base,
                      live(9, 7).replace('9 reads', 'PRIVATE reads'), live(9, 7).split('; boot')[0]):
            got = self.standby(live(8, 7), after)
            self.assertEqual((got['llcc_reads'], got['llcc_reserved']), ('unknown', 'unknown'))
        self.assertEqual(self.standby(self.base, self.base.replace('3 refused', '2 refused'))
                         ['driver_cancel_refused'], 'unknown')

    def test_first_suspend_and_large_totals_do_not_round_to_seconds(self):
        base = (self.base.replace('suspends 5', 'suspends 0').replace('aborted 1', 'aborted 0')
                .replace('123 ms by usb', '0 ms by none').replace('total 890', 'total 0')
                .replace('power-key 1', 'power-key 0').replace('usb 2', 'usb 0')
                .replace('cancelled 1', 'cancelled 0'))
        after = (base.replace('suspends 0', 'suspends 1').replace('0 ms by none', '1 ms by lid')
                 .replace('total 0', 'total 1').replace('lid 0', 'lid 1'))
        got = self.standby(base.replace('1.999 s', '123456.999 s'), after.replace('1.999 s', '123457.000 s'))
        self.assertEqual(got['sleep_ms'], '1')
        self.assertEqual(got['lid_wakes'], '1')
        self.assertEqual(got['aosd_ms'], '1')

    def test_no_sleep_and_missing_rpmh_are_not_a_zero_residency_reading(self):
        got = self.standby(self.base, self.base.split('rpmh')[0] + 'rpmh not mapped')
        self.assertEqual(got['sleep_attempts'], '0')
        self.assertEqual(got['sleep_ms'], '0')
        for key in ('aosd_ms', 'cxsd_ms', 'ddr_ms'):
            self.assertEqual(got[key], 'unknown')
        got = self.standby(self.base, self.base.replace('1.999 s', '0.900 s'))
        self.assertEqual(got['aosd_ms'], 'unknown')

    def test_standby_rejects_reset_partial_inconsistent_and_disabled_reports(self):
        for after in ('', 'PRIVATE', self.base.replace('on;', 'off;'), self.base.replace('usb 2', 'usb 3'),
                      self.base.replace('total 890', 'total 800'), self.base.replace('total 890', 'total 891'),
                      self.base.replace('usb 2', 'usb 1').replace('lid 0', 'lid 1'),
                      self.base.replace('timer 0', 'usb 0'), self.base.replace('lid 0', 'lid PRIVATE'),
                      self.base.split(' cancelled')[0], self.base + '\n' + self.base):
            with self.subTest(after=after):
                self.standby(self.base, after, code=2)
        self.standby(self.base, '', key='', code=2)
        self.assertEqual((self.root / 'calls').read_text(), 'read\n')
        self.standby('off; PRIVATE', '', code=2)
        self.assertEqual((self.root / 'calls').read_text(), 'read\n')

    def test_wrong_platform_or_argument(self):
        self.assertEqual(self.sample('--write', code=2), {})
        self.command('uname', 'echo Linux')
        self.assertEqual(self.sample(code=2), {})


if __name__ == '__main__':
    unittest.main()
