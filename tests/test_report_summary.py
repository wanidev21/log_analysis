# -*- coding: utf-8 -*-
"""리포트 상단 요약과 탐색 메뉴 (자료는 모두 가상)."""
import re
import unittest
from datetime import datetime, timedelta, timezone

from serverlog import core, report

BASE = datetime(2026, 12, 1, tzinfo=timezone.utc)


def ev(sec, msg, sev="I"):
    return {"ts": BASE + timedelta(seconds=sec), "sev": sev, "id": "", "msg": msg, "kind": "event"}


def render(events, power):
    ctx = core.build_ctx({"name": "t", "system": {"collected": BASE + timedelta(days=1), "power": power,
                                                  "host": "demo"},
                          "firmware": [], "fru": [], "events": events, "sensors": [], "knowledge": [],
                          "files_used": [], "log_files": [], "log_patterns": [],
                          "vendor": "Demo", "format": "test", "parser": "test"})
    return report.render_html(ctx, "t")


def summary(html):
    return re.search(r'<section class="exec-summary".*?</section>', html, re.S).group(0)


class SummaryTests(unittest.TestCase):
    def test_power_off_and_latest_incident_link(self):
        html = render([ev(0, "Host Power has been turned off.")], "Power Off")
        s = summary(html)
        self.assertIn("sum-power is-off", s)
        self.assertIn("원인 미상", s)
        target = re.search(r'class="sum-link" href="#(inc-\d+)"', s).group(1)
        self.assertIn('id="%s"' % target, html)

    def test_no_power_info_and_no_incident(self):
        s = summary(render([ev(0, "Remote Login Successful.")], ""))
        self.assertIn("확인 안 됨", s)
        self.assertIn("사건 없음", s)

    def test_log_text_is_escaped(self):
        bad = "<script>alert(1)</script> Host Power has been turned off."
        html = render([ev(0, "<b>x</b> overheat", "E"), ev(30, bad)], "<i>On</i>")
        # 이벤트 자료는 스크립트 안 JSON 으로 들어가며 '</' 를 막아 스크립트를 벗어나지 못한다
        data = re.search(r"const DATA = (.*?);\n", html).group(1)
        self.assertNotIn("</", data)
        markup = html.replace(data, "")
        self.assertNotIn("<script>alert", markup)
        self.assertNotIn("<b>x</b>", markup)
        self.assertNotIn("<i>On</i>", markup)

    def test_menu_numbers_are_continuous(self):
        html = render([ev(0, "Host Power has been turned off.")], "Power On")
        side = re.search(r'<nav class="side-links".*?</nav>', html, re.S).group(0)
        nums = [int(n) for n in re.findall(r"<b>(\d+)</b>", side)]
        self.assertEqual(nums, list(range(1, len(nums) + 1)))
        self.assertEqual(side.count('aria-current="location"'), 1)


if __name__ == "__main__":
    unittest.main()
