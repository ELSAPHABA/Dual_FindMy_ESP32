# 구현 기록

### Session 1 · 2026-12-20 · P0

- main 1d32690에서 refactor/dfmk-v1 분기. b72f57c 이후 명세만 변경됨. 이전 실행 CI 없음.
- R01, R02 재현. 임시 폴더에서 고정 합성 값 1로 원본 실행 시 기존 파일 삭제와 verbose 개인키 출력 확인. 종료 후 단일 counted 파일 29바이트, 기존 C는 앞 28바이트만 소비.
- R01 수정. 암호 라이브러리 생성 API, 경로 제한, 배타 생성, 별도 private 내보내기 및 COMPLETE 도입. 종전 CLI는 새 패키지에 위임. 시작한 폴더는 실패 시에도 덮어쓰지 않는다.
- Python 3.12.16 Linux, pytest tests/tools T01~02 4건 통과. Windows ACL은 검증 대기. R02~05는 저장·제어 단계에서 처리한다.
