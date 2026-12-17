# OpenHaystack 코드 구조 및 기능 명세

분석 기준은 [seemoo-lab/openhaystack@ea05dadb](https://github.com/seemoo-lab/openhaystack/tree/ea05dadb9e6e71075ef08afb5c2087302fbb7210)와 [Dual_FindMy_ESP32@5db3981b](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/tree/5db3981b7117d3ca72e15c0fac5e974aeabffa3e)의 소스다. 아래에서 ‘원본’은 OpenHaystack, ‘Dual’은 이 저장소를 뜻한다. 설명하는 데이터 형식은 해당 버전의 구현을 기준으로 한다.

OpenHaystack은 소유자의 앱에서 Apple Find My용 키를 만들고, ESP32에서 그 키를 BLE로 광고한다. 주변 Apple 기기가 전달한 암호화된 위치 보고서를 소유자 앱이 조회하고 복호화한다. ESP32는 좌표를 측정하거나 Apple 계정으로 로그인하지 않는다.

Dual에서 Apple 광고는 한 종류다. [Macless-Haystack](macless-haystack.md)은 이 광고 형식을 공유하며 키 관리와 보고서 조회 경로가 다르다. 별도 시간대에 송신하는 두 번째 광고는 [Google Find Hub](GoogleFindMyTools.md)용이다.

## 1. 실행 위치와 주요 소스

| 실행 위치 | 진입점 및 모듈 | 책임과 입출력 |
| --- | --- | --- |
| macOS 앱 | [AccessoryController.swift](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/HaystackApp/AccessoryController.swift), [Accessory.swift](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/HaystackApp/Model/Accessory.swift), [KeychainController.swift](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/HaystackApp/KeychainController.swift) | 액세서리 생성·삭제, Keychain 저장·복원, JSON·plist 가져오기와 내보내기, 마지막 위치와 이력 갱신 |
| 키 처리 | [BoringSSL.m](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/BoringSSL/BoringSSL.m), [Accessory.getAdvertisementKey](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/HaystackApp/Model/Accessory.swift#L154-L185) | P-224 키 쌍에서 광고 키와 보고서 조회 ID를 만든다. 개인키는 복호화에 사용한다. |
| 배포 도구 | [ESP32Controller.swift](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/HaystackApp/ESP32Controller.swift#L28-L59), [flash_esp32.sh](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/Firmware/ESP32/flash_esp32.sh) | 선택한 직렬 포트와 Base64 광고 키를 스크립트에 전달한다. 스크립트는 디코딩한 키와 펌웨어 이미지를 원본 파티션 배치에 기록한다. |
| ESP32 | [openhaystack_main.c](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/Firmware/ESP32/main/openhaystack_main.c), [partitions.csv](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/Firmware/ESP32/partitions.csv) | 부팅 시 키 하나를 읽고 BLE 주소와 광고 데이터를 설정한다. |
| 근거리 탐지 | [Advertisement.swift](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/HaystackApp/Bluetooth/Advertisement.swift#L33-L54), [AccessoryNearbyMonitor.swift](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/HaystackApp/AccessoryNearbyMonitor.swift#L36-L78) | 스캔한 제조사 데이터에서 키의 뒷부분을 추출해 근처에 있는 액세서리를 표시한다. |
| 계정 및 통신 | [AnisetteDataManager.swift](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/AnisetteDataManager.swift#L44-L65), [Mail 플러그인](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystackMail/OpenHaystackPluginService.m), [ReportsFetcher.m](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/ReportsFetcher/ReportsFetcher.m#L124-L175) | 계정 정보와 인증 헤더를 준비해 키 해시 목록 및 조회 기간을 전송한다. |
| 보고서 처리 | [FindMyController.swift](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/FindMy/FindMyController.swift#L113-L231), [Models.swift](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/FindMy/Models.swift), [DecryptReports.swift](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/FindMy/DecryptReports.swift) | 응답을 기기와 키에 연결하고 복호화한 좌표·시각·정확도를 앱에 반환한다. |
| 모바일 앱 | [Flutter 앱 설명](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/openhaystack-mobile/README.md), [reports_fetcher.dart](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/openhaystack-mobile/lib/findMy/reports_fetcher.dart) | 별도 프록시에 `ids`를 POST하고 `results`를 받는다. [원본 설명](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/README.md#L120-L127)은 Mac에서 실행하는 프록시를 전제로 한다. |

## 2. 키가 생성되어 위치로 표시되는 과정

```mermaid
sequenceDiagram
    participant App as 소유자 앱
    participant Tag as ESP32
    participant Finder as 주변 Apple 기기
    participant Cloud as Apple 서비스
    App->>App: 키 쌍 생성 및 개인키 보관
    App->>Tag: 배포 시 광고 키 28바이트
    Tag-->>Finder: BLE 주소와 제조사 데이터
    Finder->>Cloud: 암호화된 위치 보고서
    App->>Cloud: 인증 정보와 키 해시, 조회 기간
    Cloud-->>App: 보고서 목록
    App->>App: ID 매칭, 복호화, 지도 갱신
```

1. `addAccessory()`가 새 `Accessory`를 만든다. `getAdvertisementKey()`는 압축 공개키에서 접두사 한 바이트를 제거하고 남은 28바이트를 검사한다. 이 값을 `K`라 한다.
2. `getKeyId()`는 `Base64(SHA-256(K))`를 반환한다. 앱 내부의 정수 `Accessory.id`, 배포용 `Base64(K)`, 조회용 해시 문자열은 서로 용도가 다르다.
3. `flashToESP32()`는 배포용 문자열을 스크립트에 넘긴다. [원본 ESP32 펌웨어](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/Firmware/ESP32/README.md)는 단일 정적 키를 사용한다. 앱 모델에 키 파생 관련 속성이 있어도 이 펌웨어가 주기적으로 키를 바꾸지는 않는다.
4. 주변 기기의 보고가 있어야 원격 위치가 생긴다. 근거리 스캔, 서버의 보고서 반환, 소유자 앱의 복호화는 각각 독립적으로 확인해야 한다.

## 3. ESP32 펌웨어 명세

### 부팅과 광고 수명주기

[`app_main()`과 보조 함수](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/Firmware/ESP32/main/openhaystack_main.c#L93-L162)는 NVS 초기화, Classic BT 메모리 해제, BLE 컨트롤러 및 Bluedroid 활성화 후 `load_key()`를 호출한다. 파티션 검색 조건은 이름 `key`, 타입 `0x40`, 서브타입 `0x00`이다. 절대 위치 `0xE000`의 파티션 내 오프셋 0에서 28바이트를 읽는다. 개수 헤더는 없다.

읽기에 실패하면 광고를 시작하지 않고 반환한다. 성공하면 같은 `K`로 `set_addr_from_key()`와 `set_payload_from_key()`를 호출한다. GAP 콜백을 등록하고 임의 주소 설정과 원시 데이터 설정을 요청한다. [`esp_gap_cb()`](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/Firmware/ESP32/main/openhaystack_main.c#L41-L91)는 데이터 설정 완료 이벤트에서 광고를 시작하고 시작·정지 완료 상태를 로그에 기록한다. 비연결형 광고이며 설정 간격 범위는 `0x0640–0x0C80`(1–2초)다.

### 주소와 광고 데이터의 관계

아래 인덱스는 0부터 시작하며 양 끝을 포함한다. 주소는 원본 Bluedroid의 `esp_bd_addr_t` 배열 순서로 표기한다. NimBLE 내부 배열이나 패킷 캡처 도구의 표시 순서는 별도로 대조해야 한다.

| 위치 | 길이 | 원본 값 또는 의미 |
| --- | ---: | --- |
| 광고 주소 `A[0]` | 1 | `K[0] OR 0xC0`. 정적 임의 주소에 필요한 상위 두 비트를 설정한다. |
| 광고 주소 `A[1..5]` | 5 | `K[1..5]` |
| 광고 데이터 `D[0..1]` | 2 | `1E FF`. 뒤따르는 30바이트와 제조사 지정 데이터 유형 |
| `D[2..5]` | 4 | `4C 00 12 19`. Apple 회사 ID와 Offline Finding 유형 및 길이 |
| `D[6]` | 1 | 상태 `00` |
| `D[7..28]` | 22 | `K[6..27]` |
| `D[29]` | 1 | `K[0] >> 6`. 주소를 설정할 때 덮어쓴 두 비트 |
| `D[30]` | 1 | 힌트 `00` |

검증할 때는 `(A[0] & 0x3F) OR (D[29] << 6)`으로 첫 바이트를 복원하고 `A[1..5]`와 `D[7..28]`을 이어 붙인다. 결과가 `K`와 같아야 한다. 예를 들어 `K[0] = 0x42`라면 `A[0] = 0xC2`, `D[29] = 0x01`이다.

## 4. 앱의 조회 및 오류 처리

- [근거리 판정](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/HaystackApp/AccessoryNearbyMonitor.swift#L51-L78)은 제조사 데이터 29바이트에서 추출한 22바이트를 `K`의 뒤쪽 22바이트와 비교한다. 마지막 수신 후 기본 120초를 넘기면 `isNearby`를 해제한다. 이 판정만으로 주소에 담긴 나머지 부분까지 검증할 수 없다.
- [`downloadLocationReports()`](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/HaystackApp/AccessoryController.swift#L238-L274)는 인증 정보와 토큰을 확인한다. `requestAnisetteData()`는 AOSKit을 먼저 시도하고 실패하면 분산 알림으로 플러그인에 요청한다. 이 경로의 타임아웃은 1초다.
- `fetchReports()`는 기기별 키 해시를 묶어 최근 21일을 요청한다. 이 수치는 클라이언트가 요청하는 기간이다. `ReportsFetcher`가 `search` 배열에 `ids`, `startDate`, `endDate`를 넣고 POST한다. 응답 `results[]`의 `id`로 복호화 키를 고른다.
- [보고서 모델](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/FindMy/Models.swift#L109-L141)은 서버 게시 시각 `datePublished`와 관측 시각 `timestamp`를 구분한다. 관측 시각은 디코딩한 `payload`의 첫 4바이트에 저장된 2001년 기준 초다.
- [`DecryptReports.decrypt()`](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/FindMy/DecryptReports.swift#L22-L88)는 길이가 88바이트를 넘으면 인덱스 5의 한 바이트를 제거한다. 임시 공개키와 개인키로 공유 비밀을 계산하고 SHA-256 기반 KDF와 AES-GCM을 사용한다. 평문의 위도·경도 정수를 각각 10⁷으로 나누고 정확도를 읽는다. 앱은 관측 시각 기준 최신 위치와 전체 이력을 갱신한다.
- 인증 실패, 빈 토큰, 결과 없음은 서로 다른 오류로 처리한다. [복호화 배열](https://github.com/seemoo-lab/openhaystack/blob/ea05dadb9e6e71075ef08afb5c2087302fbb7210/OpenHaystack/OpenHaystack/FindMy/FindMyController.swift#L208-L227)은 초기값으로 좌표 (0, 0)을 넣고 매칭이나 복호화에 실패한 항목을 그대로 둘 수 있다. 후속 구현은 성공 여부를 별도로 기록하고 성공한 보고서만 최신 위치 후보로 삼아야 한다.

## 5. Dual과 대조한 결과

| 항목 | Dual의 현재 동작 | 통합 시 확인할 사항 |
| --- | --- | --- |
| 키 저장 | [파티션 표](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/partitions_dual.csv)의 `key_apple`은 `0x220000`에 있다. [읽기 함수](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/main/Dual_FindMy_ESP32.c#L51-L61)는 data 타입에서 이름으로 찾아 0부터 읽는다. | 원본의 `0xE000`은 Dual의 `phy_init`이다. 원본 플래시 스크립트는 Dual용 배포에 사용할 수 없다. [개수 헤더 차이](macless-haystack.md)도 확인한다. |
| 광고 데이터 | [`build_apple_payload()`](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/main/Dual_FindMy_ESP32.c#L64-L72)가 원본과 같은 31바이트를 만든다. | 호스트에서 첫 바이트가 0부터 255까지인 합성 키 256개로 OpenHaystack, Macless-Haystack, Dual의 데이터 일치를 확인했다. |
| 광고 주소 | [`start_adv_with_payload()`](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/main/Dual_FindMy_ESP32.c#L98-L104)는 두 모드 모두 `BLE_OWN_ADDR_PUBLIC`을 사용한다. Apple 키에서 유도한 주소를 설정하는 경로가 없다. | 현재는 원본의 주소와 데이터 조합을 재현하지 못한다. 원본 주소로 수행한 키 복원 시험은 통과했지만 Dual의 실제 송신 주소는 검증되지 않았다. |
| 모드 전환 | [`on_sync()`와 타이머](https://github.com/ELSAPHABA/Dual_FindMy_ESP32/blob/5db3981b7117d3ca72e15c0fac5e974aeabffa3e/main/Dual_FindMy_ESP32.c#L122-L153)는 두 키가 읽히면 Apple부터 시작해 1.5초마다 광고를 교체한다. | Apple으로 돌아올 때마다 해당 키의 주소와 데이터를 한 쌍으로 확인한다. Google 모드의 주소 정책도 독립적으로 확인한다. |

## 6. 검증 기준과 취급 주의

1. 합성 키와 실제 BLE 캡처를 같은 바이트 순서로 정규화한다. 광고 주소와 데이터에서 복원한 28바이트 및 그 조회 ID가 배포 전 값과 일치해야 한다.
2. 키가 없거나 읽기에 실패하면 Apple 광고가 시작되지 않아야 한다. 지워진 파티션의 `FF` 반복값은 읽기 성공과 별개로 거부하는 시험이 필요하다. 현재 Dual에는 해당 내용 검사가 없다.
3. 소유자 계정으로 확인할 때는 근거리 탐지, 서버 결과 수, 복호화 성공 수, 최신 관측 시각을 구분한다. 실제 보드 송신과 Apple 서비스 연동은 이 문서 작업에서 시험하지 않았다.

정적 키는 근거리에서 반복 식별될 수 있다. 본인 소유 또는 명시적으로 동의를 받은 기기에만 사용한다. 내보낸 파일에는 개인키가 포함될 수 있으며 원본의 일부 디버그 로그에는 인증 헤더와 파생 키가 출력된다. 해당 파일과 로그를 저장소나 공개 이슈에 올리지 않는다.
