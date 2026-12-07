"""2026-12 점검에서 찾은 문제의 회귀 테스트."""
import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import serverlog_web
from serverlog import core, flow, oslog


class KoreanReportIdTests(unittest.TestCase):
    """한글 이름 덤프의 리포트를 열고 저장할 수 있어야 한다."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.rid = "20261207_120000_" + serverlog_web.safe_name("서버A_덤프")
        with open(os.path.join(self.dir, self.rid + ".html"), "w", encoding="utf-8") as f:
            f.write("<p>ok</p>")
        self.patch = patch.object(serverlog_web, "REPORT_DIR", self.dir)
        self.patch.start()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), serverlog_web.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d/reports/%s.html" % (
            self.server.server_address[1], urllib.parse.quote(self.rid))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.patch.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_open(self):
        with urllib.request.urlopen(self.base) as r:
            self.assertEqual(r.status, 200)

    def test_download_header_carries_utf8_name(self):
        with urllib.request.urlopen(self.base + "?download=1") as r:
            cd = r.headers["Content-Disposition"]
        self.assertIn("filename*=UTF-8''" + urllib.parse.quote(self.rid + ".html", safe=""), cd)
        self.assertTrue(re.search(r'filename="[\x20-\x7e]+"', cd))

    def test_traversal_still_rejected(self):
        url = "http://127.0.0.1:%d/reports/..%%2F..%%2Fsecret.html" % self.server.server_address[1]
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(url)
        cm.exception.close()
        self.assertEqual(cm.exception.code, 404)


class ArchiveNameTests(unittest.TestCase):
    def test_long_name_keeps_extension(self):
        for ext in (".tgz", ".tar.gz", ".zip", ".tzz"):
            name = serverlog_web.safe_archive_name("A" * 120 + ext)
            self.assertTrue(name.endswith(ext), name)
            self.assertTrue(core.is_archive_name(name))

    def test_uppercase_extension_is_normalized(self):
        self.assertEqual(serverlog_web.safe_archive_name("dump.TGZ"), "dump.tgz")


class SyslogYearTests(unittest.TestCase):
    def test_invalid_date_does_not_shift_years(self):
        text = "\n".join([
            "Dec 31 23:00:00 h k: a",
            "Feb 30 10:00:00 h k: bad",
            "Jan  1 01:00:00 h k: b",
            "Jan  2 01:00:00 h k: c"])
        g = {"lines": [], "files": [{}]}
        oslog._parse_syslog(text, datetime(2026, 1, 3), {"label": "messages"}, g)
        got = {l["msg"]: l["local"].year for l in g["lines"]}
        self.assertEqual(got, {"a": 2025, "b": 2026, "c": 2026})


class PowerOnActionTests(unittest.TestCase):
    def test_regex_has_word_boundary_not_backspace(self):
        self.assertNotIn("\x08", flow.R_POWER_ON_ACTION.pattern)
        self.assertTrue(flow.R_POWER_ON_ACTION.search("Server Power On by user USERID"))
        self.assertFalse(flow.R_POWER_ON_ACTION.search("Power Online"))

    def test_no_control_chars_in_flow_source(self):
        path = os.path.join(os.path.dirname(flow.__file__), "flow.py")
        with open(path, encoding="utf-8") as f:
            self.assertIsNone(re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", f.read()))


class PairOrderTests(unittest.TestCase):
    def test_serial_match_wins_over_earlier_host_match(self):
        dump = {"system": {"host": "srv1", "serial": "J300ABCD"}}
        host_only = {"host": "srv1", "serial": ""}
        exact = {"host": "srv1", "serial": "J300ABCD"}
        pairs, left = core._pair([dump], [host_only, exact])
        self.assertIs(pairs[0][1], exact)
        self.assertEqual(left, [host_only])


class AuthLogTests(unittest.TestCase):
    def test_sosreport_keeps_auth_log(self):
        self.assertTrue(oslog.SOS_KEEP.match("sosreport-x/var/log/auth.log"))
        self.assertTrue(oslog.SOS_KEEP.match("sosreport-x/var/log/auth.log.1"))

    def test_web_upload_accepts_auth_log(self):
        self.assertTrue(serverlog_web.accepted("var/log/auth.log"))
        self.assertTrue(serverlog_web.accepted("var/log/auth.log.2.gz"))


class WebServerBehaviorTests(unittest.TestCase):
    def test_mtime_validation(self):
        self.assertIsNone(serverlog_web._mtime_seconds("1700000000000"))
        self.assertIsNone(serverlog_web._mtime_seconds(True))
        self.assertIsNone(serverlog_web._mtime_seconds(0))
        self.assertIsNone(serverlog_web._mtime_seconds(4102444800000))  # 2100년
        self.assertEqual(serverlog_web._mtime_seconds(1700000000000), 1700000000.0)

    def test_folder_upload_restores_mtime(self):
        seen = {}

        def fake_analyze_all(root):
            p = os.path.join(root, "var", "log", "messages")
            seen["mtime"] = os.path.getmtime(p)
            return []
        import base64
        payload = {"name": "web01", "files": {"var/log/messages": base64.b64encode(b"x\n").decode()},
                   "mtimes": {"var/log/messages": 1700000000000}}
        with patch.object(core, "analyze_all", fake_analyze_all):
            serverlog_web.analyze_folder(payload)
        self.assertAlmostEqual(seen["mtime"], 1700000000.0, places=0)

    def test_shutdown_refused_while_analyzing(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), serverlog_web.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            serverlog_web._job(+1)
            req = urllib.request.Request("http://127.0.0.1:%d/api/shutdown" % server.server_address[1],
                                         data=b"", headers={"X-ServerLog": "1"})
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(req)
            cm.exception.close()
            self.assertEqual(cm.exception.code, 409)
        finally:
            serverlog_web._job(-1)
            server.shutdown()
            server.server_close()

    def test_delete_failure_keeps_index_entry(self):
        d = tempfile.mkdtemp()
        try:
            with patch.object(serverlog_web, "REPORT_DIR", d), \
                    patch.object(serverlog_web, "INDEX_PATH", os.path.join(d, "index.json")):
                open(os.path.join(d, "r1.html"), "w", encoding="utf-8").close()
                serverlog_web.save_index([{"id": "r1"}])
                server = ThreadingHTTPServer(("127.0.0.1", 0), serverlog_web.Handler)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    req = urllib.request.Request("http://127.0.0.1:%d/api/reports/delete" % server.server_address[1],
                                                 data=b'{"id": "r1"}', headers={"X-ServerLog": "1"})
                    with patch("os.remove", side_effect=PermissionError("locked")):
                        with self.assertRaises(urllib.error.HTTPError) as cm:
                            urllib.request.urlopen(req)
                    cm.exception.close()
                    self.assertEqual(cm.exception.code, 500)
                    self.assertEqual(serverlog_web.load_index(), [{"id": "r1"}])
                finally:
                    server.shutdown()
                    server.server_close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class ThemeTests(unittest.TestCase):
    def test_theme_vars_defined_only_in_ui(self):
        from serverlog import report
        # 공용 CSS 가 들어가기 전 부분에 테마 색이 다시 정의돼 있으면 안 된다
        self.assertNotRegex(serverlog_web.INDEX_HTML.split(serverlog_web.UI_CSS)[0], r"--page\s*:")
        self.assertNotRegex(report.HTML_TEMPLATE.split("{ui_css}")[0], r"--page\s*:")

    def test_print_forces_light_colors(self):
        from serverlog import ui
        self.assertIn("@media print{:root,:root[data-theme]{%s}}" % ui.LIGHT_VARS, ui.CSS)
        self.assertIn("@media screen{:root[data-theme=dark]", ui.CSS)


if __name__ == "__main__":
    unittest.main()
