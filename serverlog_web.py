#!/usr/bin/env python3
"""서버 로그 분석기 - 웹 화면.

브라우저에 덤프 폴더나 .tgz/.zip 을 끌어다 놓으면 분석해서 리포트를 보여준다.
리포트는 reports/ 폴더에 쌓인다.

    python serverlog_web.py                  # 내 PC 전용 (127.0.0.1), 브라우저 자동 실행
    python serverlog_web.py --host 0.0.0.0   # 팀 공유 (사내망에서 접속)

표준 라이브러리만 사용한다.
"""

import argparse
import base64
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)
from serverlog import APP_NAME, __version__, core, oslog, report, vendors  # noqa: E402
from serverlog.ui import CSS as UI_CSS, BRAND  # noqa: E402

APP_ID = "serverlog_web"
DEFAULT_PORT = 8765
PORT_TRIES = 10  # 기본 포트를 다른 프로그램이 쓰면 이 개수만큼 다음 번호를 시도한다
MAX_UPLOAD = 1024 * 1024 * 1024  # 1GB
IDLE_EXIT_SEC = 30 * 60

REPORT_DIR = os.path.join(APP_DIR, "reports")
INDEX_PATH = os.path.join(REPORT_DIR, "index.json")
LOG_PATH = os.path.join(APP_DIR, "serverlog_web.log")
# 업로드로 받는 파일: BMC 파서가 쓰는 파일 + OS 로그. 경로 '끝부분'이 패턴과 맞으면 받는다.
UPLOAD_PATTERNS = vendors.input_patterns() + oslog.UPLOAD_PATTERNS
INPUT_RX = [re.compile(r"(?:^|/)" + re.escape(p).replace(r"\*", "[^/]*") + "$") for p in UPLOAD_PATTERNS]
index_lock = threading.Lock()
last_activity = time.time()
# 진행 중인 분석 수. 0 보다 크면 자동 종료와 화면 종료를 미룬다.
jobs_lock = threading.Lock()
active_jobs = 0


def _job(delta):
    global active_jobs, last_activity
    with jobs_lock:
        active_jobs += delta
        last_activity = time.time()


def _busy():
    with jobs_lock:
        return active_jobs > 0


def log(msg):
    line = "%s %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass
    if sys.stdout and not sys.stdout.closed:
        try:
            sys.stdout.write(line)
        except (OSError, ValueError, UnicodeEncodeError):
            pass


# ---------------------------------------------------------------- 리포트 보관

def load_index():
    try:
        with open(INDEX_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def save_index(items):
    tmp = INDEX_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    os.replace(tmp, INDEX_PATH)


def safe_name(name):
    name = re.sub(r"[^\w.\-]+", "_", name, flags=re.UNICODE).strip("._")
    return name[:80] or "dump"


def safe_archive_name(filename):
    """압축 파일 이름을 정리한다. 이름 본문만 자르고 확장자(.tar.gz 등)는 살린다."""
    base = os.path.basename(filename)
    stem = core.strip_archive_ext(base)
    ext = base[len(stem):].lower()
    return safe_name(stem) + ext if ext else safe_name(base)


def content_disposition(filename):
    """다운로드 헤더. HTTP 헤더는 latin-1 만 담으므로 한글 이름은 filename* 로 보낸다."""
    ascii_name = re.sub(r"[^A-Za-z0-9._\-]+", "_", filename).strip("_") or "report.html"
    return "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (ascii_name, quote(filename, safe=""))


NAV_HTML = ('<div style="margin-bottom:12px"><a href="/" style="color:var(--accent);'
            'text-decoration:none;font-size:13px">&larr; 새 분석 / 리포트 목록</a></div>')


def save_report(ctx):
    """분석 결과로 리포트를 저장하고 목록 항목을 돌려준다."""
    name = ctx["name"]
    html = report.render_html(ctx, name, nav=NAV_HTML)
    # 같은 이름을 동시에 분석해도 서로 덮어쓰지 않게 이름을 예약하고, 다 쓴 뒤에 바꿔 넣는다
    with index_lock:
        base = datetime.now().strftime("%Y%m%d_%H%M%S_") + safe_name(name)
        rid, n = base, 1
        while os.path.exists(os.path.join(REPORT_DIR, rid + ".html")):
            n += 1
            rid = "%s_%d" % (base, n)
        path = os.path.join(REPORT_DIR, rid + ".html")
        open(path, "a").close()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)
    os.replace(tmp, path)
    lv = {"critical": 0, "warning": 0, "info": 0}
    for x in ctx["findings"]:
        lv[x["level"]] += 1
    sysi = ctx["system"]
    item = {
        "id": rid,
        "name": name,
        "vendor": ctx["vendor"],
        "format": ctx["format"],
        "host": sysi.get("host", ""),
        "model": sysi.get("model") or sysi.get("machine_type", ""),
        "serial": sysi.get("serial", ""),
        "dump_time": core.fmt_ts(sysi.get("collected")),
        "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "version": __version__,
        "events": len(ctx["events"]),
        "findings": lv,
        "top": [x["title"] for x in ctx["findings"] if x["level"] != "info"][:3],
    }
    with index_lock:
        items = [i for i in load_index() if i["id"] != rid]
        items.insert(0, item)
        save_index(items)
    log("분석 완료: %s (%s %s) → %s" % (name, ctx["vendor"], ctx["format"], rid))
    return item


def accepted(rel):
    """올라온 파일을 받을지. 등록된 패턴이거나, 묶음 바로 아래(한 단계까지)의 압축 파일이면 받는다."""
    if not core.is_safe_relpath(rel):
        return False
    if any(rx.search(rel) for rx in INPUT_RX):
        return True
    return core.is_archive_name(rel) and rel.count("/") <= 1


def _mtime_seconds(ms):
    """브라우저 File.lastModified(밀리초) → 초. 숫자가 아니거나 1990년~현재+1일 밖이면 None."""
    if isinstance(ms, bool) or not isinstance(ms, (int, float)):
        return None
    ts = ms / 1000.0
    return ts if 631152000 <= ts <= time.time() + 86400 else None


def analyze_folder(payload):
    """브라우저가 골라 보낸 파일들로 폴더를 다시 만들어 분석한다 (BMC 덤프와 OS 로그를 함께)."""
    name = safe_name(payload.get("name") or "dump")
    files = payload.get("files") or {}
    mtimes = payload.get("mtimes")
    if not isinstance(mtimes, dict):
        mtimes = {}
    tmp = tempfile.mkdtemp(prefix="serverlog_web_")
    root = os.path.join(tmp, name)  # 폴더 이름에 수집 시각이 들어 있으므로 그대로 살린다
    try:
        for rel, b64 in files.items():
            if not accepted(rel):  # 정해진 파일만 받는다 (경로 조작 방지)
                continue
            dest = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(base64.b64decode(b64))
            # 연도 없는 syslog 는 파일 수정 시각으로 연도를 추정하므로, 브라우저가 알려 준 원래 시각을 되살린다
            ts = _mtime_seconds(mtimes.get(rel))
            if ts is not None:
                os.utime(dest, (ts, ts))
        return [save_report(ctx) for ctx in core.analyze_all(root)]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def analyze_archive(filename, data):
    work = tempfile.mkdtemp(prefix="serverlog_web_")
    try:
        # 원래 파일 이름을 살려 저장해야 압축 안에 상위 폴더가 없어도 덤프 이름을 알 수 있다
        arc = os.path.join(work, safe_archive_name(filename))
        with open(arc, "wb") as f:
            f.write(data)
        try:
            results = core.analyze_all(arc)
        except core.ArchiveError as e:
            log("압축 해제 실패 (%s): %r" % (filename, e))
            raise ValueError("압축을 풀 수 없습니다. .tgz / .tar.gz / .tar.xz / .zip / .tzz 파일이 맞는지 확인하세요.")
        return [save_report(ctx) for ctx in results]
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------- HTTP

class UploadAborted(Exception):
    """업로드 본문이 Content-Length 만큼 오기 전에 연결이 끊김"""


class Handler(BaseHTTPRequestHandler):
    server_version = "ServerLog/" + __version__
    local_only = True

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _host_ok(self):
        # 내 PC 전용 모드에서는 다른 사이트가 localhost 로 접근하는 것(DNS rebinding)을 막는다
        if not self.local_only:
            return True
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        return host in ("127.0.0.1", "localhost", "::1")

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ValueError("요청 길이(Content-Length)가 올바르지 않습니다.")
        if n < 0:
            # read(-1) 은 연결이 끊길 때까지 읽으므로 업로드 한도를 우회한다
            raise ValueError("요청 길이(Content-Length)가 올바르지 않습니다.")
        if n > MAX_UPLOAD:
            raise ValueError("업로드가 너무 큽니다 (최대 1GB).")
        data = self.rfile.read(n)
        if len(data) < n:
            # 화면에서 취소했거나 연결이 끊겨 일부만 왔다. 잘린 자료를 분석하지 않는다.
            raise UploadAborted("%d / %d 바이트" % (len(data), n))
        return data

    def do_GET(self):
        global last_activity
        last_activity = time.time()
        if not self._host_ok():
            return self._send(403, {"error": "forbidden"})
        # 한글 리포트 ID 는 브라우저가 %XX 로 인코딩해 보내므로 풀어서 비교한다
        path = unquote(urlparse(self.path).path)
        if path == "/":
            cfg = json.dumps({"files": UPLOAD_PATTERNS, "local": self.local_only,
                              "version": __version__, "app": APP_NAME,
                              "formats": vendors.supported()}, ensure_ascii=False)
            return self._send(200, INDEX_HTML.replace("__CONFIG__", cfg), "text/html; charset=utf-8")
        if path == "/api/ping":
            return self._send(200, {"app": APP_ID, "version": __version__})
        if path == "/api/reports":
            return self._send(200, load_index())
        m = re.fullmatch(r"/reports/([\w.\-]+)\.html", path)
        if m:
            p = os.path.join(REPORT_DIR, m.group(1) + ".html")
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    data = f.read()
                q = parse_qs(urlparse(self.path).query)
                extra = {}
                if "download" in q:
                    extra["Content-Disposition"] = content_disposition(m.group(1) + ".html")
                return self._send(200, data, "text/html; charset=utf-8", extra)
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        global last_activity
        last_activity = time.time()
        # 본문을 먼저 받아야 거부 응답을 보내도 클라이언트 연결이 끊기지 않는다
        try:
            body = self._body()
        except UploadAborted as e:
            # 받을 상대가 없으므로 응답을 보내지 않고 연결을 닫는다
            self.close_connection = True
            log("업로드 중단 (%s): %s" % (urlparse(self.path).path, e))
            return None
        except ValueError as e:
            self.close_connection = True
            return self._send(413, {"error": str(e)})
        # 사용자 지정 헤더를 요구해 다른 사이트의 단순 POST(CSRF)를 막는다
        if not self._host_ok() or self.headers.get("X-ServerLog") != "1":
            return self._send(403, {"error": "forbidden"})
        path = urlparse(self.path).path
        try:
            if path in ("/api/analyze/folder", "/api/analyze/archive"):
                _job(+1)
                try:
                    if path == "/api/analyze/folder":
                        items = analyze_folder(json.loads(body.decode("utf-8")))
                    else:
                        fn = parse_qs(urlparse(self.path).query).get("name", ["dump.tgz"])[0]
                        items = analyze_archive(fn, body)
                finally:
                    _job(-1)
                return self._send(200, {"items": items})
            if path == "/api/reports/delete":
                rid = json.loads(body.decode("utf-8")).get("id", "")
                if not re.fullmatch(r"[\w.\-]+", rid):
                    return self._send(400, {"error": "잘못된 ID"})
                # 파일을 먼저 지운다. 실패하면 목록에 남겨 두고 오류를 알린다.
                p = os.path.join(REPORT_DIR, rid + ".html")
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError as e:
                    log("리포트 삭제 실패 (%s): %r" % (rid, e))
                    return self._send(500, {"error": "리포트 파일을 지우지 못했습니다. 다른 프로그램에서 열려 있는지 확인하세요."})
                with index_lock:
                    save_index([i for i in load_index() if i["id"] != rid])
                return self._send(200, {"ok": True})
            if path == "/api/shutdown":
                if not self.local_only:
                    return self._send(403, {"error": "공유 모드에서는 화면에서 종료할 수 없습니다."})
                if _busy():
                    return self._send(409, {"error": "분석이 진행 중입니다. 끝난 뒤에 종료하세요."})
                self._send(200, {"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                log("화면에서 종료")
                return None
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:  # 분석 중 예상하지 못한 오류
            log("오류: %r" % e)
            return self._send(500, {"error": "분석 중 오류가 발생했습니다: %s" % e})
        return self._send(404, {"error": "not found"})


def idle_watchdog(server):
    while True:
        time.sleep(60)
        if not _busy() and time.time() - last_activity > IDLE_EXIT_SEC:
            log("%d분 동안 사용하지 않아 종료" % (IDLE_EXIT_SEC // 60))
            server.shutdown()
            return


def already_running(port):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/ping" % port, timeout=1) as r:
            return json.loads(r.read().decode()).get("app") == APP_ID
    except Exception:
        return False


def port_error(host, port):
    """포트를 쓸 수 없으면 사용자에게 보여 줄 이유를, 쓸 수 있으면 None 을 돌려준다."""
    with socket.socket() as s:
        try:
            s.bind((host, port))
            return None
        except PermissionError:
            # Windows 의 Hyper-V·WSL 예약 포트 범위는 WinError 10013(EACCES)으로 거부된다
            return ("포트 %d 를 이 PC 에서 쓸 수 없습니다(시스템 예약 범위이거나 권한 부족). "
                    "--port 로 다른 번호를 지정하세요. 예약 범위 확인: "
                    "netsh interface ipv4 show excludedportrange protocol=tcp" % port)
        except OSError:
            return "포트 %d 가 다른 프로그램에서 사용 중입니다. --port 로 바꾸세요." % port


class StartError(RuntimeError):
    """웹 화면을 시작하지 못한 이유. 실행기가 사용자에게 그대로 보여 준다."""


def choose_port(host, port, explicit):
    """(포트, 이미 실행 중인지, 오류) 를 돌려준다.

    포트를 직접 지정하지 않았으면 기본 포트부터 차례로 보면서, 이미 떠 있는 분석기가 있으면 그것을 쓰고
    없으면 처음 비어 있는 포트를 쓴다. 다른 앱(예: 같은 포트를 쓰는 개발 도구)과 겹쳐도 실행되게 하려는 것이다.
    """
    candidates = [port] if explicit else list(range(port, port + PORT_TRIES))
    for p in candidates:
        if already_running(p):
            return p, True, None
    first_err = None
    for p in candidates:
        err = port_error(host, p)
        if err is None:
            if p != port:
                log("포트 %d 를 다른 프로그램이 쓰고 있어 %d 로 시작합니다." % (port, p))
            return p, False, None
        first_err = first_err or err
    if not explicit:
        first_err = "포트 %d~%d 를 모두 쓸 수 없습니다. %s" % (candidates[0], candidates[-1], first_err)
    return None, False, first_err


def main(argv=None):
    ap = argparse.ArgumentParser(description="%s - 웹 화면" % APP_NAME)
    ap.add_argument("--host", default="127.0.0.1",
                    help="접속을 받을 주소. 팀 공유 시 0.0.0.0 (기본: 127.0.0.1, 내 PC 전용)")
    ap.add_argument("--port", type=int, default=None,
                    help="포트 (기본: %d, 사용 중이면 다음 번호를 찾음)" % DEFAULT_PORT)
    ap.add_argument("--no-browser", action="store_true", help="브라우저를 자동으로 열지 않음")
    ap.add_argument("--no-idle-exit", action="store_true", help="30분 미사용 시 자동 종료하지 않음")
    args = ap.parse_args(argv)

    local = args.host in ("127.0.0.1", "localhost", "::1")
    port, running, err = choose_port(args.host, args.port or DEFAULT_PORT, args.port is not None)
    if err:
        log(err)
        raise StartError(err)
    args.port = port
    url = "http://127.0.0.1:%d/" % port

    if running:
        if not args.no_browser:
            webbrowser.open(url)
        return 0

    os.makedirs(REPORT_DIR, exist_ok=True)
    Handler.local_only = local
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    log("시작: http://%s:%d/ (%s)" % (args.host, args.port, "내 PC 전용" if local else "공유 모드"))
    if local and not args.no_idle_exit:
        threading.Thread(target=idle_watchdog, args=(server,), daemon=True).start()
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.server_close()
    return 0


INDEX_HTML = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>서버 로그 분석기</title>
<style>
/* 테마 색(--page, --ink 등)과 공통 토큰은 serverlog/ui.py 에서 정의한다 */
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--ink); }
.sub { color: var(--ink-2); font-size: var(--text-sm); }
button { font: inherit; font-size: var(--text-sm); padding: 0 var(--space-3); min-height: var(--btn-h); border-radius: var(--radius-md); cursor: pointer;
  border: 1px solid var(--axis); background: var(--surface); color: var(--ink); }
button.primary { background: var(--accent); border-color: var(--accent); color: var(--on-solid); }
button:disabled { opacity: .5; cursor: default; }
.drop.over { border-color: var(--accent); background: var(--accent-bg); }
.status { margin-top: var(--space-3); font-size: var(--text-sm); }
.status.err { color: var(--crit); }
.status .bar { height: 5px; border-radius: var(--radius-pill); background: var(--grid); margin: var(--space-2) 0 0; max-width: 420px; overflow: hidden; }
.status .bar i { display: block; height: 100%; width: 0; background: var(--accent); transition: width .2s; }
.status .cancel { margin-left: var(--space-2); font-size: var(--text-xs); padding: 0 10px; min-height: var(--btn-h-sm); }
.status .note { color: var(--muted); font-size: var(--text-xs); margin-top: var(--space-1); }
#listStatus { margin: 0 0 var(--space-3); }
#listStatus:empty { display: none; }
.spin { display: inline-block; width: 14px; height: 14px; border: 2px solid var(--grid);
  border-top-color: var(--accent); border-radius: 50%; animation: s 0.8s linear infinite; vertical-align: -2px; margin-right: 6px; }
@keyframes s { to { transform: rotate(360deg); } }
.mono { font-family: var(--font-mono); }
.empty { color: var(--muted); font-size: var(--text-sm); }
__UI_CSS__
</style>
<script>try { const t=localStorage.getItem('serverlog-theme'); if(t==='light'||t==='dark')document.documentElement.dataset.theme=t; } catch(e) {}</script>
</head>
<body>
<aside class="app-sidebar" aria-label="메뉴">
  <a class="app-brand" href="#upload">__BRAND__<span>ServerLog</span></a>
  <div class="sidebar-caption">SERVER DIAGNOSTICS</div>
  <div class="side-label">워크스페이스</div>
  <nav class="side-links"><a class="active" aria-current="location" href="#upload"><b>01</b> 새 분석</a><a href="#history"><b>02</b> 분석 기록</a></nav>
  <div class="side-label">지원 자료</div>
  <div class="side-note">Lenovo IMM2 · XCC<br>Linux OS 로그 · sosreport<br><br>BMC와 OS 기록을 함께 확인</div>
  <div class="side-bottom"><span class="local-dot"></span><span id="modeLabel">로컬 분석</span><br>로그는 실행 중인 PC에서 분석합니다.</div>
</aside>
<main class="app-main">
<div class="wrap">
  <div class="topbar">
    <div class="breadcrumb">워크스페이스 &nbsp;/&nbsp; <b>새 분석</b></div>
    <div class="toolbar"><span class="version" id="versionLabel"></span>
      <button type="button" id="theme" aria-label="밝은 테마와 어두운 테마 전환">테마 전환</button>
      <button type="button" id="quit">종료</button>
    </div>
  </div>
  <header class="page-heading web-heading" id="upload"><div class="eyebrow">BMC + OS LOG ANALYSIS</div>
    <h1>서버 로그 분석기</h1>
    <div class="sub">BMC와 OS 기록을 연결해 장애 발생 전후의 흐름을 확인하세요.</div>
  </header>
  <div class="upload-grid">
  <div class="drop" id="drop">
    <div class="drop-row">
      <div class="drop-main">
        <div class="upload-icon" aria-hidden="true"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5"/></svg></div>
        <div class="drop-copy">
          <div class="big">분석할 로그를 여기에 놓으세요</div>
          <div class="sub">BMC 덤프와 OS 로그(폴더·압축 파일)를 함께 올리면 같은 서버 자료를 연결합니다.</div>
          <div class="format-tags" aria-label="지원 자료"><span>IMM2 / XCC</span><span>SOSREPORT</span><span>SYSLOG / DMESG</span></div>
        </div>
      </div>
      <div class="btns">
        <button type="button" class="primary" id="pickDir">폴더 선택</button>
        <button type="button" id="pickFile">파일 선택</button>
      </div>
    </div>
    <input type="file" id="dirInput" webkitdirectory multiple hidden>
    <input type="file" id="fileInput" multiple hidden>
    <div class="status" id="status" role="status" aria-live="polite"></div>
  </div>
  <aside class="workflow-card" aria-label="분석 순서"><h2>분석은 이렇게 진행됩니다</h2>
    <div class="workflow-step"><span>1</span><div><b>자료 연결</b><p>서버와 로그 형식을 식별합니다.</p></div></div>
    <div class="workflow-step"><span>2</span><div><b>시간축 정리</b><p>BMC·OS 기록을 UTC 기준으로 맞춥니다.</p></div></div>
    <div class="workflow-step"><span>3</span><div><b>사건 흐름 확인</b><p>원인 후보와 결과·복구 기록을 함께 봅니다.</p></div></div>
  </aside>
  </div>
  <section class="history-panel" id="history">
    <div class="section-head"><h2>분석 기록 <span class="count-pill" id="reportCount">0</span></h2>
      <div class="list-controls"><input id="historySearch" type="search" placeholder="호스트명, 시리얼, 파일 검색" aria-label="분석 기록 검색">
        <select id="historyFilter" aria-label="분석 기록 필터"><option value="all">전체 리포트</option><option value="critical">심각 항목 포함</option><option value="warning">주의 항목 포함</option></select></div>
    </div>
    <div class="status err" id="listStatus" role="status" aria-live="polite"></div>
    <div class="list" id="list"><div class="empty">불러오는 중…</div></div>
  </section>

  <footer id="foot"></footer>
</div>
</main>
<script>
const CFG = __CONFIG__;
const $ = id => document.getElementById(id);
const statusEl = $('status');
const H = {'X-ServerLog': '1'};
const escH = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let busy = false;
let reportItems = [];
$('versionLabel').textContent = `v${CFG.version}`;
$('modeLabel').textContent = CFG.local ? '내 PC 전용' : '공유 모드';

$('foot').textContent = `${CFG.app} v${CFG.version} · 지원 형식: ` +
  CFG.formats.map(f => `${f.vendor} ${f.name}`).join(', ') + ' · ' +
  (CFG.local ? '내 PC 전용 모드 · 30분 동안 사용하지 않으면 자동 종료' : '공유 모드');
if (!CFG.local) $('quit').hidden = true;

$('theme').onclick = () => {
  const r = document.documentElement;
  const dark = r.dataset.theme ? r.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  r.dataset.theme = dark ? 'light' : 'dark';
  try { localStorage.setItem('serverlog-theme',r.dataset.theme); } catch(e) {}
};
$('quit').onclick = async () => {
  if (busy) { alert('분석이 진행 중입니다. 끝난 뒤에 종료하세요.'); return; }
  try {
    const r = await fetch('/api/shutdown', {method: 'POST', headers: H});
    if (r.status === 409) { alert((await r.json()).error); return; }
  } catch (e) {}
  document.body.innerHTML = '<div class="wrap"><h1>분석기를 종료했습니다.</h1>' +
    '<p class="sub">다시 쓰려면 바로가기를 더블클릭하세요. 이 탭은 닫아도 됩니다.</p></div>';
};

function setStatus(html, err) {
  statusEl.className = 'status' + (err ? ' err' : '');
  statusEl.innerHTML = html;
}

// ---------- 리포트 목록
async function loadList() {
  try {
    const response = await fetch('/api/reports');
    if (!response.ok) throw new Error('load failed');
    reportItems = await response.json();
    renderList();
  } catch(e) {
    $('list').innerHTML = '<div class="empty-state"><strong>분석 기록을 불러오지 못했습니다.</strong>연결 상태를 확인하고 다시 열어주세요.</div>';
  }
}
function renderList() {
  const mainEl = document.querySelector('.app-main');
  if (mainEl) mainEl.classList.toggle('has-history', reportItems.length > 0);
  const q = $('historySearch').value.trim().toLowerCase();
  const filter = $('historyFilter').value;
  const items = reportItems.filter(i => [i.host,i.serial,i.name,i.model].join(' ').toLowerCase().includes(q) &&
    (filter === 'all' || (i.findings || {})[filter] > 0));
  $('reportCount').textContent = q || filter !== 'all' ? `${items.length} / ${reportItems.length}` : reportItems.length;
  const list = $('list');
  if (!items.length) { list.innerHTML = reportItems.length
    ? '<div class="empty-state"><strong>조건에 맞는 분석 기록이 없습니다.</strong>검색어나 필터를 변경해 보세요.</div>'
    : '<div class="empty-state"><strong>첫 번째 분석을 시작해 보세요.</strong>로그를 선택하면 분석 결과가 여기에 보관됩니다.</div>'; return; }
  list.innerHTML = items.map(i => {
    const f = i.findings || {};
    const crit = f.critical || 0, warn = f.warning || 0, info = f.info || 0;
    const cardCls = crit ? 'card-crit' : (warn ? 'card-warn' : '');
    const chip = (n, label, c, cls) => `<span class="chip ${n ? cls : 'chip-zero'}" style="--c:${c}">${label} ${n}</span>`;
    const hw = [i.vendor, i.model].filter(Boolean).join(' ');
    return `<div class="card ${cardCls}">
      <div class="card-body">
        <div class="card-head">
          <a class="title" href="/reports/${encodeURIComponent(i.id)}.html">${escH(i.host || i.serial || i.name)}</a>
          <span class="hw-meta">${escH(hw || '장비 정보 없음')} · S/N ${escH(i.serial || '-')}</span>
        </div>
        <div class="chips">${chip(crit, '심각', 'var(--crit)', 'chip-critical')}${chip(warn, '주의', 'var(--warn)', 'chip-warning')}${chip(info, '참고', 'var(--info)', '')}
          ${i.version !== CFG.version ? `<span class="chip chip-old" title="현재 분석기(v${escH(CFG.version)})와 다른 버전으로 만든 리포트입니다. 같은 로그를 다시 올리면 최신 규칙으로 분석합니다.">v${escH(i.version || '0.5 이전')}</span>` : ''}</div>
        ${(i.top || []).length ? '<ul class="top">' + i.top.slice(0,2).map(t => `<li>${escH(t)}</li>`).join('') + '</ul>' : ''}
        <div class="card-foot">
          <span class="mono">${escH(i.name)}</span>
          <span>· 이벤트 ${i.events}건</span>
          <span>· 수집 ${escH(i.dump_time || '-')} UTC</span>
          <span>· 분석 ${escH(i.created)}</span>
        </div>
      </div>
      <div class="actions">
        <a href="/reports/${encodeURIComponent(i.id)}.html">열기</a>
        <a href="/reports/${encodeURIComponent(i.id)}.html?download=1">저장</a>
        <button type="button" data-del="${escH(i.id)}" data-label="${escH(i.host || i.serial || i.name)}" aria-label="${escH(i.host || i.serial || i.name)} 리포트 삭제">삭제</button>
      </div>
    </div>`;
  }).join('');
  list.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    if (!confirm(`'${b.dataset.label}' 리포트를 삭제할까요?\n삭제하면 되돌릴 수 없습니다.`)) return;
    $('listStatus').textContent = '';
    b.disabled = true;
    try {
      const r = await fetch('/api/reports/delete', {method: 'POST', headers: {...H, 'Content-Type': 'application/json'},
        body: JSON.stringify({id: b.dataset.del})});
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
      loadList();
    } catch (e) {
      // 업로드 진행 영역을 덮지 않도록 목록 위의 별도 영역에 알린다
      b.disabled = false;
      $('listStatus').textContent = '삭제하지 못했습니다: ' + e.message;
    }
  });
}
$('historySearch').addEventListener('input',renderList);
$('historyFilter').addEventListener('change',renderList);

// ---------- 업로드
const isArchive = n => /\.(tgz|tar\.gz|tar\.xz|txz|tar\.bz2|tbz2|tar|zip|tzz|lzo)$/i.test(n);
// 서버가 받는 파일 패턴 ('*' 는 경로 구분자를 넘지 않음). 경로 '끝부분'이 맞으면 올린다.
const PATTERNS = CFG.files.map(p => new RegExp('(?:^|/)' +
  p.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '[^/]*') + '$'));
const wanted = rel => PATTERNS.some(rx => rx.test(rel)) || (isArchive(rel) && rel.split('/').length <= 2);

// 끌어다 놓은 항목(폴더) 하나가 한 묶음. 낱개 파일들은 모두 한 묶음으로 합친다.
function groupItems(entries) {
  const groups = new Map();
  for (const {path, file} of entries) {
    const cut = path.indexOf('/');
    const name = cut < 0 ? '' : path.slice(0, cut);
    const rel = cut < 0 ? path : path.slice(cut + 1);
    if (!wanted(rel)) continue;
    if (!groups.has(name)) groups.set(name, Object.create(null));
    groups.get(name)[rel] = file;
  }
  return [...groups.entries()].map(([name, files]) => ({name: name || 'upload', files}));
}

function toB64(file) {
  return new Promise((ok, fail) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).split(',', 2)[1] || '');
    r.onerror = () => fail(r.error);
    r.readAsDataURL(file);
  });
}

// 업로드 진행률을 보여 주고 취소할 수 있게 XHR 을 쓴다
let currentXhr = null, cancelled = false;
function post(url, body, json, onProgress) {
  return new Promise((ok, fail) => {
    // 마지막 파일을 읽는 동안 취소를 눌렀으면 보내지 않는다
    if (cancelled) { fail(new Error('취소했습니다.')); return; }
    const x = new XMLHttpRequest();
    currentXhr = x;
    x.open('POST', url);
    x.setRequestHeader('X-ServerLog', '1');
    x.setRequestHeader('Content-Type', json ? 'application/json' : 'application/octet-stream');
    x.upload.onprogress = e => { if (onProgress && e.lengthComputable) onProgress('upload', e.loaded / e.total); };
    x.upload.onload = () => onProgress && onProgress('analyze', 1);
    x.onload = () => {
      currentXhr = null;
      let data;
      try { data = JSON.parse(x.responseText); } catch (e) { fail(new Error('서버 응답을 읽을 수 없습니다.')); return; }
      if (x.status >= 200 && x.status < 300) ok(data); else fail(new Error(data.error || x.statusText));
    };
    x.onerror = () => { currentXhr = null; fail(new Error('서버에 연결할 수 없습니다.')); };
    // 업로드가 막 끝난 순간에 취소하면 서버는 이미 분석을 시작했을 수 있다
    x.onabort = () => { currentXhr = null; fail(new Error('취소했습니다. 서버에 이미 도착한 자료는 분석이 끝나면 목록에 나타날 수 있습니다.')); };
    x.send(body);
  });
}
const fmtMB = n => n >= 1048576 ? (n / 1048576).toFixed(1) + 'MB' : Math.max(1, Math.round(n / 1024)) + 'KB';
// 진행 표시는 한 번만 만들고 값만 바꾼다. 매번 새로 만들면 취소 버튼의 키보드 포커스가 사라진다.
function progress(i, total, label, stage, ratio) {
  const text = {read: '파일 읽는 중', upload: '업로드 중', analyze: '서버에서 압축 해제·분석 중'}[stage];
  const pct = stage === 'analyze' ? 100 : Math.round((ratio || 0) * 100);
  if (!$('progText')) {
    setStatus('<span class="spin"></span><span id="progText" tabindex="-1"></span>' +
      '<button type="button" class="cancel" id="cancelJob">취소</button>' +
      '<div class="note" id="progNote" hidden>업로드가 끝나 서버에서 분석하고 있습니다. 이 단계는 취소할 수 없습니다.</div>' +
      '<div class="bar" role="progressbar" aria-label="진행률" aria-valuemin="0" aria-valuemax="100"><i id="progBar"></i></div>');
    $('cancelJob').onclick = () => { cancelled = true; if (currentXhr) currentXhr.abort(); };
  }
  $('progText').textContent = `${i + 1}/${total} ${text}${stage === 'analyze' ? '' : ' ' + pct + '%'}: ${label}`;
  $('progBar').style.width = pct + '%';
  $('progBar').parentNode.setAttribute('aria-valuenow', pct);
  // 업로드가 끝나면 서버 분석은 멈출 수 없으므로 취소 버튼을 숨기고 그 사실을 알린다
  const serverSide = stage === 'analyze';
  // 포커스가 있던 취소 버튼을 숨기면 키보드 위치를 잃으므로 진행 문구로 옮긴다
  if (serverSide && document.activeElement === $('cancelJob')) $('progText').focus();
  $('cancelJob').hidden = serverSide;
  $('progNote').hidden = !serverSide;
}
function setBusy(on) {
  busy = on;
  ['pickDir', 'pickFile'].forEach(id => $(id).disabled = on);
}

const MAX_UPLOAD = 1024 * 1024 * 1024;  // 서버 한도와 같게 (1GB)
async function processAll(entries) {
  if (busy) return;
  const loose = entries.filter(e => !e.path.includes('/'));
  let jobs, skipped = 0, tooBig = [];
  if (loose.length === 1 && entries.length === 1 && isArchive(loose[0].file.name)) {
    // 압축 파일 하나만 놓았으면 그대로 보낸다 (큰 파일도 부담 없이)
    const a = loose[0];
    if (a.file.size > MAX_UPLOAD) tooBig.push(`${a.file.name} (${fmtMB(a.file.size)})`);
    jobs = [{label: `${a.file.name} (${fmtMB(a.file.size)})`, run: p =>
      post('/api/analyze/archive?name=' + encodeURIComponent(a.file.name), a.file, false, p)}];
  } else {
    const groups = groupItems(entries);
    const kept = groups.reduce((n, g) => n + Object.keys(g.files).length, 0);
    skipped = entries.length - kept;
    jobs = groups.map(g => {
      const list = Object.values(g.files), size = list.reduce((n, f) => n + f.size, 0);
      const name = g.name === 'upload' ? Object.keys(g.files).join(', ') : g.name;
      // 폴더 업로드는 파일마다 Base64(4/3 배, 패딩 포함)로 바꾸고 경로·시각을 JSON 으로 붙여 보낸다
      const wire = Object.entries(g.files).reduce((n, [rel, f]) =>
        n + 4 * Math.ceil(f.size / 3) + new Blob([rel]).size * 2 + 40, 256);
      if (wire > MAX_UPLOAD) tooBig.push(`${name} (${fmtMB(size)})`);
      return {label: `${name} (파일 ${list.length}개, ${fmtMB(size)})`,
        run: async p => {
          const files = Object.create(null), mtimes = Object.create(null);
          let k = 0;
          for (const [rel, f] of Object.entries(g.files)) {
            if (cancelled) throw new Error('취소했습니다.');
            p('read', k++ / list.length);
            files[rel] = await toB64(f);
            mtimes[rel] = f.lastModified;  // 연도 없는 syslog 의 연도 추정에 쓴다
          }
          return post('/api/analyze/folder', JSON.stringify({name: g.name, files, mtimes}), true, p);
        }};
    });
  }
  if (tooBig.length) {
    setStatus('업로드 한도(1GB)를 넘습니다: ' + tooBig.map(escH).join(', ') +
      '<br>폴더는 압축(.tgz/.zip)해서 올리면 더 크게 올릴 수 있고, CLI(<span class="mono">python serverlog.py</span>)는 한도가 없습니다.', true);
    return;
  }
  if (!jobs.length) {
    setStatus('지원하는 BMC 덤프나 OS 로그를 찾지 못했습니다. 지원 형식: ' +
      escH(CFG.formats.map(f => `${f.vendor} ${f.name}`).join(', ')) + ', Linux OS 로그(sosreport, messages, dmesg)', true);
    return;
  }
  setBusy(true);
  cancelled = false;
  const done = [], errors = [];
  for (const [i, job] of jobs.entries()) {
    if (cancelled) { errors.push(`${escH(job.label)}: 취소했습니다.`); continue; }
    const p = (stage, ratio) => progress(i, jobs.length, job.label, stage, ratio);
    p('read', 0);
    try {
      const res = await job.run(p);
      if (!res || !Array.isArray(res.items)) throw new Error('서버 응답 형식이 올바르지 않습니다.');
      done.push(...res.items);
    }
    catch (e) { errors.push(`${escH(job.label)}: ${escH(e.message)}`); }
  }
  // 목록 갱신과 결과 표시(또는 리포트로 이동)가 끝날 때까지 새 작업을 받지 않는다
  try {
    await loadList();
    if (done.length === 1 && !errors.length && !skipped) { location.href = `/reports/${encodeURIComponent(done[0].id)}.html`; return; }
    setStatus((done.length ? `${done.length}건 분석 완료. 아래 목록에서 여세요.` : '') +
      (skipped ? `<br>분석에 쓰지 않는 파일 ${skipped}개는 올리지 않았습니다.` : '') +
      (errors.length ? '<br>실패: ' + errors.join('<br>') : ''), errors.length > 0);
  } finally {
    setBusy(false);
  }
}

// 끌어다 놓은 폴더를 재귀로 펼친다
function readEntry(entry, path) {
  return new Promise(resolve => {
    if (entry.isFile) {
      entry.file(f => resolve([{path: path + f.name, file: f}]), () => resolve([]));
    } else if (entry.isDirectory) {
      const reader = entry.createReader(), all = [];
      const next = () => reader.readEntries(async batch => {
        if (!batch.length) {
          const nested = await Promise.all(all.map(e => readEntry(e, path + entry.name + '/')));
          resolve(nested.flat());
        } else { all.push(...batch); next(); }
      }, () => resolve([]));
      next();
    } else resolve([]);
  });
}

const drop = $('drop');
['dragenter', 'dragover'].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add('over'); }));
['dragleave', 'drop'].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove('over'); }));
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => e.preventDefault());
drop.addEventListener('drop', async e => {
  if (busy) { alert('분석이 진행 중입니다. 끝난 뒤에 다시 놓으세요.'); return; }
  const items = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
  // 메일 첨부·압축 프로그램 등에서 끌어온 파일은 항목 정보 없이 File 만 오기도 한다.
  // 이벤트가 끝나면 dataTransfer 를 읽을 수 없으므로 await 전에 받아 둔다.
  const plain = items.length ? [] : [...e.dataTransfer.files].map(f => ({path: f.name, file: f}));
  setStatus('<span class="spin"></span>파일 목록을 읽는 중…');
  const entries = items.length ? (await Promise.all(items.map(it => readEntry(it, '')))).flat() : plain;
  processAll(entries);
});
$('pickDir').onclick = () => $('dirInput').click();
$('pickFile').onclick = () => $('fileInput').click();
$('dirInput').onchange = e => { processAll([...e.target.files].map(f => ({path: f.webkitRelativePath, file: f}))); e.target.value = ''; };
$('fileInput').onchange = e => { processAll([...e.target.files].map(f => ({path: f.name, file: f}))); e.target.value = ''; };

// 스크롤 위치에 따라 사이드바 현재 메뉴 표시 (aria-current)
(function () {
  const links = [...document.querySelectorAll('.side-links a[href^="#"]')];
  const secs = links.map(a => document.getElementById(a.getAttribute('href').slice(1))).filter(Boolean);
  function setActive(id) {
    links.forEach(a => {
      const on = a.getAttribute('href') === '#' + id;
      a.classList.toggle('active', on);
      if (on) a.setAttribute('aria-current', 'location');
      else a.removeAttribute('aria-current');
    });
  }
  function updateSpy() {
    if (!secs.length) return;
    const atBottom = window.scrollY > 0 && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
    if (atBottom) { setActive(secs[secs.length - 1].id); return; }
    let chosen = secs[0].id;
    for (const s of secs) if (s.getBoundingClientRect().top <= 120) chosen = s.id;
    setActive(chosen);
  }
  links.forEach(a => a.addEventListener('click', () => setActive(a.getAttribute('href').slice(1))));
  let tick = false;
  addEventListener('scroll', () => {
    if (!tick) { tick = true; requestAnimationFrame(() => { tick = false; updateSpy(); }); }
  }, {passive: true});
  updateSpy();
})();

loadList();
</script>
</body>
</html>
"""

INDEX_HTML = INDEX_HTML.replace('__UI_CSS__', UI_CSS).replace('__BRAND__', BRAND)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except StartError as e:
        sys.exit("시작할 수 없습니다: %s" % e)
