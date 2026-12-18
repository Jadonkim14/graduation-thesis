# 졸업논문

[中文](README-zh.md)

대규모 언어 모델 추론의 에너지 인지 스케줄링을 주제로 한 학부 졸업논문 연구 기록이다.

## 연구 방향

- 처음에는 실행 중인 작업을 VM 이전으로 다른 서버에 옮기는 방향을 다뤘다.
- 2026-12-10부터 VM 이전은 보류하고, Docker/Kubernetes 위에서 요청 라우팅과 노드 스케일링을 다루는 방향으로 바꿨다. 실험에는 CPC 플랫폼을 쓴다.

## 진행 현황

- 선행 논문을 읽고 하드웨어 모니터링, 에너지 모델링, TCES 스케줄링 방법을 정리했다.
- HwGauge의 데이터 수집과 추론 에너지 측정 코드를 분석했다. WSL에서 시스템 수집기가 메모리 지표를 CSV로 기록하는 것을 확인했다.
- WSL2 호스트 한 대에서 QEMU 라이브 마이그레이션을 실습했다. CPC 모의 추론 중 VM을 옮긴 뒤에도 클라이언트가 요청을 다시 보내지 않고 같은 HTTP 연결에서 스트림 끝까지 받았다.
- 실험 1 완료(2026-12-11): 노트북 한 대에서 마스터/워커 통신과 CPU 추론을 확인하고, 실제 요청 기록을 재생했다. 전력은 고정값 가짜 전력계라 에너지 값은 결과로 쓰지 않는다.
- 실험 2 완료(2026-12-18): 알리바바 DSW의 A10 한 장에서 vLLM과 CPC로 GPU 추론, nvml 실제 전력 측정, 요청 기록 재생을 확인했다. 진짜 서버 1대 + 모의 서버 1대로 확장/축소를 흉내 냈고, 켜는 지연(60초)과 줄일 때의 진동을 확인했다. 두 번째 서버는 표 값이라 논문용 결과는 아니다.

## 다음 단계

- 논문용 실험: 실제 GPU 여러 장에서 요청 라우팅과 노드 스케일링을 검증하고 알고리즘을 설계한다. 선배에게 물을 것은 [실험 2 계획서](experiments/gpu-inference/plan.md) 7절에 정리했다.

## 문서 안내

- [선행 연구와 코드 분석](previous-work/README.md)
- [QEMU 라이브 마이그레이션 실습](experiments/vm-live-migration/README.md): [한국어](experiments/vm-live-migration/qemu-live-migration-lab.md) · [中文](experiments/vm-live-migration/qemu-live-migration-lab-zh.md)
- [실험 1: 마스터/워커 통신과 CPU 추론](experiments/cpu-inference/README.md)
  - 계획서: [한국어](experiments/cpu-inference/plan.md) · [中文](experiments/cpu-inference/plan-zh.md)
  - 실행 기록(단계 0–6, 맨 위에 요약): [한국어](experiments/cpu-inference/notes.md) · [中文](experiments/cpu-inference/notes-zh.md)
- [실험 2: GPU 한 장에서 CPC 추론과 라우팅 확인](experiments/gpu-inference/README.md)
  - 계획서: [한국어](experiments/gpu-inference/plan.md) · [中文](experiments/gpu-inference/plan-zh.md)
  - 실행 기록(단계 1–7, 맨 위에 요약): [한국어](experiments/gpu-inference/notes.md) · [中文](experiments/gpu-inference/notes-zh.md)
