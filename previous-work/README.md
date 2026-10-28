# 선행연구 자료 및 분석 안내

## 자료와 노트

| 경로 | 내용 |
|---|---|
| 01_overview.md | 선행논문의 연구 문제와 전체 흐름 |
| 03_questions.md | 논문 해석·검증 및 후속 연구 관련 미해결 질문 8개 |
| 04_limitations-and-extensions.md | 구체화할 한계·확장 방향 |
| thesis-analysis/ | 논문 1~6장별 분석과 관련 핵심 용어 |
| code-analysis/ | 전달 코드의 구성·배포·학습·문제 분석 노트 |
| code-analysis/HwGauge/ | 2026-10-19 받은 코드·배포 설정·결과 자료 |

참고논문 PDF는 이 폴더에 보관한다. 교수님 전달 자료의 내부 구조는 유지한다.

## 읽는 순서

1. 01_overview.md에서 연구 흐름을 확인한다.
2. thesis-analysis/에서 해당 장의 설명과 핵심 용어를 읽고, 질문은 03_questions.md에서 확인한다.
3. code-analysis/01_structure.md에서 전달 자료 구성을 확인한다.
4. code-analysis/code-reading-notes.md에서 GPU 수집·추론 에너지 측정 경로를 복습한다.
5. 확장 방향은 04_limitations-and-extensions.md에서 검토한다.

## 현재 진행 상황 (2026-10-28 기준)

- 선행논문 1~6장 분석 노트가 있다.
- GPU 수집·Prometheus·프록시·벤치마크 관련 핵심 코드·설정 12개를 한 차례 읽었다. 전체 전달 코드 분석 완료를 뜻하지 않는다.
- 코드에서 확인한 문제는 정적 검토 결과이며 실행 재현 전이다.
- 로컬 환경 조회에서 AMD Radeon 780M, CMake 4.2.3, g++ 15.2.0을 확인했다. NVIDIA GPU는 확인되지 않았고 WSL의 Docker 명령도 사용할 수 없었다.
- 시스템 메모리 수집 코드와 /proc/meminfo를 비교하는 학습을 시작했다.
- 전달본의 서브모듈 4개가 미초기화 상태인 것을 확인했다. 학습용 복사본 생성·의존성 다운로드·빌드·실행 완료 여부는 아직 확인하지 않았다.
- 연구 주제는 아직 확정하지 않았다.

## 질문 기록 위치

논문 해석·검증 및 후속 연구 질문은 03_questions.md에 기록한다. 필요한 용어 정의는 관련 장에 통합한다. 구체화한 한계·확장 방향은 04_limitations-and-extensions.md에 기록하며, 미해결 질문을 해결 또는 검증 완료로 표시하지 않는다.
