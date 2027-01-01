# 구현 기록

### Session 1 · 2026-12-20 · P0

- main 1d32690에서 refactor/dfmk-v1 분기. b72f57c 이후 명세만 변경됨. 이전 실행 CI 없음.
- R01, R02 재현. 임시 폴더에서 고정 합성 값 1로 원본 실행 시 기존 파일 삭제와 verbose 개인키 출력 확인. 종료 후 단일 counted 파일 29바이트, 기존 C는 앞 28바이트만 소비.
- R01 수정. 암호 라이브러리 생성 API, 경로 제한, 배타 생성, 별도 private 내보내기 및 COMPLETE 도입. 종전 CLI는 새 패키지에 위임. 시작한 폴더는 실패 시에도 덮어쓰지 않는다.
- Python 3.12.16 Linux, pytest tests/tools T01~02 4건 통과. Windows ACL은 검증 대기. R02~05는 저장·제어 단계에서 처리한다.

### Session 1 · 2026-12-20 · P1~P9

기준은 main 1d32690이다. [소스·시험 4cec72f](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/commit/4cec72f8815bd0831e96b7bf6b79852a34da899e)까지 검증했다. 원본 대조 문서 세 편과 명세에 따른 합성 입력만 사용했다. 연결된 사용자 PC와 실기기가 없어 GitHub에서 받은 격리 복제본으로 작업했다. 사용자 작업 폴더, 실제 키와 장치 Flash는 변경하지 않았다.

| 단계 | 상태 | 근거와 한계 |
| --- | --- | --- |
| P0 | VERIFIED (Linux) | T01~02. 같은 접두사와 동시 생성, 경로 이탈, 오류 및 비노출 확인. Windows ACL 실증은 대기 |
| P1 | VERIFIED | T13. ESP-IDF 5.5.2 네 타깃 독립 빌드·재빌드·크기·파티션 검사. 2 MiB와 슬롯 초과, 표 손상 거부 |
| P2 | VERIFIED (빌드·호스트) | protocol, storage, ble_manager, device_manager 분리. T07 합성 Apple 256개 및 Google 31바이트 통과. 각 ELF에 app_main 1개 확인 |
| P3 | VERIFIED (오프라인) | T03~06. 공통 고정 벡터, CRC, 종류, 버전, 길이, 패딩, 읽기 실패 및 슬롯 조합 시험 |
| P4 | IN_PROGRESS | T08~12, T15 모의 제어기 통과. 무선 주소 실측, 실제 큐 포화와 호스트 종료·자원 회수는 미검증 |
| P5 | VERIFIED (Linux) | 설치한 CLI 및 기존 스크립트 시험. T14 두 영역 삭제와 바이트별 쓰기 사이 재시작 및 복구 모의 검증 |
| P6 | IN_PROGRESS | 네 명령과 GPIO 선택 설정 구현. 모의 오류 및 취소 시험 통과. 실제 UART·USB·버튼 동작 미확인 |
| P7 | BLOCKED | 보드와 전류 계측기가 없어 T16 및 24시간 시험 미실행 |
| P8 | DEFERRED | 2 MiB, OTA 전송, 보안 부팅, 심층 절전 신규 도입 보류 |
| P9 | IN_PROGRESS | 호스트 및 빌드 결과만 확보. 무선·보드 검증 전 실사용 배포 보류 |

#### 결정 및 재현 기록

- 커밋된 sdkconfig와 esp32의 새 defaults를 대조했다. 4 MiB, 사용자 CSV, NimBLE 4역할, ESP32 모뎀 절전, INFO 기본 로그, 크기 최적화를 유지했다. NimBLE 로그는 식별자 보호를 위해 껐다. 메인 태스크 스택은 6144바이트다. 타깃 강제 설정과 생성물 추적은 제거했다.
- 초기 C6/H2 빌드는 기존 esp_nimble_hci.h 포함에서 실패했다. 불필요한 헤더를 제거하고 고정 버전의 공용 NimBLE API를 사용했다. 빈 data subtype은 실제 생성된 표의 0x06과 비교한다. 두 OTA 및 두 데이터 영역은 그대로다.
- R04~05. 단발 타이머는 제어 태스크 하나의 절대 만료 시각과 알림 대기로 구현했다. 별도 타이머 객체의 생성·시작·취소 API가 없으므로 그 API의 장애 주입은 해당하지 않는다. T11은 큐 유실 신호와 GAP 종료를 시험했다. STOP/RESET은 일반 큐와 독립된 플래그로 처리한다. NimBLE 구성·시작·정지의 동기 반환은 즉시 후속 이벤트로 넘기고 GAP 완료는 작업 번호로 대조한다.
- 최초 상태 시험에서 저장 오류에 NO_ACTION을 기대했으나 설계상 VERIFY_INACTIVE가 필요해 해당 검증을 수정했다. T08은 시계 순환·1,499/1,500 ms·긴 지연을 포함한다. T15는 모의 10,000회 교대와 100회 재초기화·정지를 포함한다.
- 초기 미설정 중지 값은 안전을 위해 true로 취급한다. 확인되지 않은 Apple 정적 주소 정책은 실험 옵션으로 분리했다. 정지 저장에 실패하면 전원 재인가 후 이전 값이 남을 수 있다. 실패 응답을 받으면 이관을 중단한다.
- Linux, Python 3.12.16, GCC 14.2. README의 호스트 명령 기준 CTest 5/5, pytest 11/11, Ruff 및 mypy 통과. 로컬 LeakSanitizer는 ptrace 환경에서 실행 자체가 실패했다. 누수 검사를 제외한 ASan·UBSan 5/5 통과. GitHub의 호스트 작업에는 누수 검사를 포함했다.
- [중간 통합 CI](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/actions/runs/50522569607) 5개 성공. [소스·시험 CI](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/actions/runs/50522859545)와 [최신 브랜치 실행](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/actions?query=branch%3Arefactor%2Fdfmk-v1)에서 커밋별 결과를 확인한다.

| 타깃 | 로컬 앱 바이트 | 1 MiB 슬롯 잔여 바이트 | 빌드 / 재빌드 / 표 | 부팅 / BLE / 서비스 |
| --- | ---: | ---: | --- | --- |
| esp32 | 464112 | 584464 | 통과 | 미검증 |
| esp32c3 | 495792 | 552784 | 통과 | 미검증 |
| esp32c6 | 589056 | 459520 | 통과 | 미검증 |
| esp32h2 | 608368 | 440208 | 통과 | 미검증 |

다음 작업은 [실기기 시험표](../../tests/hardware/README.md) 순서로 진행한다. 승인된 보드에서 중지 상태와 백업을 먼저 확인한다. 회귀 시 기존 앱과 그에 맞는 두 슬롯 백업으로 복구한다. 실키·위치·계정 자료는 기록에 넣지 않는다.

#### 추가 검증 · 콘솔을 끈 프로파일

- 4cec72f의 GitHub 호스트와 네 타깃 작업 모두 통과했다. [ea335a9 호스트 로그](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/actions/runs/50523119895/job/155892676072)에서 Python 11건, C 5건, detect_leaks=1을 포함한 ASan·UBSan 5건과 정적 검사 통과를 확인했다.
- 별도 esp32c6 빌드에서 DFM_CONSOLE=n, DFM_LAB_STATIC=y, DFM_STOP_GPIO=4, DFM_LED_GPIO=5로 조건부 코드를 컴파일했다. 콘솔 비활성 시 정지 결과가 미사용이라는 경고를 발견해 실패한 단계와 오류 번호만 진단으로 남겼다. 수정 후 경고 없이 빌드·파티션 검사 통과, 앱 590192바이트. GPIO 번호는 컴파일 시험값이며 실제 보드 핀 권장값이 아니다. 보드에 기록하지 않았다.

### Session 2 · 2026-12-20 · P4·P6·P7·P9 IN_PROGRESS

- `refactor/dfmk-v1`의 `a78c8bd`에서 T12·T16 일부를 실측했다. 소스 변경 없이 이 기록과 [보드 시험표](../../tests/hardware/README.md)를 갱신했다. 이번 실행은 Windows 로컬 시험이며 다른 타깃과 원격 CI는 재실행하지 않았다.
- ESP32-D0WD-V3 rev 3.1, 4 MiB, USB CH340, UART 115200, 전압 미측정. 기존 앱은 파티션 배치가 달랐다. 전체 백업을 `esptool read_flash`와 `verify_flash`로 대조하고 사용자 지시에 따라 덮어썼다. 시험 후 사용자 요청으로 기존 플래시 백업을 삭제했다. 이 백업으로는 이전 앱과 데이터를 복구할 수 없다.
- ESP-IDF v5.5.2, `idf.py -B build/esp32 -DIDF_TARGET=esp32 -DSDKCONFIG=<빌드 폴더>/sdkconfig build`, `python tools/check_layout.py build/esp32 esp32`. 기본 및 DFM_LAB_STATIC=y 빌드와 파티션 검사 통과. 각각 앱 464112바이트, 슬롯 여유 584464바이트. 두 설정 모두 버튼과 LED는 비활성이다.

#### 실기기 관측

`tests/fixtures/vectors.hex`의 합성 데이터만 사용했다. 중지 후 매번 두 슬롯을 기록하고 8192바이트 전체를 다시 읽어 대조했다. Windows BluetoothLEAdvertisementWatcher에서 합성 데이터와 일치하는 광고를 집계했다. Apple은 주소 순서와 데이터도 대조했다. Google은 서비스 데이터 필드를 대조했다. 전체 무선 프레임이나 API 내부 시각은 측정하지 않았다.

| 설정과 입력 | UART 결과 | PC 무선 관측 |
| --- | --- | --- |
| 기본, 빈 슬롯 | UNCONFIGURED, resume -6 | 일치 없음 |
| 기본, 잘린 Apple / Google 버전 오류 / Apple CRC 오류와 정상 Google / Google 패딩 오염 | 순서대로 INVALID / UNSUPPORTED_VERSION / CORRUPTED와 VALID / INVALID. 모두 stage=1, 재개 거부 | 각 3초간 일치 없음 |
| 기본, 양쪽 VALID | 주소 정책 차단, stage=3, last=-2 | 3초간 일치 없음 |
| 기본, Google 단독 | 약 4초 ACTIVE, resume 응답 33 ms | 첫 관측 29 ms, 7건 |
| 실험, Apple 단독 | 약 4초 ACTIVE, resume 응답 35 ms | 첫 관측 31 ms, 8건 |
| 실험, 양쪽 VALID | 약 9초간 Apple부터 6구간 교대, resume 응답 33 ms | 첫 관측 470 ms, 같은 순서로 6구간 13건 |
| 실험, 양쪽 VALID 60초 | 462회 조회, 40구간 교대, 오류·리셋 징후 없음 | Apple 70건, Google 51건. 연속된 동일 모드를 묶으면 35구간. 중지 응답 후 일치 0건 |

- 시각은 PC의 resume 전송 직전 기준이다. UART 응답에는 직렬 전송 시간이 포함된다. 무선 관측 간격으로 80 ms 송신 주기나 모든 전환의 성공을 단정할 수 없다.
- 세 송신 모드에서 동작 중 validate는 -4로 거부됐다. stop 후 RTS 리셋 시 비활성을 유지했고, Google 송신 중 중지 없이 리셋하면 자동 재개됐다. 교대 시작 요청 후 1450·1490·1500·1511·1550 ms에 stop을 보냈다. 5회 모두 1.7초 뒤에도 비활성이었다. status 16개와 stop 1개를 연속 전송해 17개 응답을 확인했다. 큐 포화 여부는 미측정이다.
- 실험 설정에서 합성 NVS의 stopped=2를 주입하자 stage=2, last=259로 validate와 resume을 거부했다. stop으로 복구 후 리셋하니 두 슬롯 VALID, IDLE, stopped=1이었다.
- 종료 시 최초 기본 앱을 다시 기록하고 양쪽 VALID에서 정책 차단을 재확인했다. 두 슬롯을 모두 FF로 되돌린 후 stop과 RTS 리셋을 수행했다. 최종 상태는 UNCONFIGURED, active=0, stopped=1, apple=0, google=0이며 마지막 7초 관측에서 합성 광고가 없었다.

#### 호스트 회귀와 남은 검증

- MinGW GCC 14.2, CMake 3.30.2, `ctest --test-dir build/host` 5/5 통과. Python 3.13.9, pywin32 311, pytest 8.4.2에서 로컬 패키지 설치 후 `python -m pytest -q tests/tools` 7/11 통과. T01 관련 3건은 `export.py`의 SetNamedSecurityInfo에 0x80000004를 넘길 때 C long 변환 OverflowError가 재현됐다. 경로 이탈 시험 1건은 Windows 심볼릭 링크 생성 권한 부족(1314)으로 중단됐다.
- 배포 보류. 다음 단계는 Windows ACL 오류 수정 및 권한을 갖춘 환경에서 재시험이다. 실제 전원 차단과 재인가, 버튼, NVS 쓰기 장애, 호스트 강제 리셋과 자원 회수, 24시간 힙·스택·전류 측정, 서비스 호환은 미검증이다.

### Session 3 · 2026-12-20 · P0 Windows 회귀 시험

- `a78c8bd` 기반 작업 트리에서 Python 시험 4건 실패를 재현했다. `export.py`에서 pywin32가 제공하는 보호된 DACL 플래그를 사용해 정수 변환 오류를 해결했다. Windows 분기를 `sys.platform`으로 구분해 mypy가 Unix 전용 함수 호출을 올바르게 판별하도록 했다.
- `test_export.py`에서 합성 키 파일을 포함한 출력 파일의 ACL이 소유자 한 명에게만 권한을 부여하는지 검사했다. 심볼릭 링크 권한 오류 1314가 발생하면 디렉터리 정션을 만들어 연결된 경로로의 쓰기가 차단되는지 검사한다. 이번 Windows 실행에서는 정션을 사용했다.
- Windows Python 3.13.9, pywin32 311, pytest 8.4.2. 임시 경로에 패키지를 설치한 뒤 `python -m pytest -p no:cacheprovider -q tests/tools` 11/11 통과. Ruff와 mypy(Windows 및 Linux 대상) 통과. 실제 Windows 심볼릭 링크 경로와 Linux 런타임은 이번에 실행하지 않았다. 펌웨어와 보드 상태는 변경하지 않았으며 T16 잔여 항목은 그대로다.
