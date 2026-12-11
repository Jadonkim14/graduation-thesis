# 실험 1 실행 기록: 단계 0\~6

[中文](notes-zh.md)

## 요약

- 목적: 마스터(요청 받기·판단)와 워커(CPU 추론)가 통신하며 실제 요청을 처리하는지 확인한다.
- 한 일: 노트북 한 대(WSL2, 16코어, 메모리 7.1GiB)에 마스터 5개와 워커 2개 컨테이너를 띄웠다. 모델은 Qwen2.5 0.5B(q4)다. 실제 요청 기록(azure-llm-2024-conv)을 요청률을 줄여 100초씩 재생했다.
- 진행 방식: AI가 단계별로 명령어를 쓰고 설명하면, 직접 내용을 이해한 뒤 실행하고 다음 단계로 넘어갔다. AI는 명령어 작성, 설명, 결과 해석, 문서 정리를 도왔다.
- 현재까지 이해한 부분: 마스터와 워커가 어떻게 연결되어 요청이 처리되고 기록되는지, 전체 흐름을 대략적으로 이해했다.
- 확인된 것: 게이트웨이로 보낸 요청을 워커 cpu1-llm0가 처리했다(응답 헤더로 확인). 실제 요청 기록을 재생해 요청별 결과까지 남는 흐름이 끝까지 돌았다.
- 핵심 결과: 서버가 한가하고 노트북에 충전기가 연결되어 있을 때 요청률 0.002는 SLO(TTFT 2초) 100%(2회), 0.006은 90%, 0.004는 38%, 0.01은 51%였다.
- 앞 실행의 밀린 요청이 남은 채로 돌리면 결과가 크게 나빠졌다. 그래서 실행마다 서버가 한가해질 때까지 기다렸다.
- 가설: 배터리 전원에서는 같은 부하에서도 SLO가 20%로 떨어졌다(1회뿐). 못 지킨 요청은 주로 입력이 긴 요청(최대 7835토큰)이고, 긴 요청이 뒤따르는 요청까지 느리게 만든다고 보고 있다.
- 한계: 전력은 120W 고정 가짜 전력계라 에너지·비용·탄소 값은 의미가 없다. 노트북 한 대라 모의 사이트가 필요한 배치 점검(스모크 테스트)은 끝까지 실행하지 못했다.
- 미확인: 사이트가 요청을 거부하는 기준, 게이트웨이 누적 오류 273건의 시점과 원인.
- 다음: 실험 2에서 NVIDIA GPU 서버로 GPU 추론과 라우팅·스케일링을 검증한다.

[계획서](plan.md)의 단계를 순서대로 직접 실행한 기록이다. 각 작업은 무엇을 했나 → 결과 → 의미 → 막힌 곳과 해결 순서로 적었다.

## 진행 현황

| 단계 | 내용 | 상태 |
|---|---|---|
| 단계 0 | 환경 점검 | 완료 (2026-12-10) |
| 단계 1 | llama.cpp CPU 단독 추론 | 완료 (2026-12-10) |
| 단계 2 | 마스터 기동 | 완료 (2026-12-11) |
| 단계 3 | 워커 기동과 마스터 연결 | 완료 (2026-12-11) |
| 단계 4 | 게이트웨이로 첫 요청 | 완료 (2026-12-11) |
| 단계 5 | cpc live로 워크로드 재생과 해석 | 완료 (2026-12-11) |
| 단계 6 | 배치 점검과 기록 수집 | 완료 (2026-12-11). 스모크 테스트는 실험 환경(노트북 한 대)상 끝까지 실행하지 못함 |

## 실행 환경 (2026-12-10)

| 항목 | 값 |
|---|---|
| 실행 위치 | 노트북 WSL2 |
| Python | 3.14.4 |
| CPU | 16코어 (`nproc`) |
| 메모리 | 7.1GiB (여유 5.9GiB), 스왑 2GiB (`free -h`) |
| cpc-platform | 커밋 28a8f86 |
| Docker | Docker Engine 29.10.1 (Docker Desktop 4.102.0), Compose v5.8.1 |
| llama.cpp 이미지 | `ghcr.io/ggml-org/llama.cpp:server`, digest `sha256:a43fd2e2f8bb0caf7cf5ba80cbd017e4ba350ee72cfa91dcde8777b6950b444b` |
| 모델 | `qwen2.5-0.5b-instruct-q4_k_m.gguf` (468.6MB), `~/models`에 저장 |

## 단계 0. 환경 점검

### 0-1. 코드·Python·하드웨어·Docker 확인

#### 한 일

```bash
cd ~/cpc-platform && git rev-parse --short HEAD
. .venv/bin/activate
python3 --version
nproc && free -h
docker version && docker compose version
```

#### 결과

- 커밋 28a8f86, Python 3.14.4, CPU 16코어, 메모리 7.1GiB(여유 5.9GiB), 스왑 2GiB.
- 처음에는 WSL에서 docker 명령을 찾지 못했다.

#### 막힌 곳과 해결

- 원인: Docker Desktop의 WSL 통합이 꺼져 있었다.
- 해결: Docker Desktop Settings → Resources → WSL integration에서 사용하는 배포판을 켜고 Apply & restart를 눌렀다. 이후 `docker version && docker compose version`이 정상으로 출력됐다(Engine 29.10.1, Compose v5.8.1).

#### 의미

- 11월 실습 때와 같은 커밋과 Python 환경이 그대로 남아 있다.
- 16코어이므로 단계 1에서 llama.cpp 스레드 수를 `-t 16`으로 정했다.
- Docker는 WSL 안의 별도 엔진이 아니라 Docker Desktop의 WSL 통합으로 쓴다.

### 0-2. 오프라인 스모크 테스트

#### 한 일

```bash
python scripts/smoke_test.py --offline
```

#### 결과

| 검사 항목 | 결과 |
|---|---|
| 서비스 기동 | 8개 서비스(grid, sh, gd, gz, nm, lab, gateway, controller) 모두 ok |
| 요청 처리 | 233/233 처리, 실패 0, TTFT P50 0.084s, 시설 에너지 0.2938kWh |
| 컨트롤러·에너지 지표 | 컨트롤러 결정 적용, 에너지 지표 ok |
| 수요 반응 이벤트 | site nm에 5.92kW 한도 → 가동 서버 1대로 감소, 1.54kW |
| 센서 고장 | lab 전력계 고장 시나리오 ok |
| 사이트 고장 | sh 중단 시나리오 ok |

마지막 줄은 "Smoke test passed"였다.

#### 의미

- 11월 결과(233/233, TTFT P50 0.082s)와 같은 수준으로 플랫폼이 정상 동작한다. 이후 단계에서 문제가 생기면 플랫폼 자체가 아니라 새로 추가한 구성(llama.cpp, 워커 설정) 쪽을 먼저 보면 된다.

### 0-3. 전력 센서 확인

#### 한 일

```bash
cpc sensors --list
cpc sensors --types rapl
```

#### 결과

- `cpc sensors --list`: nvml, rapl, ipmi, command 네 종류가 나왔다.
- `cpc sensors --types rapl`: 초기화에 실패했다.
  ```text
  rapl: no package / dram / psys domain under /sys/class/powercap
  ```

#### 의미

- WSL2에는 CPU 전력 센서(RAPL)가 없다는 것을 직접 확인했다.
- 따라서 [계획서](plan.md) 5절의 방침대로, WSL2에서는 워커에 command 센서 기반 가짜 전력계(고정값)를 붙여 진행하기로 확정했다. 이 경우 전력값은 결과로 쓰지 않는다.

## 단계 1. llama.cpp CPU 단독 추론

### 1-1. 모델 내려받기

#### 한 일

계획서대로 `/data/models`를 만들려고 했다.

```bash
mkdir -p /data/models
```

#### 막힌 곳과 해결

- `mkdir: Permission denied`가 났다. `/data`가 루트 소유라 일반 사용자로는 만들 수 없다.
- 모델 위치를 홈 디렉터리의 `~/models`로 바꿨다.

```bash
M=https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main
mkdir -p ~/models && curl -L -o ~/models/qwen2.5-0.5b-instruct-q4_k_m.gguf \
  $M/qwen2.5-0.5b-instruct-q4_k_m.gguf
```

#### 결과

- 468.6MB 다운로드 성공(약 19분).

#### 의미

- 이후 모든 명령에서 모델 경로는 `$HOME/models`를 쓴다. 계획서의 사전 준비 표와 단계 1·3 명령도 이 경로로 고쳤다.

### 1-2. llama.cpp 이미지 받기

#### 한 일

`docker run ... ghcr.io/ggml-org/llama.cpp:server`로 바로 실행했다.

#### 막힌 곳과 해결

- 이미지를 받는 단계에서 `error from registry: denied`가 났다.
- `docker logout ghcr.io`로 ghcr.io 로그인 정보를 지운 뒤 `docker pull ghcr.io/ggml-org/llama.cpp:server`를 다시 하니 받아졌다.
- 예전에 저장된 ghcr.io 로그인 정보가 원인으로 보이지만, 원인을 확정하지는 못했다.

#### 결과

- 이미지 digest: `sha256:a43fd2e2f8bb0caf7cf5ba80cbd017e4ba350ee72cfa91dcde8777b6950b444b`

#### 의미

- 공개 이미지는 로그인 없이 받을 수 있다. 같은 오류가 다시 나면 먼저 `docker logout ghcr.io`를 해 본다.

### 1-3. llama.cpp 서버 실행

#### 한 일

```bash
docker run -d --name cpc-llm-test -p 127.0.0.1:8000:8080 -v $HOME/models:/models:ro \
  ghcr.io/ggml-org/llama.cpp:server \
  -m /models/qwen2.5-0.5b-instruct-q4_k_m.gguf --alias cpc --host 0.0.0.0 --port 8080 \
  -c 65536 --parallel 4 -t 16
```

#### 결과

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
| API 키 없음, CORS 전체 허용 | 호스트의 127.0.0.1:8000에만 노출했으므로 문제없음 |
| 모델에 control-looking token이 있다는 경고 | 모델 토크나이저 관련 경고로, 응답에는 영향이 없었음 |

#### 의미

- `n_ctx_slot` 16384로 슬롯 하나가 담을 수 있는 길이를 확인했다. 워커 시나리오의 `max_inflight`는 슬롯 수와 같은 4로 맞추면 된다.

### 1-4. 상태 확인과 추론 요청

#### 한 일

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
```

#### 결과

- `/health`: `{"status":"ok"}`
- 채팅 응답:

| 항목 | 값 |
|---|---|
| 응답 내용 | "Hello! It's nice to meet you. How may I assist you today?" |
| `finish_reason` | stop (최대 길이 32에 닿기 전에 스스로 끝냄) |
| 토큰 수 | 프롬프트 30, 생성 17, 합계 47 |
| 프롬프트 처리 | 80.751ms, 초당 371.5토큰 |
| 생성 | 362.375ms, 초당 44.15토큰 (토큰당 22.65ms) |

#### 의미

- 이 노트북의 CPU만으로 0.5B q4 모델이 정상적으로 답한다. 짧은 요청은 0.5초 안에 끝난다.
- 모델 이름 cpc(`--alias cpc`)로 OpenAI 호환 요청이 통한다. 단계 4에서 게이트웨이를 거칠 때도 같은 이름을 쓴다.
- 토큰당 약 23ms라는 값은 나중에 서버 유형 cpu-llm의 표를 정할 때 참고할 수 있다(이번 실험에서는 임시 값을 쓴다).

### 1-5. 기록 저장과 정리

#### 한 일

- 요청을 한 번 더 보내 응답을 파일로 저장했다.
- 컨테이너 로그를 저장했다.
- `docker rm -f cpc-llm-test`로 컨테이너를 지웠다.

#### 결과

| 파일 (노트북 로컬) | 크기 | 내용 |
|---|---|---|
| `~/notes/exp1/standalone-response.json` | 735바이트 | 채팅 응답 JSON |
| `~/notes/exp1/llm-standalone.log` | 3076바이트 | llama.cpp 컨테이너 로그 |

이 두 파일은 노트북에만 있고 저장소에는 올리지 않았다. 응답의 주요 값은 1-4에 옮겨 적었다.

## 단계 0·1에서 정해진 것

| 항목 | 결정 |
|---|---|
| Docker | Docker Desktop의 WSL 통합으로 사용 |
| 전력 측정 | WSL2에 RAPL이 없으므로 가짜 전력계(command 센서) 사용, 전력값은 결과로 쓰지 않음 |
| 모델 경로 | `$HOME/models` (`/data/models`는 권한 문제로 사용하지 않음) |
| llama.cpp 설정 | `-t 16`, `--parallel 4`, `-c 65536` (슬롯당 16384) |
| ghcr.io 이미지 | 받을 때 거부되면 `docker logout ghcr.io` 후 다시 받기 |

## 단계 2. 마스터 기동

작업 위치: `~/cpc-platform/deploy/cloud/control-stack/`

### 2-1. 데이터셋 만들기

#### 한 일

```bash
cd ~/cpc-platform
python examples/datasets/azure_llm.py --variant 2024-conv --zero-output fail
python examples/datasets/cn_grid/convert.py --start 2026-01-01 --end 2027-01-01
```

계획서에는 2023-conv로 적혀 있었지만, 실제로는 2024-conv를 썼다.

#### 결과

| 데이터셋 | 내용 |
|---|---|
| azure-llm-2024-conv | 요청 기록 27,303,999건 (원본 약 1.1GB 다운로드) |
| cn-grid-2026 | 2026년 전력망 데이터, 4개 성 9600행 |

둘 다 `~/.cache/cpc/datasets`에 저장됐다.

#### 의미

- 워크로드(사용자 요청이 언제 얼마나 오는가)와 전력망 신호(시간대별 전기 상태)가 준비됐다. 마스터는 이 두 데이터를 읽어 시나리오를 돌린다.
- 컨테이너가 이 데이터를 찾을 수 있도록 `.env`에 `CPC_DATA_DIR=$HOME/.cache/cpc/datasets`를 절대 경로로 넣었다.

### 2-2. 설정 파일 고치기

#### 한 일

| 파일 | 고친 내용 |
|---|---|
| `.env` | `CPC_ADMIN_TOKEN`, `GRAFANA_PASSWORD`, `CPC_IMAGE=ghcr.io/x1ngchui/cpc-platform:0.4.2`, `CPC_DATA_DIR` |
| `scenario.yaml` | 실제 서버 사이트를 CPU 사이트 cpu1 하나로 바꿈 |
| `endpoints.yaml` | 사이트 이름을 시나리오와 같은 cpu1로, 주소는 WSL IP 172.23.204.175로 작성 |
| `prometheus.yml` | `cpc-site` 수집 대상을 172.23.204.175:9100 하나로 바꾸고, node 관련 항목은 지움 |

`endpoints.yaml`에 적은 주소:

| 서비스 | 주소 |
|---|---|
| grid | 172.23.204.175:9000 |
| gateway | 172.23.204.175:8080 |
| controller | 172.23.204.175:9300 |
| 사이트 cpu1 (워커) | 172.23.204.175:9100 |

#### 의미

- 마스터와 워커가 같은 노트북에 있지만, 컨테이너끼리는 localhost가 아니라 WSL IP로 서로를 찾는다.
- 토큰과 비밀번호 값은 이 문서에 적지 않는다.

### 2-3. 기동

#### 한 일

```bash
docker compose up -d
docker compose ps
```

#### 결과

- 마스터 컨테이너 5개(gateway, grid, controller, prometheus, grafana)가 모두 Up.
- `/health`로 요청하면 Not Found가 나왔다. 이 경로가 없을 뿐 서버가 응답한 것이므로 정상이다(계획서의 확인 경로는 `/healthz`, `/readyz`).
- 워커가 아직 없을 때 controller 로그에 `upstream site:cpu1` ConnectError, `no_site_available` 경고가 나왔다. 워커를 아직 띄우지 않았으니 예상한 상태다.

#### 의미

- 마스터 쪽(요청 받는 곳, 전력망 신호, 판단하는 곳, 지표 수집과 화면)이 모두 준비됐다. 이제 일할 워커만 붙이면 된다.

### 막힌 곳과 해결

| 문제 | 원인 | 해결 |
|---|---|---|
| 이미지 받기가 오래 걸림 | cpc-platform:0.4.2 이미지가 큼 | 약 16분 기다림. 예전에 났던 denied는 단계 1과 같이 `docker logout ghcr.io`로 해결 |
| 포트 충돌 | Windows가 9090, 3000 포트를 이미 쓰고 있음 | `docker-compose.yml` 53행을 `127.0.0.1:9091:9090`, 64행을 `127.0.0.1:3001:3000`으로 바꿔 외부 포트만 변경(로컬 파일만 수정) |
| gateway가 계속 재시작 | 처음에 `endpoints.yaml` 사이트 이름을 sh로 잘못 적음(안내 실수). 로그: `sites [sh] differ from the scenario [cpu1]` | 시나리오와 같은 cpu1로 고침 |

#### 배운 점

- `sed -i`는 파일을 고치는 게 아니라 **새 파일을 만들어 바꿔치기**한다. 그러면 컨테이너에 연결(bind mount)된 파일은 예전 파일을 계속 보게 된다. 그래서 `docker compose restart`로는 바뀐 내용이 반영되지 않고, `docker compose down` 후 `docker compose up -d`를 해야 한다.
- 사이트 이름은 `scenario.yaml`, `endpoints.yaml`, 워커 `.env`의 `SITE_ID`에서 모두 같아야 한다.
- 이후 Prometheus는 127.0.0.1:9091, Grafana는 127.0.0.1:3001로 연다.

## 단계 3. 워커 기동과 마스터 연결

작업 위치: `~/cpc-platform/deploy/cloud/site-stack/`

### 3-1. WSL2용 compose 파일 만들기

#### 한 일

- 원래 파일 `docker-compose.cpu.yml`은 `/dev/ipmi0`(IPMI 전력 센서)와 `/sys/devices/virtual/powercap`(RAPL)을 컨테이너에 연결한다. WSL2에는 둘 다 없어서 그대로는 띄울 수 없다.
- 시나리오가 가짜 전력계(fake-meter, 항상 `echo 120`, 즉 120W 고정)를 쓰므로 이 두 줄은 필요 없다. 두 줄만 뺀 사본 `docker-compose.wsl.yml`을 만들었다. 원본은 그대로 두고, 사본은 노트북에만 있다.

#### 의미

- 단계 0-3에서 확인한 "WSL2에는 RAPL이 없다"가 여기서 실제로 걸렸다. 가짜 전력계 방침 덕분에 장치 연결만 빼면 된다. 전력값은 고정값이라 결과로 쓰지 않는다.

### 3-2. .env 작성과 기동

#### 한 일

| 변수 | 값 |
|---|---|
| `SITE_ID` | cpu1 |
| `CONTROL_URL` | `http://172.23.204.175:9000` |
| `CPC_IMAGE` | `ghcr.io/x1ngchui/cpc-platform:0.4.2` |
| `MODEL_DIR` | `~/models` |
| `MODEL_FILE` | `qwen2.5-0.5b-instruct-q4_k_m.gguf` (491MB, 단계 1과 같은 파일) |
| `THREADS` | 8 |
| `CPC_ADMIN_TOKEN` | 마스터 `.env`와 같은 값 (값은 적지 않음) |

```bash
docker compose -f docker-compose.wsl.yml up -d
docker compose -f docker-compose.wsl.yml logs -f site-agent
```

#### 결과

- site-agent 컨테이너 Up.
- 로그: `site cpu1 power sensors: [fake-meter]` (가짜 전력계가 잡힘)
- 01:11:55에 controller 로그: `upstream site:cpu1 recovered` (마스터가 워커를 찾음)
- 추론 컨테이너 cpc-llm-0가 healthy.

#### 의미

- 단계 2에서 보였던 ConnectError가 recovered로 바뀌었다. 마스터와 워커가 처음으로 연결됐다는 뜻이다.
- 워커는 사이트 에이전트(마스터와 통신하는 쪽)와 llama.cpp 컨테이너(실제로 추론하는 쪽) 두 부분으로 되어 있다.

### 막힌 곳과 해결

| 문제 | 해결 |
|---|---|
| 원본 compose가 IPMI·RAPL 장치를 요구 | 두 줄을 뺀 `docker-compose.wsl.yml` 사본 사용 |
| 컴퓨터를 껐다 켠 뒤 docker 명령이 npipe … dockerDesktopLinuxEngine 오류 | Docker Desktop을 먼저 실행 |

#### 배운 점

- 컴퓨터를 다시 켜면 **Docker Desktop부터 켠다**.
- WSL IP가 그대로(172.23.204.175)라면 설정 파일은 고칠 필요가 없다. IP가 바뀌면 `endpoints.yaml`, `prometheus.yml`, 워커 `.env`의 주소를 바꾸고 down 후 up -d를 한다.

## 단계 4. 게이트웨이로 첫 요청

#### 한 일

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 40,
       "messages": [{"role": "user", "content": "Introduce yourself in one sentence."}]}'
```

- 0.5B 모델은 한국어 답이 부정확해서 영어로 물었다.

#### 결과

| 항목 | 값 |
|---|---|
| 응답 | 정상 응답 |
| `finish_reason` | length (최대 길이 40에 닿아서 끊김) |
| 생성 속도 | 초당 약 88토큰 |
| 프롬프트 처리 | 초당 약 383토큰 |

요청 경로: 게이트웨이(8080) → 사이트 에이전트(cpu1) → 추론 컨테이너 cpc-llm-0.

#### 의미

- 사용자는 마스터의 게이트웨이에만 요청하고, 실제 추론은 워커가 했다. 실험 1의 핵심인 "마스터/워커 통신 + CPU 추론"이 한 번 끝까지 통했다.
- `finish_reason`이 length인 것은 오류가 아니라 `max_tokens`를 작게 줘서다.
- 생성 속도가 단계 1(약 44토큰/초)보다 빠르게 나왔다. 질문, 출력 길이, 스레드 수(16 → 8)가 달라 직접 비교할 수는 없다. 요청 1건이라 차이의 원인은 아직 모른다.
- 계획서의 응답 헤더 확인과 스트리밍 요청은 처음에는 하지 않았고, 단계 5에 들어가기 전에 추가로 확인했다.

#### 추가 확인 (2026-12-11)

| 항목 | 값 |
|---|---|
| 스트리밍 요청 1건의 TTFT(첫 토큰까지 시간) | 0.06초 |
| `x-cpc-site` | cpu1 |
| `x-cpc-node` | cpu1-llm0 |
| 라우팅 이유 | nearest |

- 요청이 사이트 cpu1의 추론 서버 llm0로 갔다는 것을 헤더로 확인했다. 계획서 완료 기준 3·4번의 증거가 채워졌다.

## 단계 2\~4에서 정해진 것

| 항목 | 결정 |
|---|---|
| 사이트 이름 | cpu1 (시나리오, endpoints, 워커 `SITE_ID` 모두 같게) |
| 주소 | WSL IP 172.23.204.175 |
| 포트 | Prometheus 외부 9091, Grafana 외부 3001 (Windows 점유 때문) |
| 워커 compose | `docker-compose.wsl.yml` (IPMI·RAPL 장치 연결 뺀 로컬 사본) |
| 설정 반영 | 마운트된 파일을 고친 뒤에는 restart 말고 down → up -d |
| 데이터셋 | azure-llm-2024-conv, cn-grid-2026 (`~/.cache/cpc/datasets`) |

## 단계 5. cpc live로 워크로드 재생과 해석

계획서의 단계 5는 기록 수집이었지만, 그 전에 실제 요청 기록(azure-llm-2024-conv)을 마스터·워커에 흘려 보는 실행을 먼저 했다. 기록 수집과 배치 점검은 단계 6으로 미뤘다.

작업 위치: `~/cpc-platform` (가상환경 `.venv` 활성화, `CPC_DATA_DIR=$HOME/.cache/cpc/datasets`)

### 5-1. 실행 전 점검

#### 한 일

```bash
cpc check -s deploy/cloud/control-stack/scenario.yaml --duration-s 120 --rate-scale 0.005
```

#### 결과

| 항목 | 값 |
|---|---|
| 사이트 | cpu1, 서버 1대, 슬롯 4개 |
| 서버 유형 | cpu-llm, 유휴·피크 전력 모두 120W(가짜 전력계 고정값) |
| 워크로드 | 120초 동안 41건 |
| 평균 길이 | 입력 1306.7토큰, 출력 53.8토큰 |
| SLO | TTFT 2초 (`scenario.yaml`에 정해진 값) |

#### 의미

- `--rate-scale`은 원본 요청 기록의 요청률에 곱하는 배율이다. 원본은 요청이 매우 많아서, 노트북 CPU 하나로 감당할 수 있게 크게 줄여 쓴다.
- SLO는 "첫 토큰이 2초 안에 나와야 한다"는 기준이다. 이후 결과의 SLO 비율은 이 기준을 지킨 요청의 비율이다.

### 5-2. cpc live 실행

#### 한 일

```bash
cpc live -s deploy/cloud/control-stack/scenario.yaml \
  -e deploy/cloud/control-stack/endpoints.yaml \
  --duration 100 --duration-s 120 --rate-scale R --out results/NAME
```

R에는 요청률 배율, NAME에는 결과 폴더 이름을 넣는다.

#### 결과

결과 폴더에 다음 파일이 생긴다.

| 파일 | 내용 |
|---|---|
| `summary.json` | 처리 건수, 거부 건수, SLO 비율, TTFT 백분위 등 요약 |
| `requests.parquet` | 요청별 기록(입력·출력 토큰, TTFT, 처리 여부, SLO 충족 여부) |
| `timeseries.csv` | 시간대별 지표 |
| `decisions.jsonl` | 컨트롤러의 결정(켜진 서버 수, 큐 길이, 바쁜 슬롯 수 등) |
| `run.yaml`, `datapackage.yaml` | 실행 설정과 데이터 설명 |

#### 막힌 곳과 해결

| 문제 | 해결 |
|---|---|
| `--duration 150`으로 하니 `covers only 109 s` 오류 | 변환된 워크로드 구간이 109초뿐이라 그보다 길게 돌릴 수 없음. `--duration 100`으로 줄임 |
| `requests.parquet`을 읽을 수 없음 | 가상환경에 pandas 설치(pyarrow는 이미 있었음) |

### 5-3. 실행 결과

모든 실행에서 공통으로 라우팅은 nearest, 용량 조절은 reactive였고, 서버는 항상 1대 켜져 있었으며 게이트웨이 큐는 0이었다. 전력은 가짜 전력계 120W 고정이라 **에너지, 비용, 탄소 값은 의미가 없다.**

| # | 요청률 | 전원 | 도착 | 거부 | SLO 충족 | TTFT P50 | TTFT P99 | 비고 |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.005 | 배터리 | 34 | 0 | 23.53% | 7.57초 | 44.0초 | 첫 실행 |
| 2 | 0.002 | 배터리 | 10 | 0 | 20% | 6.55초 | 29.7초 | |
| 3 | 0.002 | 충전기 연결 | 10 | 0 | 100% | 0.072초 | 0.287초 | 2와 전원 상태만 다름 |
| 4 | 0.02 | 충전기 연결 | 133 | 98 | 0% | 75.6초 | | 35건만 처리 |
| 5a | 0.006 | 충전기 연결 | 40 | 0 | 0% | 29.2초 | | 4 직후 연속 실행 |
| 5b | 0.01 | 충전기 연결 | 67 | 25 | 7.14% | 42.7초 | | 5a 직후 연속 실행 |
| 6 | 0.002 | 충전기 연결 | 10 | 0 | 100% | 0.246초 | 1.186초 | 서버가 한가한 상태에서 다시 실행 |
| 7a | 0.004 | 충전기 연결 | 26 | 0 | 38.46% | 5.27초 | 28.2초 | 매번 한가해질 때까지 기다림 |
| 7b | 0.006 | 충전기 연결 | 40 | 0 | 90% | 0.22초 | 9.26초 | 〃 |
| 7c | 0.01 | 충전기 연결 | 67 | 10 | 50.88% | 1.05초 | 75.2초 | 〃 |

거부는 게이트웨이가 아니라 사이트가 한 것이다. 빈칸은 기록하지 않은 값이다.

#### 실행별로 본 것

- 실행 2(배터리, 0.002): 입력 길이가 315\~7835토큰으로 편차가 컸다. 7835토큰짜리 요청의 TTFT가 30초였고, 같은 시기에 들어온 짧은 요청들도 18\~26초가 걸렸다. `decisions.jsonl`에서 서버는 켜져 있었고 큐는 0, 바쁜 슬롯은 최대 3개였다.
- 실행 4(0.02): llama.cpp 로그를 보면 실행이 끝난 뒤에도 요청들이 20\~95초씩 걸려 계속 처리되고 있었다. 밀린 요청이 남은 것이다.
- 실행 5: 실행 4가 남긴 요청이 다 처리되기 전에 120초 간격으로 이어서 돌렸다. 요청률이 더 낮은데도 결과가 나빠서, 앞 실행의 잔여 부하에 오염된 결과로 판단하고 버렸다.
- 실행 6: 실행 3과 같은 조건에서 다시 SLO 100%가 나왔다. llama.cpp 로그의 요청당 생성 토큰은 3\~39개로 워크로드 기록의 출력 길이와 맞았다. 앞서 로그에서 본 300\~435토큰짜리 생성은 더 높은 요청률에서 기록상 출력이 긴 요청이 섞여 들어온 것으로 보인다.
- 실행 7: 아래처럼 서버가 한가해질 때까지 기다린 뒤 하나씩 돌렸다(`wait_idle`: cpc-llm-0의 CPU 사용률이 5% 미만이 된 뒤 20초 더 기다림). 세 실행 모두 입력 7835\~7891토큰의 같은 긴 요청이 들어 있었다.

| 요청률 | 처리 | SLO 못 지킴 | 처리된 요청 평균 입력 | 느린 요청 평균 입력 | 최대 입력 |
|---|---|---|---|---|---|
| 0.004 | 26 | 16 | 1512 | 1851 | 7835 |
| 0.006 | 40 | 4 | 1594 | 2770 | 7835 |
| 0.01 | 57 | 28 | 1644 | 1854 | 7891 |

- 요청률이 0.004 → 0.006 → 0.01로 올라가도 SLO 충족률은 38% → 90% → 51%로, 부하에 따라 한 방향으로 변하지 않았다.

#### llama.cpp 로그에서 본 속도

| 항목 | 값 |
|---|---|
| 입력 처리 속도 | 초당 250\~464토큰 |
| 여러 슬롯 동시 처리 시 생성 속도 | 초당 4\~28토큰 |

- 단계 1의 초당 44토큰, 단계 4의 초당 88토큰이 각각 배터리와 충전기 연결 중 어느 상태에서 나온 값인지는 기록이 없어 알 수 없다.

### 5-4. 해석

확인된 사실과 가설을 나눠 적는다.

#### 확인된 것

- 마스터의 게이트웨이와 컨트롤러가 실제 요청 기록을 재생하고, 워커의 llama.cpp가 CPU로 처리하고, 결과가 요청별로 남는 흐름이 끝까지 동작했다.
- 이전 실행의 밀린 요청이 남아 있으면 다음 실행의 결과가 크게 나빠진다(실행 5).
- 같은 조건(0.002, 충전기 연결, 서버 한가)에서 두 번 SLO 100%가 나왔다(실행 3, 6).
- 이번 실행들에서 서버는 1대만 켜져 있었고 게이트웨이 큐는 0이었다. 즉 느린 요청은 게이트웨이에서 줄을 서서 생긴 것이 아니다.

#### 가설 (확정 아님)

- 가설 1: 노트북이 배터리 전원일 때 CPU 속도가 크게 떨어져 TTFT가 길어진다. 같은 부하에서 배터리일 때 SLO 20%, 충전기가 연결되어 있을 때 100%였다. 다만 배터리 1회, 충전기 연결 2회뿐이라 더 반복해야 한다.
- 가설 2: 100초 동안 요청이 수십 건뿐이고 입력 길이 편차가 커서(315\~7835토큰), 긴 입력 요청 하나가 처리되는 동안 뒤따르는 요청들이 함께 느려진다. 실행 2와 실행 7의 "느린 요청 평균 입력이 전체 평균보다 큼"이 이를 뒷받침하지만, 원인을 직접 확인하지는 않았다.
- 가설 3: `--rate-scale`을 바꾸면 요청 수만 늘어나는 게 아니라 뽑히는 요청 자체가 달라진다. 그래서 어떤 긴 요청이 언제 들어오는지가 바뀌고, 부하와 SLO의 관계가 한 방향으로 나오지 않는다.

#### 처음에 세웠다가 맞지 않은 설명

- "모델이 출력을 제한 없이 길게 생성해서 느리다": 실행 6에서 요청당 생성 토큰이 3\~39개로 기록의 출력 길이와 맞았으므로 이 설명은 맞지 않는다.
- "전체가 포화돼서 줄을 선다": 게이트웨이 큐는 항상 0이었고, 실행 2에서도 바쁜 슬롯은 최대 3개(전체 4개)였다. 낮은 요청률에서의 느린 응답은 이 설명으로 맞지 않는다. 다만 높은 요청률(실행 4)에서 사이트가 요청을 거부한 것은 처리 능력을 넘었다는 뜻이다.

### 5-5. 다음 실험을 위한 정리

- 실행마다 서버가 한가해질 때까지 기다린 뒤 시작한다(`wait_idle` 방식).
- 노트북은 충전기를 연결한 상태로 실행하고, 전원 상태를 기록에 남긴다.
- 실험 2에서 정책을 비교할 때는 매번 서버를 비우고, 같은 요청 집합에 정책만 바꿔서 돌린다.

## 단계 6. 배치 점검과 기록 수집

계획서에서는 단계 5가 기록 수집, 단계 6이 배치 점검이지만, notes.md의 단계 5는 cpc live 실행으로 이미 썼기 때문에 이 둘을 단계 6 하나로 묶었다.

### 6-1. 배치 점검 (스모크 테스트 --external)

#### 한 일

실행 직전에 `docker stats`로 추론 컨테이너가 한가한지 봤다. cpc-llm-0의 CPU 사용률은 0.49%, 메모리는 3.9GiB/7.1GiB였다.

```bash
cd ~/cpc-platform/deploy/cloud/control-stack
. ../../../.venv/bin/activate
python3 ../../../scripts/smoke_test.py --external -e endpoints.yaml -s scenario.yaml
```

#### 결과

- 검사 1(준비 상태)은 통과했다. grid 9000, gateway 8080, controller 9300, cpu1 9100 모두 ok.
- 그다음 `main()`에서 `basic_checks`를 부르는 곳(298행 부근)에서 멈췄다.

```text
[s.id for s in scn.sites if not s.real][-1]
IndexError: list index out of range
```

배치 점검은 끝까지 실행하지 못했다. 스크립트는 고치지 않았다.

#### 원인 확인

공개 저장소 x1ngchui/cpc-platform v0.4.2의 `scripts/smoke_test.py`를 읽었다. 노트북의 `~/cpc-platform`도 `git describe --tags`가 v0.4.2이고, 인자 정의(`add_argument`) 6개가 같다는 것을 확인했다.

- 인자는 `-s`, `-e`, `--external`, `--duration`(기본 30), `--rate-scale`, `--offline` 뿐이고, 사이트가 하나뿐인 구성을 위한 옵션은 없다.
- `--external`은 시나리오에 모의(real이 아닌) 사이트가 최소 하나 있다고 가정한다. 위 코드는 모의 사이트 목록의 마지막 것을 고르는데, 우리 시나리오에는 실제 사이트 cpu1(backend openai) 하나뿐이라 목록이 비어서 실패했다.
- 코드를 읽은 바로는(실행해 본 것은 아님) 검사 1(준비 상태), 2(cpc live로 모든 요청 처리), 3(컨트롤러 결정 적용), 4 중 grid 가격·탄소 지표는 모의 사이트와 관계가 없다. 사이트 전력 지표 검사(4)와 검사 5(수요 반응 이벤트 뒤 전력 한도 준수)만 모의 사이트가 필요하다.
- 문서에는 노트북 한 대(단일 노드) 구성 안내가 없다. 가이드 7.6은 GPU 서버 2\~3대와 제어 노드를 권장한다.

#### 의미

스크립트를 고치지 않고 갈 수 있는 길은 두 가지다.

| 방법 | 내용 | 판단 |
|---|---|---|
| (a) | 시나리오에 모의 사이트를 추가하고 마스터에서 그 에이전트를 띄움 | 지금 잘 돌아가는 구성을 흔들게 되므로 하지 않음 |
| (b) | 단계 5에서 한 cpc live로 검사 2\~3에 해당하는 것을 이미 확인했다고 정리 | 이번에는 이렇게 정리 |

검사 1은 실제로 통과했고, 검사 2\~3에 해당하는 내용(게이트웨이로 들어온 요청을 워커가 처리, 컨트롤러 결정 기록)은 단계 5의 결과 파일에 남아 있다. 사이트 전력 검사와 수요 반응 검사는 이번에 확인하지 못했다. 다만 이 둘은 전력값에 기대는 검사인데, 우리 전력계는 120W 고정이라 돌렸더라도 의미가 작다.

### 6-2. 기록 수집

#### 한 일

`~/notes/exp1/step6`에 저장했다. 컨테이너 로그는 `docker logs --tail 200`, 상태는 워커 9100과 게이트웨이 8080의 `/state`로 받았다.

#### 결과

| 파일 (노트북 로컬) | 크기 | 받은 곳 |
|---|---|---|
| `llm0.log` | 23,589바이트 | 추론 컨테이너 cpc-llm-0 로그 |
| `site-agent.log` | 24,400바이트 | site-agent 로그 |
| `controller.log` | 2,894바이트 | controller 로그 |
| `gateway.log` | 418바이트 | gateway 로그 |
| `worker-state.json` | 1,029바이트 | 워커 9100 `/state` |
| `gateway-state.json` | 673바이트 | 게이트웨이 8080 `/state` |

- 계획서에 적힌 마스터의 `logs/` 폴더를 찾아보니 `~/cpc-platform/logs`에는 11월 28일 폴더(20261128-153056, 스모크 테스트) 하나만 있었다. 오늘 실행과는 관계없다.
- 오늘 cpc live 결과는 `~/cpc-platform/results` 아래에 있다.
- 이 파일들은 노트북에만 있고 저장소에는 올리지 않았다. 주요 값은 아래에 옮겨 적었다.

### 6-3. 저장한 상태의 내용

#### 워커 /state

| 항목 | 값 |
|---|---|
| 사이트, 백엔드 | cpu1, openai |
| 서버 수 | 전체 1, 켜짐 1, 켜지는 중 0, 비우는 중 0 |
| 슬롯 | 서버당 4, 바쁜 슬롯 0 |
| 큐 | 길이 0, 한도 16 |
| 전력 상한 비율(`cap_ratio`) | 1.0 (최소 0.5) |
| 전력 | IT 120W, 시설 150W, PUE 1.25, 범위 node |
| 누적 IT 에너지 | 1,199,214.8J (coverage 1.0) |
| 예상 처리 시간 | 13.011초 |
| 센서 | fake-meter 정상, 오류 0, 마지막 성공 0.06초 전, sample_coverage 1.0 |
| 서버 cpu1-llm0 | 상태 on, 전력 출처 sensors, 마지막 오류 없음 |

- 전력은 가짜 전력계(120W 고정)라 에너지 값은 의미가 없다.
- 큐 한도 16은 아래 참고 사항 6번(사이트가 요청을 거부하는 기준, 미확인)과 관련이 있어 보인다. 아직 확인하지는 않았다.

#### 게이트웨이 /state

| 항목 | 값 |
|---|---|
| 정책 | nearest, 가중치 없음 |
| 요청률 추정 | 지역별·사이트별 모두 1e-253 수준(사실상 0, 요청이 멈춘 상태) |
| 지역에서 cpu1까지 RTT | east 4.52ms, south 21.74ms, north 19.93ms |
| 사이트 cpu1 | 부하 0, 예상 대기 0초, 사용 가능 |
| 업스트림 grid | 정상, 오류 0 |
| 업스트림 site:cpu1 | 정상, 누적 오류 273, 연속 오류 0 |
| site:cpu1 마지막 오류 | `RemoteProtocolError: Server disconnected without sending a response.` |
| 시계(signal_time) | 2026-07-16 20:01 (+08:00), 계속 흐름 |

- 시계는 시나리오 시간이라 실제 날짜와 다르고, 12배 속도로 흐른다.

#### controller 로그 끝부분

```text
2026-12-11 01:11:25,975 WARNING cpc.controller: control period skipped: no_site_available {}
2026-12-11 01:11:55,985 INFO cpc.health: upstream site:cpu1 recovered
```

그 앞(01:09:49부터)에도 같은 no_site_available 경고가 약 30초 간격으로 있다.

워커가 뜨기 전까지 no_site_available 경고가 나다가 01:11:55에 cpu1을 찾았다는 기록이다. 단계 3에서 본 것과 같은 사실이다.

#### 확인된 것과 아직 모르는 것

- 확인된 것: 수집 시점에 워커와 게이트웨이 모두 정상이고, 서버는 한가하며(바쁜 슬롯 0, 큐 0), 현재 연속 오류는 0이다.
- 아직 모르는 것: 게이트웨이가 cpu1로 보낸 요청의 누적 오류 273건이 언제, 왜 쌓였는지. 단계 5의 과부하 실행(실행 4, 5b, 7c)에서 연결이 끊기거나 사이트가 거부한 것이 쌓였다고 추정하지만, 로그에서 시각을 맞춰 보지는 않았다.

### 6-4. 정리

#### 한 일

```bash
cd ~/cpc-platform/deploy/cloud/site-stack
docker compose -f docker-compose.wsl.yml down
cd ~/cpc-platform/deploy/cloud/control-stack
docker compose down
docker ps
```

#### 결과

- 2026-12-11에 워커 컨테이너 2개(cpc-llm-0, site-agent)와 마스터 컨테이너 5개(grafana, grid, gateway, controller, prometheus), 각 네트워크를 내렸다. `docker ps`에 남은 컨테이너는 없다.
- 실행 결과(`~/cpc-platform/results`)와 기록(`~/notes/exp1`), 설정 파일(`.env`, `scenario.yaml`, `endpoints.yaml`, `docker-compose.wsl.yml` 등)은 디스크에 그대로 남아 있다.

#### 다시 올릴 때

Docker Desktop을 먼저 켠다. 그다음 마스터, 워커 순서로 올린다.

```bash
cd ~/cpc-platform/deploy/cloud/control-stack
docker compose up -d
cd ~/cpc-platform/deploy/cloud/site-stack
docker compose -f docker-compose.wsl.yml up -d
```

## 실험 1 목적 달성 여부

실험 1의 목적은 마스터/워커 통신과 CPU 추론 동작 확인이었다. 단계 3에서 마스터가 워커를 찾았고, 단계 4에서 게이트웨이로 보낸 요청을 워커(cpu1-llm0)가 처리했으며, 단계 5에서 실제 요청 기록을 재생해 요청별 결과까지 남겼다. 단계 6의 배치 점검(스모크 테스트)은 모의 사이트가 없어 중간에 멈췄지만, 그 앞부분에 해당하는 것은 단계 3\~5에서 확인했다. 따라서 **목적은 달성했다**고 정리한다. 에너지 값은 가짜 전력계 때문에 의미가 없으며, 이는 계획 단계에서 예상한 한계다.

## 참고 사항

실험 1을 진행하면서 정한 방식과, 아직 확인하지 못한 것을 적는다. 실험 2에 관한 질문은 실험 2를 시작할 때 따로 정리한다.

1. SLO는 `scenario.yaml`에 정해진 TTFT 2초를 조정하지 않고 그대로 썼다. 서버가 한가하고 노트북에 충전기가 연결되어 있을 때 요청률 0.002는 두 번 모두 100%, 0.006은 90%를 지켰고, 0.004는 38%, 0.01은 51%였다. 못 지킨 요청은 주로 입력이 긴 요청이었다. 로그의 입력 처리 속도(초당 250\~464토큰)로 계산하면 7835토큰 입력은 첫 토큰까지 17\~31초가 걸리므로, 이런 요청은 이 CPU에서 2초를 지킬 수 없다.
2. 실행 사이에는 cpc-llm-0의 CPU 사용률이 5% 미만이 된 뒤 20초 더 기다려 서버를 비웠다(`wait_idle`).
3. `--rate-scale`을 바꾸면 뽑히는 요청 자체가 달라진다. 그래서 정책을 비교할 때는 요청률 배율을 고정해 같은 요청 집합에 정책만 바꿔 돌리기로 했다. 입력 길이는 거르지 않았다.
4. 실행은 노트북에 충전기를 연결한 상태로 하고, 전원 상태를 기록에 남겼다.
5. 배치 점검(`smoke_test.py --external`)은 검사 1(준비 상태)까지 확인했고, 검사 2\~3에 해당하는 것은 단계 5의 cpc live로 대신 확인했다. 모의 사이트가 필요한 전력 지표·수요 반응 검사는 하지 않았다.
6. 미확인: 사이트가 요청을 거부하는 기준. 워커 `/state`의 큐 한도 16(또는 슬롯 4개 기준 `max_inflight`)과 관련된 것으로 추정하지만 확인하지 않았다. 필요하면 코드로 확인한다.
7. 미확인: 게이트웨이 `/state`의 site:cpu1 누적 오류 273건(`RemoteProtocolError: Server disconnected without sending a response.`)의 시점과 원인. 단계 5의 과부하 실행 때 쌓였다고 추정하지만 로그에서 시각을 맞춰 보지 않았다. 필요하면 확인한다.
