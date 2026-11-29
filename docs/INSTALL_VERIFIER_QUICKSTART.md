# 서버 설치 검증기

설치가 끝난 Linux 서버에서 BMC와 OS 정보를 비교하는 도구입니다. 이 폴더 전체만 복사하면 되며 로그 분석기는 필요하지 않습니다. Python 3.6 이상이 필요합니다.

## 대상 서버에서 실행

압축을 풀고 `server-install-verifier` 폴더로 이동한 뒤 root로 실행하세요.

```sh
sh ./run_install_check.sh --bmc-user USERID
```

BMC 암호는 실행 중에 입력합니다. Python 3가 없으면 RHEL 8의 `/usr/libexec/platform-python`을 자동으로 찾습니다. 서버 설정은 변경하지 않습니다.

보고서는 이 폴더의 `reports/`에 생성됩니다. 저장 위치를 지정하려면:

```sh
sh ./run_install_check.sh --bmc-user USERID -o /tmp/install-reports
```

BMC 연결 없이 OS만 확인하려면:

```sh
sh ./run_install_check.sh --no-bmc
```

기본 출력 폴더에 쓰기 권한이 없으면 `-o`로 쓸 수 있는 위치를 지정하세요. Windows에서는 도움말 확인과 오프라인 자료 시험만 가능합니다.

## 결과 확인

- PASS: 수집한 정보에서 지원 규칙에 해당하는 이상·주의·미확인 항목 없음
- WARN: 확인이 필요한 주의 항목 있음
- INCOMPLETE: 읽지 못했거나 대응을 확정하지 못한 항목 있음
- FAIL: 이상 항목 있음

종료 코드는 PASS·WARN 0, FAIL 1, INCOMPLETE·실행 오류 2입니다. 생성된 HTML을 PC로 가져와 브라우저에서 확인하세요.

다른 서버로 옮길 때는 `serverinstall.py`, `serverinstall/`, `servercommon/`, 실행기를 포함한 폴더 전체를 복사하세요. 실제 XCC·RHEL 서버 검증은 아직 필요합니다.

상세 설명: MANUAL.md

## BMC 인증서와 보고서 탐색

기본 LAN over USB 주소(`169.254.95.118`)는 자체 서명 인증서를 허용합니다. 다른 `--bmc-host`는 기본적으로 시스템 신뢰 저장소로 인증서를 검증합니다. 사설 CA를 쓰면 CA 번들을 지정하세요.

```sh
sh ./run_install_check.sh --bmc-host xcc.example.com --bmc-user USERID --bmc-ca /path/to/ca.pem
```

인증서 검증을 명시적으로 생략하려면 `--bmc-insecure`를 지정합니다. 이때 영문 경고가 출력됩니다. 인증서 검증 실패 시 해당 옵션 안내와 함께 HW 점검을 생략하고 OS 점검과 HTML 생성을 계속합니다.

HTML 상단 목차로 각 구성 표에 이동할 수 있습니다. 점검 결과의 판정(fail/warn/skip/ok/info)·영역 칩을 눌러 표시할 항목을 조합합니다. JavaScript가 꺼져 있으면 모든 항목이 보입니다.

RAID 볼륨은 WWN·시리얼 등 안정 식별자를 우선 대조하며, 용량만 같으면 양쪽에서 유일한 후보일 때만 일대일로 연결합니다. 중복 후보는 미확정으로 남깁니다. 실시간 시계 비교는 BMC Manager 응답 수신 시점의 OS UTC를 사용하며, sosreport는 저장된 OS 시각 기준임을 표시합니다.
