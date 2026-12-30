# Phase 3 · 통합 키 발급과 ESP32 플래싱

저장소 루트에서 Python 3.11 이상을 사용한다. 예시의 `board01`은 새 출력 폴더 이름이며 `COM13`은 연결 포트 예시다. 기존 보드는 3절의 자동 검색과 5절의 가져오기 절차부터 확인한다. 2절의 발급 명령은 실제 키를 생성한다.

## 1. 준비

```sh
python -m pip install -e "tools[flash]"
```

Apple 단독 발급과 플래싱은 인터넷 연결이 필요 없다. Google 작업은 [서버 설정](../server/README.md)에 따라 Compose와 Google 인증 볼륨을 먼저 준비한다. Phase 2에서 만든 이미지는 다음 명령으로 갱신한다.

```sh
python server/forks/prepare.py
docker compose up -d --build --wait findmy-google
```

Google 발급은 로컬 Docker Compose의 `findmy-google` 안에서 실행한다. 서버의 계정과 인증 캐시를 그대로 사용하며 PC에 별도 Google 로그인이나 Python 의존성 설치가 필요 없다. 발급과 조회가 동시에 캐시를 바꾸지 않도록 잠근다. 작업 중이면 잠시 뒤 재시도한다. Docker에 접근할 수 있는 운영자만 사용한다.

## 2. 발급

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

## 3. 검사와 기록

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

1. 입력 레코드, 실제 플래시 용량, 파티션 표와 펌웨어 슬롯 상태가 일치해야 한다. 포트와 슬롯을 확인하고 `FLASH`를 입력한다.
2. 광고를 중지하고 재부팅 후에도 중지가 유지되는지 확인한다. 두 슬롯 원본을 `output/backup-<임의값>/`에 저장한다. 백업은 기기 식별용 해시와 슬롯만 포함한다. 펌웨어와 NVS는 포함하지 않는다.
3. 달라진 선택 슬롯만 쓰고 두 영역 전체를 다시 읽어 대조한다. 같은 데이터는 쓰지 않는다. 펌웨어 `validate`와 상태 검사 성공 후에도 기본은 중지 상태다.
4. 명령에 `--resume`을 추가한 경우에만 검증 후 송신을 재개한다. 이후에 재개하려면 [로컬 콘솔](../README.md)의 `resume`과 `status`를 사용한다. Apple 정책 차단을 해제하지 않는다. `ACTIVE`는 전파 수신이나 실제 위치 조회 성공을 보장하지 않는다.

## 4. 실패 시 복구

두 슬롯은 동시에 기록되지 않는다. 실패하면 송신을 재개하지 말고 콘솔에서 중지를 확인한다. 예시 경로를 작업 중 출력된 **해당 보드의 기존 백업 폴더**로 교체하고 복구할 슬롯을 지정한다.

```sh
python flash_keys.py --port COM13 --restore output/backup-EXAMPLE --mode google
```

보드 식별자가 다르거나 백업 슬롯이 정상 또는 빈 상태가 아니면 거절한다. 현재 슬롯이 깨진 경우에는 해당 슬롯을 복구 대상으로 선택해야 한다. 이전에 빈 슬롯이었다면 복구 시 해당 슬롯이 비워진다. 복구 후에도 계정 등록과 DB 연결은 별도로 확인한다.

## 5. 기존 자료와 보드 등록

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

## 6. 로컬 DB와 중복 방지

현재 작업 디렉터리의 `output/.inventory/devices.sqlite3`를 사용한다. 같은 저장소 루트에서 실행하고 `output` 전체를 접근 제한된 위치에 백업한다. SQLite에는 하드웨어 MAC의 SHA-256, 서비스별 DFMK 지문, 조회 ID, 파일 경로, 서버 연결 정보와 이력이 있다. 개인키, 광고 원문, 로그인 비밀번호와 토큰은 저장하지 않는다. DB 자체는 평문이다.

- `boards`는 직전 확인 결과다. 현재 연결 상태는 `--scan`으로 확인한다. 최초 플래싱 시 묶음 폴더 이름을 사용하고 `--name`으로 다른 이름을 선택할 수 있다.
- `keys`는 `UNUSED`, `VERIFIED`, `RECHECK`, `HELD`로 구분한다. `--paths`를 붙이면 원본 경로도 표시한다. `history`는 등록·기록·복구 시각(UTC), 결과, 백업 폴더 이름을 표시한다.
- 중복 방지는 **같은 로컬 DB에서 관리하는 보드**에 적용한다. 기존 보드의 한쪽 키를 다른 보드로 옮기려면 기존 보드의 해당 키부터 교체하고 검증한다. 실패·중단된 작업은 이전 키와 예정 키를 보류한다. 원래 보드에서 슬롯을 검사하고 필요시 복구한 후 다시 등록한다. 백업 폴더를 지워도 DB 예약은 풀리지 않는다.

## 7. 서버에 등록·동기화

```sh
python manage_devices.py sync tracker01
python manage_devices.py sync tracker01 --url https://findmy.example.org --user operator --ca server/tls/cert.pem
```

기본값은 `https://127.0.0.1:18443`, `operator`, 로컬 개발 인증서다. 원격 주소는 호스트명에 맞는 인증서를 사용하고, 공인 인증서라면 `--ca`를 생략한다. 비밀번호는 프롬프트로 입력한다. 동기화는 명시적으로 실행한 기기 한 대에 한정한다. 연결된 보드의 마지막 검증 상태를 사용하므로 먼저 최근 상태를 검사한다.

서버에는 기기 이름과 두 조회 ID만 보낸다. 최초 등록 시 같은 데이터가 이미 있으면 해당 행을 연결한다. 이후 로컬 변경은 같은 행에 반영하며 한쪽 슬롯이 비면 해당 연결도 해제한다. 양쪽이 모두 비어 있으면 서버에서 삭제하지 않고 중단한다. 서버 쪽 변경이나 ID 중복이 발견되면 자동 덮어쓰기를 중단한다. Google 등록 후 서버의 EID 자동 갱신 대상이 될 수 있다.
