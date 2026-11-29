"""검토에서 나온 판정·웹 입력 결함의 회귀 테스트."""
import io
import socket
import unittest
from unittest.mock import patch

import serverlog_web
from serverinstall import checks, report
from test_regressions import sample


class BlankStatusTests(unittest.TestCase):
    def setUp(self):
        self.osd, self.bmc = sample()

    def verdict(self):
        return report.result(checks.run(self.osd, self.bmc))

    def test_all_blank_status_is_not_pass(self):
        for key in ("cpus", "dimms", "drives", "volumes", "psus", "fans"):
            for d in self.bmc[key]:
                d["health"] = ""
                d["state"] = ""
        self.assertEqual(self.verdict(), "INCOMPLETE")

    def test_blank_drive_health_is_skip_not_ok(self):
        for d in self.bmc["drives"]:
            d["health"] = ""
        rows = [r for r in checks.run(self.osd, self.bmc) if r["area"] == "디스크"]
        self.assertTrue(any(r["status"] == "skip" and "상태값" in r["title"] for r in rows))
        self.assertFalse(any(r["status"] == "ok" for r in rows))

    def test_disabled_cpu_fails_with_reason(self):
        self.bmc["cpus"].append(dict(self.bmc["cpus"][0], socket="1", state="Disabled"))
        rows = [r for r in checks.run(self.osd, self.bmc) if r["area"] == "CPU"]
        self.assertTrue(any(r["status"] == "fail" and "비활성" in r["title"] for r in rows))

    def test_healthy_still_pass(self):
        self.assertEqual(self.verdict(), "PASS")


class _FakeHandler(object):
    _body = serverlog_web.Handler._body

    def __init__(self, length):
        self.headers = {"Content-Length": length}
        self.rfile = io.BytesIO(b"x" * 100)


class WebInputTests(unittest.TestCase):
    def test_negative_content_length_rejected(self):
        with self.assertRaises(ValueError):
            _FakeHandler("-1")._body()

    def test_bad_content_length_rejected(self):
        with self.assertRaises(ValueError):
            _FakeHandler("abc")._body()

    def test_normal_content_length(self):
        self.assertEqual(_FakeHandler("5")._body(), b"xxxxx")

    def test_reserved_port_message(self):
        class Sock(object):
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def bind(self, addr): raise PermissionError(10013, "denied")
        with patch.object(socket, "socket", lambda *a, **k: Sock()):
            msg = serverlog_web.port_error("127.0.0.1", 8800)
        self.assertIn("예약", msg)
        self.assertNotIn("사용 중", msg)


class ExtractMtimeTests(unittest.TestCase):
    """연도 없는 syslog 의 연도 추정이 파일 수정 시각에 기대므로, 해제 후에도 원래 시각이 남아야 한다."""

    def _check(self, make):
        import os, shutil, tarfile, tempfile, zipfile
        from serverlog import core
        tmp = tempfile.mkdtemp()
        try:
            arc = make(tmp, tarfile, zipfile)
            top = core.extract_archive(arc)
            try:
                for d, _, files in os.walk(top):
                    for f in files:
                        if f == "messages":
                            mt = os.path.getmtime(os.path.join(d, f))
                            self.assertLess(abs(mt - 1577836800), 2 * 86400)  # 2020-01-01 근처
                            return
                self.fail("messages 파일이 풀리지 않았습니다")
            finally:
                shutil.rmtree(top, ignore_errors=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_tar_keeps_mtime(self):
        def make(tmp, tarfile, zipfile):
            import os
            src = os.path.join(tmp, "messages")
            with open(src, "w") as f:
                f.write("Jan  1 00:00:00 host kernel: x\n")
            os.utime(src, (1577836800, 1577836800))
            arc = os.path.join(tmp, "logs.tar.gz")
            with tarfile.open(arc, "w:gz") as t:
                t.add(src, "logs/messages")
            return arc
        self._check(make)

    def test_zip_keeps_mtime(self):
        def make(tmp, tarfile, zipfile):
            import os
            arc = os.path.join(tmp, "logs.zip")
            with zipfile.ZipFile(arc, "w") as z:
                z.writestr(zipfile.ZipInfo("logs/messages", (2020, 1, 1, 0, 0, 0)), "x\n")
            return arc
        self._check(make)

    def test_zip_limit_not_swallowed(self):
        import os, shutil, tempfile, zipfile
        from serverlog import core
        tmp = tempfile.mkdtemp()
        try:
            arc = os.path.join(tmp, "big.zip")
            with zipfile.ZipFile(arc, "w") as z:
                z.writestr("a.txt", "x" * 1000)
            with patch.object(core, "MAX_EXTRACT_BYTES", 10):
                with self.assertRaises(core.ArchiveError):
                    core.extract_archive(arc)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
