# Dual_FindMy_ESP32

Partly forked from [seemoo-lab/openhaystack](https://github.com/seemoo-lab/openhaystack), [dchristl/macless-haystack](https://github.com/dchristl/macless-haystack), [leonboe1/GoogleFindMyTools](https://github.com/leonboe1/GoogleFindMyTools).

This repository includes an [AGPL-3.0 license](LICENSE). See the [server build notes](server/README.md) for the separate upstream licenses and revisions.

Android 전용 Kotlin 앱(OpenHaystack·Google Find My 통합 조회), Docker Compose 서버, 키 발급 및 ESP32 플래싱 도구의 개발 계획은 [Dual FindMy 기능명세서](docs/Functional_Specification_202612.md)에 정리했다.

[Phase 1~2 서버 실행 및 계정 설정](server/README.md) · [Phase 3 키 발급과 ESP32 플래싱](docs/PC_Tools.md) · [개발 진행 기록](docs/development/DUAL_FINDMY_PROGRESS.md)

## Build

Use ESP-IDF v5.5.2 with 4 MiB flash. In an activated shell, run
`bash tools/build.sh esp32` (or esp32c3, esp32c6, esp32h2). Each target
uses its own build directory and sdkconfig. The script rebuilds, reports
size and checks the generated partition table against partitions_dual.csv.
PlatformIO is a reference for esp32dev only. Do not flash 2 MiB devices.

## 사용 전 확인

본인 소유 또는 명시적 동의를 받은 시험 보드에만 사용한다. 이 저장소는 BLE 송신 펌웨어, PC 관리 도구와 조회 서버를 제공한다. 실제 계정 등록부터 위치 조회까지의 통합 동작과 원치 않는 추적 방지 기능은 완전히 검증되지 않았다. 고정된 광고 값과 주소로 근거리에서 장치를 식별할 수 있다.

- 기존의 raw 데이터 또는 개수 헤더가 있는 파일을 펌웨어에 직접 쓰면 안 된다. DFMK v1만 허용한다. 펌웨어는 누락·손상된 파티션을 지우지 않는다.
- 초기 NVS 설정이 없으면 중지를 유지한다. 두 파티션이 비었으면 UNCONFIGURED다. 명시적으로 resume이 성공하면 중지 플래그가 해제되며 이후 부팅 때 자동 시작할 수 있다.
- Apple과 Google 모드 선택은 기본으로 켜져 있다. Apple 주소 정책은 실기기 검증 대기 중이다. 활성 Apple 슬롯이 VALID일 때는 기본 정책상 전체 송신을 차단한다. 동의받은 실험용 보드에서만 menuconfig → Dual FindMy → DFM_LAB_STATIC을 검토한다. Google 단독 시험은 Apple 슬롯을 EMPTY로 유지하거나 DFM_APPLE을 끈다.
- 한 모드만 유효하면 계속 유지한다. 두 모드가 준비되면 Apple부터 시작해 시작 성공 시점부터 기본 1,500 ms마다 교대한다. BLE 광고 간격의 명목값은 80 ms다.
- 두 모드를 끄거나 콘솔과 정지 버튼을 모두 끄면 진단 전용으로 동작한다. GPIO 번호 기본값은 -1이다. 보드 회로와 핀 기능을 확인한 뒤에만 정지 입력(저레벨)과 동작 표시 LED(고레벨)를 지정한다.

## 오프라인 도구

Python 3.11 이상을 사용한다. 저장소 루트에서 실행한다. 아래 예제는 합성 입력만 읽으며 기존 출력이 있으면 중단한다.

```bash
python -m pip install -e 'tools[test]'
mkdir -p build
dual-findmy inspect --format apple-counted --input tests/fixtures/two.counted
dual-findmy convert --format apple-counted --index 0 --input tests/fixtures/two.counted --output build/example.dfmk
dual-findmy validate --kind apple --input build/example.dfmk --json
```

| 명령 또는 옵션 | 동작 |
| --- | --- |
| inspect | apple-raw 28바이트, google-raw 20바이트, apple-counted 1+28×k바이트, apple-dfmk 40바이트, google-dfmk 32바이트의 메타데이터 출력 |
| convert | raw 또는 counted → DFMK. 2개 이상이면 0부터 시작하는 --index 필수. 부모 디렉터리는 미리 준비 |
| validate | --kind apple 또는 google. --json 사용 시 상태·종류·버전·오류 코드만 출력 |
| python generate_keys.py 또는 dual-findmy generate | -p/--prefix, -n/--nkeys, -y/--yaml, -v/--verbose 유지. 기본 1개. 2~50개는 종전 동의 옵션 필요. 상세 모드에도 키를 출력하지 않음 |
| --export-private | 명시한 경우에만 개인키 평문을 별도 생성. 기본 생성 시 개인키는 저장되지 않아 나중에 복원할 수 없음 |

종료 코드 0은 성공, 2는 인자 오류, 3은 데이터 오류, 4는 경로 충돌·I/O 오류, 5는 내부 오류다. 실제 식별자나 개인키를 명령행 인자로 입력하지 않는다.

생성기는 작업 디렉터리의 output/ 아래에 접두사별 새 디렉터리를 만든다. 접두사와 YAML 이름에는 영문, 숫자, 하이픈, 밑줄만 허용한다. 기존 output이 POSIX에서 0700이 아니거나 Windows에서 소유자 전용 ACL이 아니면 별도의 비공개 작업 디렉터리를 사용한다. COMPLETE 표시가 없는 묶음은 사용하지 않는다. 기존 파일을 자동으로 정리하지 않는다.

| 상대 경로 | 용도 |
| --- | --- |
| device/이름_keyfile | 개수와 공개 데이터. convert의 apple-counted 입력 |
| device/이름_목록.yaml | 선택적 공개 데이터 목록. 장치에 직접 입력할 수 없음 |
| private/이름.keys | 선택적 개인키·공개 데이터·조회 ID 대조용 평문 |
| private/이름_devices.json | 선택적 외부 앱 가져오기용 개인키 포함 JSON. 마지막 키가 대표 키 |

## 로컬 제어

기본 UART 또는 설정한 USB 콘솔에 소문자로 한 줄씩 보낸다. 응답의 id는 요청 순번이다. 로컬 콘솔이 연결되지 않은 경우 마지막 저장 상태가 적용되며 설정한 GPIO 버튼으로 정지할 수 있다. 정지 수단을 확보하지 않은 보드에서 시험을 시작하지 않는다.

| 명령 | 결과 |
| --- | --- |
| status | 상태, 요청·활성 모드, 중지 여부, 두 슬롯 판정, 오류 단계 및 버전. 활성은 호스트 API의 확인 결과 |
| stop | 예약 취소, 광고 중지 확인, NVS 중지 저장. 저장 오류가 나면 전원을 다시 넣기 전 상태를 점검 |
| validate | IDLE, ERROR, UNCONFIGURED에서 정지를 유지한 채 재검사. 동작 중이면 거절 |
| resume | 비활성·호스트 동기화 확인 후 재검사. 시작 확인 후 중지 플래그 해제 |

모드 0/1/2/3은 NONE/APPLE/GOOGLE/UNKNOWN이다. 슬롯 0~8은 EMPTY, VALID, MISSING, LAYOUT_ERROR, READ_ERROR, INVALID, MIGRATION_REQUIRED, UNSUPPORTED_VERSION, CORRUPTED 순이다. 단계 0~10은 정상, 저장소, 중지 설정, 주소 정책, 호스트, 구성, 시작, 정지, 타이머, GAP, 큐 순이다. -2는 정책 미지원, -3은 잘못된 명령, -4는 현재 실행 불가, -5는 취소, -6은 시작할 모드 없음이다. 오류 시 단계와 함께 확인한다.

## 이관과 복구

1. 실제 보드 용량, 앱 버전, 파티션 표를 확인한다. 원본 파일과 기존 두 영역 전체 및 기존 앱을 접근 제한된 별도 경로에 백업한다. 기존 펌웨어에 stop이 없으면 전원을 분리하고 안전한 오프라인 유지보수 환경에서만 취급한다.
2. 원본 형식을 직접 지정해 변환하고 검증한다. 4 KiB 덤프만으로 raw와 부분 기록을 구분할 수 없으면 보류한다. 계정 JSON이나 개인키 파일을 입력하지 않는다. CRC는 우발적 손상 검사용이다.
3. 장치에 기록하기 전 stop 성공과 NVS 유지 여부를 확인한다. 두 슬롯은 원자적으로 바뀌지 않는다. 새 레코드 뒤는 FF로 채우고 미사용 슬롯은 전체 FF로 유지한다. 실제 장치 쓰기와 삭제는 이 도구에 포함되지 않는다.
4. 두 영역을 다시 읽어 선택한 공개 데이터와 전체 레코드를 대조한 뒤 validate로 확인한다. 실패하면 정지를 유지하고 대응하는 백업으로 복구한다. 구 버전으로 되돌릴 때 앱과 두 영역을 함께 복구한다. 검증 전 resume은 금지한다.
5. 소유권 이전 시 stop만으로 키나 계정 정보가 삭제되지 않는다. 장치의 두 슬롯, NVS, 외부 파일과 계정 등록은 별도로 관리한다. 삭제 기능은 제공하지 않는다.

## 검증

```bash
cmake -S tests/host -B build/host
cmake --build build/host
ctest --test-dir build/host --output-on-failure --no-tests=error
python -m pytest -q tests/tools
python -m ruff check tools tests/tools
python -m mypy tools/src
```

[설계 명세](docs/Refactoring_Specification_202612.md) · [진행 기록](docs/development/PROGRESS.md) · [실기기 시험표](tests/hardware/README.md)
