# Dual FindMy 서버 · Phase 1

저장소 루트의 [compose.yaml](../compose.yaml)로 FastAPI와 PostgreSQL 17을 실행한다. 현재 제공하는 기능은 자체 계정 인증 및 등록 기기 관리다. Apple과 Google은 `verify` 프로필에서 네트워크 없이 빌드와 회귀 시험을 수행하고 종료한다. 외부 계정 로그인과 위치 조회는 Phase 2에서 연동한다.

## 로컬 실행

Git, Docker Compose v2 이상(Linux 컨테이너), Python 3.10 이상과 Python 패키지 `cryptography`가 필요하다. 아래 명령은 모두 저장소 루트에서 실행한다.

```sh
python server/init_local.py
docker compose up -d --build --wait
docker compose exec findmy-api python app.py operator
curl --cacert server/tls/cert.pem https://127.0.0.1:18443/health
```

- 초기화는 새 설치에서 한 번만 실행한다. 이 작업 공간에는 검증용으로 이미 생성했다. `server/tls/`에 무작위 DB 비밀번호와 localhost용 1년 자체 서명 인증서·개인키를 생성하며 기존 파일은 덮어쓰지 않는다. 폴더 접근을 운영자로 제한한다. 기존 DB를 사용할 때는 원래 DB 비밀번호를 유지한다.
- `operator`는 예시 계정명이다. 영문·숫자·점·밑줄·하이픈 1~64자와 비밀번호 12~256자를 사용한다. 비밀번호는 대화형 터미널에서 두 번 입력한다. 기본 계정은 없다. 기존 계정으로 생성 명령을 반복하면 거절된다.
- 기본 주소는 `https://127.0.0.1:18443`이다. 호스트 포트는 `FINDMY_PORT`로 변경할 수 있다. DB 포트는 공개하지 않는다. 기본 `FINDMY_BIND`는 로컬 전용이다. 원격 배포에는 실제 호스트명을 포함한 신뢰할 수 있는 인증서와 별도의 접근 제어가 필요하다. 컨테이너 상태 검사도 인증서의 SAN과 일치하는 주소를 사용해야 한다.
- `docker compose down`은 DB 볼륨을 유지한다. 운영 데이터가 있는 프로젝트에서 `down -v`를 실행하면 볼륨이 삭제된다.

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

`apple_id`는 Apple 조회 ID, `google_id`는 Google 등록 ID다. 기기 이름과 최소 한 가지 ID가 필요하다. 계정 인증 파일과 개인키를 보내지 않는다. 세션 오류는 401, 타인 소유 또는 없는 기기는 404, 소유자별 동일 서비스 ID 중복은 409, 잘못된 입력은 422로 처리한다.

## 포크 재현 및 검증

| 로컬 브랜치 `dual-findmy` | 기준 커밋과 원본 라이선스 | 변경 내역 |
| --- | --- | --- |
| `server/forks/apple` | [macless-haystack 780d453](https://github.com/dchristl/macless-haystack/tree/780d4534bf3b0b669323a61ff5daf366d3a10239) · [AGPL-3.0](https://github.com/dchristl/macless-haystack/blob/780d4534bf3b0b669323a61ff5daf366d3a10239/LICENSE) | [Apple 패치](forks/apple.patch) |
| `server/forks/google` | [GoogleFindMyTools 660be53](https://github.com/leonboe1/GoogleFindMyTools/tree/660be5395702ff7f1a6174f4ec4c865a57c7b527) · [GPL-3.0](https://github.com/leonboe1/GoogleFindMyTools/blob/660be5395702ff7f1a6174f4ec4c865a57c7b527/LICENSE) | [Google 패치](forks/google.patch) |

```sh
python server/forks/prepare.py
docker compose --profile verify config -q
docker compose run --rm --build findmy-apple
docker compose run --rm --build findmy-google
python server/verify_phase1.py
```

준비 스크립트는 공개 원본의 고정 커밋을 내려받아 로컬 브랜치에 패치를 스테이징한다. GitHub에 저장소를 만들거나 푸시하지 않는다. 변경 내용은 각 폴더에서 `git diff --cached`로 확인한다. 원본 계정 파일이 들어 있는 별도 작업 트리는 Docker 빌드에 사용하지 않는다. 기준 커밋과 패치가 달라진 작업 트리는 자동 초기화하지 않는다.

Apple 검증은 모듈 로딩까지 수행한다. Google 검증은 합성 메시지와 모의 응답을 사용한다. API 통합 시험은 임의의 Compose 프로젝트와 로컬 포트에 두 시험 계정을 만들고 컨테이너를 재생성한다. 종료 시 해당 시험 프로젝트의 볼륨만 삭제한다.

### Google PR 검토 · 2026-12-30

- [#126](https://github.com/leonboe1/GoogleFindMyTools/pull/126)과 [#130](https://github.com/leonboe1/GoogleFindMyTools/pull/130)의 Web Push 헤더 문제를 대조했다. 순서와 패딩에 관계없이 이름으로 `dh`와 `salt`를 읽고 중복·손상된 메시지를 건너뛰는 로컬 수정을 이관했다.
- [#128](https://github.com/leonboe1/GoogleFindMyTools/pull/128)을 참고해 위치 요청의 발신 유형과 빈 `locateTracker` 필드를 반영했다. 대상 범위와 FCM 라우팅, 소리 요청은 유지한다.
- [#114](https://github.com/leonboe1/GoogleFindMyTools/pull/114)의 대기·콜백 문제에 대해 Nova HTTP 타임아웃, 알림 대기 30초, 요청 종료 시 콜백 해제와 예외 격리를 적용했다. 최초 FCM 등록과 토큰 발급을 포함한 전체 작업 시간 제한은 별도 과제다.
- [#122](https://github.com/leonboe1/GoogleFindMyTools/pull/122)의 리스너 재연결은 Phase 2 서비스 생명주기 시험에서 다룬다. [#131](https://github.com/leonboe1/GoogleFindMyTools/pull/131)은 Apple Silicon의 ChromeDriver 문제로 현재 Linux 검증 이미지에는 적용하지 않았다.
