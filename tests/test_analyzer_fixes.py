"""짝짓기·날짜·시간대·복구 판정의 집중 회귀 테스트."""
import ast
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from serverlog import core, flow, oslog


UTC = timezone.utc


def event(minutes, msg, sev="I", role=None):
    e = {"ts": datetime(2023, 6, 1, tzinfo=UTC) + timedelta(minutes=minutes),
         "msg": msg, "sev": sev, "id": "test", "kind": "event"}
    if role:
        e.update(kind="os", role=role)
    return e


class PairTests(unittest.TestCase):
    def test_conflicting_serial_never_pairs(self):
        for host in ("same", "different"):
            g = {"host": host, "serial": "OS123"}
            pairs, left = core._pair([{"system": {"host": "same", "serial": "BMC123"}}], [g])
            self.assertIsNone(pairs[0][1])
            self.assertEqual(left, [g])
            self.assertIn("시리얼 번호가 달라", g["pair_note"])

    def test_placeholder_is_unknown(self):
        for serial in ("", "Unknown", "To be filled by O.E.M.", "N/A", "000000"):
            g = {"host": "same", "serial": serial}
            pairs, left = core._pair([{"system": {"host": "same", "serial": "REAL123"}}], [g])
            self.assertIs(pairs[0][1], g)
            self.assertFalse(left)
            self.assertIn("호스트", pairs[0][2])

    def test_serial_match_wins_over_host(self):
        ds = [{"system": {"host": "same", "serial": "AAA"}},
              {"system": {"host": "other", "serial": "BBB"}}]
        g = {"host": "same", "serial": "bbb"}
        pairs, left = core._pair(ds, [g])
        self.assertIsNone(pairs[0][1])
        self.assertIs(pairs[1][1], g)


class YearTests(unittest.TestCase):
    def test_bmc_reference_over_uploaded_mtime_and_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td, "messages")
            p.write_text("Dec 31 23:59:00 node kernel: Linux version test\n"
                         "Jan  1 00:01:00 node kernel: Linux version test\n", encoding="utf-8")
            stamp = datetime(2026, 6, 1).timestamp()
            os.utime(str(p), (stamp, stamp))
            sources = [{"type": "syslog", "path": str(p)}]
            refs = lambda groups: {id(groups[0]): datetime(2023, 1, 2, tzinfo=UTC)}
            g = oslog.load(sources, reference_dates=refs)[0]
            self.assertEqual([l["local"].year for l in g["lines"]], [2022, 2023])
            self.assertIn("BMC", g["meta"]["notes"][0])
            ctx = core.build_ctx(core._os_only_dump(g), g, tz_override=timedelta(0))
            self.assertIn("연도 없는 syslog 연도 추정", ctx["os"]["tz_source"])
            g = oslog.load([{"type": "syslog", "path": str(p)}])[0]
            self.assertEqual(g["lines"][-1]["local"].year, 2026)
            self.assertIn("파일 수정", g["meta"]["notes"][0])

    def test_analyze_all_passes_only_paired_reference(self):
        dump = {"system": {"host": "node", "serial": "A", "collected": None},
                "events": [event(0, "test")]}
        source = type("Source", (), {"dumps": [("root", "parser")], "os_sources": ["source"],
                                   "__enter__": lambda s: s, "__exit__": lambda *a: None})()
        def load(sources, reference_dates):
            a, b = {"host": "node", "serial": "A"}, {"host": "node", "serial": "B"}
            refs = reference_dates([a, b])
            self.assertEqual(refs, {id(a): dump["events"][0]["ts"]})
            return [a]
        with patch.object(core, "DumpSource", return_value=source), \
                patch.object(core, "parse_dump", return_value=dump), \
                patch.object(oslog, "load", side_effect=load), \
                patch.object(core, "build_ctx", return_value={}):
            self.assertEqual(core.analyze_all("test"), [{}])

    def test_sos_reference_has_priority(self):
        with tempfile.TemporaryDirectory() as td:
            logdir = Path(td, "var", "log")
            logdir.mkdir(parents=True)
            (logdir / "messages").write_text("Jun  1 00:00:00 node kernel: Linux version test\n", encoding="utf-8")
            meta = {"host": "node", "serial": "AAA", "ref_local": datetime(2022, 6, 2)}
            with patch.object(oslog, "_sos_meta", return_value=meta):
                g = oslog.load([{"type": "sosreport", "path": td}],
                               ref_utc=datetime(2023, 6, 2, tzinfo=UTC))[0]
            self.assertEqual(g["lines"][0]["local"].year, 2022)
            self.assertIn("sosreport", g["meta"]["notes"][0])


class TimezoneTests(unittest.TestCase):
    def os_data(self, boots):
        return {"lines": [], "boots_wtmp": boots, "meta": {}}

    def test_quarter_hour_offsets(self):
        bmc = datetime(2023, 6, 1, tzinfo=UTC)
        for minutes in (345, 525, 765):
            off = timedelta(minutes=minutes)
            g = self.os_data([bmc.replace(tzinfo=None) + off + timedelta(minutes=2)])
            self.assertEqual(oslog.resolve_tz(g, [bmc])[0], off)

    def test_offset_change_is_visible(self):
        winter = datetime(2023, 1, 1, tzinfo=UTC)
        summer = datetime(2023, 7, 1, tzinfo=UTC)
        g = self.os_data([winter.replace(tzinfo=None) + timedelta(hours=1, minutes=2),
                          summer.replace(tzinfo=None) + timedelta(hours=2, minutes=2)])
        off, source, count = oslog.resolve_tz(g, [winter, summer])
        self.assertTrue(g["meta"]["tz_variable"])
        self.assertIn("DST", source)
        self.assertIn("구간별 확인", source)
        g["meta"]["tz_offset"] = timedelta(hours=2)
        self.assertIn("DST", oslog.resolve_tz(g, [winter, summer])[1])


class RecoveryTests(unittest.TestCase):
    def test_component_matching_and_category_fallback(self):
        for a, b, cat in (("Power Supply 1", "PSU 2", "power"),
                          ("Disk 1", "Drive 2", "storage"),
                          ("DIMM A1", "DIMM A2", "memory"),
                          ("sda", "sdb", "storage")):
            cause = (event(0, a), (flow.CAUSE, cat))
            self.assertFalse(flow._recovery_matches(cause, (event(1, b), (flow.RESOLVE, cat))))
            self.assertTrue(flow._recovery_matches(cause, (event(1, a), (flow.RESOLVE, cat))))
        self.assertTrue(flow._recovery_matches((event(0, "power warning"), (flow.CAUSE, "power")),
                                              (event(1, "power recovered"), (flow.RESOLVE, "power"))))

    def test_wrong_psu_does_not_resolve_incident(self):
        ev = [event(0, "Power Supply 1 has lost input", "E"),
              event(1, "Host Power has been turned off"),
              event(2, "Power Supply 2 has returned to a Normal Input"),
              event(3, "Host Power has been turned on")]
        i = flow.analyze_flow(ev)["incidents"][0]
        self.assertFalse(any("원인 후보가 복구" in n for n in i["notes"]))
        self.assertTrue(any("전원 복원 기준" in n for n in i["notes"]))

    def test_wrong_dimm_does_not_resolve_pattern(self):
        ev = [event(0, "DIMM A1 has failed", "E"), event(1, "DIMM A2 has recovered")]
        patterns = flow.analyze_flow(ev)["patterns"]
        self.assertIn("복구 기록 없음", patterns[0]["interp"])

    def test_boot_does_not_mean_service_recovery(self):
        ev = [event(0, "Host Power has been turned off"),
              event(5, "Linux version test", role=(flow.BOOT, "os_boot"))]
        i = flow.analyze_flow(ev)["incidents"][0]
        text = " ".join(i["notes"])
        self.assertIn("OS 부팅 기준", text)
        self.assertNotIn("서비스 중단(OS 기준)", text)
        self.assertIn("서비스 복구 시각은", text)

    def test_link_does_not_repeat_outcome(self):
        ev = [event(0, "Power Supply 1 has lost input", "E"),
              event(46, "Host Power has been turned off")]
        f = {"title": ev[0]["msg"], "evidence": []}
        flow.link_findings([f], flow.analyze_flow(ev))
        self.assertEqual(f["evidence"][0].count("전원 꺼짐"), 1)


class CompatibilityTests(unittest.TestCase):
    def test_python36_syntax(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("serverlog/core.py", "servercommon/osrules.py"):
            ast.parse((root / name).read_text(encoding="utf-8"), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
