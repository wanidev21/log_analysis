# -*- coding: utf-8 -*-
"""기본 포트를 다른 프로그램이 쓰고 있어도 분석기가 시작되는지."""
import socket
import unittest
from unittest.mock import patch

import serverlog_web as web


def scenario(running=(), busy=()):
    """running: 분석기가 떠 있는 포트, busy: 다른 프로그램이 쓰는 포트."""
    return (patch.object(web, "already_running", lambda p: p in running),
            patch.object(web, "port_error", lambda h, p: "사용 중 %d" % p if p in busy or p in running else None),
            patch.object(web, "log", lambda m: None))


class PortChoiceTests(unittest.TestCase):
    def run_choice(self, port=8765, explicit=False, **kw):
        a, b, c = scenario(**kw)
        with a, b, c:
            return web.choose_port("127.0.0.1", port, explicit)

    def test_default_port_free(self):
        self.assertEqual(self.run_choice(), (8765, False, None))

    def test_other_app_on_default_port(self):
        self.assertEqual(self.run_choice(busy={8765}), (8766, False, None))

    def test_reuse_running_analyzer_on_fallback_port(self):
        self.assertEqual(self.run_choice(busy={8765}, running={8766}), (8766, True, None))

    def test_explicit_port_is_strict(self):
        port, running, err = self.run_choice(port=9000, explicit=True, busy={9000})
        self.assertEqual((port, running), (None, False))
        self.assertIn("9000", err)

    def test_all_busy_raises_on_start(self):
        a, b, c = scenario(busy=set(range(8765, 8765 + web.PORT_TRIES)))
        with a, b, c, self.assertRaises(web.StartError):
            web.main(["--no-browser"])

    def test_real_socket_conflict(self):
        """실제로 포트를 점유한 상태에서 다음 번호를 고른다."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen(1)
            taken = s.getsockname()[1]
            with patch.object(web, "already_running", lambda p: False), patch.object(web, "log", lambda m: None):
                port, running, err = web.choose_port("127.0.0.1", taken, False)
        self.assertIsNone(err)
        self.assertNotEqual(port, taken)
        self.assertFalse(running)


if __name__ == "__main__":
    unittest.main()
