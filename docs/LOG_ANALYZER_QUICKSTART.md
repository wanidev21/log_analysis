# 서버 로그 분석기

엔지니어 PC에서 BMC 덤프와 Linux 로그를 분석하는 도구입니다. 이 폴더 전체만 있으면 실행할 수 있으며 설치 검증기는 필요하지 않습니다. Python 3.8 이상이 필요합니다.

## Windows에서 실행

`서버 로그 분석기.bat`을 더블클릭하세요. 브라우저가 열리면 로그 파일이나 폴더를 끌어다 놓습니다. 실행 오류는 폴더 안의 `launcher-error.log`에서 확인할 수 있습니다.

## Linux 또는 macOS PC에서 실행

```sh
sh ./launch_log_analyzer.sh
```

명령으로 분석할 수도 있습니다.

```sh
python3 serverlog.py /path/to/logs -o reports --open
```

분석은 PC 안에서 수행하며, 웹 실행 결과는 이 폴더의 `reports/`에 저장됩니다. 다른 PC로 옮길 때는 폴더 전체를 복사하세요. `servercommon/`은 실행에 필요한 공통 규칙입니다.

상세 설명: MANUAL.md
