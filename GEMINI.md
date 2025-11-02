# 코드 설명
OpenHaystack과 GoogleFindMy톨 통합
ESP32, ESP32-C3, C6, H2에서 사용

# 코드 개발 규정

## 코드 설정 규정
1. BLE Stack = NimBLE
Disable Bluedroid: CONFIG_BT_BLUEDROID_ENABLED=n
Enable NimBLE: CONFIG_BT_NIMBLE_ENABLED=y
2. 커스텀 파티션 테이블 (partitions_dual.csv)
3. Flash PUBKEY by esptool.py
4. Firmware Partition =  ota_1, ota_2 (Over The Air)

## 코드 작성 규정
1. 
2. 

