# Graduation Thesis

졸업논문 연구 및 진행 과정을 기록하는 저장소입니다.

현재는 지도교수님께 전달받은 이전 졸업논문을 분석하고,
기존 연구와 코드를 이해하는 단계입니다.

## Previous Thesis

**Title**  
数据中心算电协同感知的负载预测与调度技术研究

**한국어**  
데이터센터의 컴퓨팅-전력 협동 인지를 기반으로 한 부하 예측 및 스케줄링 기술 연구

### Main Research Flow

```text
Multi-dimensional Data Collection
            ↓
Energy Consumption Modeling
            ↓
Token-based Cost Estimation
            ↓
TCES Scheduling
````

이전 연구는 대규모 언어 모델(LLM) 추론 환경에서
서비스 품질을 유지하면서 전력 비용과 탄소배출을 줄이는 것을 목표로 한다.

주요 흐름은 다음과 같다.

1. CPU / GPU / NPU 및 시스템 운영 데이터 수집
2. 입력 및 출력 Token과 에너지 소비 간 관계 모델링
3. Token 정보를 이용한 작업 비용 추정
4. 전기요금 및 탄소배출 정보를 고려한 TCES 스케줄링

## Repository Structure

```text
graduation-thesis/
├── README.md
├── previous-work/
│   ├── 01_overview.md
│   ├── 02_terms.md
│   ├── 03_questions.md
│   ├── 04_limitations-and-extensions.md
│   └── notes-by-section/
├── src/
├── experiments/
└── docs/
```

## Current Status

* Previous thesis received
* Reading and analyzing previous work
* Organizing key concepts and questions
* Waiting for previous source code
* Research topic not finalized yet

## Research Process

```text
Previous Research
      ↓
Understand Existing System
      ↓
Identify Limitations
      ↓
Explore Possible Extensions
      ↓
Define Thesis Topic
```
