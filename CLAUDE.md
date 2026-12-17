# 서버 로그 분석기

Lenovo 서버(IMM2·XCC)의 BMC 서비스 덤프와 OS 로그를 한 시간축에 올려 사건 흐름(원인 → 결과 → 복구)을 판정하고 HTML 리포트를 만드는 도구(`serverlog`, v0.6.0)다. 엔지니어 PC에서 실행하며 Python 표준 라이브러리만 쓴다.

사용자 문서는 `README.md`, 배포 묶음에 넣는 짧은 안내는 `docs/LOG_ANALYZER_QUICKSTART.md`, 보완·검증 기록은 `docs/VALIDATION.md`에 있다.

서버 설치 검증기(`serverinstall`)는 별도 프로젝트로 분리했다. 이 저장소에는 커밋 `4d43935`까지 코드와 테스트가 남아 있다(`git archive 4d43935 serverinstall serverinstall.py servercommon tests run_install_check.sh` 등으로 꺼낼 수 있음). 이 저장소에 검증기 코드를 다시 넣지 않는다.

## 실행 (Python 3.8 이상)

```
python serverlog.py <폴더 또는 압축 파일> [-o 결과.html] [--open] [--os-tz +09:00]
python serverlog.py --formats              # 지원 형식 목록
python serverlog_web.py                    # 웹 화면, 127.0.0.1:8765(사용 중이면 8766~8774), 브라우저 자동 실행
python serverlog_web.py --host 0.0.0.0 --no-browser   # 팀 공유
```
- Windows에서는 `서버 로그 분석기.bat`을 더블클릭한다. Linux·macOS PC에서는 `launch_log_analyzer.sh`를 쓴다. 둘 다 `launch_log_analyzer.py`를 거쳐 웹 화면을 연다(실패하면 `launcher-error.log`).
- Windows는 Hyper-V·WSL 예약 포트 범위(`netsh interface ipv4 show excludedportrange protocol=tcp`)에 든 포트에 바인드하지 못한다. 기본 8765는 보통 범위 밖이다. `--port`를 주지 않으면 8765~8774 중 이미 떠 있는 분석기를 재사용하고, 없으면 빈 포트를 쓴다(같은 PC의 다른 앱이 8765를 쓰는 경우가 있음). 시작하지 못하면 `StartError`를 내고 실행기가 오류 창을 띄운다.
- 웹 화면은 리포트를 `reports/`에 저장하고 목록을 `reports/index.json`에 남긴다. 실행 기록은 `serverlog_web.log`에 쌓인다. 30분 동안 쓰지 않으면 저절로 종료되고, 업로드 한도는 1GB이다.
- CLI 종료 코드: 지원하지 않는 덤프이거나 압축이 손상됐으면 2를 돌려준다.

### 테스트와 배포
```
python -m unittest discover -s tests        # 저장소 루트에서 실행
python scripts/build_release.py [--output-dir 폴더]   # dist/server-log-analyzer/ 와 ZIP
```
- `dist/`(배포 산출물)와 `repositories/`(분리한 저장소 사본)는 git 제외 대상이다. 소스를 고친 뒤 배포본에 반영하려면 다시 빌드한다.

## 구조

```
serverlog.py            CLI 진입점
serverlog_web.py        웹 화면 (http.server 기반, 업로드 → 분석 → reports/ 보관)
launch_log_analyzer.py  PC용 실행기 (.bat / .sh 가 호출)
서버 로그 분석기.bat     Windows 더블클릭 실행
serverlog/
  core.py       입력 처리(압축·중첩 압축), 덤프 찾기, BMC·OS 짝 맞추기, 개별 규칙, 집계
                (파일 맨 위 docstring에 벤더 파서가 돌려줄 "공통 형식 덤프" 스키마가 있음)
  flow.py       사건 흐름 분석과 판정 (장애 추정 / 계획 작업 / 원인 미상)
  oslog.py      OS 로그 읽기, 시간대 판단, UPLOAD_PATTERNS
  osrules.py    OS 로그 메시지 분류 규칙(classify_line)
  report.py     외부 파일 없이 열리는 단일 HTML 리포트
  ui.py         웹 화면·리포트가 함께 쓰는 화면 요소
  knowledge.py  메시지별 해설·권장 조치
  lzop.py       .tzz(lzop) 해제 (순수 Python)
  vendors/      벤더별 BMC 파서. __init__.py의 PARSERS에 등록
                _lenovo.py(IMM2·XCC 공통), lenovo_imm2.py, lenovo_xcc.py
tests/          unittest 회귀 테스트
scripts/        build_release.py (배포 묶음 생성)
docs/           빠른 안내서, 검증 기록
sample log/, reports/   실제 로그와 생성된 리포트 (git 제외 대상)
```

## 작업할 때 주의할 점

- **외부 패키지를 추가하지 않는다.** 표준 라이브러리만 쓰는 것을 전제로 한다.
- 시간 기준: BMC 이벤트 `ts`는 UTC datetime으로 다루고, OS 로그 시간대는 자동으로 판단하거나 `--os-tz`로 지정한다.
- 연도 없는 syslog는 짝지어진 BMC 덤프의 수집 시각을 우선 기준으로, 없으면 파일 수정 시각으로 연도를 추정한다. 그래서 압축을 풀 때 원래 수정 시각을 남겨야 한다(`core._extract_into`).
- 압축 해제는 입력 하나(중첩 압축 포함)에 총량 `MAX_EXTRACT_BYTES`, 항목 수 `MAX_EXTRACT_MEMBERS` 한도를 함께 적용한다. 해제 코드를 고칠 때 이 예산과 경로 탈출·링크 차단을 유지한다.
- 벤더 파서를 추가하는 절차:
  1. 모듈에 `KEY`, `VENDOR`, `NAME`, `PRODUCTS`, `INPUT_FILES`, `KNOWLEDGE`, `detect(root)`, `parse(root, name)`를 갖춘다.
  2. `vendors/__init__.py`의 `PARSERS`에 등록한다.
  3. 웹 업로드는 `INPUT_FILES`와 `oslog.UPLOAD_PATTERNS`에 맞는 파일만 받으므로, 새 파일을 읽게 되면 이 목록도 고친다.
  4. 결과·원인·복구 문구가 `flow.py`의 규칙에 걸리는지 확인한다.
- **민감 정보**: 로그와 리포트에는 IP, 시리얼, 계정이 들어 있다. `.gitignore`가 `sample log/`, `samples/`, `reports/`, `*_report.html`, `install_check_*.html`, 각종 압축 파일, `*.log`를 제외하고 있으니, 이 규칙을 약화하거나 샘플·리포트를 커밋하지 않는다.
- 웹 화면은 기본으로 127.0.0.1에만 바인드된다. 로그인과 권한 기능이 없으므로 외부 공개를 전제로 한 변경은 피한다.
- 문서, 주석, 보고서 문구는 한국어로 쓴다. 기존 코드처럼 `%` 포맷 문자열을 쓴다.
- 수정한 뒤에는 `python -m unittest discover -s tests`를 돌리고, `sample log/`의 실제 덤프로 CLI를 돌려 리포트를 확인한다.
- 파일을 읽고 쓸 때는 `encoding='utf-8'`을 명시한다. Windows 기본 인코딩(cp949)에서 깨진다.
- 브랜치: `main`에서 작업한다.
