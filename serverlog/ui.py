"""웹 화면과 독립 HTML 리포트가 공유하는 화면 스타일. 외부 자원 없이 동작한다."""

# 테마 색은 여기 한 곳에서만 정의한다. 웹 화면과 리포트는 이 CSS 를 그대로 넣는다.
# --muted 등 보조 글자 색과 배지 조합은 밝은/어두운 테마 모두 대비 4.5:1 이상을 유지한다.
LIGHT_VARS = (
    "--page:#f1f5f8;--surface:#fff;--ink:#152b3c;--ink-2:#465d6e;--muted:#546978;"
    "--grid:#e3eaf0;--axis:#c4d1db;--border:#dde6ed;--accent:#077582;--accent-bg:#e8f5f4;"
    "--crit:#bf3445;--warn:#9e6208;--good:#12765d;--info:#546c7d;--serious:#945c17;"
    "--crit-bg:#fdf0f2;--warn-bg:#fff7e8;--good-bg:#eaf6f2;--on-solid:#fff;"
    "--nav:#132c3e;--nav-ink:#ecf5f8;--nav-muted:#a3becf;--nav-link:#cfe0ea;"
    "--nav-hover:#233f50;--nav-active-bg:#254957;--nav-active:#8ee3dc;"
    "--nav-accent:#70d6d2;--nav-border:#365264;--nav-dot:#70d6b0;"
    "--shadow:0 8px 30px rgba(20,46,64,.04);--shadow-sm:0 2px 7px rgba(20,46,64,.03);"
    "--shadow-tip:0 4px 16px rgba(20,46,64,.14);")
DARK_VARS = (
    "--page:#101e29;--surface:#192c39;--ink:#e2edf3;--ink-2:#b0c4d1;--muted:#94acbc;"
    "--grid:#2b4352;--axis:#506b7d;--border:#304957;--accent:#56cccb;--accent-bg:#183c43;"
    "--crit:#fa8291;--warn:#edbd70;--good:#6bd1ad;--info:#91aab9;--serious:#e5b170;"
    "--crit-bg:#3a2631;--warn-bg:#382f23;--good-bg:#17362f;--on-solid:#101e29;"
    "--nav:#0e1d28;--nav-ink:#ecf5f8;--nav-muted:#a3becf;--nav-link:#cfe0ea;"
    "--nav-hover:#1c3545;--nav-active-bg:#1d3c49;--nav-active:#8ee3dc;"
    "--nav-accent:#70d6d2;--nav-border:#2d4758;--nav-dot:#70d6b0;"
    "--shadow:none;--shadow-sm:none;--shadow-tip:0 4px 16px rgba(0,0,0,.35);")

# 크기·여백·모서리·버튼 높이 공통 토큰 (본문 13px 이상, 보조 글자 12px 이상)
TOKENS_CSS = (
    ":root{"
    "--font-sans:'Segoe UI','Malgun Gothic','Apple SD Gothic Neo',system-ui,sans-serif;"
    "--font-mono:Consolas,'D2Coding',ui-monospace,monospace;"
    "--text-xs:12px;--text-sm:13px;--text-base:14px;--text-md:15px;--text-lg:17px;"
    "--text-xl:22px;--text-2xl:28px;"
    "--space-1:4px;--space-2:8px;--space-3:12px;--space-4:16px;--space-5:20px;--space-6:24px;"
    "--radius-sm:6px;--radius-md:8px;--radius-lg:12px;--radius-pill:999px;"
    "--btn-h:36px;--btn-h-sm:32px;}\n"
)

THEME_CSS = (
    ":root{%s}\n"
    "@media screen and (prefers-color-scheme:dark){:root:not([data-theme=light]){%s}}\n"
    "@media screen{:root[data-theme=dark]{%s}}\n"
    # 인쇄는 화면 테마와 상관없이 흰 종이에 맞는 밝은 색으로 찍는다
    "@media print{:root,:root[data-theme]{%s}}\n" % (LIGHT_VARS, DARK_VARS, DARK_VARS, LIGHT_VARS))

CSS = THEME_CSS + TOKENS_CSS + r"""
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
.print-only{display:none}
html{scroll-behavior:smooth;scroll-padding-top:84px}
body{font-family:var(--font-sans);font-size:var(--text-base);line-height:1.6;letter-spacing:-.015em;word-break:keep-all;overflow-wrap:break-word;background:var(--page);color:var(--ink)}
button,input,select{font:inherit}
button,a,input,select{touch-action:manipulation}
button,a,input,select,summary{-webkit-tap-highlight-color:transparent}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
button{transition:border-color .15s,background-color .15s,color .15s;min-height:var(--btn-h);border-radius:var(--radius-md);font-size:var(--text-sm)}
button:hover:not(:disabled),.actions a:hover{border-color:var(--accent);background:var(--accent-bg)}
button.primary{background:var(--accent);border-color:var(--accent);color:var(--on-solid);font-weight:600}
button.primary:hover:not(:disabled){background:var(--ink);border-color:var(--ink);color:var(--surface)}

/* 사이드바 */
.app-sidebar{position:fixed;inset:0 auto 0 0;width:216px;background:var(--nav);color:var(--nav-ink);display:flex;flex-direction:column;padding:var(--space-6) var(--space-4);z-index:10}
.app-brand{display:flex;align-items:center;gap:11px;text-decoration:none;color:inherit;font-size:18px;font-weight:700;letter-spacing:.01em}
.brand-mark{display:grid;gap:4px;width:27px;flex:none}
.brand-mark i{height:7px;border:1.5px solid var(--nav-accent);border-radius:2px;position:relative}
.brand-mark i:after{content:'';position:absolute;width:4px;height:2px;right:3px;top:1px;background:var(--nav-accent)}
.sidebar-caption{font-size:var(--text-xs);letter-spacing:.08em;color:var(--nav-muted);margin:6px 0 var(--space-6) 38px}
.side-label{font-size:var(--text-xs);letter-spacing:.06em;color:var(--nav-muted);margin:var(--space-5) var(--space-3) var(--space-2)}
.side-links{display:grid;gap:var(--space-1)}
.side-links a{display:flex;gap:10px;align-items:center;color:var(--nav-link);text-decoration:none;padding:9px var(--space-3);border-radius:var(--radius-md);font-size:var(--text-sm);line-height:1.4;transition:background-color .15s,color .15s}
.side-links a:hover{background:var(--nav-hover);color:var(--nav-ink)}
.side-links a.active,.side-links a[aria-current="location"]{background:var(--nav-active-bg);color:var(--nav-active);font-weight:600;box-shadow:inset 3px 0 var(--nav-accent)}
.side-links a b{font-family:var(--font-mono);font-size:var(--text-xs);color:var(--nav-muted);font-weight:400;min-width:18px}
.side-links a.active b,.side-links a[aria-current="location"] b{color:var(--nav-active)}
.side-note{padding:var(--space-3);border:1px solid var(--nav-border);border-radius:var(--radius-md);color:var(--nav-link);font-size:var(--text-xs);line-height:1.7}
.side-bottom{margin-top:auto;padding-top:var(--space-5);font-size:var(--text-xs);color:var(--nav-muted);line-height:1.65}
.local-dot{display:inline-block;width:7px;height:7px;border-radius:var(--radius-pill);background:var(--nav-dot);margin-right:7px;vertical-align:1px}

/* 본문 레이아웃 & 상단바 */
.app-main{margin-left:216px;min-width:0}
.wrap{max-width:1240px;margin:0 auto;padding:var(--space-5) 34px 48px}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:var(--space-3);margin-bottom:var(--space-4);min-height:var(--btn-h)}
.breadcrumb{font-size:var(--text-xs);color:var(--muted)}
.breadcrumb b{color:var(--ink);font-weight:600}
.toolbar{display:flex;gap:var(--space-2);align-items:center}
.toolbar button{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-md);color:var(--ink-2);padding:0 var(--space-3);min-height:var(--btn-h);font-size:var(--text-xs);cursor:pointer}
.version{font:var(--text-xs)/1 var(--font-mono);background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-sm);padding:6px var(--space-2);color:var(--muted)}
.eyebrow{font-size:var(--text-xs);font-weight:700;letter-spacing:.1em;color:var(--accent);margin-bottom:var(--space-1)}
.page-heading{display:block;margin:0 0 var(--space-4)}
.page-heading h1{font-size:var(--text-2xl);line-height:1.3;letter-spacing:-.035em;margin:0 0 var(--space-1);color:var(--ink)}
.page-heading .sub{font-size:var(--text-sm);color:var(--ink-2);max-width:760px}

/* 웹 첫 화면: 압축 업로드 + 워크스페이스 */
.web-heading{margin-bottom:var(--space-4)}
.web-heading h1{font-size:24px}
.upload-grid{display:grid;grid-template-columns:minmax(0,1fr);gap:var(--space-3);align-items:stretch}
.drop{margin:0;padding:var(--space-4) var(--space-5);border:1.5px dashed var(--axis);border-radius:var(--radius-lg);background:var(--surface);box-shadow:var(--shadow);transition:border-color .15s,background-color .15s;text-align:left}
.drop-row{display:flex;align-items:center;justify-content:space-between;gap:var(--space-4);flex-wrap:wrap}
.drop-main{display:flex;align-items:center;gap:var(--space-4);min-width:0;flex:1 1 360px}
.upload-icon{display:grid;place-items:center;flex:none;width:40px;height:40px;border-radius:var(--radius-md);background:var(--accent-bg);color:var(--accent)}
.drop-copy{min-width:0}
.drop .big{font-size:var(--text-md);font-weight:700;line-height:1.4;margin:0 0 2px;color:var(--ink)}
.drop .sub{font-size:var(--text-sm);line-height:1.5;color:var(--ink-2);margin:0}
.drop .btns{margin:0;display:flex;gap:var(--space-2);flex-wrap:wrap;flex:none}
.drop .btns button{padding:0 var(--space-4);min-height:var(--btn-h);border-radius:var(--radius-md);font-size:var(--text-sm)}
.format-tags{display:flex;gap:6px;flex-wrap:wrap;margin-top:var(--space-2)}
.format-tags span{font:var(--text-xs)/1.3 var(--font-mono);color:var(--muted);background:var(--page);border:1px solid var(--grid);padding:2px var(--space-2);border-radius:var(--radius-sm)}
.drop .status{min-height:0;margin-top:var(--space-3);font-size:var(--text-sm);overflow-wrap:anywhere}
.drop .status:empty{display:none;margin-top:0}
.drop .status .bar{margin:var(--space-2) 0 0;max-width:420px}
.workflow-card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-lg);padding:var(--space-3) var(--space-4);box-shadow:var(--shadow-sm);display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--space-3);align-items:start}
.workflow-card h2{grid-column:1 / -1;font-size:var(--text-xs);color:var(--muted);font-weight:600;margin:0}
.workflow-step{display:grid;grid-template-columns:24px 1fr;gap:var(--space-2);align-items:start;padding:0;position:relative}
.workflow-step>span{font:600 var(--text-xs)/1 var(--font-mono);display:grid;place-items:center;background:var(--accent-bg);color:var(--accent);width:24px;height:24px;border-radius:var(--radius-pill)}
.workflow-step b{display:block;font-size:var(--text-sm);font-weight:600;color:var(--ink)}
.workflow-step p{font-size:var(--text-xs);color:var(--muted);margin:2px 0 0;line-height:1.5}
.has-history .workflow-card{display:none}
.has-history .web-heading{margin-bottom:var(--space-3)}
.has-history .drop{padding:var(--space-3) var(--space-4)}

/* 분석 기록 목록 & 카드 위계 */
.history-panel{margin-top:var(--space-5)}
.has-history .history-panel{margin-top:var(--space-4)}
.section-head{display:flex;align-items:center;justify-content:space-between;gap:var(--space-3);margin-bottom:var(--space-3);flex-wrap:wrap}
.section-head h2{font-size:var(--text-lg);margin:0;color:var(--ink)}
.count-pill{display:inline-flex;align-items:center;justify-content:center;min-width:26px;border-radius:var(--radius-sm);font:600 var(--text-xs)/1.2 var(--font-mono);background:var(--accent-bg);color:var(--accent);padding:3px 7px;margin-left:6px;vertical-align:1px}
.list-controls{display:flex;gap:var(--space-2);flex-wrap:wrap}
.list-controls input,.list-controls select{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-md);padding:0 var(--space-3);min-height:var(--btn-h);color:var(--ink);font-size:var(--text-sm);max-width:100%}
.list-controls input{width:240px}
.list{display:grid;gap:var(--space-3)}
.card{background:var(--surface);border:1px solid var(--border);border-left:4px solid var(--grid);border-radius:var(--radius-md);box-shadow:var(--shadow-sm);padding:var(--space-4);min-width:0;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:var(--space-2) var(--space-4);align-items:start;transition:border-color .15s}
.card:hover{border-color:var(--axis)}
.card.card-crit{border-left-color:var(--crit)}
.card.card-crit:hover{border-left-color:var(--crit)}
.card.card-warn{border-left-color:var(--warn)}
.card.card-warn:hover{border-left-color:var(--warn)}
.card-body{min-width:0}
.card-head{display:flex;align-items:baseline;flex-wrap:wrap;gap:var(--space-1) var(--space-2)}
.card a.title{font-size:16px;font-weight:700;letter-spacing:-.015em;color:var(--ink);text-decoration:none;overflow-wrap:anywhere}
.card a.title:hover{color:var(--accent)}
.card .hw-meta{font-size:var(--text-xs);color:var(--ink-2);overflow-wrap:anywhere}
.card .chips{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:var(--space-2)}
.chip{display:inline-flex;align-items:center;gap:6px;border-radius:var(--radius-sm);font-size:var(--text-xs);font-weight:600;padding:3px var(--space-2);border:1px solid var(--border);background:var(--surface);color:var(--ink);white-space:nowrap}
.chip::before{content:'';display:inline-block;width:7px;height:7px;border-radius:var(--radius-pill);background:var(--c);flex:none}
.chip-critical{background:var(--crit-bg);border-color:var(--crit);color:var(--crit)}
.chip-warning{background:var(--warn-bg);border-color:var(--warn);color:var(--warn)}
.chip-zero{background:var(--page);border-color:var(--grid);color:var(--muted);font-weight:500}
.chip-old{--c:var(--muted);background:var(--page);color:var(--muted);font-weight:500}
.top{font-size:var(--text-sm);color:var(--ink-2);line-height:1.55;margin:var(--space-2) 0 0;padding-left:18px}
.top li+li{margin-top:2px}
.card-foot{display:flex;flex-wrap:wrap;align-items:center;gap:var(--space-1) var(--space-2);margin-top:var(--space-3);padding-top:var(--space-2);border-top:1px solid var(--grid);font-size:var(--text-xs);color:var(--muted)}
.card-foot .mono{font-family:var(--font-mono);font-size:var(--text-xs);white-space:normal;overflow-wrap:anywhere;color:var(--ink-2)}
.actions{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.actions a,.actions button{display:inline-flex;align-items:center;justify-content:center;border-radius:var(--radius-sm);font-size:var(--text-xs);font-weight:600;padding:0 var(--space-3);min-height:var(--btn-h-sm);border:1px solid var(--border);background:var(--surface);color:var(--ink-2);text-decoration:none;cursor:pointer}
.actions a:first-child{background:var(--accent-bg);color:var(--accent);border-color:var(--accent)}
.actions a:first-child:hover{background:var(--accent);color:var(--on-solid)}
.actions button[data-del]:hover:not(:disabled){border-color:var(--crit);background:var(--crit-bg);color:var(--crit)}
.empty-state{text-align:center;border:1px dashed var(--axis);border-radius:var(--radius-lg);padding:32px var(--space-4);background:var(--surface);color:var(--muted);font-size:var(--text-sm)}
.empty-state strong{display:block;color:var(--ink);font-size:var(--text-md);margin-bottom:var(--space-1)}

/* 리포트 헤더 & 핵심 요약 */
.report-heading h1{font:700 var(--text-2xl)/1.3 var(--font-sans);overflow-wrap:anywhere}
.report-heading .sub{overflow-wrap:anywhere;font-size:var(--text-sm);color:var(--ink-2)}
.report-heading .mono{white-space:normal;font-size:var(--text-xs)}
.exec-summary{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-lg);padding:var(--space-4) var(--space-5);margin-top:0;box-shadow:var(--shadow)}
.exec-summary h2{font-size:var(--text-md);margin:0 0 var(--space-3);color:var(--ink);display:flex;align-items:center;gap:var(--space-2)}
.summary-grid{display:grid;grid-template-columns:minmax(180px,.9fr) minmax(260px,1.7fr) minmax(180px,.9fr);gap:var(--space-3);align-items:stretch}
.sum-card{background:var(--page);border:1px solid var(--grid);border-radius:var(--radius-md);padding:var(--space-3) var(--space-4);display:flex;flex-direction:column;gap:var(--space-1);min-width:0}
.sum-label{font-size:var(--text-xs);font-weight:600;color:var(--muted)}
.sum-value{font-size:var(--text-md);font-weight:700;color:var(--ink);line-height:1.4;overflow-wrap:anywhere}
.sum-sub{font-size:var(--text-xs);color:var(--ink-2);line-height:1.55;overflow-wrap:anywhere}
.sum-power.is-off{background:var(--crit-bg);border:1.5px solid var(--crit);border-left:5px solid var(--crit)}
.sum-power.is-off .sum-label,.sum-power.is-off .sum-value{color:var(--crit)}
.sum-power.is-on{border-left:4px solid var(--good)}
.sum-power.is-unknown{border-left:4px solid var(--axis)}
.power-pill{display:inline-flex;align-items:center;gap:6px;font-size:var(--text-xs);font-weight:700;padding:2px var(--space-2);border-radius:var(--radius-sm);width:fit-content}
.sum-power.is-off .power-pill{background:var(--crit);color:var(--on-solid)}
.sum-power.is-on .power-pill{background:var(--good-bg);color:var(--good)}
.sum-power.is-unknown .power-pill{background:var(--surface);border:1px solid var(--border);color:var(--muted)}
.sum-incident{border-left:4px solid var(--accent)}
.sum-incident.k-fault{border-left-color:var(--crit)}
.sum-incident.k-unexplained{border-left-color:var(--serious)}
.sum-incident.k-none{border-left-color:var(--good)}
.sum-inc-head{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:2px}
.sum-inc-verdict{font-size:var(--text-sm);color:var(--ink);line-height:1.55;margin:2px 0 0}
.sum-link{display:inline-flex;align-items:center;gap:4px;margin-top:auto;padding-top:var(--space-2);font-size:var(--text-sm);font-weight:600;color:var(--accent);text-decoration:none;width:fit-content}
.sum-link:hover{text-decoration:underline}
.sum-counts{display:flex;gap:var(--space-3);flex-wrap:wrap;align-items:baseline;margin-top:2px}
.sum-stat{display:inline-flex;align-items:baseline;gap:5px;font-size:var(--text-sm);color:var(--ink-2)}
.sum-stat strong{font:700 22px/1.2 var(--font-mono);color:var(--ink)}
.sum-stat.st-crit strong{color:var(--crit)}
.sum-stat.st-warn strong{color:var(--warn)}
.sum-findings.has-crit{border-left:4px solid var(--crit)}
.sum-findings.has-warn{border-left:4px solid var(--warn)}
.sum-findings.is-clear{border-left:4px solid var(--good)}

/* 모바일 빠른 이동 (데스크톱은 사이드바와 중복되므로 숨김) */
.report-nav{display:none;gap:6px;flex-wrap:wrap;margin:var(--space-3) 0 0}
.report-nav a{display:inline-flex;align-items:center;min-height:var(--btn-h-sm);text-decoration:none;color:var(--ink-2);background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-sm);padding:0 var(--space-3);font-size:var(--text-xs);font-weight:500}
.report-nav a:hover,.report-nav a.active,.report-nav a[aria-current="location"]{color:var(--accent);border-color:var(--accent);background:var(--accent-bg);font-weight:600}

/* 사건 수 지표 카드 (사건 흐름 분석 섹션 상단) */
.incident-metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:var(--space-3);margin-bottom:var(--space-3)}
.incident-metric{background:var(--page);border:1px solid var(--grid);border-radius:var(--radius-md);padding:var(--space-3) var(--space-4);position:relative}
.incident-metric label{display:block;font-size:var(--text-xs);color:var(--ink-2);font-weight:600}
.incident-metric strong{display:block;font:600 26px/1.25 var(--font-mono);margin-top:var(--space-1);color:var(--mc,var(--ink))}
.incident-metric:before{content:'';position:absolute;top:14px;right:14px;width:7px;height:7px;border-radius:var(--radius-pill);background:var(--mc,var(--accent))}

/* 리포트 섹션 공통 */
.report-main section{border-radius:var(--radius-lg);padding:var(--space-5) var(--space-6);margin-top:var(--space-5);box-shadow:var(--shadow);min-width:0}
.report-main section.exec-summary{margin-top:0;padding:var(--space-4) var(--space-5)}
.report-main h2{font-size:var(--text-lg);line-height:1.5;margin:0 0 var(--space-3);color:var(--ink)}
.report-main h2 small{display:block;margin:2px 0 0;font-size:var(--text-xs);font-weight:400;line-height:1.6;color:var(--muted)}
.report-main .flow-sum{display:flex;flex-wrap:wrap;gap:var(--space-2);margin-bottom:var(--space-3)}
.report-main .flow-sum .chip{font-size:var(--text-xs);border-radius:var(--radius-sm);background:var(--page);color:var(--ink-2);font-weight:500}
.report-main .flow-sum .chip::before{display:none}
.report-main .flow-notes{font-size:var(--text-sm);background:var(--page);padding:var(--space-3) var(--space-4) var(--space-3) 30px;line-height:1.7;border-radius:var(--radius-md)}
.inc{border:1px solid var(--border);border-left:4px solid var(--kc);border-radius:var(--radius-md);padding:var(--space-4);margin-bottom:var(--space-3);background:var(--surface)}
.inc-title{font-size:var(--text-md);font-weight:700;margin:var(--space-2) 0 var(--space-1);line-height:1.5;color:var(--ink)}
.inc-head{display:flex;flex-wrap:wrap;align-items:center;font-size:var(--text-xs);gap:var(--space-2);color:var(--ink-2)}
.kbadge{display:inline-flex;align-items:center;border-radius:var(--radius-sm);font-size:var(--text-xs);font-weight:700;padding:2px var(--space-2);color:var(--on-solid);background:var(--kc)}
.inc-verdict{font-size:var(--text-base);line-height:1.65;margin:0 0 var(--space-2);color:var(--ink)}
.inc-notes{font-size:var(--text-xs);line-height:1.7;color:var(--ink-2);margin:0 0 var(--space-2);padding-left:18px}
.report-main details summary{font-size:var(--text-sm);font-weight:600;color:var(--accent);padding:var(--space-1) 0;cursor:pointer}

/* 발견 사항 필터 & 목록 */
.ffilter{display:flex;gap:var(--space-2);flex-wrap:wrap;margin:0 0 var(--space-3)}
.ffilter .ff{display:inline-flex;align-items:center;gap:7px;min-height:var(--btn-h-sm);padding:0 var(--space-3);border-radius:var(--radius-md);border:1.5px solid var(--fc,var(--border));background:var(--fbg,var(--surface));color:var(--ink);font-size:var(--text-xs);font-weight:600;cursor:pointer;line-height:1}
.ffilter .ff.b-critical{--fc:var(--crit);--fbg:var(--crit-bg)}
.ffilter .ff.b-warning{--fc:var(--warn);--fbg:var(--warn-bg)}
.ffilter .ff.b-info{--fc:var(--info);--fbg:var(--page)}
.ffilter .ff .ff-dot{width:8px;height:8px;border-radius:var(--radius-pill);background:var(--fc,var(--muted));flex:none}
.ffilter .ff .ff-cnt{font-family:var(--font-mono);font-size:var(--text-xs);color:var(--ink-2)}
.ffilter .ff .ff-state{font-size:var(--text-xs);color:var(--muted);margin-left:2px}
.ffilter .ff:hover{border-color:var(--accent)}
.ffilter .ff[aria-pressed="false"]{background:var(--page);border-style:dashed;border-color:var(--axis);color:var(--muted);text-decoration:line-through}
.ffilter .ff[aria-pressed="false"] .ff-dot{background:transparent;border:2px solid var(--fc,var(--muted))}
.ffilter .ff[aria-pressed="false"] .ff-cnt{color:var(--muted)}
.findings{list-style:none;margin:0;padding:0;display:grid;gap:var(--space-3)}
.report-main .finding{display:flex;gap:var(--space-3);align-items:flex-start;padding:var(--space-4);border:1px solid var(--border);border-left:4px solid var(--border);border-radius:var(--radius-md);background:var(--surface)}
.report-main .finding.f-critical{border-left-color:var(--crit);background:var(--surface);margin:0}
.report-main .finding.f-warning{border-left-color:var(--warn)}
.report-main .finding.f-info{border-left-color:var(--info)}
.finding.f-hide{display:none}
.f-body{min-width:0;flex:1;overflow-wrap:anywhere}
.f-title{font-size:var(--text-md);font-weight:700;color:var(--ink);line-height:1.45}
.f-detail{font-size:var(--text-sm);color:var(--ink-2);margin-top:2px}
.why{margin:var(--space-2) 0 0;font-size:var(--text-sm);line-height:1.6;color:var(--ink)}
.why b{color:var(--ink-2);margin-right:6px;font-weight:700}
.why-action b{color:var(--accent)}
.finding ul.f-evidence,.finding ul{margin:var(--space-2) 0 0;padding:var(--space-2) var(--space-3) var(--space-2) 26px;background:var(--page);border-radius:var(--radius-sm);color:var(--muted);font-size:var(--text-xs);line-height:1.65}
.badge{flex:none;display:inline-flex;align-items:center;gap:5px;min-height:26px;padding:0 var(--space-2);border-radius:var(--radius-sm);font-size:var(--text-xs);font-weight:700;border:1px solid var(--border);background:var(--page);color:var(--ink)}
.badge.b-critical{border-color:var(--crit);background:var(--crit-bg);color:var(--crit)}
.badge.b-warning{border-color:var(--warn);background:var(--warn-bg);color:var(--warn)}
.badge.b-info{border-color:var(--axis);background:var(--page);color:var(--info)}
.badge .ico{display:inline-grid;place-items:center;width:16px;height:16px;border-radius:var(--radius-pill);font-size:var(--text-xs);line-height:1;font-weight:700;color:var(--on-solid)}
.b-critical .ico{background:var(--crit)}
.b-warning .ico{background:var(--warn)}
.b-info .ico{background:var(--info)}

/* 사건 전후 흐름 세로 타임라인 */
table.chain{width:100%;border-collapse:collapse;font-size:var(--text-sm)}
table.chain td{border-bottom:1px solid var(--grid);padding:7px var(--space-2);vertical-align:top}
table.chain tr:last-child td{border-bottom:0}
table.chain td.chain-rel{width:1%;white-space:nowrap;text-align:right;color:var(--muted);padding-right:var(--space-2);font-family:var(--font-mono);font-size:var(--text-xs)}
table.chain td.chain-rail{width:24px;min-width:24px;padding:0;position:relative;text-align:center;vertical-align:top}
table.chain td.chain-rail::before{content:'';position:absolute;left:50%;top:0;bottom:0;width:2px;margin-left:-1px;background:var(--grid)}
table.chain tr:first-child td.chain-rail::before{top:14px}
table.chain tr:last-child td.chain-rail::before{bottom:auto;height:14px}
table.chain tr:only-child td.chain-rail::before{display:none}
table.chain tr.chain-gap td.chain-rail::before{background:none;border-left:2px dashed var(--axis);width:0}
table.chain td.chain-rail .sev{position:relative;z-index:1;display:inline-flex;align-items:center;justify-content:center;min-width:0;margin-top:9px}
table.chain td.chain-rail .sev::before{margin:0;width:9px;height:9px;box-shadow:0 0 0 3px var(--surface)}
table.chain tr.anchor td{background:var(--accent-bg)}
table.chain tr.anchor td.chain-rel{color:var(--accent);font-weight:700}
table.chain tr.anchor td.chain-rail .sev::before{width:11px;height:11px;box-shadow:0 0 0 3px var(--accent-bg),0 0 0 5px var(--accent)}
table.chain td.chain-main{padding-left:var(--space-2);overflow-wrap:anywhere}
.chain-entry{display:flex;align-items:baseline;gap:var(--space-2);flex-wrap:wrap}
.chain-meta{display:inline-flex;align-items:center;gap:5px;flex:none}
.chain-msg{flex:1 1 240px;min-width:0;color:var(--ink);line-height:1.5}
table.chain tr.anchor .chain-msg{font-weight:600}
table.chain tr.chain-gap td.chain-main{color:var(--muted);font-size:var(--text-xs);padding-top:6px;padding-bottom:6px}

/* 타일·표·기타 리포트 요소 */
.report-main .tile{border-radius:var(--radius-md);box-shadow:none;padding:var(--space-3) var(--space-4)}
.report-main .tiles{margin-top:0;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:var(--space-3)}
.tile-value{font:600 24px/1.25 var(--font-mono);margin:var(--space-1) 0}
.tile-sub,.tile-label{font-size:var(--text-xs)}
.report-main th{font-size:var(--text-xs);padding:9px 10px;background:var(--page)}
.report-main td{padding:9px 10px;font-size:var(--text-sm)}
.report-main .mono{font-family:var(--font-mono);font-size:var(--text-xs)}
.report-main .small{font-size:var(--text-xs)}
.report-main .chart svg{height:210px}
.report-main .scroll{border-radius:var(--radius-md)}
.report-main .cols-2{grid-template-columns:repeat(2,minmax(0,1fr))}
.system-info{margin-top:var(--space-5);border:1px solid var(--border);background:var(--surface);border-radius:var(--radius-lg);padding:var(--space-3) var(--space-5)}
.system-info>section{box-shadow:none;border:0;margin:0;padding:var(--space-3) 0}
.report-main .grid{grid-template-columns:repeat(auto-fit,minmax(190px,1fr))}
.report-main .kv dt{font-size:var(--text-xs)}
.report-main .kv dd{font-size:var(--text-sm)}
.report-main footer{font-size:var(--text-xs);overflow-wrap:anywhere}
footer{margin-top:var(--space-6);font-size:var(--text-xs);color:var(--muted);line-height:1.7}
.report-nav-print{display:none}

/* 반응형 */
@media(max-width:1100px){
  .wrap{padding:var(--space-5) var(--space-6)}
  .app-sidebar{width:196px;padding:var(--space-5) var(--space-3)}
  .app-main{margin-left:196px}
  .summary-grid{grid-template-columns:1fr 1fr}
  .summary-grid .sum-incident{grid-column:1 / -1;order:-1}
}
@media(max-width:900px){
  .app-sidebar{display:none}
  .app-main{margin-left:0}
  .report-nav{display:flex}
  .workflow-card{grid-template-columns:1fr}
  .topbar{margin-bottom:var(--space-4)}
  .page-heading h1{font-size:24px}
}
@media(max-width:620px){
  .wrap{padding:var(--space-4) var(--space-3) 36px}
  .workflow-card{display:none}
  .page-heading h1{font-size:22px}
  .page-heading .sub{font-size:var(--text-sm)}
  .topbar{gap:var(--space-2);margin-bottom:var(--space-3)}
  .version{display:none}
  .toolbar{gap:6px}
  .toolbar button{padding:0 var(--space-2)}
  .drop{padding:var(--space-3)}
  .drop-main{gap:var(--space-3)}
  .drop .btns{width:100%}
  .drop .btns button{flex:1}
  .section-head{align-items:stretch}
  .list-controls{width:100%}
  .list-controls input{flex:1;width:150px;min-width:0}
  .list-controls select{max-width:150px}
  .card{grid-template-columns:1fr;padding:var(--space-3)}
  .actions{margin-top:var(--space-1)}
  .summary-grid{grid-template-columns:1fr}
  .summary-grid .sum-incident{grid-column:auto;order:0}
  .incident-metrics{grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--space-2)}
  .incident-metric strong{font-size:22px}
  .report-heading h1{font-size:22px}
  .report-main section{padding:var(--space-4) var(--space-3)}
  .report-main section.exec-summary{padding:var(--space-3)}
  .report-main .cols-2{grid-template-columns:minmax(0,1fr)}
  .report-main .finding{flex-direction:column;gap:var(--space-2);padding:var(--space-3)}
  .report-main .flow-notes{padding-left:24px}
  .inc{padding:var(--space-3)}
  .inc-title{font-size:var(--text-base)}
  .inc-verdict{font-size:var(--text-sm)}
  .report-main .controls input[type=search]{min-width:0}
  .report-main .tip{white-space:normal;max-width:260px}
  .report-main .grid{grid-template-columns:minmax(0,1fr)}
  table.chain td.chain-rel{padding:7px 4px 7px 0;font-size:var(--text-xs)}
  table.chain td.chain-rail{width:18px;min-width:18px}
  table.chain td.chain-main{padding:7px 0 7px 6px}
  .chain-entry{flex-direction:column;gap:3px}
  .chain-msg{flex:none;width:100%}
}
@media(prefers-reduced-motion:reduce){
  html{scroll-behavior:auto}
  *,*:before,*:after{animation:none!important;transition:none!important}
}
@media print{
  .app-sidebar,.topbar,.report-nav,.ffilter{display:none!important}
  .finding.f-hide{display:flex!important}
  .app-main{margin:0}
  .wrap{max-width:none;padding:0}
  .report-main section,.incident-metric,.exec-summary{box-shadow:none}
  .system-info{display:block}
  .system-info>section{display:block!important}
  body{background:var(--surface);color:var(--ink)}
  .print-only{display:block}
  .summary-grid{grid-template-columns:repeat(3,minmax(0,1fr))}
}
"""

BRAND = '<span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span>'
