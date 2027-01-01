# Dual_FindMy_ESP32

ESP32 한 대에서 Apple OpenHaystack과 Google Find My 광고를 번갈아 송신한다. Android Kotlin 앱은 하나의 서버 주소로 두 네트워크를 조회하고, 같은 기기의 최신 보고와 기간별 기록을 지도에 표시한다.

## 시작 경로

모든 명령은 저장소 루트에서 실행한다. 아래 예시의 `COM13`은 실제 포트로, `board01`은 관리할 기기 이름으로 바꾼다. 예시는 작업별로 나누어 실행한다.

| 목적 | 순서 |
| --- | --- |
| 기존 보드 상태만 확인 | [PC 설치](#pc-설치) → [자동 검색](#보드-검사와-기록). 키 발급과 플래싱은 생략한다. |
| 기존 키와 보드를 처음 관리 | [기존 자료 가져오기](#기존-자료와-보드-등록) → [목록과 이력](#로컬-db와-중복-방지) → [서버 동기화](#서버에-등록동기화) |
| 새 보드 준비 | [펌웨어 설치](#펌웨어-빌드와-설치) → [계정 설정](#외부-계정-설정) → [키 발급](#키-발급) → [기록](#보드-검사와-기록) → [송신 확인](#로컬-제어) |
| 위치 조회 | [서버 실행](#서버-실행) → [계정 설정](#외부-계정-설정) → [기기 동기화](#서버에-등록동기화) → [Android 앱](#android-앱) 또는 [PC 조회 예제](#위치-조회-예제) |
| 장애 대응 | [슬롯 복구](#실패-시-복구) · [기존 형식 이관](#이관과-복구) · [API 상태](#위치-응답과-자동-갱신) · [검증](#검증) |

## 사용 전 확인

본인 소유 또는 명시적 동의를 받은 시험 보드에만 사용한다. 이 저장소는 BLE 송신 펌웨어, PC 관리 도구, 조회 서버와 Android 앱을 제공한다. 실제 계정 등록부터 위치 조회까지의 통합 동작과 원치 않는 추적 방지 기능은 완전히 검증되지 않았다. 고정된 광고 값과 주소로 근거리에서 장치를 식별할 수 있다.

- 기존의 raw 데이터 또는 개수 헤더가 있는 파일을 펌웨어에 직접 쓰면 안 된다. DFMK v1만 허용한다. 펌웨어는 누락·손상된 파티션을 지우지 않는다.
- 초기 NVS 설정이 없으면 중지를 유지한다. 두 파티션이 비었으면 UNCONFIGURED다. 명시적으로 resume이 성공하면 중지 플래그가 해제되며 이후 부팅 때 자동 시작할 수 있다.
- Apple과 Google 모드 선택은 기본으로 켜져 있다. Apple 주소 정책은 실기기 검증 대기 중이다. 활성 Apple 슬롯이 VALID일 때는 기본 정책상 전체 송신을 차단한다. 동의받은 실험용 보드에서만 menuconfig → Dual FindMy → DFM_LAB_STATIC을 검토한다. Google 단독 시험은 Apple 슬롯을 EMPTY로 유지하거나 DFM_APPLE을 끈다.
- 한 모드만 유효하면 계속 유지한다. 두 모드가 준비되면 Apple부터 시작해 시작 성공 시점부터 기본 1,500 ms마다 교대한다. BLE 광고 간격의 명목값은 80 ms다.
- 두 모드를 끄거나 콘솔과 정지 버튼을 모두 끄면 진단 전용으로 동작한다. GPIO 번호 기본값은 -1이다. 보드 회로와 핀 기능을 확인한 뒤에만 정지 입력(저레벨)과 동작 표시 LED(고레벨)를 지정한다.

## PC 설치

Python 3.11 이상을 사용한다. Windows PowerShell에서 처음 설치할 때 다음 명령을 실행한다. 다음 세션부터는 가상환경 활성화 명령만 실행한다.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e "tools[flash]"
```

Linux와 macOS에서는 `python3 -m venv .venv`와 `source .venv/bin/activate`를 사용한다. Linux의 포트 예시는 `/dev/ttyUSB0`이다. 플래싱 도구는 esptool 5와 pyserial을 사용한다.

```sh
python flash_keys.py --list
python manage_devices.py boards
python manage_devices.py keys
python manage_devices.py history
```

`--list`는 포트만 열거한다. `--scan`은 보드를 재부팅하므로 다른 시리얼 장치가 연결되어 있으면 포트를 지정한다. 로컬 DB와 발급 결과는 현재 작업 디렉터리의 `output/`에 쌓인다.

## 펌웨어 빌드와 설치

이미 DFMK v1 펌웨어가 있으면 [보드 검사](#보드-검사와-기록)부터 진행한다. 최초 설치는 ESP-IDF v5.5.2 환경에서 실행한다. 지원 대상은 4 MiB의 `esp32`, `esp32c3`, `esp32c6`, `esp32h2`다. 2 MiB 보드에는 기록하지 않는다. PlatformIO 구성은 esp32dev 참고용이다.

다음은 ESP-IDF PowerShell에서 ESP32를 빌드하는 예시다. 칩을 바꾸면 대상 이름과 빌드 경로를 함께 바꾼다. 메뉴에서 UART 콘솔과 위의 Apple 송신 정책을 확인한다.

```powershell
idf.py -B build/esp32 -DIDF_TARGET=esp32 -DSDKCONFIG=build/esp32/sdkconfig menuconfig
idf.py -B build/esp32 build
python tools/check_layout.py build/esp32 esp32
```

ESP-IDF가 활성화된 Bash에서는 `bash tools/build.sh esp32`로 대상별 빌드, 크기와 파티션 검사를 실행할 수 있다. 기존 앱과 데이터가 있는 보드는 먼저 백업한다. 다음 명령은 부트로더, 파티션 표와 앱을 기록한다.

```sh
idf.py -B build/esp32 -p COM13 flash monitor
```

콘솔에서 `status`를 확인하고 `Ctrl+]`로 모니터를 종료한 뒤 PC 도구로 돌아온다. 펌웨어 설치와 광고 키 기록은 별도 작업이다.

## 서버 실행

저장소 루트의 [compose.yaml](compose.yaml)로 FastAPI, PostgreSQL 17, Apple 및 Google 조회 서비스를 실행한다. API만 호스트에 공개하며 각 조회 서비스는 별도 네트워크와 인증 볼륨을 사용한다. 계정이 준비되지 않아도 API와 다른 서비스는 실행된다. 실제 계정에 연결하기 전에 아래 시험을 먼저 수행할 수 있다.

Git, Docker Compose v2.17 이상(Linux 컨테이너, 추가 빌드 컨텍스트 지원), Python 3.10 이상과 Python 패키지 `cryptography`가 필요하다. 아래 명령은 모두 저장소 루트에서 실행한다.

Windows에서는 `curl.exe`, Linux와 macOS에서는 `curl`을 사용한다. 이미 초기화한 서버는 인증서 생성과 계정 생성 단계를 건너뛴다.

```sh
python server/forks/prepare.py
python server/init_local.py  # 새 설치에서만 실행
docker compose up -d --build --wait
docker compose exec findmy-api python app.py operator
curl.exe --cacert server/tls/cert.pem https://127.0.0.1:18443/health
```

- 초기화는 새 설치에서 한 번만 실행한다. `server/tls/`에 무작위 DB 비밀번호와 localhost용 1년 자체 서명 인증서·개인키를 생성하며 기존 파일은 덮어쓰지 않는다. 폴더 접근을 운영자로 제한한다. 기존 DB를 사용할 때는 원래 DB 비밀번호를 유지한다.
- `FINDMY_OPERATOR`(기본값 `operator`)와 이름이 일치하는 계정만 외부 계정 한 쌍을 통해 조회하고 EID를 갱신할 수 있다. 계정명은 영문·숫자·점·밑줄·하이픈 1~64자, 비밀번호는 12~256자를 사용한다. 비밀번호는 대화형 터미널에서 두 번 입력한다. 계정은 자동 생성되지 않는다.
- 기본 주소는 `https://127.0.0.1:18443`이다. 호스트 포트는 `FINDMY_PORT`로 변경할 수 있다. DB 포트는 공개하지 않는다. 기본 `FINDMY_BIND`는 로컬 전용이다. 원격 배포에는 실제 호스트명을 포함한 신뢰할 수 있는 인증서와 별도의 접근 제어가 필요하다. 컨테이너 상태 검사도 인증서의 SAN과 일치하는 주소를 사용해야 한다.
- `docker compose down`은 DB 볼륨을 유지한다. 운영 데이터가 있는 프로젝트에서 `down -v`를 실행하면 볼륨이 삭제된다.

### 운영과 재시작

```sh
docker compose ps
docker compose logs --tail 50 findmy-api
docker compose restart findmy-google
docker compose down
```

위 명령은 각각 상태 확인, 로그 확인, Google 서비스 재시작, 전체 중지다. 중지 후 `docker compose up -d --wait`로 다시 실행한다. 코드를 변경했다면 `--build`를 추가한다. 아래 계정 설정 전에는 서비스를 실행해 둔다.

### RPi3 자동 배포

[RPi3.yml](.github/workflows/RPi3.yml)은 `main`에 서버 코드, Compose 설정 또는 워크플로 변경을 푸시하면 실행된다. 서버 Markdown 문서는 제외한다. 기본 브랜치에 워크플로가 등록되면 GitHub Actions의 **Run workflow**로도 실행할 수 있다.

1. RPi3에 위 서버 실행 도구를 설치한다. SSH 사용자가 `python3`로 `cryptography`를 불러오고, sudo 없이 Docker를 실행할 수 있어야 한다. `/home/elsaphaba/HongDev/Dual_FindMy_ESP32`에 저장소를 미리 복제하고 `git fetch origin`이 비대화형으로 되는지 확인한다.
2. GitHub 저장소의 **Settings → Secrets and variables → Actions**에 `RPI3_SERVER_HOST`(러너에서 접근 가능한 호스트, SSH 22번), `RPI3_SERVER_USER`(SSH 사용자), `RPI3_SSH_PRIVATE_KEY`(해당 사용자의 SSH 개인키 전문)를 등록한다.
3. 첫 배포가 끝나면 RPi3 저장소 루트에서 아래 명령으로 운영 계정을 만들고 다음 절의 외부 계정 설정을 진행한다. PC의 DB와 인증 자료는 자동 전송되지 않는다. 기본 API는 RPi3 내부의 `https://127.0.0.1:18443`에서만 접근할 수 있다.

```sh
export COMPOSE_PROJECT_NAME=dual_findmy_esp32
export COMPOSE_FILE=compose.yaml:server/compose.rpi3.yaml
docker compose ps
docker compose exec findmy-api python app.py operator
```

수동 관리 시 새 셸에서도 두 `export`를 적용한다. 배포는 러너에서 통합 시험을 통과한 커밋을 RPi3에서 체크아웃하고 빌드한 뒤 네 서비스의 상태를 확인한다. [RPi3 설정](server/compose.rpi3.yaml)은 직접 중지한 컨테이너를 제외하고 재부팅 후 서비스를 다시 시작한다. 기존 DB와 인증 볼륨, `server/tls/`는 유지한다. 포크 패치가 바뀌어 준비 단계가 실패하면 해당 `server/forks/apple` 또는 `server/forks/google` 디렉터리를 별도 경로에 보관한 뒤 다시 실행한다.

## 외부 계정 설정

### Apple

시작 시 전용 볼륨의 `auth_adi.json`과 `CoreADI.x86_64`를 확인한다. 최초 등록과 재인증은 동일한 볼륨을 연결한 대화형 컨테이너에서 수행한다. 설치 프로그램의 약관을 검토하고 동의하는 경우에만 다운로드를 진행한다. Apple ID, 비밀번호와 2단계 인증 코드는 터미널에 입력한다. 기존 계정이 유효하면 이 단계를 반복할 필요가 없다.

```sh
docker compose stop findmy-apple
docker compose run --rm --no-deps findmy-apple python /adapter/worker.py apple-login
docker compose up -d --no-deps findmy-apple
```

인증 실패나 취소 시에도 마지막 명령으로 서비스를 다시 시작할 수 있다. CoreADI 방식만 지원한다. [원본 등록 안내](https://github.com/dchristl/macless-haystack/blob/780d4534bf3b0b669323a61ff5daf366d3a10239/docs/endpoint.md)도 참고한다.

### Google

PC에서 GoogleFindMyTools로 로그인하고 기기 위치 조회까지 확인한다. 아래 예시는 같은 PC의 인접 저장소에서 인증 파일을 가져온다. 파일 경로만 인자로 지정한다. 운영자 본인 계정과 소유 기기를 확인한 후 실행한다.

```sh
python server/import_google.py ../GoogleFindMyTools/Auth/secrets.json
```

도구가 Google 서비스를 멈추고 표준 입력으로 파일을 전달한다. 사용자명, AAS 토큰, 소유자 키, FCM 정보의 기본 형식을 검사한 후 `/data/google_secrets.json`을 원자적으로 교체한다. 검사 실패 시 기존 파일을 유지하고 서비스를 다시 시작한다. 서버 런타임은 동일한 경로에 캐시를 갱신한다. 형식 검사만으로 실제 토큰 유효성을 보장할 수 없다. Google이 인증을 거절하면 PC에서 재인증하고 다시 가져온다.

### Google 발급 준비

Apple 단독 발급과 플래싱은 인터넷 연결이 필요 없다. Google 작업은 [서버 설정](#서버-실행)에 따라 Compose와 Google 인증 볼륨을 먼저 준비한다. Phase 2에서 만든 이미지는 다음 명령으로 갱신한다.

```sh
python server/forks/prepare.py
docker compose up -d --build --wait findmy-google
```

Google 발급은 로컬 Docker Compose의 `findmy-google` 안에서 실행한다. 서버의 계정과 인증 캐시를 그대로 사용하며 PC에 별도 Google 로그인이나 Python 의존성 설치가 필요 없다. 발급과 조회가 동시에 캐시를 바꾸지 않도록 잠근다. 작업 중이면 잠시 뒤 재시도한다. Docker에 접근할 수 있는 운영자만 사용한다.

## 키 발급

다음 중 필요한 명령 하나를 선택한다. 이름은 영문, 숫자, 밑줄, 하이픈 1~64자다.

```sh
python issue_keys.py board01 --mode both --export-private
python issue_keys.py board02 --mode apple --export-private
python issue_keys.py board03 --mode google
```

- Apple 발급에서 `--export-private`는 개인키를 평문 파일로 저장하는 데 동의한다는 뜻이다. 앱 가져오기 파일의 개인키와 광고 데이터가 일치하는지 확인한다. 기존 Apple 키를 유지하려면 `google`만 발급·기록한다.
- Google에서 `existing`을 고르면 계정에 등록된 MCU 목록에서 번호로 선택한다. `new`는 기기 이름 중복을 확인하고 `CREATE` 입력 후 계정에 실제 트래커를 만든다. 등록 목록에서 다시 찾고 EID가 일치하는지 대조한다.
- Google 진행 중 중단된 경우 `python issue_keys.py board01 --mode both --retry`로 같은 이름과 모드를 지정한다. 기존 Apple 키를 재사용한다. `GOOGLE_PENDING`은 등록 요청 시도 기록이다. 이름이 유일하게 일치하면 기존 등록을 재사용한다. 아직 목록에 없다면 동기화를 기다리고, 계정에 기기가 생성되지 않은 것을 직접 확인한 경우에만 `RECREATE`를 입력한다.
- 출력 충돌은 중단한다. `READY`가 생긴 폴더만 사용한다. 기존 생성기의 `COMPLETE`는 Apple 단계에만 해당한다. 기존 키를 새로 발급하면 조회 대상이 달라질 수 있다.

| `output/board01/` 아래 파일 | 용도 |
| --- | --- |
| `device/apple.dfmk`, `device/google.dfmk` | 선택한 종류의 DFMK v1 레코드. 각각 40, 32바이트 |
| `private/board01_devices.json`, `private/board01.keys` | Apple 앱 가져오기 및 복구용 민감 파일. 별도 보호하고 서버나 ESP32로 보내지 않는다. |
| `device.json` | `POST /api/v1/devices`용 등록 본문. 이름과 서비스별 조회 ID만 포함한다. DB 등록은 별도 작업이다. 기존 기기라면 필요한 연결 ID만 PATCH한다. |
| `plan.json`, `READY` | 재시도 모드와 완료 표시 |

## 보드 검사와 기록

시리얼 모니터를 닫고 전원을 안정적으로 유지한다. UART 명령이 가능한 DFMK v1 펌웨어와 표준 4 MiB 파티션 표가 필요하다. 검사 과정에서도 부트로더 진입과 재부팅으로 광고가 잠시 중단된다.

```sh
python flash_keys.py --list
python flash_keys.py --scan
python flash_keys.py --port COM13 --inspect
```

`--list`는 포트 목록만 표시한다. `--scan`은 일반적인 CH340·CH343, CP210x, FTDI, Espressif USB 식별자를 가진 포트에 부트로더 연결을 시도한다. Bluetooth 포트는 기본 검색에서 제외한다. USB 시리얼 칩은 다른 장치에도 쓰이므로 검사해도 되는 장치만 연결하거나 `--scan --port COM13`으로 한정한다. 자동 검색은 후보 장치를 리셋하며 키를 쓰지 않는다.

`--port`를 생략하면 검사에 통과한 보드가 한 대일 때 자동 선택한다. 여러 대이거나 감지되지 않으면 포트를 지정한다. 손상된 슬롯 복구 시 포트를 직접 지정한다. 보드가 바뀌면 작업을 차단한다.

| 표시 | 의미 |
| --- | --- |
| `NEW` | 부트로더·파티션 표·앱 시작부와 두 슬롯이 비어 있다. 과거 사용 이력은 판정할 수 없다. 펌웨어 설치가 먼저 필요하다. |
| `UNCONFIGURED` | 호환 펌웨어에서 두 슬롯이 모두 비어 있다. |
| `UNREGISTERED` | 유효한 슬롯이 있고 로컬 등록 이력이 없다. |
| `REGISTERED` | 하드웨어 지문과 두 슬롯이 로컬 등록 정보와 일치한다. 외부 계정의 등록 상태는 별도다. |
| `MISMATCH`, `RECHECK` | 저장된 슬롯과 다르거나 이전 작업이 불확실하다. 실제 키가 올바른지 확인한 뒤 같은 이름으로 다시 등록한다. |
| `DUPLICATE` | 다른 보드가 한쪽 이상의 키를 사용하거나 예약 중이다. |
| `CORRUPTED` | 레코드·패딩이 잘못됐거나 콘솔 판정이 다르다. |
| `UNKNOWN_FIRMWARE`, `UNSUPPORTED`, `UNREACHABLE` | 파티션·콘솔 호환성 미확인, 지원하지 않는 칩·용량, 연결 실패에 해당한다. |

키를 바꿀 때만 발급 폴더와 슬롯을 지정한다. `--mode`는 `apple`, `google`, `both` 중 하나다.

```sh
python flash_keys.py --port COM13 --bundle output/board01 --mode both
```

최초 기록에서 `--name tracker01`을 추가하면 로컬 보드 이름을 지정할 수 있다. 기록 검증 직후 송신까지 원하면 위 명령에 `--resume`을 추가한다.

1. 입력 레코드, 실제 플래시 용량, 파티션 표와 펌웨어 슬롯 상태가 일치해야 한다. 포트와 슬롯을 확인하고 `FLASH`를 입력한다.
2. 광고를 중지하고 재부팅 후에도 중지가 유지되는지 확인한다. 두 슬롯 원본을 `output/backup-<임의값>/`에 저장한다. 백업은 기기 식별용 해시와 슬롯만 포함한다. 펌웨어와 NVS는 포함하지 않는다.
3. 달라진 선택 슬롯만 쓰고 두 영역 전체를 다시 읽어 대조한다. 같은 데이터는 쓰지 않는다. 펌웨어 `validate`와 상태 검사 성공 후에도 기본은 중지 상태다.
4. 명령에 `--resume`을 추가한 경우에만 검증 후 송신을 재개한다. 이후에 재개하려면 [로컬 콘솔](#로컬-제어)의 `resume`과 `status`를 사용한다. Apple 정책 차단을 해제하지 않는다. `ACTIVE`는 전파 수신이나 실제 위치 조회 성공을 보장하지 않는다.

## 실패 시 복구

두 슬롯은 동시에 기록되지 않는다. 실패하면 송신을 재개하지 말고 콘솔에서 중지를 확인한다. 예시 경로를 작업 중 출력된 **해당 보드의 기존 백업 폴더**로 교체하고 복구할 슬롯을 지정한다.

```sh
python flash_keys.py --port COM13 --restore output/backup-EXAMPLE --mode google
```

보드 식별자가 다르거나 백업 슬롯이 정상 또는 빈 상태가 아니면 거절한다. 현재 슬롯이 깨진 경우에는 해당 슬롯을 복구 대상으로 선택해야 한다. 이전에 빈 슬롯이었다면 복구 시 해당 슬롯이 비워진다. 복구 후에도 계정 등록과 DB 연결은 별도로 확인한다.

## 기존 자료와 보드 등록

키 파일과 보드 등록은 독립적이다. **이미 새 도구로 발급한 폴더는 자동으로 목록에 들어간다.** 과거 파일은 아래 두 가져오기 명령 중 형식에 맞는 하나를 선택한다.

```sh
python manage_devices.py import output/board01
python manage_devices.py import-legacy tracker01 --apple output/openhaystack --google "GoogleFindMy Key 1.txt"
```

- `import`는 기존 `READY` 묶음을 색인한다. 같은 레코드가 여러 폴더에 있으면 하나의 키로 관리한다.
- `import-legacy`는 Apple 단일 키 생성 폴더와 Google 광고 키 텍스트 중 하나 또는 둘 다 받는다. Google 입력은 독립된 40자리 16진수 한 줄이며 양쪽 공백과 `|`를 허용한다. 프롬프트에는 **동일 트래커의 Google 등록 UUID**를 입력한다. UUID와 EID의 서버 측 연결은 로컬 파일만으로 검증할 수 없다.
- 새 `output/tracker01`에 플래싱 레코드와 등록 본문을 만든다. 원본 Apple 개인키는 복사하지 않으므로 기존 앱용 파일을 보존한다.

```sh
python flash_keys.py --adopt tracker01 --port COM13
python flash_keys.py --scan
python manage_devices.py boards
python manage_devices.py keys --paths
python manage_devices.py history
```

`--adopt`는 화면의 기기와 슬롯을 확인하고 `ADOPT`를 입력하면 읽은 상태를 로컬 기준으로 저장한다. 이미 등록된 보드는 같은 이름을 사용한다. 가져온 파일과 슬롯의 해시가 일치할 때만 같은 키로 연결한다. Google 슬롯만 읽어서는 등록 UUID를 알 수 없다. 이때는 `missing ID`로 표시되며 해당 파일과 ID를 가져오기 전까지 서버 동기화가 차단된다.

## 로컬 DB와 중복 방지

현재 작업 디렉터리의 `output/.inventory/devices.sqlite3`를 사용한다. 같은 저장소 루트에서 실행하고 `output` 전체를 접근 제한된 위치에 백업한다. SQLite에는 하드웨어 MAC의 SHA-256, 서비스별 DFMK 지문, 조회 ID, 파일 경로, 서버 연결 정보와 이력이 있다. 개인키, 광고 원문, 로그인 비밀번호와 토큰은 저장하지 않는다. DB 자체는 평문이다.

- `boards`는 직전 확인 결과다. 현재 연결 상태는 `--scan`으로 확인한다. 최초 플래싱 시 묶음 폴더 이름을 사용하고 `--name`으로 다른 이름을 선택할 수 있다.
- `keys`는 `UNUSED`, `VERIFIED`, `RECHECK`, `HELD`로 구분한다. `--paths`를 붙이면 원본 경로도 표시한다. `history`는 등록·기록·복구 시각(UTC), 결과, 백업 폴더 이름을 표시한다.
- 중복 방지는 **같은 로컬 DB에서 관리하는 보드**에 적용한다. 기존 보드의 한쪽 키를 다른 보드로 옮기려면 기존 보드의 해당 키부터 교체하고 검증한다. 실패·중단된 작업은 이전 키와 예정 키를 보류한다. 원래 보드에서 슬롯을 검사하고 필요시 복구한 후 다시 등록한다. 백업 폴더를 지워도 DB 예약은 풀리지 않는다.

## 서버에 등록·동기화

```sh
python manage_devices.py sync tracker01
python manage_devices.py sync tracker01 --url https://findmy.example.org --user operator --ca server/tls/cert.pem
```

기본값은 `https://127.0.0.1:18443`, `operator`, 로컬 개발 인증서다. 원격 주소는 호스트명에 맞는 인증서를 사용하고, 공인 인증서라면 `--ca`를 생략한다. 비밀번호는 프롬프트로 입력한다. 동기화는 명시적으로 실행한 기기 한 대에 한정한다. 연결된 보드의 마지막 검증 상태를 사용하므로 먼저 최근 상태를 검사한다.

서버에는 기기 이름과 두 조회 ID만 보낸다. 최초 등록 시 같은 데이터가 이미 있으면 해당 행을 연결한다. 이후 로컬 변경은 같은 행에 반영하며 한쪽 슬롯이 비면 해당 연결도 해제한다. 양쪽이 모두 비어 있으면 서버에서 삭제하지 않고 중단한다. 서버 쪽 변경이나 ID 중복이 발견되면 자동 덮어쓰기를 중단한다. Google 등록 후 서버의 EID 자동 갱신 대상이 될 수 있다.

## 로컬 제어

기본 UART 또는 설정한 USB 콘솔에 소문자로 한 줄씩 보낸다. 응답의 id는 요청 순번이다. 로컬 콘솔이 연결되지 않은 경우 마지막 저장 상태가 적용되며 설정한 GPIO 버튼으로 정지할 수 있다. 정지 수단을 확보하지 않은 보드에서 시험을 시작하지 않는다.

| 명령 | 결과 |
| --- | --- |
| status | 상태, 요청·활성 모드, 중지 여부, 두 슬롯 판정, 오류 단계 및 버전. 활성은 호스트 API의 확인 결과 |
| stop | 예약 취소, 광고 중지 확인, NVS 중지 저장. 저장 오류가 나면 전원을 다시 넣기 전 상태를 점검 |
| validate | IDLE, ERROR, UNCONFIGURED에서 정지를 유지한 채 재검사. 동작 중이면 거절 |
| resume | 비활성·호스트 동기화 확인 후 재검사. 시작 확인 후 중지 플래그 해제 |

모드 0/1/2/3은 NONE/APPLE/GOOGLE/UNKNOWN이다. 슬롯 0~8은 EMPTY, VALID, MISSING, LAYOUT_ERROR, READ_ERROR, INVALID, MIGRATION_REQUIRED, UNSUPPORTED_VERSION, CORRUPTED 순이다. 단계 0~10은 정상, 저장소, 중지 설정, 주소 정책, 호스트, 구성, 시작, 정지, 타이머, GAP, 큐 순이다. -2는 정책 미지원, -3은 잘못된 명령, -4는 현재 실행 불가, -5는 취소, -6은 시작할 모드 없음이다. 오류 시 단계와 함께 확인한다.

## API 계약

`POST /api/v1/login`에 JSON 필드 `username`, `password`를 보내면 `access_token`, `token_type`, `expires_at`을 반환한다. 이후 요청에 `Authorization: Bearer <access_token>`을 사용한다. 서버에는 Argon2id 비밀번호 해시와 세션 토큰의 SHA-256 해시만 저장한다. 세션은 12시간 후 만료한다. 요청 IP당 1분간 로그인 시도 10회를 초과하면 HTTP 429를 반환한다. 프록시 전달 헤더를 신뢰하지 않으므로 프록시 뒤에서는 같은 IP로 집계될 수 있다.

| 메서드 및 경로 | 동작 |
| --- | --- |
| `POST /api/v1/logout` | 현재 세션 폐기, 204 |
| `GET /api/v1/devices` | 로그인한 소유자의 기기 목록 |
| `POST /api/v1/devices` | 예시 본문 `{"name":"시험 보드","apple_id":"sample-a","google_id":"sample-g"}`, 성공 시 201 |
| `GET /api/v1/devices/{id}` | 서버가 부여한 UUID로 조회 |
| `PATCH /api/v1/devices/{id}` | 보낸 필드만 수정한다. 연결 해제는 해당 ID에 JSON `null`을 보낸다. |
| `DELETE /api/v1/devices/{id}` | DB 등록만 해제, 204. 외부 등록과 보드 광고는 유지된다. |
| `GET /api/v1/devices/{id}/locations` | 소유권과 운영자 권한을 확인하고 DB에 연결된 서비스만 병렬 조회한다. |

`apple_id`는 Apple 조회 ID, `google_id`는 Google 등록 ID다. 기기 이름과 최소 한 가지 ID가 필요하다. 계정 인증 파일과 개인키를 보내지 않는다. 세션 오류는 401, 타인 소유 또는 없는 기기는 404, 소유자별 동일 서비스 ID 중복은 409, 잘못된 입력은 422로 처리한다.

## Android 앱

[android/](android/)를 Android Studio에서 열거나 저장소 루트에서 PowerShell로 빌드한다. Android 8.0(API 26) 이상, JDK 17 또는 21, Android SDK Platform 35와 Platform Tools가 필요하다. 첫 빌드에는 Gradle과 의존성을 다운로드할 인터넷 연결이 필요하다.

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$adb = "$env:ANDROID_HOME\platform-tools\adb.exe"
.\android\gradlew.bat -p android :app:testDebugUnitTest :app:assembleDebug
& $adb devices
& $adb install -r android/app/build/outputs/apk/debug/app-debug.apk
```

USB 디버깅을 허용한 휴대전화 또는 에뮬레이터에서 실행한다. 여러 대가 보이면 각 `adb` 명령에 `-s 일련번호`를 붙여 대상을 지정한다. 디버그 APK는 개발 시험용이다.

### PC에서 실행한 서버에 연결

[서버 실행](#서버-실행) 절차로 만든 로컬 서버에 USB로 연결할 때 다음 명령을 실행한다. `adb reverse`는 휴대전화의 18443 포트를 PC의 18443 포트로 연결한다. USB를 다시 연결하거나 재부팅했을 때는 다시 설정한다.

```powershell
& $adb reverse tcp:18443 tcp:18443
& $adb push server/tls/cert.pem /sdcard/Download/dual-findmy-cert.pem
```

1. 우측 상단 **설정**을 열고 **엔드포인트**에 `https://127.0.0.1:18443`, **계정**에 조회 서버 자체 계정(기본 `operator`)을 입력한다. Apple이나 Google 계정 비밀번호를 입력하지 않는다.
2. **인증서 선택**에서 신뢰하는 PC에서 복사한 공개 인증서 `dual-findmy-cert.pem`을 선택하고 로그인한다. `key.pem`, `db_password`와 외부 계정 인증 파일은 휴대전화에 복사하지 않는다.
3. 원격 서버에는 인증서와 호스트명이 일치하는 `https://호스트명[:포트]`만 입력한다. `/api/v1` 경로는 앱이 붙인다. 시스템이 신뢰하는 인증서는 **선택 해제** 상태로 사용한다. 주소를 수정하면 선택한 인증서가 해제된다.
4. 로그인 전에 **계정 저장**과 **자동 로그인**을 선택한다. 처음 설치하면 두 항목 모두 꺼져 있다. 로그인에 성공하면 서버 주소와 선택한 공개 인증서는 항상 저장한다. 로컬 시험이 끝나면 `& $adb reverse --remove tcp:18443`으로 연결을 해제한다.

| 계정 저장 | 자동 로그인 | 앱을 다시 실행하면 |
|---|---|---|
| 끔 | 끔 | 설정에서 아이디와 비밀번호를 입력한다. |
| 켬 | 끔 | 아이디와 비밀번호가 채워진 설정 화면이 열린다. **로그인**만 누르면 된다. |
| 끔 | 켬 | 저장한 아이디와 유효한 세션으로 접속한다. 세션이 만료되면 비밀번호를 다시 입력한다. |
| 켬 | 켬 | 세션을 복원한다. 시작할 때 세션이 만료된 경우 HTTPS에서만 저장한 비밀번호로 한 번 다시 로그인한다. |

비밀번호와 세션은 Android Keystore로 암호화하며 서버 주소·아이디·인증서가 일치할 때만 사용한다. **로그아웃 및 연결 변경**을 누르면 자동 로그인이 해제된다. 저장한 계정까지 지우려면 로그인 화면에서 **계정 저장**을 해제한다. 이전 버전의 저장된 세션은 자동 로그인으로 이어지며 비밀번호는 별도로 계정 저장을 선택해 로그인한 경우에만 저장한다.

HTTP를 지원하는 별도 시험 서버에는 `http://호스트명:포트`를 입력하고 경고를 확인한다. HTTP는 비밀번호·세션·위치를 평문으로 전송한다. 기본 Compose 서버는 HTTPS 전용이며 인증 오류가 발생해도 앱이 HTTP로 자동 전환하지 않는다.

### 지도와 조회 설정

앱은 시스템의 라이트·다크 모드를 따른다. 하단 **지도** 탭은 로그인 전부터 전체 화면으로 열린다. 계정 연결은 우측 상단 **설정**, 등록·편집과 키 관리는 **기기** 탭을 이용한다.

- 기본 지도에는 기기마다 **Apple(파랑)**과 **Google(자홍)**의 가장 최근 위치를 각각 한 곳씩 표시한다. 두 출처의 좌표가 같으면 마커를 좌우로 나란히 표시한다.
- 지도 마커, 지도 상단의 기기 목록 또는 **기기** 탭의 기기 이름을 누르면 해당 기기의 두 네트워크 기록만 지도에 펼쳐진다. 상단에는 조회 기간과 출처별 건수가 표시된다. 큰 점은 최신 위치 또는 현재 선택한 위치이고 작은 점은 이전 위치다.
- 과거 지점을 누르면 하단 카드에 보고 시각과 출처가 표시된다. 카드를 열면 좌표·서비스 상태와 시간순 기록을 확인할 수 있다. 목록에서 시각을 누르면 그 위치로 이동한다. **전체 기기** 또는 뒤로 가기로 기본 지도에 돌아간다.
- 마커가 겹치거나 보고가 없는 기기는 상단 목록에서 선택한다. **전체 기기**는 모든 마커에 맞춰 지도를 다시 맞춘다. 오른쪽 아래 **새로고침**은 모든 기기를 조회하고 **내 위치**는 휴대전화 위치로 이동한다. 휴대전화 위치가 없으면 설정으로 이동한다.
- 위치 보고가 없으면 허용된 휴대전화 위치 또는 앱을 사용하는 동안 마지막으로 본 영역을 표시한다. 둘 다 없을 때는 대한민국 전역을 기준으로 시작한다.
- 지도 탭이 열리면 별도 확인 없이 OpenStreetMap 타일을 요청한다. 타일 서버에 표시 지역과 IP 주소가 전달되며 타일은 앱 캐시에 남을 수 있다. 휴대전화 위치 권한은 별도로 관리한다.

**설정**에서 다음 값을 변경한다.

| 항목 | 기본값 | 동작 |
| --- | --- | --- |
| 시작 시 자동 조회 | 켬 | 로그인하거나 유효한 세션을 복원하면 선택한 기기부터 등록된 기기를 순서대로 조회한다. 끄면 목록만 가져온다. **새로고침**으로 전체를 조회하거나 목록에서 개별 기기를 선택한다. |
| 이 기기의 위치 표시 | 끔 | 권한을 허용하면 지도 화면을 보는 동안 휴대전화 위치를 주황색으로 표시한다. **내 위치**로 중심을 옮긴다. 위치를 조회 서버에 업로드하지 않는다. |
| 위치를 주소로 표시 | 끔 | 선택한 보고의 좌표를 Android 주소 검색 서비스로 보낼 수 있다. 변환에 실패해도 좌표를 확인할 수 있다. |
| 기기 위치 조회 기간 | 최근 7일 | **최신 위치만** 또는 최근 1~7일을 선택한다. 기간은 조회 시각부터 24시간 단위로 계산한다. 과거 보고가 있으면 **위치 기록**에서 시각을 골라 지도에 표시한다. |

앱은 `GET /api/v1/devices/{id}/locations?days=0`으로 네트워크별 최신 한 건을 요청한다. `days=1`부터 `7`까지는 서버가 각 서비스에서 받은 보고를 기간으로 필터링한다. 생략하면 기존 응답을 유지한다. 조회 가능 범위는 각 서비스가 제공하는 기록에 한정된다. 기존 서버는 `docker compose up -d --build findmy-api`로 갱신한다.

### 기기 등록과 조회

- PC에서 이미 동기화했다면 목록에서 기기 이름을 눌러 선택한다. 처음 등록할 때는 **device.json 가져오기**로 PC의 등록 파일을 열고 이름과 두 조회 ID를 확인한 뒤 **저장**한다. **직접 등록**에서는 Apple 조회 ID와 Google 등록 ID 중 하나 이상을 입력한다. Google 등록 ID는 광고용 EID와 구분한다.
- Apple을 연결한 경우 **Apple 개인키 가져오기**로 해당 기기의 `private/board01_devices.json`을 선택한다. Android 파일 선택기로 접근할 수 있는 보호된 저장소를 사용한다. 앱은 조회 ID가 일치하는 키만 Android Keystore로 암호화해 서버 주소·아이디·Apple 조회 ID별로 저장한다. 가져오기 파일은 최대 64 KiB다. 원본은 안전하게 백업하고 전송용 사본은 지운다.
- 각 네트워크의 가장 최근 유효한 좌표와 휴대전화 시간대 기준 보고 시각이 표시된다. **최신 보고**가 기본 선택이며 다른 카드를 누르면 지도 중심이 이동한다. 한쪽에 보고가 없거나 재인증·시간 초과·복호화 오류가 있어도 다른 쪽의 결과를 볼 수 있다.
- **편집**에서 이름과 조회 ID를 수정하거나 **기기 등록 해제**로 서버에서 삭제한다. ESP32 송신, 외부 계정 등록, 앱의 기존 개인키는 유지된다. 키도 지우려면 조회 ID 변경이나 등록 해제 **전**에 **키 삭제**를 누른다. 앱 데이터 삭제 시 저장한 모든 키를 다시 가져와야 한다.

### Android 자동 시험

전용 시험 에뮬레이터만 연결한 뒤 `.\android\gradlew.bat -p android :app:connectedDebugAndroidTest`로 HTTPS, Keystore와 화면 전환을 시험한다. 시험은 앱의 서버 설정을 변경하므로 사용 중인 휴대전화에서는 실행하지 않는다. 합성 보고와 에뮬레이터 내부의 임시 HTTPS 서버를 사용한다. 지도 타일 요청을 차단하려면 시험 전 에뮬레이터의 Wi-Fi와 모바일 데이터를 끈다.

Windows에서 Gradle의 UTP gRPC 수집기가 시작되지 않으면 위에서 지정한 `$adb`로 동일한 시험을 직접 실행한다. 성공하면 `OK (3 tests)`가 표시된다.

```powershell
.\android\gradlew.bat -p android :app:assembleDebug :app:assembleDebugAndroidTest
& $adb install -r -t android/app/build/outputs/apk/debug/app-debug.apk
& $adb install -r -t android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
& $adb shell am instrument -w dev.elsaphaba.dual.test/androidx.test.runner.AndroidJUnitRunner
```

## 위치 조회 예제

동기화한 기기의 이름을 입력하면 해당 기기의 두 응답을 조회한다. 다음 Python 코드를 저장소 루트에 `lookup.py`로 저장하고 `python lookup.py`로 실행한다. 기본 로컬 인증서를 확인하고 종료 시 로그아웃한다. 출력에는 Google 위치가 포함될 수 있으므로 화면 공유와 로그 저장에 주의한다.

```python
import json
from http.client import HTTPSConnection
from getpass import getpass
from pathlib import Path
from manage_devices import Endpoint

api = Endpoint("https://127.0.0.1:18443", Path("server/tls/cert.pem"))
user = input("User [operator]: ").strip() or "operator"
api.token = api.request("POST", "login", {
    "username": user, "password": getpass("Password: ")
})["access_token"]
try:
    name = input("Device name: ").strip()
    matches = [d for d in api.request("GET", "devices") if d["name"] == name]
    if len(matches) != 1:
        raise SystemExit("Expected exactly one device with this name")
    conn = HTTPSConnection("127.0.0.1", 18443, timeout=42, context=api.context)
    try:
        conn.request("GET", f"/api/v1/devices/{matches[0]['id']}/locations",
                     headers={"Authorization": "Bearer " + api.token})
        response = conn.getresponse()
        if response.status != 200:
            raise SystemExit(f"HTTP {response.status}")
        print(json.loads(response.read()))
    finally:
        conn.close()
finally:
    api.request("POST", "logout")
```

`manage_devices.Endpoint`의 기본 연결 제한은 10초다. 위치 요청은 서버에서 최대 35초가 걸릴 수 있으므로 예제에서는 위치 요청에 42초를 허용한다.

### 위치 응답과 자동 갱신

아래 예시는 Apple 보고가 없고 Google만 성공한 합성 결과다. 시간은 UTC Unix 초 단위다.

```json
{
  "device_id": "00000000-0000-4000-8000-000000000001",
  "apple": {"status": "no_reports", "reports": []},
  "google": {"status": "ok", "reports": [
    {"timestamp": 1700000000, "latitude": 1.2, "longitude": -0.5, "accuracy": 25, "own": false}
  ]}
}
```

- Apple은 최근 7일의 일치하는 보고에 대해 `id`, 암호화된 `payload`, `timestamp`를 반환한다. 개인키와 복호화는 앱에서 관리한다. Google은 좌표가 있는 보고만 반환한다. 좌표 없는 장소 이름은 제외한다.
- 각 서비스 결과는 `ok`, `no_reports`, `not_linked`, `missing_credentials`, `invalid_credentials`, `setup_required`, `reauth_required`, `busy`, `timeout`, `unavailable`, `invalid_response`, `decrypt_failed`로 구분한다. 서비스 오류도 HTTP 200 응답에 개별 상태로 표시한다. 다른 사용자의 기기는 404, 자체 기기여도 운영자 계정이 아니면 403이다.
- 서비스별 동시 작업 1개, 내부 연결 3초, 작업 프로세스 32초, API의 서비스별 전체 요청 35초 제한을 둔다. Google은 요청마다 새 프로세스에서 FCM에 연결하므로 중단된 리스너를 다음 조회에서 재사용하지 않는다. 현재 요청은 자동 재전송하지 않는다.
- API 단일 인스턴스가 60초마다 기한이 된 운영자 소유 기기를 확인한다. Google 계정의 MCU 중 DB의 기본 등록 ID와 일치하는 기기만 EID 목록을 갱신한다. 성공 후 24시간, 다른 작업 중이면 1분, 실패하면 15분 뒤 다시 시도한다. 계정 인증 파일을 올리면 이 작업이 자동 실행될 수 있다. 상태는 아래 명령으로 확인한다.

```sh
docker compose exec findmy-db psql -U findmy -c "SELECT device,status,last_success,next_attempt FROM eid_refresh"
```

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

## 이관과 복구

1. 실제 보드 용량, 앱 버전, 파티션 표를 확인한다. 원본 파일과 기존 두 영역 전체 및 기존 앱을 접근 제한된 별도 경로에 백업한다. 기존 펌웨어에 stop이 없으면 전원을 분리하고 안전한 오프라인 유지보수 환경에서만 취급한다.
2. 원본 형식을 직접 지정해 변환하고 검증한다. 4 KiB 덤프만으로 raw와 부분 기록을 구분할 수 없으면 보류한다. 계정 JSON이나 개인키 파일을 입력하지 않는다. CRC는 우발적 손상 검사용이다.
3. 장치에 기록하기 전 stop 성공과 NVS 유지 여부를 확인한다. 두 슬롯은 원자적으로 바뀌지 않는다. 새 레코드 뒤는 FF로 채우고 미사용 슬롯은 전체 FF로 유지한다. 오프라인 변환 도구는 파일만 만든다. 기기 기록에는 [플래싱 도구](#보드-검사와-기록)를 사용한다.
4. 두 영역을 다시 읽어 선택한 공개 데이터와 전체 레코드를 대조한 뒤 validate로 확인한다. 실패하면 정지를 유지하고 대응하는 백업으로 복구한다. 구 버전으로 되돌릴 때 앱과 두 영역을 함께 복구한다. 검증 전 resume은 금지한다.
5. 소유권 이전 시 stop만으로 키나 계정 정보가 삭제되지 않는다. 장치의 두 슬롯, NVS, 외부 파일과 계정 등록은 별도로 관리한다. 삭제 기능은 제공하지 않는다.

## 검증

```bash
cmake -S tests/host -B build/host
cmake --build build/host
ctest --test-dir build/host --output-on-failure --no-tests=error
python -m pip install -e "tools[test,flash]"
python -m pytest -q tests/tools
python -m ruff check tools tests/tools
python -m mypy tools/src
```

[설계 명세](docs/Refactoring_Specification_202612.md) · [진행 기록](docs/development/PROGRESS.md) · [실기기 시험표](tests/hardware/README.md)

## 포크 재현 및 검증

| 로컬 브랜치 `dual-findmy` | 기준 커밋과 원본 라이선스 | 변경 내역 |
| --- | --- | --- |
| `server/forks/apple` | [macless-haystack 780d453](https://github.com/dchristl/macless-haystack/tree/780d4534bf3b0b669323a61ff5daf366d3a10239) · [AGPL-3.0](https://github.com/dchristl/macless-haystack/blob/780d4534bf3b0b669323a61ff5daf366d3a10239/LICENSE) | [Apple 패치](server/forks/apple.patch) |
| `server/forks/google` | [GoogleFindMyTools 660be53](https://github.com/leonboe1/GoogleFindMyTools/tree/660be5395702ff7f1a6174f4ec4c865a57c7b527) · [GPL-3.0](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/LICENSE) | [Google 패치](server/forks/google.patch) |

```sh
python server/forks/prepare.py
docker compose config -q
docker compose build
docker compose run --rm --no-deps findmy-apple python /adapter/check.py -v
docker compose run --rm --no-deps findmy-google python /adapter/check.py -v
docker compose run --rm --no-deps findmy-google python -m unittest discover -s tests -v
python server/verify_phase1.py
```

준비 스크립트는 공개 원본의 고정 커밋을 내려받아 로컬 브랜치에 패치를 스테이징한다. GitHub에 저장소를 만들거나 푸시하지 않는다. 변경 내용은 각 폴더에서 `git diff --cached`로 확인한다. 원본 계정 파일이 들어 있는 별도 작업 트리는 Docker 빌드에 사용하지 않는다. 기준 커밋과 패치가 달라진 작업 트리는 자동 초기화하지 않는다.

Phase 2의 [Apple 추가 패치](server/forks/apple-server.patch)와 [Google 추가 패치](server/forks/google-server.patch)는 작업 트리에 적용하며 각 포크에서 `git diff`로 확인한다. 컨테이너 시험은 임시 폴더와 합성 응답을 사용한다. API 통합 시험은 임의의 Compose 프로젝트와 로컬 포트에 두 시험 계정을 만들고 컨테이너를 재생성한다. 종료 시 해당 시험 프로젝트의 볼륨만 삭제한다.

## 문서와 라이선스

Partly forked from [seemoo-lab/openhaystack](https://github.com/seemoo-lab/openhaystack), [dchristl/macless-haystack](https://github.com/dchristl/macless-haystack), [leonboe1/GoogleFindMyTools](https://github.com/leonboe1/GoogleFindMyTools).

This repository includes an [AGPL-3.0 license](LICENSE). See the [server build notes](server/README.md) for the separate upstream licenses and revisions.

Android 전용 Kotlin 앱(OpenHaystack·Google Find My 통합 조회), Docker Compose 서버, 키 발급 및 ESP32 플래싱 도구의 개발 계획은 [Dual FindMy 기능명세서](docs/Functional_Specification_202612.md)에 정리했다.

[Phase 1~2 서버 실행 및 계정 설정](server/README.md) · [Phase 3 키 발급과 ESP32 플래싱](docs/PC_Tools.md) · [개발 진행 기록](docs/development/DUAL_FINDMY_PROGRESS.md)
