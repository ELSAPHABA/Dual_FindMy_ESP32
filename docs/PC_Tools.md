# Phase 3 · 통합 키 발급과 ESP32 플래싱

저장소 루트에서 Python 3.11 이상을 사용한다. 예시의 `board01`은 새 출력 폴더 이름이며 `COM13`은 연결 포트 예시다. 아래 발급 명령은 실제 키를 생성하므로 기존 보드 검사만 필요하면 **3절의 목록과 검사 명령**만 실행한다.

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
python flash_keys.py --port COM13 --inspect
```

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
