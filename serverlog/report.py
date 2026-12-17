"""분석 결과 → 단일 HTML 리포트 (외부 파일 없이 열림)."""

import html
import json
import re
from collections import Counter
from datetime import datetime

from . import APP_NAME, __version__
from .core import SEV_LABEL, fmt_ts
from .ui import CSS as UI_CSS, BRAND

LEVEL_META = {
    "critical": ("심각", "!"),
    "warning": ("주의", "▲"),
    "info": ("참고", "i"),
}


def esc(v):
    return html.escape(str(v if v is not None else ""))


def _is_os_only(ctx):
    osi = ctx.get("os")
    if ctx.get("parser") == "os":
        return True
    return bool(osi) and not any(e.get("kind") != "os" for e in ctx["events"]) \
        and not ctx["firmware"] and not ctx["sensors"]


def render_summary(ctx, inc_ids, off=None):
    """리포트 최상단 핵심 요약 (전원 상태 · 최근 주요 사건 추정 · 심각/주의 건수)."""
    sysi = ctx["system"]
    os_only = _is_os_only(ctx)
    lvl_count = Counter(f["level"] for f in ctx["findings"])

    # (a) 수집 시점 서버 전원 상태
    power_raw = (sysi.get("power") or "").strip()
    if not power_raw:
        power_cls, power_pill, power_val = "is-unknown", "확인 안 됨", "확인 안 됨"
        power_sub = "OS 로그 단독 분석 (BMC 전원 기록 없음)" if os_only else "수집된 기록에 전원 상태 정보가 없습니다."
    elif re.search(r"\boff\b|꺼짐", power_raw, re.I):
        power_cls, power_pill, power_val = "is-off", "! 전원 꺼짐", power_raw
        power_sub = "수집 시점에 서버 전원이 꺼져 있었습니다."
    elif re.search(r"\bon\b|켜짐", power_raw, re.I):
        power_cls, power_pill, power_val = "is-on", "전원 켜짐", power_raw
        power_sub = "전원 상태만 뜻합니다. OS가 응답하는지는 따로 확인하세요."
    else:
        power_cls, power_pill, power_val = "is-unknown", "상태 기록", power_raw
        power_sub = "수집 시점 기준 기록 값"

    power_html = (
        '<div class="sum-card sum-power %s">'
        '<div class="sum-label">수집 시점 서버 전원</div>'
        '<span class="power-pill">%s</span>'
        '<div class="sum-value">%s</div>'
        '<div class="sum-sub">%s</div>'
        '</div>' % (power_cls, esc(power_pill), esc(power_val), esc(power_sub))
    )

    # (b) 가장 최근의 장애 추정 또는 원인 미상 사건
    flow = ctx.get("flow")
    incs = (flow or {}).get("incidents") or []
    key_incs = [i for i in incs if i["kind"] in ("fault", "unexplained")]
    if key_incs:
        latest = max(key_incs, key=lambda i: i["start"])
        klabel, kcolor = KIND_META[latest["kind"]]
        target_id = inc_ids.get(id(latest), "flow")
        ts_str = "%s UTC%s" % (fmt_ts(latest["start"]), _local(latest["start"], off))
        inc_html = (
            '<div class="sum-card sum-incident k-%s" style="--kc:%s">'
            '<div class="sum-label">최근 주요 사건 (추정)</div>'
            '<div class="sum-inc-head"><span class="kbadge">%s</span>'
            '<span class="mono">%s</span></div>'
            '<div class="sum-value">%s</div>'
            '<p class="sum-inc-verdict">%s</p>'
            '<a class="sum-link" href="#%s">해당 사건 보기 &rarr;</a>'
            '</div>'
            % (esc(latest["kind"]), kcolor, esc(klabel), esc(ts_str),
               esc(latest["headline"]), esc(latest["verdict"]), esc(target_id))
        )
    elif incs:
        latest_p = max(incs, key=lambda i: i["start"])
        target_id = inc_ids.get(id(latest_p), "flow")
        ts_str = "%s UTC%s" % (fmt_ts(latest_p["start"]), _local(latest_p["start"], off))
        inc_html = (
            '<div class="sum-card sum-incident k-none">'
            '<div class="sum-label">최근 주요 사건 (추정)</div>'
            '<div class="sum-value">장애 추정·원인 미상 사건 없음</div>'
            '<div class="sum-sub">계획 작업으로 추정되는 사건 %d건만 확인되었습니다 (최근 %s).</div>'
            '<a class="sum-link" href="#%s">최근 계획 작업 사건 보기 &rarr;</a>'
            '</div>' % (len(incs), esc(ts_str), esc(target_id))
        )
    elif flow is not None:
        empty_sub = ("수집된 OS 로그에서 전원 꺼짐·재시작 등의 서비스 중단 사건이 추정되지 않았습니다."
                     if os_only else
                     "수집된 기록에서 전원 꺼짐·재시작 등의 서비스 중단 사건이 추정되지 않았습니다.")
        link_href = "#findings" if ctx["findings"] else "#events"
        link_text = "발견 사항 보기" if ctx["findings"] else "전체 이벤트 보기"
        inc_html = (
            '<div class="sum-card sum-incident k-none">'
            '<div class="sum-label">최근 주요 사건 (추정)</div>'
            '<div class="sum-value">확인된 서비스 중단 사건 없음</div>'
            '<div class="sum-sub">%s</div>'
            '<a class="sum-link" href="%s">%s &rarr;</a>'
            '</div>' % (esc(empty_sub), link_href, esc(link_text))
        )
    else:
        inc_html = (
            '<div class="sum-card sum-incident k-none">'
            '<div class="sum-label">최근 주요 사건 (추정)</div>'
            '<div class="sum-value">사건 흐름 분석 결과 없음</div>'
            '<div class="sum-sub">흐름 분석에 포함된 사건 기록이 없습니다.</div>'
            '<a class="sum-link" href="#events">전체 이벤트 보기 &rarr;</a>'
            '</div>'
        )

    # (c) 발견 사항 심각/주의 건수
    n_crit = lvl_count["critical"]
    n_warn = lvl_count["warning"]
    n_info = lvl_count["info"]
    f_cls = "has-crit" if n_crit else ("has-warn" if n_warn else "is-clear")
    f_sub = ("참고 %d건 · 자동 규칙 기준 추정" % n_info if (n_crit or n_warn)
             else "심각·주의 이상 징후 없음 (참고 %d건)" % n_info)
    findings_sum_html = (
        '<div class="sum-card sum-findings %s">'
        '<div class="sum-label">발견 사항 (심각 / 주의)</div>'
        '<div class="sum-counts">'
        '<span class="sum-stat%s">심각 <strong>%d</strong>건</span>'
        '<span class="sum-stat%s">주의 <strong>%d</strong>건</span>'
        '</div>'
        '<div class="sum-sub">%s</div>'
        '<a class="sum-link" href="#findings">발견 사항 보기 &rarr;</a>'
        '</div>'
        % (f_cls, " st-crit" if n_crit else "", n_crit, " st-warn" if n_warn else "", n_warn, esc(f_sub))
    )

    return ('<section class="exec-summary" id="summary" aria-label="요약">'
            '<h2>요약</h2><div class="summary-grid">%s%s%s</div></section>'
            % (power_html, inc_html, findings_sum_html))


def render_html(ctx, src_name, nav=""):
    """nav: 헤더 위에 넣을 HTML (웹 화면에서 '새 분석' 링크 등)."""
    sysi = ctx["system"]
    events = ctx["events"]
    sev_count = Counter(e["sev"] for e in events if e["kind"] in ("event", "os"))
    lvl_count = Counter(f["level"] for f in ctx["findings"])

    title_host = sysi.get("host") or sysi.get("serial") or src_name
    model = sysi.get("model", "")
    if sysi.get("machine_type"):
        model = "%s (%s)" % (model, sysi["machine_type"]) if model else sysi["machine_type"]

    def kv(label, value):
        return '<div class="kv"><dt>%s</dt><dd>%s</dd></div>' % (esc(label), esc(value or "-"))

    fw_kv = "".join(kv(f["component"], "%s (%s)" % (f["version"], f["build"]) if f["build"] else f["version"])
                    for f in ctx["firmware"] if f["role"] in ("active", ""))
    collected = sysi.get("collected")
    head_kv = "".join([
        kv("벤더 / 형식", ("%s %s" % (ctx["vendor"], ctx["format"])).strip()),
        kv("모델", model),
        kv("시리얼", sysi.get("serial")),
        kv("UUID", sysi.get("uuid")),
        kv("시스템 상태", sysi.get("power")),
        kv("수집 시각", fmt_ts(collected) + " UTC" if collected else sysi.get("clock")),
        kv("위치", sysi.get("location")),
    ]) + fw_kv
    osi = ctx.get("os")
    if osi:
        head_kv += "".join([
            kv("OS", " / ".join(x for x in (osi["release"], osi["kernel"]) if x)),
            kv("OS 호스트", osi["host"]),
            kv("OS 시간대", "%s (%s)" % (osi["tz"], osi["tz_source"])),
        ])

    def tile(label, value, sub="", cls=""):
        return ('<div class="tile %s"><div class="tile-label">%s</div>'
                '<div class="tile-value">%s</div><div class="tile-sub">%s</div></div>'
                % (cls, esc(label), esc(value), esc(sub)))

    period = ""
    if ctx["ev_first"]:
        period = "%s ~ %s" % (ctx["ev_first"].strftime("%Y-%m-%d"), ctx["ev_last"].strftime("%Y-%m-%d"))
    tiles = "".join([
        tile("발견 사항", len(ctx["findings"]),
             "심각 %d · 주의 %d · 참고 %d" % (lvl_count["critical"], lvl_count["warning"], lvl_count["info"])),
        tile("Error 이벤트", sev_count["E"], "", "t-crit" if sev_count["E"] else ""),
        tile("Warning 이벤트", sev_count["W"], "", "t-warn" if sev_count["W"] else ""),
        tile("Info 이벤트", sev_count["I"]),
        tile("이벤트 기간", "%d일" % ((ctx["ev_last"] - ctx["ev_first"]).days + 1)
             if ctx["ev_first"] else "-", period + " (UTC)" if period else ""),
    ])

    if ctx["findings"]:
        items = []
        for f in ctx["findings"]:
            label, icon = LEVEL_META[f["level"]]
            extra = ""
            if f["why"]:
                extra += '<p class="why"><b>해설</b> %s</p>' % esc(f["why"])
            if f["action"]:
                extra += '<p class="why why-action"><b>권장 조치</b> %s</p>' % esc(f["action"])
            if f["evidence"]:
                extra += '<ul class="f-evidence">%s</ul>' % "".join("<li>%s</li>" % esc(x) for x in f["evidence"])
            items.append(
                '<li class="finding f-%s"><span class="badge b-%s"><span class="ico" aria-hidden="true">%s</span>%s</span>'
                '<div class="f-body"><div class="f-title">%s</div><div class="f-detail">%s</div>%s</div></li>'
                % (f["level"], f["level"], icon, label, esc(f["title"]), esc(f["detail"]), extra))
        cnt = Counter(f["level"] for f in ctx["findings"])
        bar = "".join(
            '<button type="button" class="ff b-%s" data-level="%s" aria-pressed="true">'
            '<span class="ff-dot" aria-hidden="true"></span><span>%s</span>'
            '<span class="ff-cnt">%d</span></button>'
            % (lv, lv, LEVEL_META[lv][0], cnt[lv]) for lv in ("critical", "warning", "info") if cnt[lv])
        findings_html = ('<div class="ffilter" role="group" aria-label="등급별로 보기">%s</div>'
                         '<ul class="findings">%s</ul>' % (bar, "".join(items)))
    else:
        findings_html = '<p class="empty">자동 규칙으로 찾은 이상 징후가 없습니다.</p>'

    grp_rows = "".join(
        '<tr><td><span class="sev s-%s">%s</span></td><td class="mono">%s</td><td>%s</td>'
        '<td class="num">%d</td><td class="mono">%s</td><td class="mono">%s</td></tr>'
        % (g["sev"], SEV_LABEL.get(g["sev"], g["sev"]), esc(g["id"] or "-"), esc(g["msg"]),
           g["count"], fmt_ts(g["first"]), fmt_ts(g["last"]))
        for g in ctx["groups"])

    def sensor_cls(s):
        st = s["status"].lower()
        if s.get("discrete") or st in ("ok", "na", ""):
            return ""
        return "row-crit" if st in ("cr", "nr") else "row-warn"

    sensor_rows = "".join(
        '<tr class="%s"><td>%s</td><td class="num">%s</td><td>%s</td><td>%s</td>'
        '<td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td></tr>'
        % (sensor_cls(s), esc(s["name"]), esc(s["reading"]), esc(s["unit"]), esc(s["status"]),
           esc(s.get("lcr")), esc(s.get("lnc")), esc(s.get("unc")), esc(s.get("ucr")))
        for s in ctx["sensors"])

    fw_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td class='mono'>%s</td><td>%s</td></tr>"
        % (esc(f["name"]), esc(f["version"]), esc(f["build"]), esc(f["date"])) for f in ctx["firmware"])

    fru_rows = "".join(
        "<tr class='%s'><td>%s</td><td class='mono'>%s</td><td class='mono'>%s</td><td>%s</td></tr>"
        % ("" if f["present"] else "row-muted", esc(f["name"]), esc(f["id"]), esc(f["entity"]),
           "장착" if f["present"] else "미장착")
        for f in ctx["fru"])

    sys_rows = "".join(
        '<tr><td>%s</td><td>%s</td><td class="num">%d</td><td class="mono">%s</td><td class="mono">%s</td>'
        '<td class="mono small">%s</td></tr>'
        % (esc(g["proc"]), esc(g["pattern"]), g["count"], esc(g["first"].replace("T", " ")),
           esc(g["last"].replace("T", " ")), esc(", ".join(g["files"])))
        for g in ctx["log_patterns"][:100])
    sys_files = "".join(
        '<tr><td class="mono">%s</td><td class="num">%d</td><td class="num">%d</td><td class="mono">%s</td>'
        '<td class="mono">%s</td></tr>'
        % (esc(f["file"]), f["lines"], f["errors"], esc((f["first"] or "").replace("T", " ")),
           esc((f["last"] or "").replace("T", " "))) for f in ctx["log_files"])

    flow = ctx.get("flow")
    incs = (flow or {}).get("incidents") or []
    inc_ids = {id(inc): "inc-%d" % idx for idx, inc in enumerate(incs, 1)}
    os_off = (osi or {}).get("tz_offset")

    # 사이드바·모바일 빠른 이동 메뉴는 표시되는 섹션 기준으로 번호를 항상 이어지게 만든다
    nav_items = [("#summary", "요약")]
    if flow:
        nav_items.append(("#flow", "사건 흐름"))
    nav_items.append(("#findings", "발견 사항"))
    if osi:
        nav_items.append(("#oslog", "OS 로그"))
    nav_items.extend([
        ("#timeline", "타임라인"),
        ("#events", "전체 이벤트"),
        ("#system", "장비·수집 정보"),
    ])
    side_nav = "".join(
        '<a%s href="%s"><b>%02d</b> %s</a>'
        % (' class="active" aria-current="location"' if idx == 1 else '', href, idx, esc(label))
        for idx, (href, label) in enumerate(nav_items, 1))
    quick_nav = "".join(
        '<a%s href="%s">%s</a>'
        % (' class="active" aria-current="location"' if idx == 1 else '', href, esc(label))
        for idx, (href, label) in enumerate(nav_items, 1))

    if _is_os_only(ctx):
        eyebrow = "OS LOG INCIDENT REPORT"
    elif osi:
        eyebrow = "BMC + OS INCIDENT REPORT"
    else:
        eyebrow = "BMC INCIDENT REPORT"

    data = {
        "unit": ctx["bucket_unit"],
        "buckets": ctx["buckets"],
        "incidents": [{"d": i["start"].strftime("%Y-%m-%d"), "k": i["kind"], "h": i["headline"]}
                      for i in incs],
        "events": [{"t": fmt_ts(e["ts"]), "s": e["sev"], "id": e["id"], "m": e["msg"], "k": e["kind"]}
                   for e in events],
    }
    data_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    files_used = "".join("<li class='mono'>%s</li>" % esc(f) for f in sorted(set(ctx["files_used"])))

    return HTML_TEMPLATE.format(
        nav=nav,
        ui_css=UI_CSS,
        brand=BRAND,
        side_nav=side_nav,
        quick_nav=quick_nav,
        eyebrow=eyebrow,
        summary_section=render_summary(ctx, inc_ids, os_off),
        flow_section=render_flow(flow, os_off, inc_ids),
        os_section=render_os(osi),
        title=esc("%s 로그 분석" % title_host),
        host=esc(title_host),
        src=esc(src_name),
        gen=esc(datetime.now().strftime("%Y-%m-%d %H:%M")),
        app=esc(APP_NAME),
        version=__version__,
        head_kv=head_kv,
        tiles=tiles,
        findings=findings_html,
        unit_label={"day": "일별", "week": "주별", "month": "월별"}[ctx["bucket_unit"]],
        grp_rows=grp_rows or '<tr><td colspan="6" class="empty">이벤트 없음</td></tr>',
        n_events=len(events),
        sensor_rows=sensor_rows or '<tr><td colspan="8" class="empty">센서 데이터 없음</td></tr>',
        fw_rows=fw_rows or '<tr><td colspan="4" class="empty">-</td></tr>',
        fru_rows=fru_rows or '<tr><td colspan="4" class="empty">-</td></tr>',
        fru_summary=esc("장착 %d / 전체 %d" % (sum(f["present"] for f in ctx["fru"]), len(ctx["fru"]))),
        sys_rows=sys_rows or '<tr><td colspan="6" class="empty">오류 패턴 없음</td></tr>',
        sys_files=sys_files or '<tr><td colspan="5" class="empty">-</td></tr>',
        n_patterns=len(ctx["log_patterns"]),
        files_used=files_used,
        data_json=data_json,
    )


KIND_META = {
    "fault": ("장애 추정", "var(--crit)"),
    "unexplained": ("원인 미상", "var(--serious)"),
    "planned": ("계획 작업", "var(--accent)"),
}


def _local(ts, off):
    if off is None:
        return ""
    from .oslog import fmt_offset
    return " · 현지 %s (%s)" % ((ts + off).strftime("%m-%d %H:%M:%S"), fmt_offset(off))


def _incident_card(i, open_chain, off=None, anchor_id=None):
    label, color = KIND_META[i["kind"]]
    conf = '<span>판정 신뢰도 %s</span>' % esc(i["confidence"]) if i["confidence"] else ""
    work = "<span>· 작업 기간</span>" if i.get("work_period") else ""
    notes = "".join("<li>%s</li>" % esc(n) for n in i["notes"])
    rows = []
    for r in i["chain"]:
        if "gap" in r:
            rows.append(
                '<tr class="chain-gap"><td class="chain-rel"></td>'
                '<td class="chain-rail" aria-hidden="true"></td>'
                '<td class="chain-main">… %d행 생략 …</td></tr>' % r["gap"])
            continue
        extra = ""
        if r["count"] > 1:
            extra = ' <span class="small">×%d (%s ~ %s)</span>' % (
                r["count"], fmt_ts(r["first"])[5:], fmt_ts(r["last"])[5:])
        src_val = r.get("src", "BMC")
        sev_label = SEV_LABEL.get(r["sev"], r["sev"])
        rows.append(
            '<tr class="%s"><td class="chain-rel">%s</td>'
            '<td class="chain-rail"><span class="sev s-%s" title="%s"><span class="sr-only">%s</span></span></td>'
            '<td class="chain-main"><div class="chain-entry">'
            '<span class="chain-meta"><span class="src src-%s">%s</span>'
            '<span class="role role-%s">%s</span></span>'
            '<span class="chain-msg">%s%s</span></div></td></tr>'
            % ("anchor" if r["is_anchor"] else "", esc(r["rel"]),
               esc(r["sev"]), esc(sev_label), esc(sev_label),
               esc(src_val.lower()), esc(src_val),
               esc(r["role"]), esc(r["role_label"]),
               esc(r["msg"]), extra))
    chain = ('<details %s><summary>사건 전후 흐름 (%d행, 기준 = %s)</summary><div class="tbl-wrap">'
             '<table class="chain"><tbody>%s</tbody></table></div></details>'
             % ("open" if open_chain else "", len(i["chain"]), esc(fmt_ts(i["start"])), "".join(rows)))
    id_attr = ' id="%s"' % esc(anchor_id) if anchor_id else ""
    return ('<div class="inc k-%s"%s style="--kc:%s"><div class="inc-head"><span class="kbadge">%s</span>'
            '<span class="mono">%s UTC%s</span>%s%s</div><div class="inc-title">%s</div>'
            '<p class="inc-verdict">%s</p>%s%s</div>'
            % (esc(i["kind"]), id_attr, color, esc(label), esc(fmt_ts(i["start"])), esc(_local(i["start"], off)),
               conf, work, esc(i["headline"]), esc(i["verdict"]),
               '<ul class="inc-notes">%s</ul>' % notes if notes else "", chain))


def render_flow(flow, off=None, inc_ids=None):
    if not flow:
        return ""
    from .flow import fmt_dur
    inc_ids = inc_ids or {}
    sm = flow["summary"]
    incs = flow["incidents"]
    order = {"fault": 0, "unexplained": 1, "planned": 2}
    # 계획 작업이라도 정상 종료 없이 강제로 재시작했다면 펼쳐서 보여준다
    main = [i for i in incs if i["kind"] == "fault" or i.get("forced")
            or (i["kind"] != "planned" and not i.get("work_period"))]
    side = [i for i in incs if i not in main]
    main.sort(key=lambda i: (order[i["kind"]], -i["start"].timestamp()))
    side.sort(key=lambda i: -i["start"].timestamp())

    # 사건 건수는 지표 카드 한 곳에만 표시하고, 추가 참고 지표만 칩으로 붙인다
    metrics = "".join(
        '<div class="incident-metric"%s><label>%s</label><strong>%d</strong></div>' % (
            ' style="--mc:var(%s)"' % color if color else '', label, sm.get(key, 0))
        for key, label, color in (
            ("incidents", "전체 사건", ""),
            ("fault", "장애 추정", "--crit"),
            ("unexplained", "원인 미상", "--serious"),
            ("planned", "계획 작업", "--accent"),
        ))
    extra_chips = []
    if sm.get("ac_loss"):
        extra_chips.append("AC 전원 끊김 추정 %d건" % sm["ac_loss"])
    if sm.get("downtime"):
        extra_chips.append("기록상 꺼져 있던 시간 합계 %s" % fmt_dur(sm["downtime"]))

    out = ['<section id="flow"><h2>사건 흐름 분석 <small>결과 이벤트(전원 꺼짐·재시작 등)를 기준으로 '
           '직전 원인과 이후 복구 과정을 엮어 추정 판정</small></h2>',
           '<div class="incident-metrics">%s</div>' % metrics]
    if extra_chips:
        out.append('<div class="flow-sum">%s</div>'
                   % "".join('<span class="chip">%s</span>' % esc(c) for c in extra_chips))
    if flow["notes"]:
        out.append('<details class="flow-context"><summary>분석 범위·작업 기간 참고 사항</summary>'
                   '<ul class="flow-notes">%s</ul></details>'
                   % "".join("<li>%s</li>" % esc(n) for n in flow["notes"]))
    if not incs:
        out.append('<p class="empty">전원 꺼짐·재시작 같은 서비스 중단 기록이 없습니다.</p>')
    # 같은 판정이 반복되는 원인 미상 사건은 한 묶음으로 접어 긴 목록을 줄인다
    groups, seen = [], {}
    for i in main:
        key = (i["kind"], i["headline"]) if i["kind"] == "unexplained" else id(i)
        if key in seen:
            seen[key].append(i)
        else:
            seen[key] = [i]
            groups.append(seen[key])
    for g in groups:
        if len(g) == 1:
            out.append(_incident_card(g[0], open_chain=g[0]["kind"] == "fault", off=off,
                                      anchor_id=inc_ids.get(id(g[0]))))
            continue
        label, color = KIND_META[g[0]["kind"]]
        starts = sorted(i["start"] for i in g)
        out.append('<details class="inc-group k-%s" style="--kc:%s"><summary><span class="kbadge">%s</span> '
                   '<b>%s</b> <span class="small">%d건 · %s ~ %s UTC</span></summary>%s</details>'
                   % (esc(g[0]["kind"]), color, esc(label), esc(g[0]["headline"]), len(g),
                      esc(fmt_ts(starts[0])[:10]), esc(fmt_ts(starts[-1])[:10]),
                      "".join(_incident_card(i, False, off, anchor_id=inc_ids.get(id(i))) for i in g)))
    if side:
        out.append('<details class="more"><summary>계획 작업·작업 기간 사건 %d건 펼치기</summary>%s</details>'
                   % (len(side), "".join(_incident_card(i, False, off, anchor_id=inc_ids.get(id(i))) for i in side)))
    if flow["patterns"]:
        rows = "".join(
            '<tr><td class="mono">%s<br>~ %s</td><td>%s</td><td class="num">%d</td>'
            '<td>%s<div class="small">%s</div></td></tr>'
            % (esc(fmt_ts(p["first"])), esc(fmt_ts(p["last"])), esc(", ".join(p["cats"])), p["count"],
               esc(p["interp"]), esc(p["title"]))
            for p in flow["patterns"])
        out.append('<h2 style="margin-top:20px">서비스 영향 없는 이상 구간 '
                   '<small>사건으로 이어지지 않은 경고 묶음</small></h2>'
                   '<div class="tbl-wrap"><table><thead><tr><th>기간 (UTC)</th><th>분류</th>'
                   '<th class="num">건수</th><th>해석</th></tr></thead><tbody>%s</tbody></table></div>' % rows)
    out.append("</section>")
    return "\n".join(out)


def render_os(osi):
    if not osi:
        return ""
    from .oslog import fmt_offset
    off = osi["tz_offset"]

    def loc(ts):
        return (ts + off).strftime("%Y-%m-%d %H:%M") if ts else "-"

    period = "%s ~ %s (현지)" % (osi["first_local"].strftime("%Y-%m-%d %H:%M"),
                                osi["last_local"].strftime("%Y-%m-%d %H:%M")) if osi["first_local"] else "-"
    info = [
        ("OS", " / ".join(x for x in (osi["release"], osi["kernel"]) if x) or "-"),
        ("호스트 / 시리얼", "%s / %s" % (osi["host"] or "-", osi["serial"] or "-")),
        ("시간대", "%s · 근거: %s · BMC 부팅 기록과 맞은 OS 부팅 %d건"
         % (fmt_offset(off), osi["tz_source"], osi["tz_matches"])),
        ("syslog 기간", "%s · %s줄" % (period, format(osi["n_lines"], ","))),
    ]
    if osi["pair_note"]:
        info.append(("BMC 덤프와 짝", osi["pair_note"]))
    kv = "".join('<div class="kv"><dt>%s</dt><dd>%s</dd></div>' % (esc(k), esc(v)) for k, v in info)

    how = {True: "정상 종료", False: "비정상(정상 종료 기록 없음)", None: "알 수 없음"}
    boot_rows = "".join(
        '<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td><td class="mono">%s</td><td class="small">%s</td></tr>'
        % (esc(loc(b["ts"])), esc(fmt_ts(b["ts"])), esc(how[b.get("graceful")]),
           esc(loc(b.get("prev_last"))), "last(wtmp)" if b.get("wtmp") else "syslog")
        for b in osi["boots"][:30])
    pat_rows = "".join(
        '<tr><td><span class="sev s-%s">%s</span></td><td>%s</td><td>%s</td><td>%s</td><td class="num">%d</td>'
        '<td class="mono">%s</td><td class="mono">%s</td></tr>'
        % (p["sev"], SEV_LABEL.get(p["sev"], p["sev"]), esc(p["cat"]), esc(p["proc"]), esc(p["pattern"]),
           p["count"], esc(loc(p["first"])), esc(loc(p["last"])))
        for p in osi["patterns"][:60])
    files = "".join('<tr><td class="mono">%s</td><td>%s</td><td class="num">%s</td></tr>'
                    % (esc(f["file"]), esc(f["type"]), esc(f.get("lines", "-"))) for f in osi["files"])
    auto = ""
    if osi["auto_logins"]:
        auto = ('<p class="hint">반복되는 자동 SSH 접속은 흐름에서 뺐습니다 (부팅 전후 1시간은 남김): %s</p>'
                % esc(", ".join("%s@%s %d회" % (u, h, n) for u, h, n in osi["auto_logins"][:6])))
    return ('<section id="oslog"><h2>OS 로그 <small>BMC 로그와 같은 시간축(UTC)으로 맞춰 흐름 분석에 함께 사용</small></h2>'
            '<dl class="grid">%s</dl>%s'
            '<h2 style="margin-top:18px">OS 부팅 이력 <small>최근 30건 · 직전 종료 방식</small></h2>'
            '<div class="tbl-wrap"><table><thead><tr><th>부팅 (현지)</th><th>부팅 (UTC)</th><th>직전 종료</th>'
            '<th>직전 마지막 OS 기록 (현지)</th><th>출처</th></tr></thead><tbody>%s</tbody></table></div>'
            '<h2 style="margin-top:18px">OS 오류·경고 패턴</h2>'
            '<div class="tbl-wrap scroll"><table><thead><tr><th>등급</th><th>분류</th><th>프로세스</th><th>패턴</th>'
            '<th class="num">건수</th><th>최초 (현지)</th><th>최근 (현지)</th></tr></thead><tbody>%s</tbody></table></div>'
            '<details><summary>읽은 OS 로그 파일 %d개</summary><div class="tbl-wrap"><table><thead><tr><th>파일</th>'
            '<th>형식</th><th class="num">줄 수</th></tr></thead><tbody>%s</tbody></table></div></details></section>'
            % (kv, auto, boot_rows or '<tr><td colspan="5" class="empty">부팅 기록 없음</td></tr>',
               pat_rows or '<tr><td colspan="7" class="empty">오류·경고 없음</td></tr>', len(osi["files"]), files))


HTML_TEMPLATE = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
/* 테마 색(--page, --ink 등)과 공통 토큰은 serverlog/ui.py 에서 정의한다 */
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--page); color: var(--ink); }}
section {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg);
  padding: var(--space-5); margin-top: var(--space-5); }}
dl.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 10px 24px; margin: 0; }}
.kv dt {{ color: var(--muted); font-size: var(--text-xs); }}
.kv dd {{ margin: 0; word-break: break-all; font-size: var(--text-sm); }}
.tiles {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: var(--space-3);
  margin-top: var(--space-5); }}
.tile {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-md); padding: var(--space-3) var(--space-4); }}
.tile-label {{ color: var(--ink-2); font-size: var(--text-xs); }}
.tile-value {{ font-size: 24px; font-weight: 700; font-variant-numeric: tabular-nums; }}
.tile-sub {{ color: var(--muted); font-size: var(--text-xs); min-height: 1em; }}
.tile.t-crit {{ border-left: 4px solid var(--crit); }}
.tile.t-warn {{ border-left: 4px solid var(--warn); }}
.legend {{ display: flex; gap: var(--space-4); flex-wrap: wrap; font-size: var(--text-xs); color: var(--ink-2); margin-bottom: var(--space-2); }}
.legend span.mk::before {{ width: 0; height: 0; border-radius: 0; background: none;
  border-left: 5px solid transparent; border-right: 5px solid transparent; border-top: 8px solid var(--c); }}
.role {{ display: inline-block; font-size: var(--text-xs); padding: 1px 7px; border-radius: var(--radius-sm); border: 1px solid var(--border);
  white-space: nowrap; color: var(--ink-2); background: var(--surface); }}
.role-cause {{ border-color: var(--warn); color: var(--warn); }}
.role-outcome {{ border-color: var(--crit); color: var(--crit); font-weight: 600; }}
.role-action, .role-login {{ border-color: var(--accent); color: var(--accent); }}
.role-resolve, .role-boot {{ border-color: var(--good); color: var(--good); }}
.src {{ display: inline-block; font-size: var(--text-xs); font-weight: 700; padding: 1px 6px; border-radius: var(--radius-sm);
  color: var(--ink-2); background: var(--page); border: 1px solid var(--border); }}
.src-os {{ color: var(--accent); border-color: var(--accent); background: var(--accent-bg); }}
details.more > summary {{ margin-top: var(--space-2); }}
.inc-group {{ border: 1px solid var(--border); border-left: 4px solid var(--kc); border-radius: var(--radius-md);
  padding: var(--space-3) var(--space-4); margin-bottom: var(--space-3); background: var(--surface); }}
.inc-group > summary {{ cursor: pointer; }}
.inc-group[open] > summary {{ margin-bottom: var(--space-3); }}
.inc-group .inc {{ margin-left: var(--space-1); }}
@media print {{ .ffilter {{ display: none; }} .finding.f-hide {{ display: flex; }} }}
.legend span::before {{ content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 2px;
  margin-right: 6px; vertical-align: -1px; background: var(--c); }}
.chart {{ position: relative; }}
.chart svg {{ display: block; width: 100%; height: 240px; }}
.chart .grid line {{ stroke: var(--grid); }}
.chart .axis text {{ fill: var(--muted); font-size: var(--text-xs); }}
.chart .baseline {{ stroke: var(--axis); }}
.chart .hit {{ fill: transparent; cursor: pointer; }}
.chart .hit:hover {{ fill: var(--grid); fill-opacity: .5; }}
.tip {{ position: absolute; pointer-events: none; background: var(--surface); color: var(--ink);
  border: 1px solid var(--border); border-radius: var(--radius-md); padding: var(--space-2) 10px; font-size: var(--text-xs);
  box-shadow: var(--shadow-tip); white-space: nowrap; display: none; z-index: 2; }}
.tip .row {{ display: flex; justify-content: space-between; gap: var(--space-4); }}
.tip .row i {{ display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 6px; }}
.hint {{ color: var(--muted); font-size: var(--text-xs); margin-top: 6px; }}
.tbl-wrap {{ overflow-x: auto; }}
table {{ width: 100%; border-collapse: collapse; font-size: var(--text-sm); }}
th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--grid); vertical-align: top; }}
th {{ color: var(--ink-2); font-weight: 600; position: sticky; top: 0; background: var(--surface); white-space: nowrap; }}
td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
.mono {{ font-family: var(--font-mono); font-size: var(--text-xs); white-space: nowrap; }}
.small {{ font-size: var(--text-xs); color: var(--muted); }}
.sev {{ display: inline-block; min-width: 62px; font-size: var(--text-xs); font-weight: 600; white-space: nowrap; }}
.sev::before {{ content: ""; display: inline-block; width: 8px; height: 8px; border-radius: var(--radius-pill);
  margin-right: 6px; background: var(--info); }}
.s-E::before {{ background: var(--crit); }}
.s-W::before {{ background: var(--warn); }}
.row-crit td {{ background: var(--crit-bg); }}
.row-warn td {{ background: var(--warn-bg); }}
.row-muted td {{ color: var(--muted); }}
.controls {{ display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-4); align-items: center; margin-bottom: var(--space-3); }}
.controls input[type=search] {{ flex: 1 1 260px; min-height: var(--btn-h); padding: 0 var(--space-3); border-radius: var(--radius-md); border: 1px solid var(--axis);
  background: var(--page); color: var(--ink); font-size: var(--text-sm); }}
.controls label {{ font-size: var(--text-sm); color: var(--ink-2); white-space: nowrap; }}
.controls button {{ padding: 0 var(--space-3); min-height: var(--btn-h); border-radius: var(--radius-md); border: 1px solid var(--axis); background: var(--page);
  color: var(--ink); font-size: var(--text-sm); cursor: pointer; }}
.controls select {{ min-height: var(--btn-h); padding: 0 var(--space-2); border-radius: var(--radius-md); border: 1px solid var(--axis); background: var(--page);
  color: var(--ink); font-size: var(--text-sm); max-width: 240px; }}
.more-row {{ text-align: center; margin-top: var(--space-3); }}
.more-row button {{ padding: 0 var(--space-4); min-height: var(--btn-h); border-radius: var(--radius-md); border: 1px solid var(--axis); background: var(--page);
  color: var(--ink); font-size: var(--text-sm); cursor: pointer; }}
.scroll {{ max-height: 520px; overflow: auto; border: 1px solid var(--grid); border-radius: var(--radius-md); }}
.cols-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: var(--space-5); }}
details summary {{ cursor: pointer; color: var(--ink-2); margin: var(--space-1) 0 var(--space-2); }}
.empty {{ color: var(--muted); font-size: var(--text-sm); }}
footer ul {{ columns: 2; padding-left: 18px; }}
@media (max-width: 640px) {{ footer ul {{ columns: 1; }} }}
@media print {{ .controls, .more-row {{ display: none; }} .scroll {{ max-height: none; }} }}
{ui_css}
</style>
<script>try {{ const t=localStorage.getItem('serverlog-theme'); if(t==='light'||t==='dark')document.documentElement.dataset.theme=t; }} catch(e) {{}}</script>
</head>
<body>
<aside class="app-sidebar" aria-label="리포트 탐색">
  <a class="app-brand" href="#report-top">{brand}<span>ServerLog</span></a>
  <div class="sidebar-caption">ANALYSIS REPORT</div>
  <div class="side-label">분석 리포트</div>
  <nav class="side-links">{side_nav}</nav>
  <div class="side-bottom">분석 근거를 함께 확인하세요.<br>판정은 수집된 기록에 따른 추정입니다.</div>
</aside>
<main class="app-main report-main">
<div class="wrap">
<div class="topbar" id="report-top"><div class="breadcrumb">분석 기록 &nbsp;/&nbsp; <b>로그 분석 리포트</b></div>
  <div class="toolbar"><span class="version">v{version}</span><button type="button" id="themeBtn">테마 전환</button></div></div>
{nav}
<header class="page-heading report-heading">
  <div class="eyebrow">{eyebrow}</div>
  <h1>{host}</h1>
  <div class="sub">원본 <span class="mono">{src}</span><br>생성 {gen} · 모든 사건 시각은 UTC 기준</div>
</header>
{summary_section}
<nav class="report-nav" aria-label="빠른 이동">{quick_nav}</nav>
{flow_section}
<section id="findings">
  <h2>발견 사항 <small>자동 규칙 기반 · 최종 판단은 엔지니어가 확인</small></h2>
  {findings}
</section>

{os_section}

<section><h2>로그 집계 <small>개별 이벤트의 등급별 건수 · 사건 수와 구분</small></h2><div class="tiles">{tiles}</div></section>

<section id="timeline">
  <h2>이벤트 타임라인 <small>{unit_label} 이벤트 수 · UTC</small></h2>
  <div class="legend">
    <span style="--c: var(--crit)">Error</span>
    <span style="--c: var(--warn)">Warning</span>
    <span style="--c: var(--info)">Info</span>
    <span class="mk" style="--c: var(--crit)">장애 추정 사건</span>
    <span class="mk" style="--c: var(--serious)">원인 미상 사건</span>
    <span class="mk" style="--c: var(--accent)">계획 작업 사건</span>
  </div>
  <div class="chart" id="chart"><svg id="chartSvg" role="img" aria-label="기간별 이벤트 수 누적 막대 차트"></svg>
    <div class="tip" id="tip"></div></div>
  <div class="hint">막대를 클릭하거나, 아래 전체 이벤트 표의 '기간' 목록에서 고르면 그 기간으로 필터링됩니다.</div>
</section>

<section>
  <h2>이벤트 유형별 요약</h2>
  <div class="tbl-wrap"><table>
    <thead><tr><th>등급</th><th>이벤트 ID</th><th>메시지</th><th class="num">건수</th><th>최초 (UTC)</th><th>최근 (UTC)</th></tr></thead>
    <tbody>{grp_rows}</tbody>
  </table></div>
</section>

<section id="events">
  <h2>전체 이벤트 <small>총 {n_events}건 · 이벤트 로그 + 감사 로그 통합</small></h2>
  <div class="controls">
    <label class="sr-only" for="q">이벤트 검색</label>
    <input type="search" id="q" placeholder="메시지, 이벤트 ID 검색">
    <label>기간 <select id="rangeSel"><option value="">전체 기간</option></select></label>
    <label><input type="checkbox" class="sevf" value="E" checked> Error</label>
    <label><input type="checkbox" class="sevf" value="W" checked> Warning</label>
    <label><input type="checkbox" class="sevf" value="I" checked> Info</label>
    <label><input type="checkbox" id="audit" checked> 감사 로그 포함</label>
    <label><input type="checkbox" id="osbox" checked> OS 로그 포함</label>
    <button type="button" id="reset">필터 초기화</button>
    <span class="small" id="count" role="status" aria-live="polite" tabindex="-1"></span>
  </div>
  <p class="print-only small" id="printNote"></p>
  <div class="scroll"><table>
    <thead><tr><th>시각 (UTC)</th><th>등급</th><th>ID</th><th>메시지</th></tr></thead>
    <tbody id="evBody"></tbody>
  </table></div>
  <div class="more-row"><button type="button" id="more" hidden></button></div>
</section>

<section>
  <h2>센서 <small>수집 시점 값</small></h2>
  <div class="tbl-wrap scroll"><table>
    <thead><tr><th>센서</th><th class="num">값</th><th>단위</th><th>상태</th><th class="num">하한 위험</th><th class="num">하한 경고</th><th class="num">상한 경고</th><th class="num">상한 위험</th></tr></thead>
    <tbody>{sensor_rows}</tbody>
  </table></div>
</section>

<div class="cols-2">
<section>
  <h2>펌웨어</h2>
  <div class="tbl-wrap"><table>
    <thead><tr><th>구분</th><th>버전</th><th>빌드</th><th>릴리스</th></tr></thead>
    <tbody>{fw_rows}</tbody>
  </table></div>
</section>
<section>
  <h2>부품(FRU) <small>{fru_summary}</small></h2>
  <details><summary>부품 목록 펼치기</summary>
  <div class="tbl-wrap"><table>
    <thead><tr><th>이름</th><th>FRU ID</th><th>Entity</th><th>상태</th></tr></thead>
    <tbody>{fru_rows}</tbody>
  </table></div></details>
</section>
</div>

<details class="system-info" id="system"><summary>장비·수집 정보 확인</summary>
<section><h2>시스템 정보</h2><dl class="grid">{head_kv}</dl></section></details>

<section>
  <h2>BMC 시스템 로그 오류 패턴 <small>오류 키워드가 들어간 줄을 묶음 · {n_patterns}개 패턴 (상위 100개 표시)</small></h2>
  <div class="tbl-wrap scroll"><table>
    <thead><tr><th>프로세스</th><th>패턴 (숫자→#, 16진수→&lt;hex&gt;)</th><th class="num">건수</th><th>최초</th><th>최근</th><th>파일</th></tr></thead>
    <tbody>{sys_rows}</tbody>
  </table></div>
  <details><summary>분석한 시스템 로그 파일</summary>
  <div class="tbl-wrap"><table>
    <thead><tr><th>파일</th><th class="num">줄 수</th><th class="num">오류 줄</th><th>처음</th><th>끝</th></tr></thead>
    <tbody>{sys_files}</tbody>
  </table></div></details>
</section>

<footer>
  분석에 사용한 파일
  <ul>{files_used}</ul>
</footer>
</div>
</main>

<script>
const DATA = {data_json};
(function () {{
  const reduceMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 발견 사항 등급 필터: 누른 등급을 숨기거나 다시 보인다
  document.querySelectorAll('.ffilter .ff').forEach(b => b.addEventListener('click', () => {{
    const on = b.getAttribute('aria-pressed') !== 'true';
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    document.querySelectorAll('.finding.f-' + b.dataset.level).forEach(li => li.classList.toggle('f-hide', !on));
  }}));
  const root = document.documentElement;
  document.getElementById('themeBtn').addEventListener('click', () => {{
    const dark = root.dataset.theme ? root.dataset.theme === 'dark'
      : matchMedia('(prefers-color-scheme: dark)').matches;
    root.dataset.theme = dark ? 'light' : 'dark';
    try {{ localStorage.setItem('serverlog-theme',root.dataset.theme); }} catch(e) {{}}
  }});

  // 접힌 상세 영역 안의 사건·장비 정보로 이동할 때 자동으로 펼친다
  function revealTarget(id) {{
    if (!id) return;
    const target = document.getElementById(id);
    if (!target) return;
    let cur = target;
    while (cur) {{
      if (cur.tagName === 'DETAILS') cur.open = true;
      cur = cur.parentElement;
    }}
  }}
  document.querySelectorAll('a[href^="#"]').forEach(a => a.addEventListener('click', () => {{
    const id = a.getAttribute('href').slice(1);
    revealTarget(id);
  }}));
  if (location.hash) revealTarget(location.hash.slice(1));
  addEventListener('hashchange', () => revealTarget(location.hash.slice(1)));

  // 스크롤 위치에 따라 현재 메뉴 표시 (aria-current)
  const navLinks = [...document.querySelectorAll('.side-links a[href^="#"], .report-nav a[href^="#"]')];
  const secIds = [...new Set(navLinks.map(a => a.getAttribute('href').slice(1)))];
  const secs = secIds.map(id => document.getElementById(id)).filter(Boolean);
  function setActiveNav(id) {{
    if (!id) return;
    navLinks.forEach(a => {{
      const on = a.getAttribute('href') === '#' + id;
      a.classList.toggle('active', on);
      if (on) a.setAttribute('aria-current', 'location');
      else a.removeAttribute('aria-current');
    }});
  }}
  function updateSpy() {{
    if (!secs.length) return;
    const atBottom = window.scrollY > 0 && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
    if (atBottom) {{ setActiveNav(secs[secs.length - 1].id); return; }}
    let chosen = secs[0].id;
    for (const s of secs) {{
      if (s.getBoundingClientRect().top <= 120) chosen = s.id;
    }}
    setActiveNav(chosen);
  }}
  navLinks.forEach(a => a.addEventListener('click', () => setActiveNav(a.getAttribute('href').slice(1))));
  let spyTick = false;
  addEventListener('scroll', () => {{
    if (!spyTick) {{
      spyTick = true;
      requestAnimationFrame(() => {{ spyTick = false; updateSpy(); }});
    }}
  }}, {{passive: true}});
  updateSpy();

  // ---------- 이벤트 표
  const body = document.getElementById('evBody');
  const q = document.getElementById('q');
  const auditBox = document.getElementById('audit');
  const osBox = document.getElementById('osbox');
  const countEl = document.getElementById('count');
  const SEV = {{E: 'Error', W: 'Warning', I: 'Info'}};
  const moreBtn = document.getElementById('more');
  const rangeSel = document.getElementById('rangeSel');
  const printNote = document.getElementById('printNote');
  const PAGE = 2000;
  let range = null, limit = PAGE;
  const escH = s => String(s).replace(/[&<>"]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
  const rangeLabel = b => b.start === b.end ? b.start : `${{b.start}} ~ ${{b.end}}`;

  // 타임라인 막대와 같은 기간을 키보드로도 고를 수 있게 목록을 만든다
  DATA.buckets.forEach((b, i) => {{
    const o = document.createElement('option');
    o.value = String(i);
    o.textContent = `${{rangeLabel(b)}} (${{b.E + b.W + b.I}}건)`;
    rangeSel.appendChild(o);
  }});
  function setRange(i) {{
    const b = i === '' ? null : DATA.buckets[+i];
    range = b ? [b.start, b.end] : null;
    rangeSel.value = b ? String(i) : '';
    limit = PAGE; render();
  }}

  function render() {{
    const sev = new Set([...document.querySelectorAll('.sevf:checked')].map(x => x.value));
    const term = q.value.trim().toLowerCase();
    const rows = DATA.events.filter(e =>
      sev.has(e.s) && (auditBox.checked || e.k !== 'audit') && (osBox.checked || e.k !== 'os') &&
      (!term || e.m.toLowerCase().includes(term) || e.id.toLowerCase().includes(term)) &&
      (!range || (e.t.slice(0, 10) >= range[0] && e.t.slice(0, 10) <= range[1])));
    const shown = rows.slice(0, limit);
    body.innerHTML = shown.map(e =>
      `<tr><td class="mono">${{e.t}}</td><td><span class="sev s-${{e.s}}">${{SEV[e.s]}}</span></td>` +
      `<td class="mono">${{escH(e.id || '-')}}</td><td>${{escH(e.m)}}${{e.k === 'audit' ? ' <span class="small">[감사]</span>' : e.k === 'os' ? ' <span class="src src-os">OS</span>' : ''}}</td></tr>`
    ).join('') || '<tr><td colspan="4" class="empty">조건에 맞는 이벤트가 없습니다.</td></tr>';
    const rest = rows.length - shown.length;
    countEl.textContent = `${{rows.length}}건` + (rest > 0 ? ` (처음 ${{shown.length}}건 표시)` : '') +
      (range ? ` · 기간 ${{range[0]}} ~ ${{range[1]}}` : '');
    moreBtn.hidden = rest <= 0;
    moreBtn.textContent = `${{Math.min(PAGE, rest)}}건 더 보기 (남은 ${{rest}}건)`;
    // 인쇄물에는 필터 UI 가 빠지므로, 어떤 조건으로 몇 건이 찍혔는지 적어 둔다
    const conds = [];
    if (term) conds.push(`검색어 "${{q.value.trim()}}"`);
    if (sev.size < 3) conds.push('등급 ' + [...sev].map(s => SEV[s]).join('·'));
    if (!auditBox.checked) conds.push('감사 로그 제외');
    if (!osBox.checked) conds.push('OS 로그 제외');
    if (range) conds.push(`기간 ${{range[0]}} ~ ${{range[1]}}`);
    printNote.textContent = (conds.length ? '적용한 필터: ' + conds.join(', ') + ' · ' : '') +
      `인쇄한 이벤트 ${{shown.length}}건 / 조건에 맞는 ${{rows.length}}건 / 전체 ${{DATA.events.length}}건`;
  }}
  const refilter = () => {{ limit = PAGE; render(); }};
  q.addEventListener('input', refilter);
  auditBox.addEventListener('change', refilter);
  osBox.addEventListener('change', refilter);
  document.querySelectorAll('.sevf').forEach(x => x.addEventListener('change', refilter));
  rangeSel.addEventListener('change', () => setRange(rangeSel.value));
  moreBtn.addEventListener('click', () => {{
    limit += PAGE; render();
    // 마지막 묶음을 보여 주면 버튼이 사라지므로 키보드 포커스를 건수 표시로 옮긴다
    if (moreBtn.hidden) countEl.focus();
  }});
  document.getElementById('reset').addEventListener('click', () => {{
    q.value = ''; auditBox.checked = true; osBox.checked = true;
    document.querySelectorAll('.sevf').forEach(x => x.checked = true);
    setRange('');
  }});
  render();

  // 인쇄할 때는 접힌 상세 내용도 펼쳐서 찍고, 끝나면 원래대로 접는다
  let reopened = [];
  addEventListener('beforeprint', () => {{
    reopened = [...document.querySelectorAll('details:not([open])')];
    reopened.forEach(d => d.open = true);
  }});
  addEventListener('afterprint', () => {{ reopened.forEach(d => d.open = false); reopened = []; }});

  // ---------- 타임라인 차트 (누적 막대)
  const svg = document.getElementById('chartSvg');
  const tip = document.getElementById('tip');
  const B = DATA.buckets;
  const NS = 'http://www.w3.org/2000/svg';
  const STACK = [['E', 'var(--crit)'], ['W', 'var(--warn)'], ['I', 'var(--info)']];
  function el(name, attrs, parent) {{
    const n = document.createElementNS(NS, name);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    parent.appendChild(n); return n;
  }}
  function niceMax(v) {{
    if (v <= 4) return 4;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= v) return m * p;
    return 10 * p;
  }}
  function topPath(x, y, w, h, r) {{
    r = Math.min(r, w / 2, h);
    return `M${{x}},${{y + h}}V${{y + r}}Q${{x}},${{y}} ${{x + r}},${{y}}H${{x + w - r}}Q${{x + w}},${{y}} ${{x + w}},${{y + r}}V${{y + h}}Z`;
  }}
  function draw() {{
    svg.innerHTML = '';
    if (!B.length) {{ el('text', {{x: 10, y: 20, fill: 'var(--muted)'}}, svg).textContent = '이벤트 없음'; return; }}
    const W = svg.clientWidth || 800, H = 250, L = 40, R = 8, T = 20, Bm = 26;
    svg.setAttribute('viewBox', `0 0 ${{W}} ${{H}}`);
    const max = niceMax(Math.max(...B.map(b => b.E + b.W + b.I)));
    const pw = W - L - R, ph = H - T - Bm, bw = pw / B.length;
    const y = v => T + ph - v / max * ph;
    const g = el('g', {{class: 'grid'}}, svg), ax = el('g', {{class: 'axis'}}, svg);
    for (let i = 0; i <= 4; i++) {{
      const v = max * i / 4, yy = y(v);
      if (i) el('line', {{x1: L, x2: W - R, y1: yy, y2: yy}}, g);
      el('text', {{x: L - 6, y: yy + 4, 'text-anchor': 'end'}}, ax).textContent = Math.round(v);
    }}
    const step = Math.max(1, Math.ceil(B.length / Math.max(2, Math.floor(pw / 80))));
    B.forEach((b, i) => {{
      if (i % step === 0) el('text', {{x: L + i * bw + bw / 2, y: H - 8, 'text-anchor': 'middle'}}, ax)
        .textContent = DATA.unit === 'month' ? b.start.slice(0, 7) : b.start.slice(5);
    }});
    const gap = bw > 6 ? 2 : 0, barW = Math.max(1, bw - Math.min(bw * 0.3, 8));
    B.forEach((b, i) => {{
      const x = L + i * bw + (bw - barW) / 2;
      let acc = 0;
      const segs = STACK.filter(([k]) => b[k] > 0);
      segs.forEach(([k, c], j) => {{
        const y0 = y(acc), y1 = y(acc + b[k]);
        acc += b[k];
        let h = y0 - y1 - (j ? gap : 0);
        if (h < 1) h = 1;
        const top = y0 - (j ? gap : 0) - h;
        if (j === segs.length - 1) el('path', {{d: topPath(x, top, barW, h, 4), fill: c}}, svg);
        else el('rect', {{x, y: top, width: barW, height: h, fill: c}}, svg);
      }});
      const inc = incidentsIn(b);
      if (inc.length) {{
        const k = ['fault', 'unexplained', 'planned'].find(k => inc.some(x => x.k === k));
        const cx = L + i * bw + bw / 2;
        el('path', {{d: `M${{cx - 5}},4H${{cx + 5}}L${{cx}},12Z`, fill: KCOLOR[k]}}, svg);
      }}
      const hit = el('rect', {{class: 'hit', x: L + i * bw, y: 0, width: bw, height: ph + T}}, svg);
      hit.addEventListener('mousemove', ev => showTip(ev, b));
      hit.addEventListener('mouseleave', () => tip.style.display = 'none');
      hit.addEventListener('click', () => {{
        setRange(String(i));
        document.getElementById('events').scrollIntoView({{behavior: reduceMotion() ? 'auto' : 'smooth'}});
      }});
    }});
    el('line', {{class: 'baseline', x1: L, x2: W - R, y1: T + ph, y2: T + ph}}, svg);
  }}
  const KCOLOR = {{fault: 'var(--crit)', unexplained: 'var(--serious)', planned: 'var(--accent)'}};
  const KLABEL = {{fault: '장애 추정', unexplained: '원인 미상', planned: '계획 작업'}};
  function incidentsIn(b) {{
    return (DATA.incidents || []).filter(x => x.d >= b.start && x.d <= b.end);
  }}
  function showTip(ev, b) {{
    const label = b.start === b.end ? b.start : `${{b.start}} ~ ${{b.end}}`;
    tip.innerHTML = `<b>${{label}}</b>` + STACK.map(([k, c]) =>
      `<div class="row"><span><i style="background:${{c}}"></i>${{SEV[k]}}</span><b>${{b[k]}}</b></div>`).join('') +
      `<div class="row"><span>합계</span><b>${{b.E + b.W + b.I}}</b></div>` +
      incidentsIn(b).slice(0, 4).map(x =>
        `<div class="row"><span><i style="background:${{KCOLOR[x.k]}}"></i>${{KLABEL[x.k]}}</span><span>${{escH(x.h)}}</span></div>`).join('');
    tip.style.display = 'block';
    const box = svg.parentNode.getBoundingClientRect();
    let x = ev.clientX - box.left + 12;
    if (x + tip.offsetWidth > box.width) x = ev.clientX - box.left - tip.offsetWidth - 12;
    tip.style.left = Math.max(0, x) + 'px';
    tip.style.top = (ev.clientY - box.top - 10) + 'px';
  }}
  draw();
  addEventListener('resize', draw);
}})();
</script>
</body>
</html>
"""
