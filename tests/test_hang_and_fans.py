# -*- coding: utf-8 -*-
"""전원이 켜진 채 멈춘 장애, 꺼진 직후의 팬 이상, 지난 문제의 등급 (자료는 모두 가상)."""
import unittest
from datetime import datetime, timedelta, timezone

from serverlog import core, flow

BASE = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
MEM = "Uncorrectable error detected for memory device 9 in Group 1 on Subsystem System Memory."
MEM2 = "An uncorrectable memory error has been detected on DIMM 9 at address 0000000000001000. TEST"
PCI = "An Uncorrectable Error has occurred on PCIs."
CPU = "An Uncorrectable Error has occurred on CPUs."
OFF = "Host Power has been turned off."
ON = "Host Power has been turned on."
FAN = "Numeric sensor Fan 3 Tach going low (lower critical) has asserted."


def ev(sec, msg, sev="I"):
    return {"ts": BASE + timedelta(seconds=sec), "sev": sev, "id": "", "msg": msg, "kind": "event"}


def ctx(events, collected=None, power="Power On", sensors=()):
    return core.build_ctx({
        "name": "t", "system": {"collected": collected or BASE + timedelta(days=1), "power": power},
        "firmware": [], "fru": [], "events": events, "sensors": list(sensors), "knowledge": []})


def level(c, title):
    return [f["level"] for f in c["findings"] if title in f["title"]]


class HangTests(unittest.TestCase):
    def hangs(self, events):
        return [i for i in flow.analyze_flow(events)["incidents"] if "시스템 멈춤 추정" in i["headline"]]

    def test_memory_ue_then_bus_error_is_fault(self):
        for bus in (PCI, CPU):
            got = self.hangs([ev(0, MEM, "E"), ev(0, MEM2, "E"), ev(11, bus, "E")])
            self.assertEqual(len(got), 1)
            self.assertEqual((got[0]["kind"], got[0]["cause_cat"], got[0]["confidence"]),
                             ("fault", "memory", "높음"))
            self.assertIn("멈춘 것으로 추정", got[0]["verdict"])
            self.assertNotIn("전원이 꺼졌습니다", got[0]["verdict"])

    def test_not_a_hang(self):
        self.assertEqual(self.hangs([ev(0, PCI, "E")]), [])
        self.assertEqual(self.hangs([ev(0, MEM, "E")]), [])
        self.assertEqual(self.hangs([ev(0, MEM, "E"), ev(5, PCI, "E"),
                                     ev(6, "Bus PCIs has recovered from an Uncorrectable Error.")]), [])

    def test_following_power_event_is_the_only_incident(self):
        got = flow.analyze_flow([ev(0, MEM, "E"), ev(5, PCI, "E"), ev(60, OFF), ev(70, ON)])["incidents"]
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0]["kind"], got[0]["cause_cat"]), ("fault", "memory"))

    def test_late_reboot_is_not_downtime(self):
        soon = self.hangs([ev(0, MEM, "E"), ev(5, CPU, "E"), ev(7200, ON)])[0]
        late = self.hangs([ev(0, MEM, "E"), ev(5, CPU, "E"), ev(86400 * 30, ON)])[0]
        self.assertEqual(soon["downtime"], 7194)
        self.assertIsNone(late["downtime"])

    def test_memory_ue_alone_warns_about_os(self):
        self.assertIn("OS 상태를 확인", flow.analyze_flow([ev(0, MEM, "E")])["patterns"][0]["interp"])


FANS = ["Numeric sensor Fan %d Tach going low (lower critical) has asserted." % n for n in (3, 4, 5, 6)]
SHUTDOWN = "Attempting to Shut Down server SN# DEMO by user admin."


class FanTests(unittest.TestCase):
    """실제 사례: 명령 없이 꺼진 뒤 16~26초에 팬 3~6 경고. 정상 종료 때는 팬 경고가 없었다."""

    def events(self):
        normal = [ev(-86400 * k, SHUTDOWN) for k in (30, 20, 10)]
        normal += [ev(-86400 * k + 5, OFF) for k in (30, 20, 10)] + [ev(-86400 * k + 60, ON) for k in (30, 20, 10)]
        return normal + [ev(0, OFF)] + [ev(16 + i * 3, m, "E") for i, m in enumerate(FANS)]

    def test_fans_right_after_unexplained_power_off_are_fault(self):
        inc = flow.analyze_flow(self.events())["incidents"][-1]
        self.assertEqual((inc["kind"], inc["confidence"], inc["cause_cat"]), ("fault", "중간", "fan"))
        self.assertIn("팬 이상", inc["headline"])
        self.assertTrue(any("다른 전원 꺼짐 3회" in n for n in inc["notes"]))
        self.assertTrue(any("팬 4개" in n for n in inc["notes"]))

    def test_fan_alerts_stay_critical_and_link_to_incident(self):
        sensors = [{"name": "Fan %d Tach" % n, "reading": "15975.000" if n < 3 else "0.000", "unit": "RPM",
                    "status": "ok" if n < 3 else "cr"} for n in range(1, 7)]
        c = ctx(self.events(), power="Power Off", sensors=sensors)
        self.assertEqual(level(c, FANS[0]), ["critical"])
        self.assertEqual(level(c, "센서 이상: Fan 3 Tach"), ["critical"])
        self.assertIn("critical", level(c, "흐름: 전원 꺼짐 + 팬 이상"))
        f = next(f for f in c["findings"] if f["title"] == "센서 이상: Fan 3 Tach")
        self.assertTrue(any("Fan 1 Tach" in x and "15975" in x for x in f["evidence"]))
        f = next(f for f in c["findings"] if f["title"] == FANS[0])
        self.assertTrue(any("직후" in x for x in f["evidence"]))
        self.assertEqual(c["flow"]["patterns"], [])

    def test_not_companion(self):
        late = flow.analyze_flow([ev(0, OFF), ev(120, FANS[0], "E")])["incidents"][0]
        self.assertEqual(late["kind"], "unexplained")
        planned = flow.analyze_flow([ev(-5, SHUTDOWN), ev(0, OFF), ev(16, FANS[0], "E")])["incidents"][0]
        self.assertEqual(planned["kind"], "planned")
        before = flow.analyze_flow([ev(-30, FANS[0], "E"), ev(0, OFF)])["incidents"][0]
        self.assertEqual((before["kind"], before["confidence"]), ("fault", "높음"))

    def test_fan_sensor_on_running_server(self):
        sensor = {"name": "Fan 3 Tach", "reading": "0", "unit": "RPM", "status": "cr"}
        self.assertEqual(level(ctx([ev(0, ON)], sensors=[sensor]), "센서 이상"), ["critical"])


class AgeTests(unittest.TestCase):
    def test_old_errors_are_lowered_and_recent_first(self):
        recent, old = BASE + timedelta(days=1), BASE + timedelta(days=91)
        self.assertEqual(level(ctx([ev(0, MEM, "E")], recent), MEM), ["critical"])
        self.assertEqual(level(ctx([ev(0, MEM, "E")], old), MEM), ["warning"])
        events = [ev(0, MEM, "E"), ev(60, OFF)]
        self.assertEqual(level(ctx(events, recent), "흐름:"), ["critical"])
        self.assertEqual(level(ctx(events, old), "흐름:"), ["warning"])
        c = ctx([ev(0, MEM, "E"), ev(3600, CPU.replace("CPUs", "X"), "E")], recent)
        titles = [f["title"] for f in c["findings"] if f["level"] == "critical"]
        self.assertEqual(titles, [CPU.replace("CPUs", "X"), MEM])


if __name__ == "__main__":
    unittest.main()
