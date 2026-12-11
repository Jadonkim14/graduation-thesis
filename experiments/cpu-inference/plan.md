# 실험 1 계획서: 마스터/워커 통신과 CPU 추론

작성일 2026-12-10 · [中文](plan-zh.md)

## 1. 배경

- 교수님과 선배의 논의에 따라 QEMU/VM 핫 마이그레이션은 보류하고, Docker·K8s 위에서 요청 라우팅과 노드 확장/축소를 다루는 에너지 인지 스케줄링으로 방향을 정했다.
- 이 실험은 선배가 지시한 실습 순서의 첫 단계다. 순서는 (1) 마스터/워커 통신 + CPU 추론, (2) NVIDIA GPU 서버에서 GPU 추론 + 라우팅·확장/축소 확인이며, 이 문서는 (1)을 다룬다.
- 사용 코드: 선배가 제공한 [cpc-platform](https://github.com/X1ngChui/cpc-platform) v0.4.2 (커밋 28a8f86)
- 이미 한 것: 11월에 WSL2(Python 3.14.4)에서 `python scripts/smoke_test.py --offline`을 통과했다(모의 서버만 사용).

## 2. 목표

1. CPC의 제어 노드(마스터)와 사이트 노드(워커)를 띄우고, 워커가 마스터에 연결되는 것을 확인한다.
2. 워커의 추론 엔진으로 llama.cpp CPU 서버를 쓰고, 게이트웨이 → 사이트 에이전트 → llama.cpp 경로로 요청 1건을 끝까지 처리한다.
3. GPU 실습에서 재사용할 수 있게 명령, 설정, 응답, 로그를 남긴다.

이번 실험에서 하지 않는 것: GPU 추론, 워커 여러 대, 확장/축소(1→2→1), 정책 비교, `cpc measure`로 서버 유형 생성.

## 3. 마스터/워커와 CPC 구성요소

| 역할 | CPC 구성 | 실행되는 것 | 포트 |
|---|---|---|---|
| 마스터 | 제어 스택 control-stack | grid(전력망 신호, 설정 배포), gateway(요청 입구·라우팅), controller(용량 결정) | 9000 / 8080 / 9300 |
| 워커 | 사이트 스택 site-stack (CPU) | site-agent(큐·배정·전력 측정·컨테이너 on/off) + llm-0(llama.cpp) | 9100 / llm-0은 컨테이너 내부 8080 |

통신 방식:

- 워커의 사이트 에이전트는 기동할 때 `CONTROL_URL`(마스터의 grid, 9000)에서 시나리오와 주소 파일을 받아온다(`GET /v1/config`). 시나리오와 주소 파일은 마스터에만 둔다.
- 마스터와 워커는 같은 `CPC_ADMIN_TOKEN`을 쓴다.
- 사이트 에이전트는 기동 기한(기본 120초) 안에 마스터에 연결되지 않으면 종료한다.
- 게이트웨이는 주소 파일의 `sites.<id>`로 사이트 에이전트에 요청을 넘기고, 사이트 에이전트는 시나리오의 `upstreams[].url`(`http://llm-0:8080`)로 llama.cpp에 넘긴다.
- 사이트 에이전트는 Docker 소켓으로 llm-0 컨테이너를 켜고 끈다.

## 4. 구성도

```text
        [클라이언트: curl]
              │  POST /v1/chat/completions  (헤더 x-cpc-source)
              ▼
┌──────────── 마스터 (제어 노드) ────────────┐
│ gateway    :8080  요청을 받아 사이트 선택    │
│ grid       :9000  시나리오·주소 배포, 신호   │
│ controller :9300  용량(켤 서버 수) 결정      │
└───────────────┬────────────────────────────┘
                │ HTTP (endpoints.yaml 의 sites.<id>)
                ▼
┌──────────── 워커 (사이트 노드) ────────────┐
│ site-agent :9100  큐·배정·전력 측정·on/off   │
│      │ HTTP (upstreams[].url)                │
│      ▼                                       │
│ llm-0 = llama.cpp server (CPU, GGUF 모델)    │
└────────────────────────────────────────────┘
```

## 5. 실행 환경과 전력 측정 방식

CPC는 실제 서버 사이트에 전력 측정 설정(`measurement`)을 필수로 요구한다(`src/cpc/config.py` 504\~511행). CPU 워커는 ipmi(BMC) 또는 rapl(CPU·메모리) 센서가 필요하지만, 안내서 7장에 따르면 WSL2에서는 nvml만 쓸 수 있다. 그래서 실행 환경을 다음과 같이 정한다.

- 베어메탈 Linux 서버(RAPL 또는 IPMI 사용 가능)를 쓸 수 있는 경우: 워커는 문서의 CPU 사이트 스택(`docker-compose.cpu.yml`)과 RAPL/IPMI 센서를 그대로 쓴다.
- 쓸 수 없는 경우: 노트북 WSL2에서 마스터와 워커를 함께 실행하고, 워커에는 CPC 오프라인 스모크 테스트와 같은 방식으로 command 센서 기반 가짜 전력계(고정값)를 붙인다(`scripts/smoke_test.py` 52\~53행, 149\~152행 참고). 이때 compose의 `/dev/ipmi0`·powercap 연결은 빼거나, compose 대신 `cpc site`를 직접 실행한다.

가짜 전력계를 쓸 때의 원칙:

- 통신과 추론은 실제로 일어나지만 **전력값은 의미가 없으므로 결과로 쓰지 않는다.**
- 실행 기록과 결과 파일에 "전력은 가짜 전력계(고정값)"라고 명시하고, 선배에게 보고할 때도 그렇게 알린다.
- 실제 전력 측정은 2번 GPU 실습에서 nvml로 한다.

검토했지만 채택하지 않은 방법:

| 방법 | 채택하지 않은 이유 |
|---|---|
| 노트북 GPU의 nvml 값을 CPU 워커에 연결 | CPU가 아닌 GPU 전력이 기록되어 측정이 왜곡된다 |
| 클라우드 VM | 대부분의 클라우드 VM은 RAPL을 제공하지 않는다(안내서 7장) |
| llama.cpp 단독 실행, 모의 사이트만 사용 | CPC 경로를 거치지 않거나 실제 워커가 없어 목표를 충족하지 못한다 |

외부 전력계(스마트 플러그·PDU 등)가 생기면 command 센서로 실제 전력을 읽는 방식으로 바꿀 수 있다(`src/cpc/sensors/builtin.py` 255행 예시).

## 6. 사전 준비

| 항목 | 내용 |
|---|---|
| OS | Linux 또는 WSL2 Ubuntu. 저장소는 Linux 파일시스템 안(`~/cpc-platform`)에 둔다 |
| Python | 3.10 이상, 저장소 안 venv |
| cpc-platform | v0.4.2 (28a8f86) |
| Docker | Docker + Docker Compose |
| CPC 이미지 | `ghcr.io/x1ngchui/cpc-platform:0.4.2` |
| llama.cpp 이미지 | `ghcr.io/ggml-org/llama.cpp:server` |
| 모델 | 문서 예시 `Qwen/Qwen2.5-0.5B-Instruct-GGUF`의 `qwen2.5-0.5b-instruct-q4_k_m.gguf`, 홈 디렉터리 `$HOME/models`에 저장(`/data/models`는 루트 소유라 일반 사용자 권한으로 만들 수 없음) |
| 서버 유형 cpu-llm | 예시 시나리오처럼 임시(illustrative) 값을 쓴다. 실측 기반 생성(`cpc measure`)은 이번 범위 밖이다 |
| 데이터셋 | 전력망 신호 cn-grid-2026, 부하 azure-llm (빠른 시작 절차로 준비) |

## 7. 실행 단계

### 단계 0. 환경 점검

```bash
cd ~/cpc-platform && git rev-parse --short HEAD   # 28a8f86
. .venv/bin/activate
python3 --version
nproc && free -h                                  # CPU 코어 수, 메모리 기록 (llama.cpp -t 결정)
docker version && docker compose version
python scripts/smoke_test.py --offline            # "Smoke test passed"
cpc sensors --list                                # 사용 가능한 센서 기록
cpc sensors --types rapl                          # 결과 기록
```

완료: 스모크 테스트 통과, Docker 동작, 센서 결과 기록.

### 단계 1. llama.cpp CPU 단독 추론

```bash
M=https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main
mkdir -p $HOME/models && curl -L -o $HOME/models/qwen2.5-0.5b-instruct-q4_k_m.gguf \
  $M/qwen2.5-0.5b-instruct-q4_k_m.gguf

docker run -d --name cpc-llm-test -p 127.0.0.1:8000:8080 -v $HOME/models:/models:ro \
  ghcr.io/ggml-org/llama.cpp:server \
  -m /models/qwen2.5-0.5b-instruct-q4_k_m.gguf --alias cpc --host 0.0.0.0 --port 8080 \
  -c 65536 --parallel 4 -t <단계 0의 코어 수>
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
docker logs cpc-llm-test > llm-standalone.log 2>&1
docker rm -f cpc-llm-test
```

- 게이트웨이가 8080을 쓰므로 단독 확인용 호스트 포트는 8000으로 한다.
- `-c`는 `--parallel` 슬롯에 똑같이 나뉜다. 이번 실험은 짧은 요청이라 기본값(65536, 4)을 쓴다.

완료: `/health` 응답, 생성된 텍스트 응답, 로그 저장.

### 단계 2. 마스터 기동

`deploy/cloud/control-stack/`에서:

1. `.env`에 `CPC_ADMIN_TOKEN`(`python3 -c "import secrets; print(secrets.token_hex(16))"`), `GRAFANA_PASSWORD`, `CPC_IMAGE=ghcr.io/x1ngchui/cpc-platform:0.4.2`를 넣는다.
2. 예시 파일을 복사해 고친다.
   ```bash
   cp ../scenario.cloud.example.yaml scenario.yaml
   cp ../endpoints.cloud.example.yaml endpoints.yaml
   cp ../prometheus.cloud.example.yml prometheus.yml
   ```
3. `scenario.yaml`의 실제 서버 사이트를 CPU 사이트 1개로 바꾼다.
   ```yaml
   pools:
     - id: cpu
       profile: cpu-llm
       backend: openai
       upstreams:
         - {id: <site>-llm0, url: "http://llm-0:8080", container: cpc-llm-0, max_inflight: 4}
   ```
   `measurement`는 5절의 실행 환경에 따라 RAPL/IPMI 또는 가짜 전력계로 쓴다. `max_inflight`는 llama.cpp `--parallel`(4)과 맞춘다.
4. 데이터셋 준비와 검사:
   ```bash
   cd ~/cpc-platform
   python examples/datasets/cn_grid/convert.py --start 2026-01-01 --end 2027-01-01
   python examples/datasets/azure_llm.py --variant 2024-conv --zero-output fail
   cpc check -s deploy/cloud/control-stack/scenario.yaml    # "Scenario check passed"
   ```
5. 기동: `docker compose up -d`

완료:

```bash
curl -s http://<마스터>:9000/healthz
curl -s http://<마스터>:8080/readyz
curl -s http://<마스터>:9300/readyz
docker compose ps
```

### 단계 3. 워커 기동과 마스터 연결

`deploy/cloud/site-stack/`에서 `cp .env.example .env` 후:

| 변수 | 값 |
|---|---|
| `SITE_ID` | 시나리오의 CPU 사이트 id |
| `CONTROL_URL` | `http://<마스터>:9000` |
| `CPC_ADMIN_TOKEN` | 마스터와 같은 값 |
| `CPC_IMAGE` | `ghcr.io/x1ngchui/cpc-platform:0.4.2` |
| `MODEL_DIR`, `MODEL_FILE` | `$HOME/models`의 절대 경로(예: `/home/<사용자>/models`), `qwen2.5-0.5b-instruct-q4_k_m.gguf` |
| `THREADS` | 단계 0의 코어 수 |

```bash
docker compose -f docker-compose.cpu.yml up -d
docker compose -f docker-compose.cpu.yml logs -f site-agent
```

가짜 전력계를 쓰는 경우 5절에 따라 장치 연결을 조정한다.

완료:

```bash
curl -s http://<워커>:9100/readyz
curl -s http://<워커>:9100/state | python3 -m json.tool | head -30
```

### 단계 4. 게이트웨이로 요청 1건

```bash
curl -i http://<마스터>:8080/v1/chat/completions -H "Content-Type: application/json" \
     -H "x-cpc-source: east" \
     -d '{"model": "cpc", "max_tokens": 32,
          "messages": [{"role": "user", "content": "hello"}]}'
```

- 응답 헤더 `x-cpc-site`, `x-cpc-node`, `x-cpc-route-reason`으로 처리한 사이트와 서버를 확인한다.
- `"stream": true`로 한 번 더 보내 스트리밍도 확인한다.

### 단계 5. 기록 수집과 정리

실행 기록([notes.md](notes.md))에서는 이 단계를 단계 6으로 묶었다.

워커:

```bash
docker compose -f docker-compose.cpu.yml logs site-agent > site-agent.log
docker logs cpc-llm-0 > llm-0.log 2>&1
curl -s http://<워커>:9100/state > site-state.json
```

마스터: `control-stack/logs/gateway.jsonl`, `controller.jsonl`을 복사하고 `curl -s http://<마스터>:8080/state > gateway-state.json`.

실제로는 이 로그 파일이 없어서 `docker logs`와 `/state`로 받았다(notes.md 6-2).

정리: 워커 `docker compose -f docker-compose.cpu.yml down`, 마스터 `docker compose down`.

### 단계 6. 배치 점검

실행 기록(notes.md)에서는 단계 5와 함께 단계 6으로 묶었다.

마스터의 `control-stack/`에서:

```bash
python3 ../../../scripts/smoke_test.py --external -e endpoints.yaml -s scenario.yaml
```

## 8. 완료 기준

| # | 기준 | 증거 |
|---|---|---|
| 1 | 마스터의 grid·gateway·controller가 준비 상태 | `/healthz`, `/readyz` 응답 |
| 2 | 워커가 마스터에서 설정을 받아 기동하고 준비 상태 | site-agent 로그, 워커 `/readyz` |
| 3 | 게이트웨이로 보낸 요청 1건이 HTTP 200으로 돌아옴 | `curl -i` 출력 |
| 4 | 그 요청을 CPU 워커가 처리함 | `x-cpc-node`가 실제 업스트림 id, llm-0 로그의 같은 시각 처리 기록 |
| 5 | 명령·설정·응답·로그가 저장소에 남음 | 9절 파일 |

## 9. 남길 기록

`experiments/cpu-inference/` 아래:

| 파일 | 내용 |
|---|---|
| `plan.md`, `plan-zh.md` | 이 계획서(한국어, 중국어) |
| `notes.md` | 실행 기록: 환경(OS, CPU, 메모리, Docker·이미지 버전, 커밋), 단계별 명령과 결과, 전력 측정 방식(실측/가짜 전력계) |
| `config/scenario.yaml`, `config/endpoints.yaml` | 사용한 설정(IP·토큰 제거) |
| `config/site.env.example` | 워커 `.env`에서 토큰 제거 |
| `results/<날짜>/` | curl 응답(헤더 포함), `site-agent.log`, `llm-0.log`, `gateway.jsonl`, `/state` JSON, `cpc sensors` 출력 |

관리 토큰, 서버 주소, 개인 정보는 커밋하지 않는다.

실행 후 정리: `config/`와 `results/` 폴더는 만들지 않았다. 기록은 노트북에만 두고 주요 값은 notes.md에 옮겼다.

## 10. 위험과 대응

| 위험 | 대응 |
|---|---|
| WSL2에서 워커가 센서 검사로 종료 | 5절의 가짜 전력계 방식 사용 |
| 가짜 전력값이 결과에 섞임 | 기록에 명시하고 전력 데이터는 분석에 쓰지 않음 |
| compose의 `/dev/ipmi0` 연결이 장치 없는 환경에서 실패 | 해당 연결 제거 또는 `cpc site` 직접 실행 |
| 포트 충돌(8080, 9000, 9100, 9300) | 단독 확인용 llama.cpp는 8000 사용, 실행 전 포트 점검 |
| 이미지·모델 다운로드 실패 | `HF_ENDPOINT=https://hf-mirror.com` 또는 ModelScope 사용 |
| `CPC_ADMIN_TOKEN` 불일치, 마스터 미연결 | 양쪽 `.env` 대조, site-agent 로그 확인 |
| CPU 추론이 느려 타임아웃 | 0.5B q4 모델, `max_tokens` 작게 시작 |
| 컨텍스트 부족으로 400 | 짧은 요청으로 시작, 필요 시 `-c` 조정 |
