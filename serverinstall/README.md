# 서버 설치 검증기 (ServerInstall Verifier)

새로 설치한 서버의 **OS 안에서 한 번 실행**해, HW(BMC)와 OS가 모두 정상인지 점검하는 도구입니다.
서버 설치 → BMC 셋업 → OS 설치가 끝난 뒤에 실행합니다.

- 화면에 판정 요약을 보여 주고, 반출용 HTML 보고서(`install_check_<시리얼>_<시각>.html`)를 만듭니다.
- 인벤토리는 **있는 그대로** 보여 줍니다. 납품 사양과의 비교는 엔지니어가 합니다.
- 핵심은 **BMC와 OS의 교차 확인**입니다. 한쪽만 봐서는 안 보이는 문제를 잡습니다.

## 실행

```sh
# root 로 실행 (dmidecode 등에 필요)
python3 serverinstall.py --bmc-user USERID -o /tmp

# RHEL 8 처럼 python3 명령이 없으면
/usr/libexec/platform-python serverinstall.py --bmc-user USERID -o /tmp
```

- `serverinstall.py`, `serverinstall/`, `serverlog/` 를 함께 복사해야 합니다 (OS 오류 분류 규칙을 공유).
- Python 3.6 이상, 표준 라이브러리만 씁니다. 서버에 아무것도 설치하지 않습니다.
- BMC 암호는 실행 중에 입력하거나 `SERVERINSTALL_BMC_PASSWORD` 환경 변수로 줍니다.
- BMC 는 XCC LAN over USB 주소(`169.254.95.118`)로 접속합니다. 다르면 `--bmc-host` 로 지정합니다.
- BMC 에 닿지 않으면 HW 항목은 **생략**으로 표시하고 OS 점검은 끝까지 진행합니다.
  도구가 서버의 네트워크 설정을 바꾸지는 않습니다.
- 모니터에는 결과(PASS/WARN/FAIL), 문제 영역, 주요 사양(CPU·메모리·RAID·PCIe·NIC), 보고서 경로만 몇 줄로 보여 줍니다.
  GUI 없는 서버의 텍스트 콘솔은 한글을 못 그리므로 화면 문구는 영문입니다. 자세한 내용은 한글 HTML 보고서에 있습니다.
- 종료 코드: 이상 항목이 있으면 1, 없으면 0.

## 점검 항목

| 영역 | 내용 | 비교 |
|---|---|---|
| 시스템 | 시리얼 번호 | BMC ↔ OS(dmidecode) |
| CPU | 개수, 스레드 수, 모델, BMC 상태 | BMC ↔ OS |
| 메모리 | DIMM 개수·용량·슬롯, BMC 상태, OS 가용 메모리 비율, 동작 속도 | BMC ↔ OS |
| PCIe | 카드 단위(슬롯 순)로 BMC 와 짝지음(vendor/device ID·슬롯), OS 미인식 카드, 링크 폭·속도 저하, 드라이버 누락 | BMC ↔ OS |
| NIC | BMC 가 아는 포트(MAC)가 OS 에 모두 보이는지, 링크 상태, LAN over USB IP | BMC ↔ OS |
| 디스크 | BMC 물리 드라이브 상태, OS 로컬 디스크(FC·iSCSI LUN 은 한 줄로 묶음) | BMC, OS |
| RAID | 볼륨별 RAID 수준·구성 드라이브·상태, 대응하는 OS 디스크(용량 기준), 볼륨 밖 드라이브 | BMC ↔ OS |
| 전원·냉각 | PSU·이중화. 팬·온도는 이상일 때만 표시 | BMC |
| 커널 | 커널 로그의 HW·드라이버 오류 | OS |
| OS | 실패한 systemd 서비스, NTP 동기화, BMC↔OS 시계 차이 | OS, BMC ↔ OS |

판정: **이상**(바로 조치) / **주의**(확인 필요) / **정상** / **참고**(있는 그대로 정보) / **생략**(읽지 못함)

## 한계

- Redfish 수집은 표준 스키마 기준으로 만들었고 **실제 XCC 에서는 아직 검증하지 않았습니다.**
  첫 실장비 실행 결과를 보고 경로·필드를 맞춰야 합니다.
- Linux 전용입니다. Windows Server 는 OS 수집기만 추가하면 되도록 수집과 판정을 나눠 두었습니다.
- 보고서는 HW 구성에 집중합니다. BMC 이벤트 로그는 넣지 않습니다 (장애 분석은 서버 로그 분석기로).
- RAID 수준은 Redfish 볼륨 정보(RAIDType)에서 읽습니다. 펌웨어가 주지 않으면 "받지 못함"으로 표시합니다.
- 번인(부하) 테스트는 아직 없습니다 (옵션으로 추가 예정).

## 개발용

Linux 장비 없이 검증하려고 숨은 옵션을 둡니다.

```sh
python serverinstall.py --sos <풀어 둔 sosreport 폴더> --redfish-mock <DMTF mockup 폴더>
```

| 파일 | 역할 |
|---|---|
| `serverinstall.py` | 실행 진입점 |
| `serverinstall/source.py` | OS 데이터 소스 (실행 중인 서버 / sosreport) |
| `serverinstall/oscollect.py` | OS 정보 수집·정규화 |
| `serverinstall/redfish.py` | BMC Redfish 수집 (mockup 폴더도 읽음) |
| `serverinstall/inventory.py` | PCIe 카드 짝짓기, RAID 볼륨 ↔ OS 디스크 연결 |
| `serverinstall/checks.py` | 교차 확인과 판정 |
| `serverinstall/report.py` | 화면 요약과 HTML 보고서 |
