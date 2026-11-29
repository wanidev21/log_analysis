"""배포 ZIP만 복사한 상태에서 실행기와 필수 모듈을 확인한다."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen
from urllib.error import URLError
import zipfile


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('release_builder', str(ROOT/'scripts/build_release.py'))
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class DistributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='server tools ')
        cls.work = Path(cls.tmp.name)
        with contextlib.redirect_stdout(io.StringIO()):
            bundles = builder.build(cls.work/'build')
        cls.isolated = cls.work/'isolated copies'
        cls.isolated.mkdir()
        for bundle in bundles:
            with zipfile.ZipFile(str(bundle)) as z:
                z.extractall(str(cls.isolated))
        cls.log = cls.isolated/'server-log-analyzer'

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_python(self, script, *args):
        return subprocess.run([sys.executable, '-E', str(script)]+list(args), cwd=str(self.work),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', timeout=20)

    def test_bundle_has_only_log_analyzer(self):
        self.assertEqual(sorted(p.name for p in self.isolated.iterdir()), ['server-log-analyzer'])
        self.assertFalse((self.log/'serverinstall').exists())
        self.assertFalse((self.log/'reports').exists())
        self.assertTrue((self.log/'serverlog/osrules.py').is_file())

    def test_bundle_hashes_and_launcher_line_endings(self):
        for folder in (self.log,):
            for row in (folder/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
                digest, name = row.split('  ', 1)
                self.assertEqual(hashlib.sha256((folder/name).read_bytes()).hexdigest(), digest)
            for sh in folder.glob('*.sh'):
                self.assertNotIn(b'\r', sh.read_bytes())
        batch = (self.log/'서버 로그 분석기.bat').read_bytes()
        self.assertIn(b'\r\n', batch)

    def test_log_cli_and_launcher_help_outside_source(self):
        p = self.run_python(self.log/'serverlog.py', '--formats')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('lenovo_xcc', p.stdout)
        p = self.run_python(self.log/'launch_log_analyzer.py', '--help')
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_os_classification_rule(self):
        from serverlog.osrules import classify_line
        from serverlog.oslog import classify_line as analyze_line
        self.assertIs(classify_line, analyze_line)
        self.assertEqual(classify_line('kernel', 'Kernel panic - not syncing'), ('cause', 'kernel', 'E'))

    def test_isolated_web_launcher_serves_its_own_reports(self):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        command = [sys.executable, '-E', str(self.log/'launch_log_analyzer.py'),
                   '--port', str(port), '--no-browser', '--no-idle-exit']
        process = subprocess.Popen(command, cwd=str(self.work), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            end = time.monotonic()+10
            ping = None
            while time.monotonic() < end:
                if process.poll() is not None:
                    out, err = process.communicate()
                    self.fail('web launcher exited: %r %r' % (out, err))
                try:
                    with urlopen('http://127.0.0.1:%d/api/ping' % port, timeout=0.5) as r:
                        ping = json.loads(r.read().decode('utf-8'))
                    break
                except (URLError, OSError):
                    time.sleep(0.05)
            self.assertIsNotNone(ping, 'web launcher startup timed out')
            self.assertEqual(ping['app'], 'serverlog_web')
            self.assertTrue((self.log/'reports').is_dir())
            self.assertFalse((self.work/'reports').exists())
        finally:
            process.terminate()
            try:
                process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill(); process.communicate()


if __name__ == '__main__': unittest.main()
