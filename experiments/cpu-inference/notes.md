# 실험 1 실행 기록: 단계 0·1

[계획서](plan.md)의 단계를 순서대로 직접 실행한 기록이다. 각 작업은 **무엇을 했나 → 결과 → 의미 → 막힌 곳과 해결** 순서로 적었다.

## 진행 현황

| 단계 | 내용 | 상태 |
|---|---|---|
| 단계 0 | 환경 점검 | 완료 (2026-12-10) |
| 단계 1 | llama.cpp CPU 단독 추론 | 완료 (2026-12-10) |
| 단계 2 이후 | 마스터 기동, 워커 연결, 게이트웨이 요청 | 아직 하지 않음 |

## 실행 환경 (2026-12-10)

| 항목 | 값 |
|---|---|
| 실행 위치 | 노트북 WSL2 |
| Python | 3.14.4 |
| CPU | 16코어 (`nproc`) |
| 메모리 | 7.1GiB (여유 5.9GiB), 스왑 2GiB (`free -h`) |
| cpc-platform | 커밋 `28a8f86` |
| Docker | Docker Engine 29.10.1 (Docker Desktop 4.102.0), Compose v5.8.1 |
| llama.cpp 이미지 | `ghcr.io/ggml-org/llama.cpp:server`, digest `sha256:a43fd2e2f8bb0caf7cf5ba80cbd017e4ba350ee72cfa91dcde8777b6950b444b` |
| 모델 | `qwen2.5-0.5b-instruct-q4_k_m.gguf` (468.6MB), `~/models`에 저장 |

## 단계 0. 환경 점검

### 0-1. 코드·Python·하드웨어·Docker 확인

**한 일**

```bash
cd ~/cpc-platform && git rev-parse --short HEAD
. .venv/bin/activate
python3 --version
nproc && free -h
docker version && docker compose version
```

**결과**

- 커밋 `28a8f86`, Python 3.14.4, CPU 16코어, 메모리 7.1GiB(여유 5.9GiB), 스왑 2GiB.
- 처음에는 WSL에서 `docker` 명령을 찾지 못했다.

**막힌 곳과 해결**

- 원인: Docker Desktop의 WSL 통합이 꺼져 있었다.
- 해결: Docker Desktop **Settings → Resources → WSL integration**에서 사용하는 배포판을 켜고 **Apply & restart**를 눌렀다. 이후 `docker version && docker compose version`이 정상으로 출력됐다(Engine 29.10.1, Compose v5.8.1).

**의미**

- 11월 실습 때와 같은 커밋과 Python 환경이 그대로 남아 있다.
- 16코어이므로 단계 1에서 llama.cpp 스레드 수를 `-t 16`으로 정했다.
- Docker는 WSL 안의 별도 엔진이 아니라 **Docker Desktop의 WSL 통합**으로 쓴다.

### 0-2. 오프라인 스모크 테스트

**한 일**

```bash
python scripts/smoke_test.py --offline
```

**결과**

| 검사 항목 | 결과 |
|---|---|
| 서비스 기동 | 8개 서비스(grid, sh, gd, gz, nm, lab, gateway, controller) 모두 ok |
| 요청 처리 | 233/233 처리, 실패 0, TTFT P50 0.084s, 시설 에너지 0.2938kWh |
| 컨트롤러·에너지 지표 | 컨트롤러 결정 적용, 에너지 지표 ok |
| 수요 반응 이벤트 | site nm에 5.92kW 한도 → 가동 서버 1대로 감소, 1.54kW |
| 센서 고장 | lab 전력계 고장 시나리오 ok |
| 사이트 고장 | sh 중단 시나리오 ok |

마지막 줄은 `Smoke test passed`였다.

**의미**

- 11월 결과(233/233, TTFT P50 0.082s)와 같은 수준으로 플랫폼이 정상 동작한다. 이후 단계에서 문제가 생기면 플랫폼 자체가 아니라 새로 추가한 구성(llama.cpp, 워커 설정) 쪽을 먼저 보면 된다.

### 0-3. 전력 센서 확인

**한 일**

```bash
cpc sensors --list
cpc sensors --types rapl
```

**결과**

- `cpc sensors --list`: `nvml`, `rapl`, `ipmi`, `command` 네 종류가 나왔다.
- `cpc sensors --types rapl`: 초기화에 실패했다.
  ```text
  rapl: no package / dram / psys domain under /sys/class/powercap
  ```

**의미**

- WSL2에는 CPU 전력 센서(RAPL)가 없다는 것을 직접 확인했다.
- 따라서 [계획서](plan.md) 5절의 방침대로, WSL2에서는 워커에 `command` 센서 기반 **가짜 전력계(고정값)**를 붙여 진행하기로 확정했다. 이 경우 전력값은 결과로 쓰지 않는다.

## 단계 1. llama.cpp CPU 단독 추론

### 1-1. 모델 내려받기

**한 일**

계획서대로 `/data/models`를 만들려고 했다.

```bash
mkdir -p /data/models
```

**막힌 곳과 해결**

- `mkdir: Permission denied`가 났다. `/data`가 루트 소유라 일반 사용자로는 만들 수 없다.
- 모델 위치를 홈 디렉터리의 `~/models`로 바꿨다.

```bash
M=https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main
mkdir -p ~/models && curl -L -o ~/models/qwen2.5-0.5b-instruct-q4_k_m.gguf \
  $M/qwen2.5-0.5b-instruct-q4_k_m.gguf
```

**결과**

- 468.6MB 다운로드 성공(약 19분).

**의미**

- 이후 모든 명령에서 모델 경로는 `$HOME/models`를 쓴다. 계획서의 사전 준비 표와 단계 1·3 명령도 이 경로로 고쳤다.

### 1-2. llama.cpp 이미지 받기

**한 일**

`docker run ... ghcr.io/ggml-org/llama.cpp:server`로 바로 실행했다.

**막힌 곳과 해결**

- 이미지를 받는 단계에서 `error from registry: denied`가 났다.
- `docker logout ghcr.io`로 ghcr.io 로그인 정보를 지운 뒤 `docker pull ghcr.io/ggml-org/llama.cpp:server`를 다시 하니 받아졌다.
- 예전에 저장된 ghcr.io 로그인 정보가 원인으로 보이지만, 원인을 확정하지는 못했다.

**결과**

- 이미지 digest: `sha256:a43fd2e2f8bb0caf7cf5ba80cbd017e4ba350ee72cfa91dcde8777b6950b444b`

**의미**

- 공개 이미지는 로그인 없이 받을 수 있다. 같은 오류가 다시 나면 먼저 `docker logout ghcr.io`를 해 본다.

### 1-3. llama.cpp 서버 실행

**한 일**

```bash
docker run -d --name cpc-llm-test -p 127.0.0.1:8000:8080 -v $HOME/models:/models:ro \
  ghcr.io/ggml-org/llama.cpp:server \
  -m /models/qwen2.5-0.5b-instruct-q4_k_m.gguf --alias cpc --host 0.0.0.0 --port 8080 \
  -c 65536 --parallel 4 -t 16
```

**결과**

컨테이너 로그에서 다음을 확인했다.

| 로그 항목 | 값 | 의미 |
|---|---|---|
| `n_threads` | 16 | `-t 16`이 적용됨 |
| `n_slots` | 4 | 동시 요청 슬롯 4개(`--parallel 4`) |
| `n_ctx_slot` | 16384 | 전체 컨텍스트 65536이 슬롯 4개에 똑같이 나뉨 |
| `model loaded` | | 모델 적재 완료 |
| `listening on http://0.0.0.0:8080` | | 컨테이너 안에서 8080으로 대기 |

함께 나온 경고와 판단:

| 경고 | 판단 |
|---|---|
| `LLAMA_ARG_HOST`/`LLAMA_ARG_PORT` 환경 변수를 명령 인자가 덮어씀 | 의도한 동작이라 문제없음 |
| API 키 없음, CORS 전체 허용 | 호스트의 `127.0.0.1:8000`에만 노출했으므로 문제없음 |
| 모델에 control-looking token이 있다는 경고 | 모델 토크나이저 관련 경고로, 응답에는 영향이 없었음 |

**의미**

- `n_ctx_slot` 16384로 슬롯 하나가 담을 수 있는 길이를 확인했다. 워커 시나리오의 `max_inflight`는 슬롯 수와 같은 4로 맞추면 된다.

### 1-4. 상태 확인과 추론 요청

**한 일**

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
```

**결과**

- `/health`: `{"status":"ok"}`
- 채팅 응답:

| 항목 | 값 |
|---|---|
| 응답 내용 | "Hello! It's nice to meet you. How may I assist you today?" |
| `finish_reason` | `stop` (최대 길이 32에 닿기 전에 스스로 끝냄) |
| 토큰 수 | 프롬프트 30, 생성 17, 합계 47 |
| 프롬프트 처리 | 80.751ms, 초당 371.5토큰 |
| 생성 | 362.375ms, 초당 44.15토큰 (토큰당 22.65ms) |

**의미**

- 이 노트북의 CPU만으로 0.5B q4 모델이 정상적으로 답한다. 짧은 요청은 0.5초 안에 끝난다.
- 모델 이름 `cpc`(`--alias cpc`)로 OpenAI 호환 요청이 통한다. 단계 4에서 게이트웨이를 거칠 때도 같은 이름을 쓴다.
- 토큰당 약 23ms라는 값은 나중에 서버 유형 `cpu-llm`의 표를 정할 때 참고할 수 있다(이번 실험에서는 임시 값을 쓴다).

### 1-5. 기록 저장과 정리

**한 일**

- 요청을 한 번 더 보내 응답을 파일로 저장했다.
- 컨테이너 로그를 저장했다.
- `docker rm -f cpc-llm-test`로 컨테이너를 지웠다.

**결과**

| 파일 (노트북 로컬) | 크기 | 내용 |
|---|---|---|
| `~/notes/exp1/standalone-response.json` | 735바이트 | 채팅 응답 JSON |
| `~/notes/exp1/llm-standalone.log` | 3076바이트 | llama.cpp 컨테이너 로그 |

이 두 파일은 노트북에만 있고 저장소에는 올리지 않았다. 응답의 주요 값은 1-4에 옮겨 적었다.

## 단계 0·1에서 정해진 것

| 항목 | 결정 |
|---|---|
| Docker | Docker Desktop의 WSL 통합으로 사용 |
| 전력 측정 | WSL2에 RAPL이 없으므로 가짜 전력계(`command` 센서) 사용, 전력값은 결과로 쓰지 않음 |
| 모델 경로 | `$HOME/models` (`/data/models`는 권한 문제로 사용하지 않음) |
| llama.cpp 설정 | `-t 16`, `--parallel 4`, `-c 65536` (슬롯당 16384) |
| ghcr.io 이미지 | 받을 때 거부되면 `docker logout ghcr.io` 후 다시 받기 |

## 단계 2 이후

아직 하지 않음.
