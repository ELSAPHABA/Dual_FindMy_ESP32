# Dual FindMy 서버 · Phase 1~2

저장소 루트의 [compose.yaml](../compose.yaml)로 FastAPI, PostgreSQL 17, Apple 및 Google 조회 서비스를 실행한다. API만 호스트에 공개하며 각 조회 서비스는 별도 네트워크와 인증 볼륨을 사용한다. 계정이 준비되지 않아도 API와 다른 서비스는 실행된다. 실제 계정에 연결하기 전에 아래 시험을 먼저 수행할 수 있다.

## 로컬 실행

Git, Docker Compose v2.17 이상(Linux 컨테이너, 추가 빌드 컨텍스트 지원), Python 3.10 이상과 Python 패키지 `cryptography`가 필요하다. 아래 명령은 모두 저장소 루트에서 실행한다.

```sh
python server/forks/prepare.py
python server/init_local.py  # 새 설치에서만 실행
docker compose up -d --build --wait
docker compose exec findmy-api python app.py operator
curl --cacert server/tls/cert.pem https://127.0.0.1:18443/health
```

- 초기화는 새 설치에서 한 번만 실행한다. 이 작업 공간에는 검증용으로 이미 생성했다. `server/tls/`에 무작위 DB 비밀번호와 localhost용 1년 자체 서명 인증서·개인키를 생성하며 기존 파일은 덮어쓰지 않는다. 폴더 접근을 운영자로 제한한다. 기존 DB를 사용할 때는 원래 DB 비밀번호를 유지한다.
- `FINDMY_OPERATOR`(기본값 `operator`)와 이름이 일치하는 계정만 외부 계정 한 쌍을 통해 조회하고 EID를 갱신할 수 있다. 계정명은 영문·숫자·점·밑줄·하이픈 1~64자, 비밀번호는 12~256자를 사용한다. 비밀번호는 대화형 터미널에서 두 번 입력한다. 계정은 자동 생성되지 않는다.
- 기본 주소는 `https://127.0.0.1:18443`이다. 호스트 포트는 `FINDMY_PORT`로 변경할 수 있다. DB 포트는 공개하지 않는다. 기본 `FINDMY_BIND`는 로컬 전용이다. 원격 배포에는 실제 호스트명을 포함한 신뢰할 수 있는 인증서와 별도의 접근 제어가 필요하다. 컨테이너 상태 검사도 인증서의 SAN과 일치하는 주소를 사용해야 한다.
- `docker compose down`은 DB 볼륨을 유지한다. 운영 데이터가 있는 프로젝트에서 `down -v`를 실행하면 볼륨이 삭제된다.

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

## 포크 재현 및 검증

| 로컬 브랜치 `dual-findmy` | 기준 커밋과 원본 라이선스 | 변경 내역 |
| --- | --- | --- |
| `server/forks/apple` | [macless-haystack 780d453](https://github.com/dchristl/macless-haystack/tree/780d4534bf3b0b669323a61ff5daf366d3a10239) · [AGPL-3.0](https://github.com/dchristl/macless-haystack/blob/780d4534bf3b0b669323a61ff5daf366d3a10239/LICENSE) | [Apple 패치](forks/apple.patch) |
| `server/forks/google` | [GoogleFindMyTools 660be53](https://github.com/leonboe1/GoogleFindMyTools/tree/660be5395702ff7f1a6174f4ec4c865a57c7b527) · [GPL-3.0](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/LICENSE) | [Google 패치](forks/google.patch) |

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

Phase 2의 [Apple 추가 패치](forks/apple-server.patch)와 [Google 추가 패치](forks/google-server.patch)는 작업 트리에 적용하며 각 포크에서 `git diff`로 확인한다. 컨테이너 시험은 임시 폴더와 합성 응답을 사용한다. API 통합 시험은 임의의 Compose 프로젝트와 로컬 포트에 두 시험 계정을 만들고 컨테이너를 재생성한다. 종료 시 해당 시험 프로젝트의 볼륨만 삭제한다.

### Google PR 검토 · 2026-12-30

- [#126](https://github.com/leonboe1/GoogleFindMyTools/pull/126)과 [#130](https://github.com/leonboe1/GoogleFindMyTools/pull/130)의 Web Push 헤더 문제를 대조했다. 순서와 패딩에 관계없이 이름으로 `dh`와 `salt`를 읽고 중복·손상된 메시지를 건너뛰는 로컬 수정을 이관했다.
- [#128](https://github.com/leonboe1/GoogleFindMyTools/pull/128)을 참고해 위치 요청의 발신 유형과 빈 `locateTracker` 필드를 반영했다. 대상 범위와 FCM 라우팅, 소리 요청은 유지한다.
- [#114](https://github.com/leonboe1/GoogleFindMyTools/pull/114)의 대기·콜백 문제에 대해 Nova HTTP 타임아웃, 알림 대기 30초, 요청 종료 시 콜백 해제와 예외 격리를 적용했다. 최초 FCM 등록과 토큰 발급을 포함한 전체 작업 시간 제한은 별도 과제다.
- [#122](https://github.com/leonboe1/GoogleFindMyTools/pull/122)의 리스너 중단 문제를 고려해 Phase 2에서는 요청별 프로세스를 사용한다. 실제 FCM 재연결은 검증 대기 중이다. [#131](https://github.com/leonboe1/GoogleFindMyTools/pull/131)은 Apple Silicon의 ChromeDriver 문제로 현재 Linux 이미지에는 적용하지 않았다.
