# GoogleFindMyTools 코드 구조 및 기능 명세

분석 기준은 [leonboe1/GoogleFindMyTools@660be539](https://github.com/leonboe1/GoogleFindMyTools/tree/660be5395702ff7f1a6174f4ec4c865a57c7b527)와 [Dual_FindMy_ESP32@5db3981b](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/tree/5db3981b7117d3ca72e15c0fac5e974aeabffa3e)의 소스다. 아래에서 ‘원본’은 GoogleFindMyTools, ‘Dual’은 이 저장소를 뜻한다. 원본은 Google Find My Device Network(FMDN, 현재 Find Hub)의 일부 기능을 구현한 실험용 프로젝트다.

ESP32의 역할은 계정에 등록한 기기의 20바이트 식별자(EID)를 BLE로 광고하는 것이다. Python 프로그램은 기기 등록, 서버 측 식별자 목록 갱신, 위치 요청과 복호화를 담당한다. Dual이 [Apple 광고](openhaystack.md)와 Google 광고를 번갈아 내보내더라도 이 프로그램의 작업은 별도로 필요하다. [Macless-Haystack](macless-haystack.md)의 키 생성기는 Google EID를 만들지 않는다.

## 1. 주요 모듈과 인터페이스

| 계층 | 소스 | 입력과 출력 |
| --- | --- | --- |
| Python 진입점 | [main.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/main.py), [nbe_list_devices.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/NovaApi/ListDevices/nbe_list_devices.py#L17-L76) | `list_devices()`가 기기 목록을 조회하고 기존 MCU 기기의 식별자 목록을 갱신한다. 사용자 선택에 따라 등록 또는 위치 조회로 분기한다. |
| 인증과 알림 | [auth_flow.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/Auth/auth_flow.py), [token_cache.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/Auth/token_cache.py), [fcm_receiver.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/Auth/fcm_receiver.py) | 브라우저를 통한 초기 계정 인증, 로컬 캐시, Firebase Cloud Messaging(FCM) 수신 및 콜백 전달을 담당한다. |
| 소유자 키 | [shared_key_retrieval.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/KeyBackup/shared_key_retrieval.py), [get_owner_key.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/SpotApi/GetEidInfoForE2eeDevices/get_owner_key.py) | 공유 키와 서버의 암호화된 소유자 키 정보를 이용해 계정의 소유자 키를 준비하고 캐시한다. |
| Nova API | [nova_request.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/NovaApi/nova_request.py), [nbe_execute_action.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/NovaApi/ExecuteAction/nbe_execute_action.py) | 기기 목록 및 동작 요청을 직렬화해 HTTP로 전송한다. 기기별 요청은 `canonicId`, 요청 UUID, FCM 등록 ID를 사용한다. |
| Spot API | [spot_request.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/SpotApi/spot_request.py), [create_ble_device.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/SpotApi/CreateBleDevice/create_ble_device.py), [upload_precomputed_public_key_ids.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/SpotApi/UploadPrecomputedPublicKeyIds/upload_precomputed_public_key_ids.py) | HTTP/2와 gRPC 형식으로 소유자 키 정보 조회, BLE 기기 등록, 시간대별 식별자 목록 업로드를 처리한다. |
| 데이터 모델 | [DeviceUpdate.proto](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/ProtoDecoders/DeviceUpdate.proto), [Common.proto](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/ProtoDecoders/Common.proto), [decoder.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/ProtoDecoders/decoder.py#L58-L80) | Protobuf 요청·응답 모델을 정의한다. 목록에서 기기 이름과 정규 ID를 추출하고 알림을 `DeviceUpdate`로 해석한다. |
| 암호 처리 | [eid_generator.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/FMDNCrypto/eid_generator.py), [decrypt_locations.py](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/NovaApi/ExecuteAction/LocateTracker/decrypt_locations.py) | EID 생성, 기기별 키 복원 및 보고서 유형별 위치 복호화를 수행한다. |
| ESP32 | [ESP32Firmware/main/main.c](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/ESP32Firmware/main/main.c) | 빌드 시 지정한 EID를 바이트 배열로 변환하고 대상 칩에 맞는 BLE 스택으로 송신한다. |

## 2. 등록과 식별자 갱신

### 값의 종류와 보관 위치

| 이름 | 형식 | 용도 |
| --- | --- | --- |
| `canonicId` | 서버가 관리하는 기기 ID | 목록에서 기기를 선택하고 해당 기기에 요청을 보낸다. |
| EIK | 32바이트 기기 비밀키 | 호스트가 EID와 관련 키를 생성하는 데 사용한다. 등록 요청에는 보호된 형태로 포함된다. |
| EID | 20바이트, CLI에서는 40자리 16진수 | 원본이 `Advertisement Key`로 출력하는 값이다. ESP32의 광고 데이터에 들어간다. |
| `truncatedEid` | EID 앞 10바이트 | 타임스탬프와 짝을 이뤄 서버에 제출된다. 20바이트 EID 전체와 용도가 다르다. |
| `requestUuid` | 위치 요청별 식별자 | 비동기로 도착하는 FCM 응답과 요청을 연결한다. |

### 최초 등록

1. [`list_devices()`](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/NovaApi/ListDevices/nbe_list_devices.py#L43-L72)는 Nova에 `DevicesListRequest`를 보내고 반환된 목록을 해석한다. 기존 MCU 기기 갱신을 마친 뒤 `r`을 선택하면 `register_esp32()`를 호출한다.
2. [`register_esp32()`](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/SpotApi/CreateBleDevice/create_ble_device.py#L19-L83)는 소유자 키를 준비하고 EIK를 새로 만든다. [`generate_eid(eik, 0)`](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/FMDNCrypto/eid_generator.py#L11-L23)는 이 경로에서 고정 시각 0을 사용해 20바이트 값을 만든다.
3. `RegisterBleDeviceRequest`에 모델, 기기 설명, 기능, 페어링 시각, 암호화된 기기 키 정보, 시간대별 식별자 목록을 넣어 `CreateBleDevice`로 전송한다. CLI가 출력하는 값을 원본 펌웨어에서는 `eid_string`으로 사용한다.
4. `spot_request()`는 HTTP 오류에서 빈 바이트열을 반환할 수 있다. 등록 함수는 반환값을 검사하지 않고 성공 메시지를 출력하므로 이후 목록에 기기가 실제로 나타나는지 확인해야 한다.

### 갱신 주기와 한계

[설정](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/SpotApi/CreateBleDevice/config.py)은 목록 길이를 4일(345,600초)로 잡고 [EID 모듈](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/FMDNCrypto/eid_generator.py#L11-L23)은 시간 간격을 1,024초로 정한다. 최초 등록은 페어링 시각부터 `int(345600 / 1024)`에 해당하는 337개 항목을 만든다.

[`refresh_custom_trackers()`](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/SpotApi/UploadPrecomputedPublicKeyIds/upload_precomputed_public_key_ids.py#L15-L68)는 모델 ID로 MCU 기기를 선택한다. `get_next_eids()`는 현재 시각에서 3시간을 뺀 뒤 페어링 시각 기준 직전 1,024초 경계에 맞춘다. 내림 전 시작 시각에서 4일이 지난 시점까지 항목을 만든다. 각 항목의 시각은 달라지지만 모두 같은 `generate_eid(eik, 0)`의 앞 10바이트를 사용한다.

[원본 안내](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/ESP32Firmware/README.md)는 4일마다 호스트 프로그램을 실행하도록 설명한다. 갱신 범위에 과거 3시간도 포함되므로 실행 시점부터 4일 전체이 보장되지는 않는다. 마지막으로 등록된 시각과 업로드 성공 여부를 별도로 확인해야 한다. 이 작업을 자동 실행하는 스케줄러는 Dual 펌웨어에 없다.

## 3. ESP32 BLE 광고 명세

[원본 초기화](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/ESP32Firmware/main/main.c#L118-L183)는 NVS를 준비하고 `hex_string_to_bytes()`로 `eid_string`을 20바이트로 변환해 광고 배열의 인덱스 8부터 복사한다. 이 변환기는 각 `sscanf`의 성공 여부를 검사하지 않는다. 배포 도구에서 40자리 16진수인지 먼저 확인해야 한다.

| 원본 빌드 대상 | BLE 스택 | 시작 경로 |
| --- | --- | --- |
| `CONFIG_IDF_TARGET_ESP32C3` | NimBLE | `nimble_port_init()` → 호스트 태스크 → `on_sync()` → `ble_start_advertising()`. 광고 완료 이벤트를 콜백으로 받는다. |
| `CONFIG_IDF_TARGET_ESP32` | Bluedroid | 컨트롤러 및 호스트 활성화 → 송신 출력 설정 → 원시 광고 데이터 설정 → 광고 시작 요청 |
| 그 외 | 해당 없음 | [전처리 분기](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/ESP32Firmware/main/main.c#L11-L26)에서 빌드 오류를 발생시킨다. |

두 경로 모두 공개 주소와 비연결형 광고를 사용한다. 설정 간격의 최솟값과 최댓값은 모두 `0x20`(20 ms)이다. [원본 광고 배열](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/ESP32Firmware/main/main.c#L31-L63)과 [Dual의 빌더](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/main/Dual_FindMy_ESP32.c#L74-L82)를 같은 인덱스로 대조하면 다음과 같다.

| 오프셋 | 길이 | 바이트 또는 의미 |
| --- | ---: | --- |
| 0–2 | 3 | `02 01 06`. Flags 구조 |
| 3–4 | 2 | `19 16`. 이어지는 25바이트의 길이와 Service Data 유형 |
| 5–6 | 2 | `AA FE`. 16비트 서비스 UUID `0xFEAA`의 전송 순서 |
| 7 | 1 | `41`. 원본의 FMDN 프레임 유형 |
| 8–27 | 20 | EID 원시 바이트 |
| 28 | 1 | Hashed flags. 두 구현 모두 `00` |
| 29–30 | 2 | 길이 필드가 가리키는 두 광고 구조 밖의 0 패딩 |

두 광고 구조의 길이 합계는 `(1 + 2) + (1 + 25) = 29`바이트다. 두 구현 모두 BLE API에는 31바이트 버퍼 전체를 전달한다. 프레임 유형만으로는 원치 않는 추적 방지 기능의 구현 여부를 판단할 수 없다. [원본 README](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/ESP32Firmware/README.md)에 따르면 Fast Pair, MAC 및 광고 식별자 순환은 지원하지 않는다.

## 4. 위치 조회와 응답 처리

```mermaid
sequenceDiagram
    participant CLI as Python CLI
    participant FCM as FCM 수신기
    participant Nova as Nova API
    participant Local as 로컬 복호화 모듈
    CLI->>FCM: 응답 콜백 등록
    FCM-->>CLI: FCM 등록 ID
    CLI->>Nova: 기기 ID와 요청 UUID를 포함한 위치 요청
    Note over CLI,FCM: 위치 결과는 별도 알림으로 도착
    FCM-->>CLI: DeviceUpdate
    alt 요청 UUID 일치
        CLI->>Local: 기기 등록 정보와 보고서 목록
        Local-->>CLI: 위치와 관측 시각 또는 빈 결과
    else 다른 요청
        CLI->>CLI: 현재 요청 대기 유지
    end
```

[`get_location_data_for_device()`](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/NovaApi/ExecuteAction/LocateTracker/location_request.py#L33-L57)는 `FcmReceiver`에 콜백을 등록하고 Nova 요청을 보낸다. HTTP 요청의 반환과 위치 수신은 서로 다른 단계다. 일치하는 UUID가 올 때까지 0.1초씩 대기하며 이 루프에는 종료 제한이 없다.

[`decrypt_location_response_locations()`](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/NovaApi/ExecuteAction/LocateTracker/decrypt_locations.py#L70-L155)는 네트워크 보고서와 최근 보고서를 해당 시각과 짝지어 처리한다.

- `SEMANTIC` 보고서는 장소 이름을 표시한다.
- `publicKeyRandom`이 비어 있으면 소유자 측 보고서로 처리한다. 그 외에는 네트워크 보고서 복호화 경로를 사용한다. MCU 기기의 시간 오프셋은 0으로 고정한다.
- 복호화된 `Location`의 위도와 경도는 10⁷으로 나누고 고도·시각·상태 및 지도 링크를 출력한다. 보고서가 없으면 빈 결과로 종료한다.

[PlaySound 요청 모듈](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/NovaApi/ExecuteAction/PlaySound/sound_request.py)은 별도로 존재하지만 이 ESP32 소스에는 명령 수신이나 부저 구동 코드가 없다. 원본 안내는 커스텀 ESP32의 위치 조회에 Python 도구를 사용하도록 명시한다.

## 5. Dual의 통합 상태와 검증 기준

[Dual의 파티션 표](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/partitions_dual.csv)는 `key_google`에 `0x221000`부터 4 KiB를 할당한다. [`app_main()`](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/main/Dual_FindMy_ESP32.c#L155-L173)은 파티션 시작점에서 20바이트를 읽는다. 40자리 16진수 문자열을 그대로 저장하면 앞 20개의 문자 코드가 광고된다. 입력은 디코딩한 20바이트여야 한다. 읽기 성공만으로 키 유무를 판단하므로 지워진 플래시를 구분하는 검사도 필요하다.

[`on_sync()` 및 `adv_timer_cb()`](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/main/Dual_FindMy_ESP32.c#L122-L153)의 동작은 다음과 같다. ‘성공’은 파티션 읽기 결과를 가리킨다.

| Apple 읽기 | Google 읽기 | 동기화 직후 | 이후 동작 |
| --- | --- | --- | --- |
| 실패 | 실패 | 광고 없음 | 경고를 기록한다. |
| 성공 | 실패 | Apple | 단일 광고를 유지한다. |
| 실패 | 성공 | Google | 단일 광고를 유지한다. |
| 성공 | 성공 | Apple | 1,500 ms마다 Google과 Apple을 교대로 요청한다. 같은 모드의 시작 간격은 명목상 3초다. |

[공통 광고 설정](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/main/Dual_FindMy_ESP32.c#L35-L37)의 `ADV_ITVL = 0x80`은 [BLE 광고 간격 단위](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/ble/get-started/ble-device-discovery.html)에 따라 `128 × 0.625 ms = 80 ms`다. 소스 주석의 50 ms와 다르다. 이 값은 각 모드 안에서의 설정 간격이며 타이머 전환 주기와 구분한다.

### 호스트에서 확인한 결과와 남은 시험

| 시험 | 결과 또는 합격 기준 |
| --- | --- |
| 광고 데이터 비교 | `00`부터 `13`까지 순서대로 채운 합성 EID로 원본과 Dual의 C 함수를 비교했다. 패딩을 포함한 31바이트가 일치했다. |
| 모드 전환 | BLE와 FreeRTOS 호출을 대체한 호스트 시험에서 네 가지 플래그 조합별로 동기화 후 타이머 콜백을 10회 호출했다. 요청 순서는 위 표와 일치했다. 실제 시간 간격을 측정한 시험은 아니다. |
| 시작 실패 | [광고 제어 함수](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/main/Dual_FindMy_ESP32.c#L93-L120)는 시작 전에 `current_mode`를 변경하고 정지·데이터 설정·시작의 반환값을 검사하지 않는다. 시작 실패를 모의했을 때도 모드가 바뀌었다. 후속 구현은 요청과 성공 상태를 분리하고 재시도 시 이전 광고가 남지 않는지 확인해야 한다. |
| 서버 갱신 | 합성 EID와 대체 메시지 객체로 `get_next_eids()`를 시험했다. 시작 오프셋에 따라 338개 또는 339개 타임스탬프가 생성됐고 10바이트 식별자는 동일했다. 서버 수락 여부는 시험하지 않았다. |
| 실기기 및 계정 | 실제 보드에서는 모드별 주소·광고 데이터·전환 간격을 캡처한다. 동의받은 시험 계정에서 등록, 갱신, FCM 수신, 복호화를 단계별로 확인해야 한다. 이번 분석은 실기기와 실서비스 검증을 포함하지 않는다. |

고정 EID와 공개 주소는 근거리에서 반복 식별될 수 있다. 본인 소유 또는 명시적으로 동의를 받은 기기에만 사용한다. `Auth/secrets.json`, 계정 키, 기기 비밀키, 실제 위치와 알림 원문은 펌웨어나 공개 저장소에 포함하지 않는다.
