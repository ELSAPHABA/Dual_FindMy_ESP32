# Macless-Haystack 코드 구조 및 기능 명세

분석 기준은 [dchristl/macless-haystack@6f0a6672](https://github.com/dchristl/macless-haystack/tree/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8)와 [Dual_FindMy_ESP32@5db3981b](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/tree/5db3981b7117d3ca72e15c0fac5e974aeabffa3e)의 소스다. 아래에서 ‘원본’은 Macless-Haystack, ‘Dual’은 이 저장소를 뜻한다.

Macless-Haystack은 [OpenHaystack](openhaystack.md)과 동일한 Apple Offline Finding 광고를 사용한다. 한 ESP32에 두 Apple 광고를 따로 배치할 필요가 없다. 이 프로젝트의 특징은 여러 광고 키를 담는 파일, 딥 슬립을 활용한 펌웨어, Apple 계정 인증을 담당하는 Python 서버, 소유자 기기에서 복호화하는 Flutter 앱이다. Dual의 다른 광고는 [Google Find Hub](GoogleFindMyTools.md)다.

## 1. 구성 및 데이터 흐름

```mermaid
flowchart TD
    G["generate_keys.py"] -->|"광고 키 묶음"| T["ESP32"]
    G -->|"개인키가 포함된 기기 JSON"| A["Flutter 앱"]
    T -->|"BLE 주소와 광고 데이터"| F["주변 Apple 기기"]
    F -->|"암호화된 보고서"| C["Apple 서비스"]
    A -->|"키 해시 목록과 조회 기간"| S["Python 엔드포인트"]
    S -->|"인증된 조회"| C
    C -->|"보고서 목록"| S
    S -->|"기간 필터와 정렬을 거친 결과"| A
    A -->|"로컬 복호화"| M["지도와 위치 이력"]
```

| 구성 요소 | 주요 소스 | 기능 |
| --- | --- | --- |
| 키 생성기 | [generate_keys.py](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/generate_keys.py) | P-224 개인키와 공개키의 x 좌표를 생성하고 배포 대상에 따라 파일을 분리한다. |
| 펌웨어 | [platformio.ini](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/firmware/ESP32/platformio.ini), [with_key.csv](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/firmware/ESP32/with_key.csv), [openhaystack_main.c](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/firmware/ESP32/src/openhaystack_main.c) | ESP-IDF 및 Bluedroid 기반이다. `esp32dev`와 `esp32-s3-devkitc-1` 환경을 정의한다. |
| 서버 | [mh_endpoint.py](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/endpoint/mh_endpoint.py), [mh_config.py](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/endpoint/mh_config.py) | `data/config.ini` 설정·인증 상태 확인, HTTP 요청 처리, Apple 조회, 기간 필터링, 응답 정렬을 담당한다. |
| 계정 인증 | [apple_cryptography.py](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/endpoint/register/apple_cryptography.py), [macos_findmy.py](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/endpoint/register/macos_findmy.py), [legacy_anisette.py](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/endpoint/register/legacy_anisette.py) | CoreADI 등록·헤더 생성 경로와 기존 Anisette 경로를 구분한다. |
| 기기 관리 | [item_file_import.dart](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/macless_haystack/lib/item_management/item_file_import.dart#L130-L156), [accessory_registry.dart](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/macless_haystack/lib/accessory/accessory_registry.dart) | 기기 JSON을 가져오고 기기별 키와 이력을 관리한다. |
| 조회 및 복호화 | [find_my_controller.dart](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/macless_haystack/lib/findMy/find_my_controller.dart), [reports_fetcher.dart](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/macless_haystack/lib/findMy/reports_fetcher.dart), [decrypt_reports.dart](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/macless_haystack/lib/findMy/decrypt_reports.dart) | 키 해시로 서버에 질의하고 반환된 보고서에 대응하는 개인키를 찾아 위치와 상태를 해석한다. |

## 2. 키 생성기와 파일 형식

[생성기](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/generate_keys.py#L104-L172)는 각 키에 대해 28바이트 빅엔디언 개인키, 28바이트 광고 키 `K`, 조회 ID `Base64(SHA-256(K))`를 만든다. `K`는 P-224 공개키의 x 좌표다. 기본 생성 개수는 1이다.

| `output/` 아래 산출물 | 내용 | 소비자 및 주의점 |
| --- | --- | --- |
| `<prefix>_keyfile` | 1바이트 개수 `N`과 생성 순서대로 이어진 `N`개의 광고 키 | 원본 ESP32용 바이너리. 개인키는 포함하지 않는다. |
| `<prefix>_devices.json` | 기기 객체 배열. 마지막 개인키는 `privateKey`, 앞선 개인키들은 `additionalKeys`에 Base64로 저장한다. | Flutter 앱 가져오기용이다. 기기 이름·ID·상태도 포함한다. |
| `<prefix>.keys` | 개인키, 광고 키, 조회용 해시를 Base64 문자열로 기록한다. | 개인키가 포함된 민감한 파일이다. |
| 선택적 YAML | `keys` 목록의 Base64 광고 키 | 별도 도구용 텍스트다. 플래시에 넣을 원시 바이트와 구분한다. |

### 바이너리 레이아웃

인덱스 `i`는 0부터 시작하며 `0 ≤ i < N`이다. 파일 길이는 `1 + 28 × N`바이트다. 파일을 검증할 때는 정확한 길이를 확인하고 파티션을 읽을 때는 선언 길이가 파티션 크기 안에 있는지 확인한다.

| 파티션 상대 오프셋 | 길이 | 값 |
| --- | ---: | --- |
| `0` | 1 | 부호 없는 키 개수 `N` |
| `1 + 28 × i` | 28 | 광고 키 `Kᵢ` |

예를 들어 키가 두 개면 57바이트다. 첫 바이트는 `02`, 첫 키는 1–28, 다음 키는 29–56에 있다. 앱에서는 두 번째 키에 대응하는 개인키가 대표 키가 된다. 펌웨어의 첫 송신 인덱스는 무작위로 정하므로 대표 키가 먼저 송신된다는 보장은 없다.

## 3. ESP32의 기동·광고·절전 동작

| 단계 | 코드에서 확인한 동작 |
| --- | --- |
| 초기화 | [`app_main()`](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/firmware/ESP32/src/openhaystack_main.c#L161-L189)이 NVS와 BLE 컨트롤러, Bluedroid를 초기화한다. `RTC_DATA_ATTR`로 `key_count`, `key_index`, `cycle`을 딥 슬립 동안 유지한다. |
| 최초 선택 | 기상 원인이 `ESP_SLEEP_WAKEUP_UNDEFINED`이면 `get_key_count()`로 개수를 읽고 `esp_random() % key_count`로 첫 인덱스를 정한다. 타이머 기상 때는 유지된 상태를 쓴다. |
| 읽기 | [`load_bytes_from_partition()`](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/firmware/ESP32/src/openhaystack_main.c#L77-L92)는 `key` 파티션(data, nvs_keys, `0x110000`)을 찾고 계산한 위치에서 원시 바이트를 읽는다. |
| 광고 | [주소와 데이터 생성](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/firmware/ESP32/src/openhaystack_main.c#L131-L147)은 OpenHaystack과 동일하다. [GAP 콜백](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/firmware/ESP32/src/openhaystack_main.c#L94-L129)이 데이터 설정 완료 후 광고 시작을 요청한다. 설정 간격은 `0x20`(20 ms)이다. |
| 정지 및 다음 키 | [광고 요청 후 처리](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/firmware/ESP32/src/openhaystack_main.c#L222-L247)는 `vTaskDelay(10)` 후 정지를 요청한다. `cycle >= 30`이면 다음 인덱스를 `(key_index + 1) % key_count`로 정하고 `cycle`을 0으로 되돌린다. 그 외에는 `cycle`만 증가한다. |
| 절전 | Bluedroid와 컨트롤러를 종료하고 60초 뒤 기상하도록 타이머를 설정한 다음 딥 슬립에 들어간다. 기상하면 `app_main()`부터 다시 실행한다. |

[펌웨어 설명](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/firmware/ESP32/README.md)의 ‘30분’은 설계 의도다. 코드에서는 `cycle`이 0인 첫 시도부터 30인 시도까지 같은 키를 사용한 뒤 교체하므로 정상 경로에서 한 인덱스당 31회 광고를 시도한다. 매회 60초의 절전 외에 초기화·종료 시간도 든다. `vTaskDelay(10)`의 단위는 RTOS 틱이며, 비동기 광고 시작 완료를 기다리는 조건이 없어 실제 송신 횟수는 캡처로 확인해야 한다.

오류 처리에도 주의가 필요하다. `get_key_count()`는 읽기에 실패하면 0을 반환하지만 최초 선택 코드는 0으로 나누는 경우를 막지 않는다. 키 개수와 전체 길이, 지워진 영역 여부를 인덱스 계산 전에 검사해야 한다.

## 4. Python 엔드포인트 명세

[시작 경로](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/endpoint/mh_endpoint.py#L240-L300)는 `auth_adi.json`이 있으면 CoreADI를 우선 사용한다. `auth.json`만 있으면 기존 Anisette 경로를 사용하고, 둘 다 없으면 CoreADI 등록을 시작한다. `macos_findmy.py`가 외부 `machoadi` 도구를 호출한다. 앱에서 이 엔드포인트에 접속할 때 쓰는 Basic 인증과 서버가 Apple에 인증하는 절차는 별개다.

| 요청 | 입력 및 처리 | 반환값 |
| --- | --- | --- |
| `GET /health` | [인증 검사 전 처리](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/endpoint/mh_endpoint.py#L135-L150) | `200`과 `ok`. 서버가 응답하는지만 확인한다. |
| `GET /` | 설정된 경우 Basic 인증 후 상태를 조립한다. | 버전, 인증 방식, 바인딩, 포트, TLS 상태를 담은 텍스트 |
| `POST /` | [`do_POST()`](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/endpoint/mh_endpoint.py#L159-L232)가 JSON의 `ids` 배열과 선택 필드 `days`(기본 7)를 읽는다. | 성공 시 `200`과 `results`가 포함된 JSON. 인증 거절은 `401`, 상위 요청 시간 초과는 `504`, 내부 try 블록의 기타 예외는 `501`이다. |

요청 형식 예시는 다음과 같다. 실제 요청에서는 각 문자열을 해당 광고 키의 조회 ID로 대체한다.

```json
{
  "ids": ["<Base64 SHA-256 of K0>", "<Base64 SHA-256 of K1>"],
  "days": 7
}
```

서버는 상위 요청의 `startDate`를 1로 고정한다. 받은 `payload`를 Base64 디코딩한 뒤 첫 4바이트를 빅엔디언 초로 읽고 `978307200`을 더해 Unix 시각으로 변환한다. 조회 시작 시각보다 큰 항목만 남겨 최신순으로 정렬한다. 시각을 딕셔너리 키로 쓰므로 서로 다른 ID라도 같은 초에 관측된 보고서는 나중에 처리한 하나만 남는다. 잘못된 JSON이나 필수 필드 누락은 위 예외 처리 구간보다 앞에서 발생할 수 있다.

## 5. Flutter 앱의 상태와 복호화

1. `FindMyController.importKeyPair()`는 개인키에서 공개키와 해시를 계산하고 해시를 키로 삼아 `FlutterSecureStorage`에 개인키를 저장한다. 가져온 `additionalKeys`는 앱 모델에서 추가 키들의 해시 목록으로 관리된다.
2. [`loadLocationReports()`](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/macless_haystack/lib/accessory/accessory_registry.dart#L84-L143)는 액세서리마다 대표 키와 추가 키를 모아 `computeResults()`를 호출한다. [조회 코드](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/macless_haystack/lib/findMy/find_my_controller.dart#L32-L83)는 설정 URL이 비어 있으면 `http://localhost:6176`을 사용한다. 서버에 보내는 본문에는 키 해시 목록과 기간만 들어간다.
3. `result.id`에 대응하는 키를 찾아 목록의 첫 보고서를 먼저 복호화한다. `DecryptReports`는 공유 비밀과 파생 키를 계산해 AES-GCM 처리 후 위도·경도·정확도와 조건부 배터리 상태를 해석한다. 원본 ESP32의 광고 상태 바이트는 0으로 고정돼 있다.
4. [`fillLocationHistory()`](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/macless_haystack/lib/accessory/accessory_registry.dart#L212-L276)는 보고서 해시로 이미 처리한 항목을 건너뛰고 새 항목을 시각순으로 정렬한다. 더 최근 위치가 있으면 화면을 갱신하고 좌표 범위를 확인해 이력을 추가한다. 기기 목록과 이력의 저장 키는 각각 `ACCESSORIES`와 `HISTORY`다.

## 6. Dual 적용 시 호환성 및 시험 기준

| 비교 항목 | Dual에서 확인한 차이와 검증 방법 |
| --- | --- |
| 파일과 파티션 | Dual의 [generate_keys.py](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/generate_keys.py)는 개수 헤더를 유지하지만 [펌웨어](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/main/Dual_FindMy_ESP32.c#L155-L168)는 [`key_apple`](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/partitions_dual.csv)의 첫 28바이트를 키로 읽는다. 1개짜리 29바이트 파일도 그대로 넣으면 `01`과 키의 앞 27바이트만 읽힌다. 합성 키 1개·2개로 두 경우의 어긋남을 확인했다. |
| 배포 위치 | 원본 주소 `0x110000`은 Dual의 `ota_0` 영역에 속한다. Dual의 Apple 파티션은 `0x220000`이다. 원본 배포 명령을 그대로 쓰면 앱 영역을 덮어쓸 수 있다. |
| 키 선택 | 현재 Dual과 호환되는 입력은 선택한 광고 키 하나의 원시 28바이트다. 다중 키 파일을 지원하려면 형식과 버전을 명시하고 개수·길이를 검사하는 별도 읽기 경로가 필요하다. 첫 바이트만 보고 형식을 추측하면 정상 키와 구분할 수 없다. |
| 시간 관리 | Dual의 1.5초 타이머는 Apple과 Google의 광고 전환용이다. 원본의 RTC 기반 키 순환과 딥 슬립은 구현되어 있지 않다. 보드 전체가 잠들면 양쪽 광고가 모두 중단된다. |
| 주소와 조회 | Apple 광고 데이터뿐 아니라 키에서 유도한 주소까지 [OpenHaystack의 복원 기준](openhaystack.md)에 맞아야 한다. 각 키의 조회 ID로 반환된 보고서가 해당 개인키에 매칭되는지 따로 시험한다. |

키 생성기는 실행 시 기존 `output/` 디렉터리를 삭제한다. 원본은 개인키 후보에 `secrets.randbits`를 쓰고 Dual은 `random.getrandbits`를 쓴다. 실제 개인키를 생성할 때는 암호학적으로 안전한 키 생성기를 사용하고 기존 키를 별도로 보존해야 한다.

서버 기본 바인딩은 `0.0.0.0:6176`이며 인증과 TLS는 설정에 따라 달라진다. [비웹 클라이언트](https://github.com/dchristl/macless-haystack/blob/6f0a6672c7be5e15e8f4a5bc196bf11f2a3d8bc8/macless_haystack/lib/findMy/reports_fetcher.dart#L56-L70)는 인증서 오류를 허용한다. 원격 배포 전에는 서버 접근 제한과 인증서 검증을 확인하고, 개인키·계정 파일·위치 이력은 공개하지 않는다. 이 문서의 시험 범위에는 실제 전력 측정, Apple 인증 및 실시간 보고서 조회가 포함되지 않는다.
