"""각 배포 ZIP만 복사한 상태에서 실행기와 필수 모듈을 확인한다."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen
from urllib.error import URLError
import zipfile

from demo_fixture import write_fixture
from servercommon.osrules import classify_line
from serverlog.oslog import classify_line as analyze_line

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
        cls.install = cls.isolated/'server-install-verifier'

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_python(self, script, *args):
        return subprocess.run([sys.executable, '-E', str(script)]+list(args), cwd=str(self.work),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', timeout=20)

    def test_bundles_have_no_opposite_tool(self):
        self.assertFalse((self.install/'serverlog').exists())
        self.assertFalse((self.log/'serverinstall').exists())
        self.assertFalse((self.install/'serverlog_web.py').exists())
        for folder in (self.log, self.install):
            self.assertFalse((folder/'reports').exists())
            self.assertTrue((folder/'servercommon/osrules.py').is_file())

    def test_bundle_hashes_and_launcher_line_endings(self):
        for folder in (self.log, self.install):
            for row in (folder/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
                digest, name = row.split('  ', 1)
                self.assertEqual(hashlib.sha256((folder/name).read_bytes()).hexdigest(), digest)
            for sh in folder.glob('*.sh'):
                self.assertNotIn(b'\r', sh.read_bytes())
        batch = (self.log/'서버 로그 분석기.bat').read_bytes()
        self.assertIn(b'\r\n', batch)

    def test_install_bundle_never_imports_log_analyzer(self):
        code = 'import sys;sys.path.insert(0,sys.argv[1]);import serverinstall.checks;assert "serverlog" not in sys.modules'
        p = self.run_python('-c', code, str(self.install))
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_install_bundle_mock_to_report(self):
        sos, mock = write_fixture(self.work/'sample data')
        out = self.work/'standalone reports'
        p = self.run_python(self.install/'serverinstall.py', '--sos', str(sos), '--redfish-mock', str(mock), '-o', str(out))
        self.assertEqual(p.returncode, 0, p.stderr+p.stdout)
        self.assertIn('Result : PASS', p.stdout)
        self.assertEqual(len(list(out.glob('*.html'))), 1)

    def test_log_cli_and_launcher_help_outside_source(self):
        p = self.run_python(self.log/'serverlog.py', '--formats')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('lenovo_xcc', p.stdout)
        p = self.run_python(self.log/'launch_log_analyzer.py', '--help')
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_shared_classification_stays_identical(self):
        self.assertIs(classify_line, analyze_line)
        self.assertEqual(classify_line('kernel','Kernel panic - not syncing'), ('cause','kernel','E'))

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

    def test_install_shell_forwards_spaced_arguments(self):
        shell = os.environ.get('SERVERTOOLS_TEST_SHELL') or shutil.which('sh')
        if not shell and Path('C:/Program Files/Git/bin/bash.exe').is_file():
            shell = 'C:/Program Files/Git/bin/bash.exe'
        if not shell:
            self.skipTest('POSIX shell unavailable')
        sos, mock = write_fixture(self.work/'shell sample')
        out = self.work/'shell reports'
        # Git Bash에는 현재 Python 실행 파일 폴더를 명시적으로 전달한다.
        env = dict(os.environ)
        env['PATH'] = str(Path(sys.executable).parent)+os.pathsep+env.get('PATH','')
        p = subprocess.run([shell, str(self.install/'run_install_check.sh'), '--sos', str(sos),
                            '--redfish-mock', str(mock), '-o', str(out)], cwd=str(self.work), env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', timeout=20)
        self.assertEqual(p.returncode, 0, p.stderr+p.stdout)
        self.assertEqual(len(list(out.glob('*.html'))), 1)


if __name__ == '__main__': unittest.main()
