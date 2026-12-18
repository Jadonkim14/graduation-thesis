# 실험 2: GPU 한 장에서 CPC 추론과 라우팅 확인

[中文](README-zh.md)

알리바바 PAI DSW 무료 체험 인스턴스(A10 한 장)에서 vLLM과 CPC를 띄우고, GPU 추론, 실제 전력 측정, 요청 기록 재생, 서버 수 확장/축소(진짜 서버 1대 + 모의 서버 1대) 흐름을 확인한 실험이다.

| 문서 | 한국어 | 中文 |
|---|---|---|
| 계획서 | [plan.md](plan.md) | [plan-zh.md](plan-zh.md) |
| 실행 기록 (단계 1\~7, 맨 위에 요약) | [notes.md](notes.md) | [notes-zh.md](notes-zh.md) |

- 시나리오 파일: [scenario-gpu1.yaml](scenario-gpu1.yaml)(진짜 서버 1대), [scenario-gpu1-scale.yaml](scenario-gpu1-scale.yaml)(진짜 서버 1대 + 모의 서버 1대)
- 결과 파일: [results/](results/). 실행별 summary.json, timeseries.csv, decisions.jsonl과 서버 수 기록(nodes.log), 로그를 두었다. 용량이 큰 gateway.jsonl과 requests.parquet은 넣지 않았다.
- DSW에는 Docker가 없어서 Docker 없이 vLLM을 직접 실행하고 cpc up으로 CPC를 띄웠다(경로 B). 두 번째 서버의 성능과 전력은 표 값이라 논문용 결과로 쓰려면 실제 GPU 여러 장으로 다시 실험해야 한다.
- 중국어 문서는 AI 번역이며, 한국어 원문이 기준이다.
