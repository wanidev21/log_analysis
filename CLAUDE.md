# 서버 로그 분석기 / 서버 설치 검증기

Lenovo 서버(IMM2·XCC)용 도구 두 개를 한 저장소에 둔다. 둘 다 Python 표준 라이브러리만 쓴다.

| 도구 | 버전 | 실행 위치 | 목적 |
|---|---|---|---|
| 서버 로그 분석기 (`serverlog`) | 0.6.0 | 엔지니어 PC | 반출한 BMC 서비스 덤프와 OS 로그를 한 시간축에 올려 사건 흐름(원인 → 결과 → 복구)을 판정하고 HTML 리포트를 만든다 |
| 서버 설치 검증기 (`serverinstall`) | 0.2.0 | 새로 설치한 서버의 OS 안 | BMC(Redfish)와 OS 정보를 교차 확인해 HW·OS 이상을 점검하고 HTML 보고서를 만든다 |

사용자 문서는 `README.md`(분석기)와 `serverinstall/README.md`(검증기)에 있다. 배포 묶음에 넣는 짧은 안내는 `docs/*_QUICKSTART.md`, 보완·검증 기록은 `docs/VALIDATION.md`에 있다.

## 실행

### 서버 로그 분석기 (Python 3.8 이상)
```
python serverlog.py <폴더 또는 압축 파일> [-o 결과.html] [--open] [--os-tz +09:00]
python serverlog.py --formats              # 지원 형식 목록
python serverlog_web.py                    # 웹 화면, 127.0.0.1:8765, 브라우저 자동 실행
python serverlog_web.py --host 0.0.0.0 --no-browser   # 팀 공유
```
- Windows에서는 `서버 로그 분석기.bat`을 더블클릭한다. Linux·macOS PC에서는 `launch_log_analyzer.sh`를 쓴다. 둘 다 `launch_log_analyzer.py`를 거쳐 웹 화면을 연다(실패하면 `launcher-error.log`).
- Windows는 Hyper-V·WSL 예약 포트 범위(`netsh interface ipv4 show excludedportrange protocol=tcp`)에 든 포트에 바인드하지 못한다. 기본 8765는 보통 범위 밖이다.
- 웹 화면은 리포트를 `reports/`에 저장하고 목록을 `reports/index.json`에 남긴다. 실행 기록은 `serverlog_web.log`에 쌓인다. 30분 동안 쓰지 않으면 저절로 종료되고, 업로드 한도는 1GB이다.
- CLI 종료 코드: 지원하지 않는 덤프이거나 압축이 손상됐으면 2를 돌려준다.

### 서버 설치 검증기 (Python 3.6 이상, 대상 서버에서 root로 실행)
```
python3 serverinstall.py --bmc-user USERID -o /tmp
/usr/libexec/platform-python serverinstall.py ...      # RHEL 8
python serverinstall.py --sos <sosreport 폴더> --redfish-mock <DMTF mockup 폴더>   # 개발용(숨은 옵션)
```
- BMC 기본 주소는 XCC LAN over USB(`redfish.DEFAULT_HOST`)이다. 암호는 `SERVERINSTALL_BMC_PASSWORD` 환경 변수로 주거나 실행 중에 입력한다. `--no-bmc`를 주면 OS만 점검한다.
- TLS: 기본 주소(LAN over USB)는 인증서를 검증하지 않는다. 다른 `--bmc-host`는 검증하며, 자체 서명 인증서면 `--bmc-ca FILE`이나 `--bmc-insecure`를 쓴다. 인증서 오류여도 OS 점검은 끝까지 진행한다.
- 대상 서버에서는 `run_install_check.sh`로 실행해도 된다(python3 → platform-python 순으로 찾고, 보고서는 스크립트 옆 `reports/`).
- 결과는 `install_check_<시리얼>_<시각>.html` 파일로 나온다. 종료 코드: FAIL 1, INCOMPLETE(미확인 항목 있음·BMC 생략·실행 오류) 2, 그 외(PASS·WARN) 0.
- 종합 결과는 FAIL > INCOMPLETE(skip 항목) > WARN > PASS 순으로 정한다. BMC가 상태값(health)을 주지 않은 장치는 정상이 아니라 skip으로 남긴다.

### 테스트와 배포
```
python -m unittest discover -s tests        # 저장소 루트에서 실행
python scripts/build_release.py [--output-dir 폴더]   # dist/ 에 도구별 실행 폴더와 ZIP
```
- `tests/demo_fixture.py`는 고객 정보 없는 sosreport·Redfish mockup을 만든다. 검증기를 끝까지 돌려 볼 때 이것을 `--sos`, `--redfish-mock`에 넘긴다.
- `dist/`(배포 산출물)와 `repositories/`(분리한 저장소 사본)는 git 제외 대상이다. 소스를 고친 뒤 배포본에 반영하려면 다시 빌드한다.

## 구조

```
serverlog.py            분석기 CLI 진입점
serverlog_web.py        분석기 웹 화면 (http.server 기반, 업로드 → 분석 → reports/ 보관)
launch_log_analyzer.py  PC용 실행기 (.bat / .sh 가 호출)
서버 로그 분석기.bat     Windows 더블클릭 실행
serverlog/
  core.py       입력 처리(압축·중첩 압축), 덤프 찾기, BMC·OS 짝 맞추기, 개별 규칙, 집계
                (파일 맨 위 docstring에 벤더 파서가 돌려줄 "공통 형식 덤프" 스키마가 있음)
  flow.py       사건 흐름 분석과 판정 (장애 추정 / 계획 작업 / 원인 미상)
  oslog.py      OS 로그 읽기, 시간대 판단, 이벤트 분류(classify_line), UPLOAD_PATTERNS
  report.py     외부 파일 없이 열리는 단일 HTML 리포트
  ui.py         웹 화면·리포트가 함께 쓰는 화면 요소
  knowledge.py  메시지별 해설·권장 조치
  lzop.py       .tzz(lzop) 해제 (순수 Python)
  vendors/      벤더별 BMC 파서. __init__.py의 PARSERS에 등록
                _lenovo.py(IMM2·XCC 공통), lenovo_imm2.py, lenovo_xcc.py
serverinstall.py        검증기 진입점
run_install_check.sh    대상 서버용 실행 스크립트
serverinstall/
  source.py     OS 데이터 소스 (LiveSource: 실행 중인 서버 / SosSource: sosreport)
  oscollect.py  OS 정보 수집·정규화
  redfish.py    Redfish 수집 (mockup 폴더도 읽음)
  inventory.py  PCIe 카드 짝짓기, RAID 볼륨과 OS 디스크 연결
  checks.py     교차 확인과 판정
  report.py     콘솔 요약과 HTML 보고서
servercommon/
  osrules.py    OS 로그 분류 규칙(classify_line). 분석기와 검증기가 함께 쓴다
tests/          unittest 회귀 테스트, demo_fixture.py(시연 자료)
scripts/        build_release.py (배포 묶음 생성)
docs/           빠른 안내서, 검증 기록
sample log/, reports/   실제 로그와 생성된 리포트 (git 제외 대상)
```

## 작업할 때 주의할 점

- **외부 패키지를 추가하지 않는다.** 두 도구 모두 표준 라이브러리만 쓰는 것을 전제로 한다.
- **검증기 쪽은 Python 3.6 문법만 쓴다.** RHEL 8 platform-python에서 돌아야 하므로 walrus(`:=`), `str.removeprefix` 같은 3.8+ 문법을 쓰면 안 된다.
  - 3.6 호환을 지켜야 하는 범위는 `serverinstall.py`, `serverinstall/`, `servercommon/`이다. 검증기는 `serverlog/`를 import하지 않는다(OS 로그 분류 규칙은 `servercommon.osrules`로 분리).
  - `servercommon/`은 분석기(`serverlog/oslog.py`)도 쓰므로, 고칠 때 두 도구를 모두 확인한다.
  - 서버에는 `serverinstall.py`, `serverinstall/`, `servercommon/`을 함께 복사한다(`scripts/build_release.py`가 만든 묶음을 쓰면 된다).
  - 3.6 문법 확인: `ast.parse(src, feature_version=(3, 6))`.
- **검증기의 화면 출력은 영문으로 쓴다.** GUI 없는 서버의 텍스트 콘솔은 한글을 표시하지 못한다. 한글은 HTML 보고서에만 쓴다.
- 검증기는 서버 설정을 바꾸지 않는다. BMC에 닿지 않으면 HW 항목을 "생략"으로 표시하고 OS 점검은 끝까지 진행한다.
- Redfish 수집은 표준 스키마 기준으로 작성했고 실제 XCC 장비에서는 아직 검증하지 않았다(README에 명시).
- 분석기의 시간 기준: BMC 이벤트 `ts`는 UTC datetime으로 다루고, OS 로그 시간대는 자동으로 판단하거나 `--os-tz`로 지정한다.
- 연도 없는 syslog는 파일 수정 시각으로 연도를 추정한다. 압축을 풀 때 원래 수정 시각을 남겨야 한다(`core._extract_into`).
- 압축 해제는 입력 하나(중첩 압축 포함)에 총량 `MAX_EXTRACT_BYTES`, 항목 수 `MAX_EXTRACT_MEMBERS` 한도를 함께 적용한다. 해제 코드를 고칠 때 이 예산과 경로 탈출·링크 차단을 유지한다.
- 벤더 파서를 추가하는 절차:
  1. 모듈에 `KEY`, `VENDOR`, `NAME`, `PRODUCTS`, `INPUT_FILES`, `KNOWLEDGE`, `detect(root)`, `parse(root, name)`를 갖춘다.
  2. `vendors/__init__.py`의 `PARSERS`에 등록한다.
  3. 웹 업로드는 `INPUT_FILES`와 `oslog.UPLOAD_PATTERNS`에 맞는 파일만 받으므로, 새 파일을 읽게 되면 이 목록도 고친다.
  4. 결과·원인·복구 문구가 `flow.py`의 규칙에 걸리는지 확인한다.
- **민감 정보**: 로그와 리포트에는 IP, 시리얼, 계정이 들어 있다. `.gitignore`가 `sample log/`, `samples/`, `reports/`, `*_report.html`, `install_check_*.html`, 각종 압축 파일, `*.log`를 제외하고 있으니, 이 규칙을 약화하거나 샘플·리포트를 커밋하지 않는다.
- 웹 화면은 기본으로 127.0.0.1에만 바인드된다. 로그인과 권한 기능이 없으므로 외부 공개를 전제로 한 변경은 피한다.
- 문서, 주석, 보고서 문구는 한국어로 쓴다. 기존 코드처럼 `%` 포맷 문자열을 쓴다.
- 수정한 뒤에는 `python -m unittest discover -s tests`를 돌리고, `sample log/`의 실제 덤프로 CLI를 돌려 리포트를 확인한다. 검증기는 `tests/demo_fixture.py`가 만든 자료로 `--sos`, `--redfish-mock` 실행까지 확인한다.
- 파일을 읽고 쓸 때는 `encoding='utf-8'`을 명시한다. Windows 기본 인코딩(cp949)에서 깨진다.
- 브랜치: 기본 브랜치는 `main`이고, 검증기 작업은 `serverinstall` 브랜치에서 진행 중이다.
