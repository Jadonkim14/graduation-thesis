# 실험 1 계획서: 마스터/워커 통신과 CPU 추론

상태: **계획 (아직 실행하지 않음)** · 작성일 2026-12-10

이 문서는 선배(星垂)가 제시한 첫 번째 실습, "주종(마스터/워커) 노드 통신을 구성하고 먼저 CPU로 추론한다"를 [cpc-platform](https://github.com/X1ngChui/cpc-platform)(v0.4.2, 커밋 `28a8f86`) 문서에서 확인되는 사실만으로 단계화한 계획이다. 문서에서 확인되지 않는 값은 **[확인 필요]** 로 표시했고, 마지막 절에 질문으로 모았다.

근거 문서(cpc-platform 저장소 기준 경로):

- 사용 안내서 중국어판 `docs/pdf/guide-zh.pdf` (원본 `docs/zh/guide/ch1-start.typ`, `ch5-live.typ`, `ch7-ops.typ`)
- CPU 사이트 스택 `deploy/cloud/site-stack/docker-compose.cpu.yml`, `.env.example`
- 제어 스택 `deploy/cloud/control-stack/docker-compose.yml`
- 예시 시나리오·주소 파일 `deploy/cloud/scenario.cloud.example.yaml`, `endpoints.cloud.example.yaml`
- 시나리오 검사 코드 `src/cpc/config.py` 498~512행

## 1. 배경

- 12/10 叶老师·星垂 대화에서 QEMU/VM 핫 마이그레이션은 보류하고, Docker·K8s 위에서 **요청 라우팅과 노드 확장/축소**를 다루는 에너지 인지 스케줄링으로 방향이 정해졌다.
- 星垂가 정한 실습 순서는 (1) 마스터/워커 통신 + CPU 추론, (2) NVIDIA GPU 서버에서 GPU 추론 + 라우팅·확장/축소 확인이다. 이 문서는 (1)만 다룬다.
- 12/4 계획의 완료 기준: **게이트웨이로 보낸 요청 한 건이 CPU 워커에서 실제로 처리돼 응답이 돌아오고, 실행 명령·응답·워커 로그를 남긴다.**
- **이 실험은 계획서 작성자가 고른 것이 아니라, 선배(星垂)가 지시한 순서(마스터/워커 통신 + CPU 추론 → GPU 추론·라우팅·확장/축소)의 첫 단계를 그대로 따른 것이다.**
- 이미 한 것: 11월에 WSL2(Python 3.14.4)에서 cpc-platform `28a8f86`의 `python scripts/smoke_test.py --offline`을 통과했다(모의 서버만 사용, [기존 기록](../vm-live-migration/qemu-live-migration-lab.md)).

## 2. 목표

1. CPC의 **제어 노드(마스터)** 와 **사이트 노드(워커)** 를 따로 띄우고, 워커가 마스터에 붙는 것을 확인한다.
2. 워커의 실제 추론 엔진으로 **llama.cpp CPU 서버**를 쓰고, 게이트웨이 → 사이트 에이전트 → llama.cpp 경로로 요청 1건을 끝까지 처리한다.
3. 다음 GPU 실습에서 그대로 재사용할 수 있게 명령, 설정, 응답, 로그를 남긴다.

이번 실험에서 **하지 않는 것**: GPU 추론, 워커 여러 대, 확장/축소(1→2→1), 정책 비교, `cpc measure`로 서버 유형 생성.

## 3. 선배가 말한 "마스터/워커"와 CPC 구성요소의 대응

CPC 문서에는 "마스터/워커"라는 용어가 없다. 안내서 5장 "云服务器" 절의 배치 방식이 이에 해당한다고 보고 아래처럼 대응시켰다. **이 대응이 선배의 의도와 맞는지는 [확인 필요: 질문 3]** 이다.

| 선배 표현 | CPC 문서의 이름 | 실행되는 것 | 포트(문서 기준) |
|---|---|---|---|
| 마스터(主节点) | 控制节点 · 제어 스택 `control-stack` | 전력망 신호 서비스 `grid`, 게이트웨이 `gateway`, 컨트롤러 `controller` (+ Prometheus, Grafana) | 9000 / 8080 / 9300 (Prometheus 9090, Grafana 3000은 127.0.0.1에만) |
| 워커(从节点) | 站点 · 사이트 스택 `site-stack` | 사이트 에이전트 `site-agent` + 추론 인스턴스 `llm-0`(llama.cpp) | 사이트 에이전트 9100, `llm-0`은 컨테이너 내부 8080(호스트에 공개하지 않음) |

문서에서 확인되는 통신 방식:

- 워커의 사이트 에이전트는 기동할 때 `CONTROL_URL`(마스터의 `grid`, 예 `http://<제어노드IP>:9000`)에서 시나리오와 주소 파일을 받아온다(`GET /v1/config`, 관리 토큰 필요). 그래서 시나리오 파일과 주소 파일은 마스터에만 둔다.
- 마스터와 모든 워커는 같은 `CPC_ADMIN_TOKEN`을 써야 한다. 다르면 사이트 에이전트가 0이 아닌 코드로 종료한다.
- 사이트 에이전트는 기동 기한(기본 120초) 안에 마스터에 닿지 못하면 종료한다.
- 사이트 에이전트는 Docker 소켓을 통해 `llm-0` 컨테이너를 켜고 끈다(서버 on/off = 컨테이너 시작/정지).
- 게이트웨이는 주소 파일의 `sites.<id>` 주소로 사이트 에이전트에 요청을 전달하고, 사이트 에이전트는 시나리오의 `upstreams[].url`(CPU 예시는 `http://llm-0:8080`)로 llama.cpp에 전달한다.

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

마스터와 워커를 **같은 컴퓨터에 둘지, 다른 컴퓨터에 둘지는 [직접 정할 것: 11절 2번]** 이다. 문서의 예시는 서로 다른 서버(같은 VPC 내부 IP)를 전제로 한다.

## 5. 먼저 해결해야 할 제약: WSL2에서 CPU 워커의 전력 측정

문서와 코드를 함께 보면, **노트북 WSL2에서는 CPU 워커가 그대로는 기동하지 않을 가능성이 높다.** 실제로 돌려 본 것은 아니므로 단계 0에서 직접 확인한다.

1. 실제 서버(`backend: openai`)가 있는 사이트는 `measurement`(전력 측정 설정)가 **필수**다. 없으면 시나리오 검사에서 오류가 난다(`src/cpc/config.py` 504~505행).
2. GPU를 쓰지 않는 업스트림은 `measurement.host`가 `excluded`일 수 없고 `server` 또는 `cpu_dram`이어야 한다(같은 파일 507~511행).
3. `server`는 `ipmi`(BMC, `/dev/ipmi0`) 읽기, `cpu_dram`은 `rapl`(powercap) 읽기가 필요하다. CPU 사이트 스택의 전제 조건도 "베어메탈 Linux(RAPL과 `/dev/ipmi0`)"이다.
4. 안내서 7장: "**WSL2에서는 `nvml`만 사용할 수 있다.**" 또 사이트 에이전트는 기동할 때 센서를 검사하고, 하나라도 안 되면 종료한다.
5. 설계 원칙상 측정값이 없을 때 추정값이나 기본값으로 대신하지 않는다. 다만 CPC 자체 오프라인 스모크 테스트는 실제 서버 사이트 `lab`에 `command` 센서로 고정값(120 W)을 돌려주는 가짜 전력계를 붙여 검사를 통과시킨다(`scripts/smoke_test.py` 52~53행, 149~152행). 즉 "테스트용 가짜 전력계"는 플랫폼이 이미 쓰는 방법이다.

### 실행 장소 결정

1. **베어메탈 Linux 서버(RAPL 또는 IPMI가 읽히는 서버)를 쓸 수 있으면** 문서의 CPU 사이트 스택을 그대로 쓴다.
2. **쓸 수 없으면 아래 방법 A를 채택한다.**

아래 판단은 cpc-platform 코드와 문서만 보고 한 것이며, **직접 실행해 확인하지는 않았다.**

| 대안 | 1번 완료 기준(CPU 워커가 실제 요청 처리) 충족 | 판단 근거와 비고 |
|---|---|---|
| **A. WSL2 + 가짜 전력계(`command` 센서, 고정값)** ← 채택 | 충족 | 통신과 추론은 실제로 일어나고 전력값만 의미가 없다. 스모크 테스트와 같은 방식이다 |
| B. 외부 전력계(스마트 플러그·PDU 등)를 `command` 센서로 읽기 | 충족 | 전력도 실제 값이다. 코드에 PDU 예시가 있다(`src/cpc/sensors/builtin.py` 255행: `kind: server`). 장비가 필요하고 WSL2에서 읽히는지는 확인 필요 |
| C. 노트북 NVIDIA GPU의 nvml 값을 CPU 워커에 연결(`gpu_indices` + `host: excluded`) | 시나리오 검사는 통과 | CPU가 아닌 GPU 전력이 기록되어 측정이 왜곡된다. 채택하지 않음 |
| D. 클라우드 VM | 문제가 그대로 남음 | 안내서 7장: 대부분의 클라우드 VM은 RAPL을 제공하지 않음 |
| E. llama.cpp 단독 실행, 또는 모의 사이트만 사용 | 미충족 | CPC 경로를 거치지 않거나 실제 워커가 없다 |

방법 A를 쓸 때 지킬 것:

- **전력값은 결과로 쓰지 않는다.** `notes.md`와 결과 파일에 "전력은 가짜 전력계(고정값)"라고 명시한다.
- 결과를 보고할 때 선배에게 **"전력은 가짜 전력계"** 라고 한 줄 알린다.
- 실제 전력 측정은 2번 GPU 실습에서 nvml로 한다.
- 세부 설정은 **[확인 필요]** 이다: `command` 센서의 명령과 `kind`·`device` 값, `measurement.host` 값, `docker-compose.cpu.yml`의 `/dev/ipmi0`·powercap 연결을 빼는 방법(또는 compose 대신 `cpc site`를 직접 실행하는 방법). 스모크 테스트의 설정(`scripts/smoke_test.py` 149~152행)을 참고해 정한다.

방법 A여도 **단계 0~2(환경 점검, llama.cpp 단독 추론, 마스터 기동)는 그대로** 진행하고, 단계 3의 센서 설정만 달라진다.

## 6. 사전 조건

| 항목 | 문서 요구 | 현재 상태 |
|---|---|---|
| OS | 서버 구성요소는 Linux(x86_64, aarch64). 개발은 Linux 또는 WSL2 Ubuntu. 저장소는 Linux 파일시스템 안(`~/`)에 둠 | WSL2 Ubuntu 사용 경험 있음. 워커 장소는 [확인 필요: 질문 1] |
| Python | 3.10 이상, venv | WSL2에 3.14.4 venv 구성 경험 있음 |
| cpc-platform | v0.4.2 (`28a8f86`) | WSL2 `~/cpc-platform`에 있었음(11월 기준). 지금도 있는지 [확인 필요: 질문 9] |
| Docker + Docker Compose | 사이트·제어 스택이 `docker compose`로 동작 | 예전에 설치함. 설치 방식과 지금 써도 되는지 [확인 필요: 질문 9] |
| CPC 이미지 | `ghcr.io/x1ngchui/cpc-platform:0.4.2` 또는 `xingchui/cpc-platform:0.4.2`, 또는 직접 `docker build` | 받을 수 있는지는 단계 0에서 확인 |
| llama.cpp 이미지 | `ghcr.io/ggml-org/llama.cpp:server` (`LLAMA_TAG`로 바꿀 수 있음) | 같음 |
| 모델(GGUF) | 문서 예시: `Qwen/Qwen2.5-0.5B-Instruct-GGUF`의 `qwen2.5-0.5b-instruct-q4_k_m.gguf`, `MODEL_DIR`(기본 `/data/models`) | 문서 예시를 그대로 쓸지 [직접 정할 것: 11절 4번] |
| 데이터셋 | 마스터의 `grid`와 `cpc live`가 `CPC_DATA_DIR`의 전력망 신호·부하 데이터셋을 읽음 | 아직 준비 안 함. 시나리오가 정해진 뒤 준비 |
| 전력 센서 | 5절 참고 | WSL2에서는 RAPL/IPMI 불가 가능성 높음 → 서버가 없으면 방법 A(가짜 전력계) |

## 7. 실행 단계

각 단계는 앞 단계의 완료를 확인한 뒤 진행한다. 명령은 모두 cpc-platform 문서에 있는 것이며, 문서에 없는 값은 `<...>`로 남겼다.

### 단계 0. 환경 점검 (WSL2)

목적: 기존 설치를 그대로 쓸 수 있는지, 5절의 제약이 실제로 그런지 확인한다.

```bash
cd ~/cpc-platform && git rev-parse --short HEAD   # 28a8f86 기대
. .venv/bin/activate
python3 --version
docker version && docker compose version          # Docker 상태 (Server 항목이 나와야 함)
python scripts/smoke_test.py --offline            # 11월과 같이 "Smoke test passed" 기대
cpc sensors --list                                # 이 환경에서 쓸 수 있는 센서 종류와 전제 조건
cpc sensors --types rapl                          # 실패(종료 코드 2) 여부와 이유를 기록
```

완료 확인: 스모크 테스트 통과, `docker version`에 Server 항목이 나옴, `cpc sensors` 결과를 기록함.

### 단계 1. llama.cpp CPU 워커 단독 추론

목적: CPC를 거치기 전에 llama.cpp가 이 CPU에서 모델을 올리고 답하는지 따로 확인한다.

모델 받기(문서 예시):

```bash
M=https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main
mkdir -p /data/models && curl -L -o /data/models/qwen2.5-0.5b-instruct-q4_k_m.gguf \
  $M/qwen2.5-0.5b-instruct-q4_k_m.gguf
```

`docker-compose.cpu.yml`의 `llm-0`은 호스트 포트를 공개하지 않으므로, 단독 확인 때만 같은 인자로 포트를 붙여 실행한다. 아래 명령은 compose 파일의 인자를 옮긴 것이고, **호스트 포트 8000은 문서의 로컬 GPU 예시(`127.0.0.1:8000`)를 따른 제안**이다. 게이트웨이가 8080을 쓰므로 8080은 피한다.

```bash
docker run -d --name cpc-llm-test -p 127.0.0.1:8000:8080 -v /data/models:/models:ro \
  ghcr.io/ggml-org/llama.cpp:server \
  -m /models/qwen2.5-0.5b-instruct-q4_k_m.gguf --alias cpc --host 0.0.0.0 --port 8080 \
  -c <CONTEXT, 기본 65536> --parallel <PARALLEL, 기본 4> -t <THREADS, 기본 16>
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
docker logs cpc-llm-test > llm-standalone.log 2>&1
docker rm -f cpc-llm-test
```

- `-t`(스레드 수) 기본값 16은 노트북 코어 수와 맞지 않을 수 있다. **[확인 필요: 질문 8]**
- `CONTEXT`는 `PARALLEL`개 슬롯에 똑같이 나뉘고, 슬롯 하나가 가장 긴 요청을 담지 못하면 그 요청은 400으로 실패한다(문서). 이번 실험은 짧은 요청 1건이라 기본값으로 시작한다.

완료 확인: `/health` 응답, 채팅 응답에 생성된 텍스트가 있음, 로그 저장.

### 단계 2. 마스터(제어 노드) 기동

목적: `grid`, `gateway`, `controller`를 띄우고 준비 상태를 확인한다.

문서 절차대로 `deploy/cloud/control-stack/`에 파일을 준비한다.

1. `.env` 파일을 만들고 세 값을 넣는다.
   - `CPC_ADMIN_TOKEN`: `python3 -c "import secrets; print(secrets.token_hex(16))"`로 만든 값 (워커와 같은 값)
   - `GRAFANA_PASSWORD`: 임의의 값
   - `CPC_IMAGE=ghcr.io/x1ngchui/cpc-platform:0.4.2`
2. 예시 파일을 복사해서 고친다.
   ```bash
   cd ~/cpc-platform/deploy/cloud/control-stack
   cp ../scenario.cloud.example.yaml scenario.yaml      # 이번 실험용으로 수정 (아래)
   cp ../endpoints.cloud.example.yaml endpoints.yaml    # 주소 채우기
   cp ../prometheus.cloud.example.yml prometheus.yml    # 주소 채우기
   docker compose up -d
   ```

이번 실험용 시나리오(`scenario.yaml`)에서 바꿀 부분:

- 실제 서버 사이트를 **CPU 사이트 1개**로 바꾼다. 문서의 CPU 사이트 예시:
  ```yaml
  pools:
    - id: cpu
      profile: cpu-llm
      backend: openai
      upstreams:
        - {id: <site>-llm0, url: "http://llm-0:8080", container: cpc-llm-0, max_inflight: 4}
  measurement:
    sensors: [{type: ipmi, max_w: 2000}, {type: rapl, root: /host/powercap}]
    host: server
  ```
- `max_inflight`는 llama.cpp의 `PARALLEL`(기본 4)과 맞춘다(문서).
- 서버 유형 `cpu-llm`의 표(`power_w`, `tpot_s`, `slots`, `prefill_tokens_per_s`, `boot_s`)는 문서상 `cpc measure`로 만들지만 이번 실험 범위 밖이다. **처음에 쓸 값은 [직접 정할 것: 11절 5번]**
- 사이트 ID, 지역(`region`), 부하 데이터셋, 모의 사이트(`site-gd`)를 남길지 **[직접 정할 것: 11절 6번]**. 모의 사이트를 빼면 제어 스택 compose의 `site-gd` 서비스도 지운다(compose 파일 주석).
- 데이터셋 준비(빠른 시작 절차. 예시 시나리오가 쓰는 2024 부하는 원본 약 1 GB):
  ```bash
  cd ~/cpc-platform
  python examples/datasets/cn_grid/convert.py --start 2026-01-01 --end 2027-01-01
  python examples/datasets/azure_llm.py --variant <2023-conv 또는 2024-conv> --zero-output fail
  cpc check -s deploy/cloud/control-stack/scenario.yaml      # "Scenario check passed" 기대
  ```

완료 확인:

```bash
curl -s http://<마스터>:9000/healthz
curl -s http://<마스터>:8080/readyz
curl -s http://<마스터>:9300/readyz
docker compose ps
```

### 단계 3. 워커(사이트 노드) 기동과 마스터 연결

목적: 사이트 에이전트가 마스터에서 시나리오를 받아 기동하고, `llm-0`을 준비 상태로 인식하는지 확인한다. **WSL2(방법 A)에서는 시나리오의 `measurement`를 가짜 전력계로 바꾸고 compose의 장치 연결을 조정해야 한다(5절, 세부는 확인 필요).**

`deploy/cloud/site-stack/`에서 `cp .env.example .env` 후 아래 값을 고친다.

| 변수 | 값 |
|---|---|
| `SITE_ID` | 시나리오의 CPU 사이트 id |
| `CONTROL_URL` | `http://<마스터IP>:9000` |
| `CPC_ADMIN_TOKEN` | 마스터와 같은 값 |
| `CPC_IMAGE` | `ghcr.io/x1ngchui/cpc-platform:0.4.2` |
| `MODEL_DIR`, `MODEL_FILE` | CPU 스택에서 추가. `/data/models`, `qwen2.5-0.5b-instruct-q4_k_m.gguf` |
| `THREADS`, `PARALLEL`, `CONTEXT` | 필요 시 추가(compose 기본값 16, 4, 65536) |

```bash
cd ~/cpc-platform/deploy/cloud/site-stack
docker compose -f docker-compose.cpu.yml up -d
docker compose -f docker-compose.cpu.yml logs -f site-agent
```

- `docker-compose.cpu.yml`은 `/dev/ipmi0` 장치와 `/sys/devices/virtual/powercap`을 컨테이너에 연결한다. 이 장치가 없는 환경에서 compose가 어떻게 동작하는지는 실행해서 기록한다.
- 같은 컴퓨터에서 마스터와 워커를 함께 띄울 경우, 마스터의 게이트웨이 컨테이너가 워커의 9100에 닿는 주소(`endpoints.yaml`의 `sites.<id>`)를 무엇으로 쓸지 **[직접 정할 것: 11절 2번]**.

완료 확인:

```bash
curl -s http://<워커>:9100/readyz
curl -s http://<워커>:9100/state | python3 -m json.tool | head -30   # 서버 상태, power_source
```

### 단계 4. 게이트웨이로 요청 1건 보내기

```bash
curl -i http://<마스터>:8080/v1/chat/completions -H "Content-Type: application/json" \
     -H "x-cpc-source: <시나리오의 source id, 예시는 east>" \
     -d '{"model": "cpc", "max_tokens": 32,
          "messages": [{"role": "user", "content": "hello"}]}'
```

- 모델 이름 `cpc`는 llama.cpp의 `--alias cpc`와 같다.
- 응답 헤더 `x-cpc-site`, `x-cpc-node`, `x-cpc-route-reason`으로 어느 사이트·서버가 처리했는지 확인한다(문서).
- 가능하면 `"stream": true`로 한 번 더 보내 스트리밍도 확인한다(첫 토큰 지연 측정에 필요).

### 단계 5. 기록 수집과 정리

워커에서:

```bash
docker compose -f docker-compose.cpu.yml logs site-agent > site-agent.log
docker logs cpc-llm-0 > llm-0.log 2>&1
curl -s http://<워커>:9100/state > site-state.json
```

마스터에서: `control-stack/logs/gateway.jsonl`, `controller.jsonl` 복사, `curl -s http://<마스터>:8080/state > gateway-state.json`.

정리: 워커에서 `docker compose -f docker-compose.cpu.yml down`, 마스터에서 `docker compose down`.

### (선택) 단계 6. 배치 점검

문서의 배치 점검 명령으로, 실행 중인 실제 구성에 1~5번 검사를 돌린다(마스터의 `control-stack/`에서).

```bash
python3 ../../../scripts/smoke_test.py --external -e endpoints.yaml -s scenario.yaml
```

## 8. 완료 기준

| # | 기준 | 증거 |
|---|---|---|
| 1 | 마스터의 grid·gateway·controller가 준비 상태 | `/healthz`, `/readyz` 응답 |
| 2 | 워커의 사이트 에이전트가 마스터에서 설정을 받아 기동하고 준비 상태 | `site-agent` 로그, 워커 `/readyz` |
| 3 | 게이트웨이로 보낸 요청 1건이 HTTP 200으로 돌아옴 | `curl -i` 출력 |
| 4 | 그 요청을 CPU 워커가 처리함 | 응답 헤더 `x-cpc-node`가 실제 업스트림 id, `llm-0` 로그에 같은 시각의 처리 기록 |
| 5 | 실행 명령·설정·응답·로그가 저장소에 남음 | 9절 파일 |

이 밖에 GPU 실습 전에 볼 지표가 필요한지는 **[직접 정할 것: 11절 7번]**.

## 9. 남길 기록

`experiments/cpu-inference/` 아래에 둔다.

| 파일 | 내용 |
|---|---|
| `plan.md` | 이 계획서 |
| `notes.md` | 실제 실행 기록: 환경(OS, CPU, 메모리, Docker·이미지 버전, 커밋), 단계별 명령과 결과, 막힌 점 |
| `config/scenario.yaml`, `config/endpoints.yaml` | 사용한 시나리오·주소 파일 (IP·토큰은 지우고 커밋) |
| `config/site.env.example` | 워커 `.env`에서 토큰을 지운 것 |
| `results/<날짜>/` | `curl` 응답(헤더 포함), `site-agent.log`, `llm-0.log`, `gateway.jsonl`, `/state` JSON, `cpc sensors` 출력 |

CPC 규칙에 따라 관리 토큰, 서버 주소, 개인 정보는 커밋하지 않는다.

## 10. 위험과 막힐 수 있는 점

| 위험 | 근거 | 대응 |
|---|---|---|
| WSL2에서 CPU 워커가 센서 검사에서 종료 | 5절 | 서버가 없으면 방법 A(가짜 전력계). 세부 설정이 막히면 선배에게 질문 |
| 가짜 전력값이 결과로 섞임 | 방법 A | 기록에 명시하고 전력 데이터는 분석에 쓰지 않음 |
| compose의 `/dev/ipmi0` 장치 연결이 장치 없는 환경에서 실패 | `docker-compose.cpu.yml`의 `devices` 항목 | 단계 3에서 오류 메시지 기록 |
| 포트 충돌 | 게이트웨이 8080, 사이트 에이전트 9100, 모의 사이트 9104. 사이트 스택의 `node-exporter`(`--profile host`)는 9101 | 같은 컴퓨터 구성이면 포트 표를 먼저 정리 |
| 이미지·모델 다운로드 실패 | 11월 git clone에서 GnuTLS 오류 경험. 문서는 중국 내에서 `HF_ENDPOINT=https://hf-mirror.com` 또는 ModelScope 사용을 안내 | 미러 사용 |
| `CPC_ADMIN_TOKEN` 불일치, 마스터 미도달 | 사이트 에이전트가 0이 아닌 코드로 종료(문서) | 양쪽 `.env` 대조, `docker compose logs site-agent` |
| CPU 추론이 느려 타임아웃 | 노트북 CPU 성능 미확인 | 0.5B q4 모델, `max_tokens` 작게 시작 |
| 컨텍스트 부족으로 400 | `CONTEXT`가 `PARALLEL`로 나뉨(문서) | 짧은 요청으로 시작, 필요 시 `CONTEXT` 조정 |
| 시스템 프록시 | CPC 내부 HTTP 클라이언트는 `trust_env=False`로 프록시를 쓰지 않음 | 서비스 간 주소는 직접 닿는 주소로 |

## 11. 확인이 필요한 질문

설정을 모두 직접 정할 수 있다고 가정하면, **선배에게 반드시 물어봐야 하는 것은 1번 하나**다. 1번은 연구실 자원 문제라 스스로 정할 수 없기 때문이다. 이미 그런 서버를 쓸 수 있다면 1번도 묻지 않아도 된다.

선배(星垂)에게 꼭 물어볼 것:

1. **베어메탈 Linux 서버**(RAPL 또는 IPMI가 읽히는 서버)를 쓸 수 있는지? 없으면 5절의 방법 A로 진행한다.

1번을 물을 때 함께 확인하면 좋은 것(필수 아님):

3. "주종 노드 통신"이 3절의 대응(마스터 = CPC 제어 노드, 워커 = 사이트 노드)을 뜻하는지? 문서 구조상 자연스러운 해석이지만 선배의 의도라서 문서로는 확정할 수 없다.

직접 정하면 되는 것(문서 예시를 기본값으로):

2. 마스터/워커 배치(같은 컴퓨터 또는 다른 컴퓨터)와 `endpoints.yaml`의 사이트 주소
4. 모델: 문서 예시 `qwen2.5-0.5b-instruct-q4_k_m.gguf`
5. 서버 유형 `cpu-llm`: 예시 시나리오처럼 임시(illustrative) 값
6. 시나리오: 사이트 ID·지역, 모의 사이트 포함 여부, 부하 데이터셋(2023-conv / 2024-conv)
7. 완료 기준: 8절 그대로

Jadon이 직접 확인할 것:

8. 노트북 사양: CPU 코어 수, 메모리 (llama.cpp `-t`와 모델 크기 결정).
9. Docker 설치 방식(Docker Desktop의 WSL 연동 / WSL 안의 Docker Engine), `docker version` 결과, `~/cpc-platform`이 아직 있는지 (단계 0에서 바로 확인 가능).
