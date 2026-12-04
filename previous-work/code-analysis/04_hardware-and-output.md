# 하드웨어 지표 수집과 출력

분석 대상은 `HwGauge-Ascend/HwGauge/Collector/`의 GPU·CPU·NPU 수집기다. 장치별 조회와 출력은 정적 코드 검토 결과이며, 해당 장치에서 실행 검증하지 않았다.

## 장치별 수집 방식

| 구분 | GPU | CPU | NPU |
|---|---|---|---|
| 조회 구현 | NVML | PCM | NPUImpl |
| 외부 인터페이스 | NVIDIA NVML | Intel PCM | Ascend DCMI |
| 장치 구분 | GPU 인덱스 | CPU 소켓 인덱스 | 카드 ID + 장치 ID |
| 전력 처리 | 조회값을 W로 변환 | 에너지 차이 ÷ 경과 시간 | 조회값을 W로 변환 |
| 메모리 관련 특징 | 이용률·주파수 | DRAM 전력·읽기/쓰기 MB/s | HBM 용량·사용률·대역폭 이용률 |
| 공유 전력 항목 | gpu_power | cpu_power, memory_power | npu_power |

## Prometheus 지표와 CSV

| 장치 | 식별 레이블 | 대표 전력 지표 | 온도 지표 |
|---|---|---|---|
| GPU | `index`, `name` | `gpu_power_usage_watts` | NVML이 읽지만 `GPUPrometheus.cpp`에는 등록되지 않음 |
| CPU | 소켓 `index`, CPU `name` | `cpu_power_usage_watts`, `memory_power_usage_watts` | Linux `hwmon`에서 읽지만 `CPUPrometheus.cpp`에는 등록되지 않음 |
| NPU | `card_id`, `device_id` | `npu_chip_power_watts` | `npu_temperature_celsius`로 노출 |

- HwGauge는 장치별 지표의 현재 값을 갱신하고, Prometheus 서버가 그 값을 가져와 시계열로 저장한다. HwGauge의 측정 주기와 Prometheus의 수집 주기는 각각 설정한다.
- NPU CSV 출력은 예를 들어 `metrics.csv`를 지정하면 `metrics_npu.csv`에 주기적으로 측정값을 기록한다. 요청별 에너지 CSV는 [에너지 측정 검토](05_energy-measurement.md)에서 다룬다.

## 확인 사항

- **GPU:** 조회 실패값 `-1.0`이 Prometheus Gauge에 전달된다. 유효한 전력 샘플과 구분해야 한다.
- **CPU:** 대역폭 지표 이름에는 `mbps`가 붙지만 구현의 계산 단위는 MB/s다. PCM의 전력·대역폭 계산은 이전 측정과 현재 측정 사이의 경과 시간을 사용한다.
- **NPU:** 전력 조회 실패값 `-1`이 장치 전력 합계와 Prometheus Gauge에 전달될 수 있다. HBM 사용률 계산에는 전체 용량이 0인지 확인하는 코드가 보이지 않는다.

함수·파일별 흐름과 줄 번호는 [코드 읽기 노트](code-reading-notes.md)를 참고한다.
