# 실험 1 실행 기록: 단계 0~4

[계획서](plan.md)의 단계를 순서대로 직접 실행한 기록이다. 각 작업은 **무엇을 했나 → 결과 → 의미 → 막힌 곳과 해결** 순서로 적었다.

## 진행 현황

| 단계 | 내용 | 상태 |
|---|---|---|
| 단계 0 | 환경 점검 | 완료 (2026-12-10) |
| 단계 1 | llama.cpp CPU 단독 추론 | 완료 (2026-12-10) |
| 단계 2 | 마스터 기동 | 완료 (2026-12-11) |
| 단계 3 | 워커 기동과 마스터 연결 | 완료 (2026-12-11) |
| 단계 4 | 게이트웨이로 첫 요청 | 완료 (2026-12-11) |
| 단계 5 이후 | 기록 수집, 배치 점검 | 아직 하지 않음 |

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

## 단계 2. 마스터 기동

작업 위치: `~/cpc-platform/deploy/cloud/control-stack/`

### 2-1. 데이터셋 만들기

**한 일**

```bash
cd ~/cpc-platform
python examples/datasets/azure_llm.py --variant 2024-conv --zero-output fail
python examples/datasets/cn_grid/convert.py --start 2026-01-01 --end 2027-01-01
```

계획서에는 `2023-conv`로 적혀 있었지만, 실제로는 `2024-conv`를 썼다.

**결과**

| 데이터셋 | 내용 |
|---|---|
| `azure-llm-2024-conv` | 요청 기록 27,303,999건 (원본 약 1.1GB 다운로드) |
| `cn-grid-2026` | 2026년 전력망 데이터, 4개 성 9600행 |

둘 다 `~/.cache/cpc/datasets`에 저장됐다.

**의미**

- 워크로드(사용자 요청이 언제 얼마나 오는가)와 전력망 신호(시간대별 전기 상태)가 준비됐다. 마스터는 이 두 데이터를 읽어 시나리오를 돌린다.
- 컨테이너가 이 데이터를 찾을 수 있도록 `.env`에 `CPC_DATA_DIR=$HOME/.cache/cpc/datasets`를 **절대 경로**로 넣었다.

### 2-2. 설정 파일 고치기

**한 일**

| 파일 | 고친 내용 |
|---|---|
| `.env` | `CPC_ADMIN_TOKEN`, `GRAFANA_PASSWORD`, `CPC_IMAGE=ghcr.io/x1ngchui/cpc-platform:0.4.2`, `CPC_DATA_DIR` |
| `scenario.yaml` | 실제 서버 사이트를 CPU 사이트 `cpu1` 하나로 바꿈 |
| `endpoints.yaml` | 사이트 이름을 시나리오와 같은 `cpu1`로, 주소는 WSL IP `172.23.204.175`로 작성 |
| `prometheus.yml` | `cpc-site` 수집 대상을 `172.23.204.175:9100` 하나로 바꾸고, node 관련 항목은 지움 |

`endpoints.yaml`에 적은 주소:

| 서비스 | 주소 |
|---|---|
| grid | `172.23.204.175:9000` |
| gateway | `172.23.204.175:8080` |
| controller | `172.23.204.175:9300` |
| 사이트 `cpu1` (워커) | `172.23.204.175:9100` |

**의미**

- 마스터와 워커가 같은 노트북에 있지만, 컨테이너끼리는 `localhost`가 아니라 WSL IP로 서로를 찾는다.
- 토큰과 비밀번호 값은 이 문서에 적지 않는다.

### 2-3. 기동

**한 일**

```bash
docker compose up -d
docker compose ps
```

**결과**

- 마스터 컨테이너 5개(gateway, grid, controller, prometheus, grafana)가 모두 `Up`.
- `/health`로 요청하면 `Not Found`가 나왔다. 이 경로가 없을 뿐 서버가 응답한 것이므로 정상이다(계획서의 확인 경로는 `/healthz`, `/readyz`).
- 워커가 아직 없을 때 controller 로그에 `upstream site:cpu1` `ConnectError`, `no_site_available` 경고가 나왔다. 워커를 아직 띄우지 않았으니 예상한 상태다.

**의미**

- 마스터 쪽(요청 받는 곳, 전력망 신호, 판단하는 곳, 지표 수집과 화면)이 모두 준비됐다. 이제 일할 워커만 붙이면 된다.

### 막힌 곳과 해결

| 문제 | 원인 | 해결 |
|---|---|---|
| 이미지 받기가 오래 걸림 | `cpc-platform:0.4.2` 이미지가 큼 | 약 16분 기다림. 예전에 났던 `denied`는 단계 1과 같이 `docker logout ghcr.io`로 해결 |
| 포트 충돌 | Windows가 9090, 3000 포트를 이미 쓰고 있음 | `docker-compose.yml` 53행을 `127.0.0.1:9091:9090`, 64행을 `127.0.0.1:3001:3000`으로 바꿔 외부 포트만 변경(로컬 파일만 수정) |
| gateway가 계속 재시작 | 처음에 `endpoints.yaml` 사이트 이름을 `sh`로 잘못 적음(안내 실수). 로그: `sites [sh] differ from the scenario [cpu1]` | 시나리오와 같은 `cpu1`로 고침 |

**배운 점**

- `sed -i`는 파일을 고치는 게 아니라 **새 파일을 만들어 바꿔치기**한다. 그러면 컨테이너에 연결(bind mount)된 파일은 예전 파일을 계속 보게 된다. 그래서 `docker compose restart`로는 바뀐 내용이 반영되지 않고, `docker compose down` 후 `docker compose up -d`를 해야 한다.
- 사이트 이름은 `scenario.yaml`, `endpoints.yaml`, 워커 `.env`의 `SITE_ID`에서 모두 같아야 한다.
- 이후 Prometheus는 `127.0.0.1:9091`, Grafana는 `127.0.0.1:3001`로 연다.

## 단계 3. 워커 기동과 마스터 연결

작업 위치: `~/cpc-platform/deploy/cloud/site-stack/`

### 3-1. WSL2용 compose 파일 만들기

**한 일**

- 원래 파일 `docker-compose.cpu.yml`은 `/dev/ipmi0`(IPMI 전력 센서)와 `/sys/devices/virtual/powercap`(RAPL)을 컨테이너에 연결한다. WSL2에는 둘 다 없어서 그대로는 띄울 수 없다.
- 시나리오가 가짜 전력계(`fake-meter`, 항상 `echo 120`, 즉 120W 고정)를 쓰므로 이 두 줄은 필요 없다. 두 줄만 뺀 사본 `docker-compose.wsl.yml`을 만들었다. 원본은 그대로 두고, 사본은 노트북에만 있다.

**의미**

- 단계 0-3에서 확인한 "WSL2에는 RAPL이 없다"가 여기서 실제로 걸렸다. 가짜 전력계 방침 덕분에 장치 연결만 빼면 된다. 전력값은 고정값이라 결과로 쓰지 않는다.

### 3-2. `.env` 작성과 기동

**한 일**

| 변수 | 값 |
|---|---|
| `SITE_ID` | `cpu1` |
| `CONTROL_URL` | `http://172.23.204.175:9000` |
| `CPC_IMAGE` | `ghcr.io/x1ngchui/cpc-platform:0.4.2` |
| `MODEL_DIR` | `~/models` |
| `MODEL_FILE` | `qwen2.5-0.5b-instruct-q4_k_m.gguf` (491MB, 단계 1과 같은 파일) |
| `THREADS` | `8` |
| `CPC_ADMIN_TOKEN` | 마스터 `.env`와 같은 값 (값은 적지 않음) |

```bash
docker compose -f docker-compose.wsl.yml up -d
docker compose -f docker-compose.wsl.yml logs -f site-agent
```

**결과**

- `site-agent` 컨테이너 `Up`.
- 로그: `site cpu1 power sensors: [fake-meter]` (가짜 전력계가 잡힘)
- 01:11:55에 controller 로그: `upstream site:cpu1 recovered` (마스터가 워커를 찾음)
- 추론 컨테이너 `cpc-llm-0`가 `healthy`.

**의미**

- 단계 2에서 보였던 `ConnectError`가 `recovered`로 바뀌었다. 마스터와 워커가 처음으로 연결됐다는 뜻이다.
- 워커는 사이트 에이전트(마스터와 통신하는 쪽)와 llama.cpp 컨테이너(실제로 추론하는 쪽) 두 부분으로 되어 있다.

### 막힌 곳과 해결

| 문제 | 해결 |
|---|---|
| 원본 compose가 IPMI·RAPL 장치를 요구 | 두 줄을 뺀 `docker-compose.wsl.yml` 사본 사용 |
| 컴퓨터를 껐다 켠 뒤 `docker` 명령이 `npipe` … `dockerDesktopLinuxEngine` 오류 | Docker Desktop을 먼저 실행 |

**배운 점**

- 컴퓨터를 다시 켜면 **Docker Desktop부터 켠다**.
- WSL IP가 그대로(`172.23.204.175`)라면 설정 파일은 고칠 필요가 없다. IP가 바뀌면 `endpoints.yaml`, `prometheus.yml`, 워커 `.env`의 주소를 바꾸고 `down` 후 `up -d`를 한다.

## 단계 4. 게이트웨이로 첫 요청

**한 일**

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 40,
       "messages": [{"role": "user", "content": "Introduce yourself in one sentence."}]}'
```

- 0.5B 모델은 한국어 답이 부정확해서 영어로 물었다.

**결과**

| 항목 | 값 |
|---|---|
| 응답 | 정상 응답 |
| `finish_reason` | `length` (최대 길이 40에 닿아서 끊김) |
| 생성 속도 | 초당 약 88토큰 |
| 프롬프트 처리 | 초당 약 383토큰 |

요청 경로: 게이트웨이(`8080`) → 사이트 에이전트(`cpu1`) → 추론 컨테이너 `cpc-llm-0`.

**의미**

- 사용자는 마스터의 게이트웨이에만 요청하고, 실제 추론은 워커가 했다. 실험 1의 핵심인 "마스터/워커 통신 + CPU 추론"이 한 번 끝까지 통했다.
- `finish_reason`이 `length`인 것은 오류가 아니라 `max_tokens`를 작게 줘서다.
- 생성 속도가 단계 1(약 44토큰/초)보다 빠르게 나왔다. 질문, 출력 길이, 스레드 수(16 → 8)가 달라 직접 비교할 수는 없다. 요청 1건이라 차이의 원인은 아직 모른다.
- 계획서의 응답 헤더(`x-cpc-site` 등) 확인과 스트리밍 요청은 이번에 하지 않았다.

## 단계 2~4에서 정해진 것

| 항목 | 결정 |
|---|---|
| 사이트 이름 | `cpu1` (시나리오, endpoints, 워커 `SITE_ID` 모두 같게) |
| 주소 | WSL IP `172.23.204.175` |
| 포트 | Prometheus 외부 9091, Grafana 외부 3001 (Windows 점유 때문) |
| 워커 compose | `docker-compose.wsl.yml` (IPMI·RAPL 장치 연결 뺀 로컬 사본) |
| 설정 반영 | 마운트된 파일을 고친 뒤에는 `restart` 말고 `down` → `up -d` |
| 데이터셋 | `azure-llm-2024-conv`, `cn-grid-2026` (`~/.cache/cpc/datasets`) |

## 단계 5 이후

아직 하지 않음.
