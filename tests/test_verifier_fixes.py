"""설치 검증기 대조·시간·TLS·보고서 회귀 테스트."""
import ast
import importlib.util
import io
import json
import ssl
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from demo_fixture import write_fixture
from test_regressions import sample
from serverinstall import checks, inventory, oscollect, redfish, report, source


class VerifierFixTests(unittest.TestCase):
    def test_equal_volumes_cannot_share_one_disk(self):
        osd, bmc = sample()
        bmc['volumes'] = [dict(bmc['volumes'][0], name=str(i)) for i in range(2)]
        rows = inventory.raid_volumes(osd, bmc)
        self.assertEqual([r['os_disk'] for r in rows], ['', ''])
        self.assertTrue(all(r['os_candidates'] for r in rows))
        self.assertTrue(any(i['area'] == 'RAID' and i['status'] == 'warn' for i in checks.run(osd, bmc)))

    def test_equal_disks_remain_candidates(self):
        osd, bmc = sample()
        osd['disks'].append(dict(osd['disks'][0], name='sdb'))
        row = inventory.raid_volumes(osd, bmc)[0]
        self.assertEqual(row['os_disk'], '')
        self.assertEqual(len(row['os_candidates']), 2)

    def test_identifier_reservation_precedes_size(self):
        osd, bmc = sample()
        osd['disks'][0]['wwid'] = 'naa.60001234'
        osd['disks'].append(dict(osd['disks'][0], name='sdb', wwid='naa.60005678'))
        v = bmc['volumes'][0]
        bmc['volumes'] = [dict(v, name='size'), dict(v, name='id', identifiers=['0x60001234'])]
        self.assertEqual([r['os_disk'] for r in inventory.raid_volumes(osd, bmc)], ['sdb', 'sda'])

    def test_serial_matches_and_duplicate_ids_do_not(self):
        osd, bmc = sample()
        osd['disks'][0]['serial'] = 'SERIAL1'
        v = dict(bmc['volumes'][0], serial='SERIAL1')
        bmc['volumes'] = [v]
        self.assertEqual(inventory.raid_volumes(osd, bmc)[0]['os_disk'], 'sda')
        bmc['volumes'].append(dict(v))
        self.assertFalse(any(r['os_disk'] for r in inventory.raid_volumes(osd, bmc)))

    def test_live_clock_uses_manager_sample(self):
        osd, bmc = sample()
        osd['source_kind'] = 'live'
        osd['time']['utc'] = bmc['bmc_time'] - timedelta(minutes=15)
        bmc['bmc_time_os_utc'] = bmc['bmc_time']
        rows = [i for i in checks.run(osd, bmc) if i['area'] == '시간']
        self.assertFalse(any(i['status'] == 'warn' for i in rows))
        osd['source_kind'] = 'sosreport'
        rows = [i for i in checks.run(osd, bmc) if i['area'] == '시간']
        self.assertTrue(any(i['status'] == 'warn' and 'sosreport' in ' '.join(i['details']) for i in rows))

    def test_invalid_dates_are_recorded(self):
        client = redfish.Client(mock_dir='unused')
        for value in ('2026-13-29T00:00:00Z', '2026-11-29T00:00:00+99:99', '2026-02-30T00:00:00Z', 'broken'):
            self.assertIsNone(redfish._parse_ts(value, client.errors))
        self.assertEqual(len(client.errors), 4)
        self.assertEqual(redfish._parse_ts('2026-11-29T09:00:00+09:00').hour, 0)

    def test_collection_timestamps_actual_manager_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_fixture(tmp)
            client = redfish.Client(mock_dir=str(Path(tmp) / 'mock'))
            seen = []
            original = client._received
            def received(doc, started):
                result = original(doc, started)
                if 'DateTime' in doc:
                    seen.append(client.read_times[id(doc)])
                return result
            with patch.object(client, '_received', side_effect=received):
                bmc = redfish.collect(client)
            self.assertAlmostEqual(bmc['bmc_time_os_utc'].timestamp(), seen[0], places=5)
            for path in (Path(tmp) / 'mock').rglob('index.json'):
                doc = json.loads(path.read_text(encoding='utf-8'))
                if 'DateTime' in doc:
                    doc['DateTime'] = '2026-13-29T00:00:00Z'
                    path.write_text(json.dumps(doc), encoding='utf-8')
            bmc = redfish.collect(client)
            self.assertIsNone(bmc['bmc_time'])
            self.assertTrue(any('Invalid Redfish DateTime' in e for e in bmc['errors']))

    def test_os_identifiers_live_and_sos(self):
        live = source.LiveSource()
        values = {'/sys/block/sda/size': '100', '/sys/block/sda/device/wwid': 'naa.1234', '/sys/block/sda/device/serial': 'ABC'}
        with patch('serverinstall.source.os.path.isdir', return_value=True), patch('serverinstall.source.os.listdir', return_value=['sda']), patch.object(live, 'read', side_effect=lambda p: values.get(p.replace("\\", "/"))):
            disk = live.block_devices()[0]
        self.assertEqual((disk['wwid'], disk['serial']), ('naa.1234', 'ABC'))
        with tempfile.TemporaryDirectory() as tmp:
            write_fixture(tmp)
            p = Path(tmp) / 'sos/sos_commands/block/udevadm_info_.dev.sda'
            p.write_text('E: ID_WWN=0x1234\nE: ID_SERIAL_SHORT=ABC\n', encoding='utf-8')
            disk = source.SosSource(str(Path(tmp) / 'sos')).block_devices()[0]
            self.assertEqual((disk['wwid'], disk['serial']), ('0x1234', 'ABC'))

    def test_tls_defaults_and_overrides(self):
        self.assertEqual(redfish.Client()._ctx.verify_mode, ssl.CERT_NONE)
        self.assertEqual(redfish.Client('xcc.example.com')._ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(redfish.Client('xcc.example.com')._ctx.check_hostname)
        self.assertEqual(redfish.Client('xcc.example.com', insecure=True)._ctx.verify_mode, ssl.CERT_NONE)
        context = ssl.create_default_context()
        with patch('serverinstall.redfish.ssl.create_default_context', return_value=context) as create:
            redfish.Client('xcc.example.com', ca_file='trusted.pem')
        create.assert_called_once_with(cafile='trusted.pem')

    def test_tls_failure_has_actionable_message(self):
        client = redfish.Client('xcc.example.com')
        with patch('serverinstall.redfish.urlopen', side_effect=URLError(ssl.SSLError('CERTIFICATE_VERIFY_FAILED'))):
            with self.assertRaises(redfish.CertificateError) as caught:
                client.get('/redfish/v1', required=True)
        self.assertIn('--bmc-ca FILE', str(caught.exception))
        self.assertIn('--bmc-insecure', str(caught.exception))

    def test_cli_tls_failure_still_writes_os_report(self):
        spec = importlib.util.spec_from_file_location('verifier_cli', str(Path(__file__).resolve().parents[1] / 'serverinstall.py'))
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        with tempfile.TemporaryDirectory() as tmp:
            write_fixture(tmp)
            err, out = io.StringIO(), io.StringIO()
            with patch.dict('os.environ', {'SERVERINSTALL_BMC_PASSWORD': 'test'}), patch.object(redfish, 'urlopen', side_effect=URLError(ssl.SSLError('CERTIFICATE_VERIFY_FAILED'))), patch('sys.stderr', err), patch('sys.stdout', out):
                code = cli.main(['--sos', str(Path(tmp) / 'sos'), '--bmc-host', 'xcc.example.com', '--bmc-user', 'test', '-o', str(Path(tmp) / 'out')])
            self.assertEqual(code, 2)
            self.assertIn('--bmc-ca FILE', err.getvalue())
            self.assertTrue(all(ord(ch) < 128 for ch in err.getvalue()))
            page = next((Path(tmp) / 'out').glob('*.html')).read_text(encoding='utf-8')
            self.assertIn('커널', page)
            self.assertIn('Demo Linux', page)

    def test_report_filters_and_escaping(self):
        osd, bmc = sample()
        osd['host'] = '<script>alert(1)</script>'
        page = report.render_html(checks.run(osd, bmc), osd, bmc)
        self.assertIn('id="check-filters"', page)
        self.assertIn('data-filter="area"', page)
        for status in ('fail', 'warn', 'skip', 'ok', 'info'):
            self.assertIn('data-value="%s"' % status, page)
        self.assertIn('href="#section-0"', page)
        self.assertIn('table-header-group', page)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', page)
        self.assertNotIn('<script>alert(1)</script>', page)

    def test_python36_syntax(self):
        root = Path(__file__).resolve().parents[1]
        for path in [root / 'serverinstall.py', Path(__file__)] + list((root / 'serverinstall').glob('*.py')):
            ast.parse(path.read_text(encoding='utf-8'), filename=str(path), feature_version=(3, 6))


if __name__ == '__main__':
    unittest.main()
