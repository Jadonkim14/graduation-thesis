# 실험 2 실행 기록: 단계 1\~7

## 요약

- 목적: 실험 1에서 만든 마스터/워커 구조를 NVIDIA GPU 한 장 환경에서 돌려 보고, GPU 추론과 실제 전력 측정이 CPC에서 정상으로 동작하는지 확인한다.
- 한 일: 알리바바 PAI DSW 무료 체험 인스턴스(A10 한 장, 메모리 29GiB)에서 vLLM으로 Qwen2.5 1.5B를 띄우고, cpc up으로 마스터(grid, gateway, controller)와 워커(site agent gpu1)를 한 프로세스에 띄웠다. 실제 요청 기록(azure-llm-2024-conv)을 요청률 세 가지로 100초씩 재생했고, 진짜 서버 1대에 모의 서버 1대를 더해 서버 수가 1→2→1로 바뀌는 흐름도 확인했다.
- 진행 방식: 실험 1과 같다. AI가 단계별로 명령어를 쓰고 설명하면 직접 이해한 뒤 실행하고 다음 단계로 넘어갔다.
- 확인된 것: DSW 무료 체험 인스턴스에는 Docker 데몬이 없어서 Docker 없이 vLLM을 직접 실행하는 경로(경로 B)로 진행했다. 게이트웨이로 보낸 요청을 워커 gpu1-vllm0이 처리했다(응답 헤더로 확인). 실제 요청 기록을 재생해 요청별 결과와 전력까지 남는 흐름이 끝까지 돌았다.
- 핵심 결과: 요청률 0.05(초당 약 3.6건)는 SLO(TTFT 2초) 100%(364건)였고, 0.1(초당 약 7.4건)은 35.9%, 0.2(초당 약 14.7건)는 6.3%에 거부 625건이었다. 한계는 초당 약 4\~7건 사이다.
- 전력: 비어 있는 A10은 9.53W, 모델을 올려 둔 채 쉴 때 55W, 생성 중에는 149W(전력 상한 150W)였다. 부하가 2배, 4배가 되어도 재생 100초의 IT 에너지는 0.0043, 0.0046, 0.0051kWh로 거의 늘지 않아서, 바쁘게 쓸수록 요청당 에너지가 줄어든다(시설 전력 기준 요청당 0.0147, 0.0078, 0.0075Wh).
- 한계: 비교 모델이 실험 1(0.5B)과 달라서 CPU와 GPU의 속도를 정확한 배수로 말할 수 없다. 요청률별로 한 번씩, 100초만 돌렸다. 에너지(약 1.2J/토큰)는 1초 간격 전력으로 어림한 값이다.
- 확장/축소: 부하를 올리자 컨트롤러가 목표 2대로 판단해 부팅(60초)을 시작했고, 그동안 대기열이 최대 42까지 쌓였다. 두 번째 서버가 켜지자 대기열은 곧 0이 되었지만, 30초 뒤에 다시 1대로 줄이는 결정이 나오고 곧이어 재부팅을 시도했다가 취소했다(진동). 고부하(0.1) SLO는 서버 1대일 때 35.9%에서 59.2%로 올랐지만 충분하지 않았다.
- 미확인: 한계가 생기는 이유(입력이 긴 요청의 prefill 때문이라는 가설뿐), 고부하 중 실패한 요청 1건의 원인(줄이는 결정 직후와 시각이 겹치지만 확인하지 못함), DSW에서 자원 쿼터 방식(DinD)으로 만들면 Docker가 되는지.
- 방식 변경: GPU 한 장에서 vLLM 두 개로 확장/축소를 흉내 내려던 계획은 CPC 설정 검사가 같은 GPU의 중복 지정을 막아서 못 하고, 대신 같은 사이트에 모의 서버 풀을 추가하는 시나리오로 바꿔서 실행했다(단계 7 참고). 두 번째 서버의 성능과 전력은 표 값이다.
- 다음: 선배에게 물을 것(계획서 7절) 정리, 논문용 실험은 실제 GPU 여러 장으로 다시 설계.

[계획서](plan.md)의 단계를 순서대로 직접 실행한 기록이다. 각 작업은 무엇을 했나 → 결과 → 의미 → 막힌 곳과 해결 순서로 적었다.

## 진행 현황

| 단계 | 내용 | 상태 |
|---|---|---|
| 단계 1 | DSW 인스턴스 생성 | 완료 (2026-12-13) |
| 단계 2 | 환경 점검, 경로 A/B 결정 | 완료 (2026-12-13) |
| 단계 3 | vLLM GPU 단독 추론 | 완료 (2026-12-13) |
| 단계 4 | CPC 설치, 데이터셋, 시나리오, 마스터·워커 기동(cpc up) | 완료 (2026-12-16) |
| 단계 5 | 게이트웨이로 요청 1건과 라우팅 확인 | 완료 (2026-12-16) |
| 단계 6 | cpc live로 워크로드 재생 (요청률 0.05, 0.1, 0.2) | 완료 (2026-12-16) |
| 단계 7 | 확장/축소 확인 (진짜 서버 1대 + 모의 서버 1대) | 완료 (2026-12-18) |
| 단계 8 | 기록 수집과 정리, 인스턴스 정지 | 완료 (2026-12-18, 인스턴스는 정지만 하고 삭제하지 않음) |

## 실행 환경

| 항목 | 값 |
|---|---|
| 실행 위치 | 알리바바 PAI DSW 무료 체험 인스턴스 (ecs.gn7i-c8g1.2xlarge) |
| GPU | NVIDIA A10 한 장, 23028MiB, 전력 상한 150W |
| 드라이버·CUDA | 580.178.04, CUDA 13.0 |
| CPU·메모리·디스크 | 8코어, 29GiB, 98GB |
| Python | 3.12.3 |
| 이미지 기본 torch | 2.7.0a0+7c8ec84dab.nv25.3 (건드리지 않음) |
| vLLM | 0.35.0, venv-vllm 안 (torch 2.14.0+cu130) |
| cpc-platform | 커밋 28a8f86 (v0.4.2), venv-cpc 안 |
| 모델 | Qwen2.5-1.5B-Instruct (체크포인트 2.88GiB), ModelScope에서 내려받음 |
| 작업 폴더 | `/mnt/workspace` |

## 단계 1. DSW 인스턴스 생성

#### 한 일

알리바바 클라우드 무료 체험 센터에서 PAI-DSW 무료 체험을 받고, PAI 콘솔에서 공용 자원 유형, 무료 체험 사양(A10 한 장)으로 인스턴스를 만들었다.

#### 의미

무료 체험은 750 CU-Hour이고 A10은 시간당 약 6.99 CU를 써서 실제로 쓸 수 있는 시간은 약 107시간이다. 켜 두기만 해도 줄어서 쓰지 않을 때는 정지한다.

## 단계 2. 환경 점검

#### 한 일

```bash
nvidia-smi
nvidia-smi --query-gpu=name,driver_version,memory.total,power.draw,power.limit --format=csv
nproc && free -h && df -h / /mnt
python3 --version
pip show vllm torch
which docker; docker version; docker info
ls -l /var/run/docker.sock /var/docker/proxy/docker-proxy.sock
```

#### 결과

- GPU는 NVIDIA A10 한 장, 메모리 23028MiB, 드라이버 580.178.04, CUDA 13.0이고, 쉬는 상태 전력이 9.96W로 숫자로 읽혔다.
- CPU 8코어, 메모리 29GiB, 디스크 98GB가 비어 있었다. Python 3.12.3이고 torch만 있고 vllm은 없었다.
- docker 명령(클라이언트 28.1.0)은 있지만 "Cannot connect to the Docker daemon"이 나왔고 docker.sock도 없었다.
- 네트워크는 GitHub, ModelScope, PyPI는 닿고 Hugging Face는 막혀 있었다. pip은 알리바바 내부 미러를 쓰고 vllm 파일(약 215MB)이 빠르게 받아졌다.

#### 의미

Docker 데몬이 없어서 실험 1처럼 compose로 컨테이너를 올리는 경로 A는 쓸 수 없고, vLLM을 직접 실행하고 CPC는 cpc up으로 한 프로세스에 띄우는 경로 B로 간다. 이때 서버 켜기/끄기는 논리 스위치로 처리되고 실제 프로세스를 끄고 켜는 시간은 확인하지 못한다. 모델은 Hugging Face가 막혀 있어 ModelScope에서 받는다.

#### 막힌 곳과 해결

pip 설정에 `/etc/pip/constraint.txt`(환경 변수 PIP_CONSTRAINT)가 걸려 있고 이미지의 torch 버전을 고정하고 있었다. vLLM은 자기가 요구하는 torch를 받기 때문에 부딪친다. 이미지 환경을 건드리지 않도록 별도 가상환경(venv)을 만들고 설치할 때만 `unset PIP_CONSTRAINT`를 했다.

## 단계 3. vLLM GPU 단독 추론

### 3-1. vLLM 설치

#### 한 일

```bash
python3 -m venv /mnt/workspace/venv-vllm
source /mnt/workspace/venv-vllm/bin/activate
unset PIP_CONSTRAINT
pip install vllm
pip install modelscope
```

#### 결과

vllm 0.35.0, torch 2.14.0+cu130이 설치됐고 `torch.cuda.is_available()`이 True였다.

### 3-2. 서버 실행과 요청

#### 한 일

```bash
export HF_HUB_OFFLINE=1
nohup vllm serve <모델 로컬 경로> --served-model-name cpc --port 8000 \
  --max-model-len 8192 --gpu-memory-utilization 0.90 --max-num-seqs 32 \
  > /mnt/workspace/logs/vllm0.log 2>&1 &
curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
```

#### 결과

- 가중치 불러오기 약 17초, 엔진 준비(컴파일, KV 캐시 할당, 워밍업) 약 95초였다. KV 캐시는 16.57GiB로 614,400토큰을 담을 수 있다고 로그에 나왔다.
- 요청에 정상 응답했고 model은 cpc, completion_tokens 32였다. 응답이 max_tokens에서 멈춰 finish_reason은 length였다.
- 서버를 띄운 뒤 GPU 메모리는 약 20GiB(0.90 설정)를 차지했다.

#### 막힌 곳과 해결

- 모델 이름(Qwen/Qwen2.5-1.5B-Instruct)으로 서버를 띄우니 엔진은 준비됐는데, 이후 vLLM이 huggingface.co에 모델 정보를 조회하다가 "Network is unreachable"과 재시도(1/5)로 멈췄다. 서버가 열리지 않았다. ModelScope가 내려받은 로컬 폴더 경로를 직접 주고 `HF_HUB_OFFLINE=1`을 켜서 해결했다.
- 서버가 뜰 때까지 기다리는 `until curl ...; do sleep 5; done` 반복문이 서버가 안 열리자 끝나지 않아 터미널을 붙잡았다. Ctrl+C로 끄고 이후에는 횟수를 제한한 `for` 반복문을 썼다. 서버는 `nohup`으로 따로 돌고 있어서 영향이 없었다.

### 3-3. 속도와 전력

#### 한 일

전력과 GPU 사용률을 1초 간격으로 기록하면서 512토큰짜리 요청(`ignore_eos`)을 한 번 보냈다.

#### 결과

- 걸린 시간 4.234초, completion_tokens 512, 약 121 tok/s였다.
- 전력은 54.87W(0%) 뒤에 123.15W, 149.04W, 149.05W, 149.39W(모두 100%)로 올랐고, 끝난 직후 89.67W(0%)로 서서히 내려갔다.
- 약 142W로 4.2초 동안 512토큰이니 에너지는 약 1.2J/토큰으로 어림된다.

#### 의미

요청 하나만으로 A10이 전력 상한(150W)에 가깝게 쓴다. 실험 1의 CPU(0.5B 모델, 단독 약 44 tok/s)와 속도를 직접 비교하려면 같은 모델로 맞춰야 한다. GPU의 강점은 동시 요청이 많을 때라 이 비교는 단계 6에서 한다.

## 단계 4. CPC 마스터와 GPU 워커 기동

### 4-1. CPC 설치와 nvml 센서 확인

#### 한 일

```bash
cd /mnt/workspace && git clone https://github.com/X1ngChui/cpc-platform.git
cd cpc-platform && git checkout 28a8f86
python3 -m venv /mnt/workspace/venv-cpc
source /mnt/workspace/venv-cpc/bin/activate
unset PIP_CONSTRAINT
pip install -e ".[nvml]"
cpc sensors --list
cpc sensors --types nvml
```

#### 결과

nvml 센서가 available이고 gpu0(NVIDIA A10)의 전력, 누적 에너지(J), 사용률이 읽혔다. rapl과 ipmi는 쓸 수 없다. 이때 전력은 55.27W, 사용률 0%였다.

#### 의미

실험 1의 가짜 전력계와 달리 이번 전력은 실측값이다. CPU 전력은 못 재므로 시나리오의 measurement는 nvml만 쓰고 host: excluded로 둔다. 쉬는 상태가 모델을 올리기 전 9.53W(인스턴스를 정지했다 다시 켠 뒤 확인), 올린 뒤 55W여서 서버를 켜 두는 것만으로 드는 전력 차이가 보인다.

### 4-2. 데이터셋 준비

#### 한 일

```bash
python examples/datasets/cn_grid/convert.py --start 2026-01-01 --end 2027-01-01
python examples/datasets/azure_llm.py --variant 2024-conv --zero-output fail
```

#### 결과

cn-grid-2026은 9600행(4개 성)으로 만들어졌다. azure-llm-2024-conv는 DSW에서 받지 못했다.

#### 막힌 곳과 해결

- 처음 azure 내려받기는 ReadTimeout으로 실패했다. curl 이어받기(`-C -`)를 시도했지만 .part 파일이 0바이트였다.
- 확인해 보니 github.com 본 주소는 열리지만, 큰 파일이 넘어가는 release-assets.githubusercontent.com과 2023 파일이 있는 raw.githubusercontent.com(Connection reset)은 DSW에서 막혀 있었다.
- 그래서 실험 1에서 노트북(WSL2)에 만들어 둔 azure-llm-2024-conv(266MB)를 tar로 묶어 JupyterLab 업로드로 올리고 `~/.cache/cpc/datasets`에 풀었다. 실험 1과 같은 부하 기록을 그대로 쓰게 됐다.

### 4-3. 시나리오 작성과 검사

#### 한 일

실험 1의 CPU 사이트 대신 GPU 사이트 gpu1 하나를 둔 시나리오 `/mnt/workspace/exp2/scenario.yaml`을 만들었다. upstream은 `http://127.0.0.1:8000`(container 없음, 논리 스위치), measurement는 nvml이다. 서버 유형 표는 임시 값이고, 쉬는 전력 55W와 낮은 부하의 토큰당 약 8ms만 단계 3 측정값을 반영했다.

```bash
cpc check -s /mnt/workspace/exp2/scenario.yaml
```

#### 결과

Scenario check passed.

### 4-4. 정지 후 재개 확인

인스턴스를 정지했다가 다시 켰을 때 `/mnt/workspace`의 venv 둘과 cpc-platform, `~/.cache/cpc/datasets`의 cn-grid가 그대로 남아 있었다. 실행 중이던 vLLM 서버만 꺼진다. 인스턴스 이름(pod)은 바뀐다. 삭제하면 이 내용이 사라질 수 있으니 정지만 한다.

### 4-5. 마스터와 워커 기동 (cpc up)

#### 한 일

vLLM을 다시 띄운 뒤(인스턴스를 정지했다 켠 후라 꺼져 있었다) 터미널 2에서 cpc up으로 서비스를 올렸다. 서버가 켜져 있는 동안 점유되므로 확인과 요청은 터미널 1에서 했다.

```bash
cpc up -s /mnt/workspace/exp2/scenario.yaml --log-dir /mnt/workspace/exp2/logs
```

#### 결과

grid 9000, site agent gpu1 9101, gateway 8080, controller 9300이 올라왔고 "site gpu1 power sensors: ['nvml']; host part: excluded"가 출력됐다. 로그는 /mnt/workspace/exp2/logs/ 아래 시각별 폴더에 쌓인다.

#### 의미

실험 1에서는 컨테이너 5개와 2개로 나눠 올렸던 마스터와 워커를 이번에는 한 프로세스가 한꺼번에 띄운다. 실험 1에서 가짜 전력계였던 자리를 nvml 센서가 대신한다.

## 단계 5. 게이트웨이로 요청 1건과 라우팅 확인

#### 한 일

```bash
curl -s http://127.0.0.1:9000/healthz
curl -s http://127.0.0.1:8080/readyz
curl -s http://127.0.0.1:9300/readyz
curl -s http://127.0.0.1:9101/readyz
curl -s http://127.0.0.1:9101/state
curl -si http://127.0.0.1:8080/v1/chat/completions -H "Content-Type: application/json" \
  -H "x-cpc-source: east" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
```

#### 결과

- grid는 alive, gateway와 controller와 사이트 에이전트는 ready: true였다. gateway의 usable_sites에 gpu1이 있었고 서비스 사이 누적 오류는 모두 0이었다.
- 사이트 상태는 nodes_on 1, 슬롯 32, queue_limit 128, 평균 처리 시간 추정(est_service_s) 3.9초였다. it_power_w 61.1W, facility_power_w 76.38W(PUE 1.25를 곱한 값), power_scope는 accelerators, energy_coverage는 1.0이었다.
- 요청은 200 OK였고 응답 헤더에 x-cpc-site gpu1, x-cpc-node gpu1-vllm0, x-cpc-route-reason nearest, x-cpc-queue-s 0.0000, x-cpc-service-s 0.2743이 붙었다. 응답 문장은 vLLM 단독 추론과 같았다.

#### 의미

요청이 gateway → 사이트 gpu1(site agent) → vLLM으로 흘러 처리됐고, 실험 1에서 cpu1-llm0로 확인한 것과 같은 흐름이다. 처리 시간 0.2743초는 32토큰에 약 117 tok/s라서, CPC 경로를 거쳐도 vLLM 단독(약 121 tok/s)과 속도 차이가 거의 없다.

## 단계 6. cpc live로 워크로드 재생

#### 한 일

cpc up이 떠 있는 상태에서 --local로 붙어 azure-llm-2024-conv를 100초 재생했다. 요청률(rate-scale)을 바꾸면 요청 집합 자체가 바뀌므로 같은 조건끼리만 비교한다. 서버가 한가한 상태에서 시작했고, 포화된 실행 뒤에는 서버가 한가해질 때까지 기다렸다.

```bash
cpc live -s /mnt/workspace/exp2/scenario.yaml --local --duration 100 --rate-scale <값> \
  --out /mnt/workspace/exp2/results/live-<번호>
cpc compare <결과 폴더들>
```

#### 결과

| rate-scale | 도착 | 처리 | 거부 | SLO 만족 | TTFT 중앙값(초) | TTFT P99(초) | IT 에너지(kWh) | 시설 에너지(kWh) |
|---|---|---|---|---|---|---|---|---|
| 0.05 (live-1) | 364 | 364 | 0 | 100.0% | 0.109 | 0.511 | 0.004 | 0.005 |
| 0.1 (live-3) | 743 | 743 | 0 | 35.9% | 4.173 | 7.240 | 0.005 | 0.006 |
| 0.2 (live-2) | 1467 | 842 | 625 | 6.3% | 16.765 | 19.579 | 0.005 | 0.006 |

비용은 0.007, 0.007, 0.008 CNY, 탄소는 0.003, 0.003, 0.004kg으로 100초라 너무 작아서 읽을 값이 아니다.

#### 의미

- 0.05까지는 대기열이 생기지 않고, 0.1부터는 모든 요청이 몇 초씩 대기열에서 기다려서 TTFT가 4초대가 된다. 0.2에서는 사이트 대기열이 가득 차서 거부가 나온다. 사이트가 요청을 거부하는 기준은 대기열 길이가 queue_limit에 닿는 것이고, queue_limit은 켜진 슬롯 수(32) × queue_limit_per_slot(기본 4.0) = 128이다. 실험 1에서 미확인으로 남겼던 항목의 답이다.
- 이 GPU 한 장의 한계는 초당 약 4\~7건 사이다. 슬롯(32)은 충분한데 처리 속도가 한계에 걸렸다. 이유는 가설로, azure 대화 기록에 입력이 긴 요청이 섞여 앞부분 계산(prefill)이 GPU를 오래 잡기 때문이라고 보고 있다. 요청별 입출력 길이와 지연을 같이 봐야 확인할 수 있다.
- 에너지는 부하가 2배, 4배가 되어도 IT 0.0043에서 0.0051kWh로 조금만 늘었다. A10이 0.05에서도 전력 상한 근처에서 일하고, 쉬는 상태에서도 55W를 먹기 때문이다. 그래서 요청당 에너지는 0.0147Wh에서 0.0078, 0.0075Wh로 줄어든다(결과 summary.json의 wh_per_request, 시설 전력 기준이고 처리된 요청 수로 나눈 값). 몰아서 쓸수록 요청당 에너지가 줄어든다는 점은 에너지 인지 스케줄링에서 의미가 있다.
- 실험 1의 CPU(요청률 0.002에서 요청 2건, 0.006에서 SLO 90%)와 비교하면 같은 SLO를 지키면서 처리한 요청 수가 100배 넘게 차이 나지만, 노트북 CPU의 0.5B와 A10의 1.5B로 모델 크기가 달라서 정확한 배수로 말할 수 없다.

#### 막힌 곳과 해결

compare 출력의 failed 열은 사이트가 거부한 요청(625건)을 같이 센 값이다. cpc live 요약의 failed 0, rejected by sites 625와 같은 건수다.

## 단계 7. 확장/축소 확인 (진짜 서버 1대 + 모의 서버 1대)

### 7-1. 방식 변경

#### 한 일

GPU 한 장에서 vLLM 두 개(포트 8000, 8001)를 띄우고 시나리오의 upstream을 둘로 늘리려 했다. CPC의 설정 검사 코드(src/cpc/config.py의 _check_site)를 확인하니 한 시나리오 안에서 같은 GPU를 두 upstream에 중복 지정하는 것을 막고 있었다(duplicate upstream ids or accelerators). 서버마다 자기 GPU의 전력을 따로 읽는 구조이기 때문이다. 그래서 같은 사이트 gpu1에 모의(emulated) 서버 풀을 하나 더 둔 시나리오(scenario-scale.yaml)로 바꿨다. 모의 서버는 서버 유형 표(전력, 토큰당 시간)로 흉내 내는 서버라 GPU가 필요 없다. cpc check는 통과했다.

#### 의미

확인할 수 있는 것은 서버 수를 정하는 판단(controller), 켜기·끄기 지연(boot_s), 요청 분산이다. 한계는 두 번째 서버의 성능과 전력이 실측이 아니라 표 값이라는 것이다. 실제 GPU 두 장일 때의 결과는 반영하지 못하므로, 논문 결과로 쓰려면 실제 GPU 여러 장으로 다시 실험해야 한다.

### 7-2. 실행

#### 한 일

인스턴스를 다시 켜서(처음에는 재고 부족 오류가 났다가 나중에 시작됐다) vLLM을 로컬 경로로 재기동하고, 서버를 한 대만 켠 채로 시작하도록 cpc up을 실행했다. 서버 수 변화는 5초마다 사이트 상태로 기록했다(poll.sh, nodes.log).

```bash
cpc up -s /mnt/workspace/exp2/scenario-scale.yaml --initial-active 1 --log-dir /mnt/workspace/exp2/logs
cpc live -s /mnt/workspace/exp2/scenario-scale.yaml --local --duration 60 --rate-scale 0.02 --out /mnt/workspace/exp2/results/scale-1-low
cpc live -s /mnt/workspace/exp2/scenario-scale.yaml --local --duration 150 --rate-scale 0.1 --out /mnt/workspace/exp2/results/scale-2-high
cpc live -s /mnt/workspace/exp2/scenario-scale.yaml --local --duration 150 --rate-scale 0.02 --out /mnt/workspace/exp2/results/scale-3-low
```

#### 결과

| 실행 | 도착 | 처리 | SLO 만족 | TTFT 중앙값(초) | TTFT P99(초) | IT 에너지(kWh) | 시설 에너지(kWh) | 요청당(Wh) |
|---|---|---|---|---|---|---|---|---|
| scale-1-low (0.02, 60초) | 81 | 81 | 100% | 0.061 | 0.460 | 0.0020 | 0.0025 | 0.0313 |
| scale-2-high (0.1, 150초) | 1118 | 1117 | 59.2% | 0.875 | 6.446 | 0.0085 | 0.0106 | 0.0095 |
| scale-3-low (0.02, 150초) | 205 | 205 | 100% | 0.057 | 0.468 | 0.0055 | 0.0069 | 0.0338 |

- scale-2-high에서 거부는 0건이었고 실패가 1건 있었다. 요청 기록(requests.parquet)으로 보면 진짜 서버(gpu1-vllm0)가 987건, 모의 서버(gpu1-emu-00)가 130건 처리했다. 라우팅 이유는 nearest 561건, overflow_wait_exceeded 556건이었다.
- 컨트롤러 타임라인(controller 로그와 5초 간격 상태 기록):
  - 10:21:32 목표 서버 수가 2가 되어 모의 서버 부팅이 시작됐다(boot_s 60초). 그동안 대기열이 최대 42까지 쌓였다.
  - 두 번째 서버가 켜지자 대기열이 몇 초 안에 0으로 줄었다.
  - 약 30초 뒤인 10:23:02에 다시 1대로 줄이는 결정(draining)이 나왔다.
  - 10:23:32에 다시 부팅을 시도했다가 10:24:02에 취소했다.
  - 부하가 내려간 뒤에는 1대로 안정되었다(nodes.log 끝부분은 on 1).

#### 의미

- 기본 정책(reactive)의 모양이 그대로 보였다. 늘릴 때는 즉시 판단하지만 부팅 지연(60초) 때문에 그만큼 늦게 효과가 나서, 그 사이 SLO가 깎인다. 줄일 때는 대기 시간(dwell) 없이 판단 주기(30초)마다 한 대씩 줄여서, 부하가 오르내리면 켰다 껐다를 반복한다(진동).
- 서버 1대일 때(단계 6, 같은 요청률 0.1) SLO 35.9%, TTFT 중앙값 4.17초였던 것이 59.2%, 0.875초로 좋아졌다. 다만 100초와 150초로 실행 시간이 다르고 한 번씩만 돌려서 정확한 비교는 아니다.
- 부팅 지연과 진동은 에너지 인지 스케줄링 알고리즘에서 개선할 지점이다. 사전에 켜 두기나 줄일 때의 대기 시간 같은 아이디어가 여기서 나온다.
- 요청당 에너지는 저부하(0.03Wh)가 고부하(0.0095Wh)보다 세 배 정도 크다. 단계 6과 같은 경향이다. 모의 서버의 전력은 표 값이라 이 수치는 절대값이 아니라 흐름을 보는 용도다.

#### 막힌 곳과 해결

- 인스턴스를 시작할 때 "ecs.gn7i-c8g1.2xlarge is not enough currently"(재고 부족) 오류가 났다. 일시적이었고 기다리니 시작됐다. 재시도 외에 정지 상태에서 사양 변경(V100은 14.553 CU/h)이나 다른 리전(환경을 다시 만들어야 함)이 대안이다.
- 고부하 중 요청 1건이 실패했다. 게이트웨이 로그에는 upstream_error(ReadError)가 남아 있고 시각이 draining 결정 직후(약 10:23:14)와 겹치지만, 원인이라고 확인한 것은 아니다. 미확인으로 둔다.
- 5초 간격 기록용 반복문을 pkill로 끄려 했지만 끄지 못해서, 스크립트(poll.sh)로 만들고 프로세스 번호로 끄는 방식으로 바꿨다.

### 7-3. 결과 파일

experiments/gpu-inference/results/ 아래에 실행별 summary.json, timeseries.csv, decisions.jsonl, run.yaml, datapackage.yaml과 nodes.log, poll.sh, live 로그를 두었다. 용량이 큰 gateway.jsonl과 requests.parquet은 저장소에 넣지 않았고, 필요하면 DSW(/mnt/workspace/exp2/results)나 내려받은 원본에 있다.

## 배운 점

- DSW 무료 체험(공용 자원)에는 Docker 데몬이 없어서 경로 B로 가야 했다.
- 이 환경의 네트워크는 GitHub 본 주소, PyPI(알리바바 미러), ModelScope만 믿을 수 있고 Hugging Face와 GitHub 파일 서버는 막혀 있다. 큰 파일은 노트북에서 받아 올리는 편이 빠르다.
- vLLM은 모델 이름으로 띄우면 Hugging Face 조회에서 멈추므로 로컬 경로와 `HF_HUB_OFFLINE=1`을 쓴다.
- 무한 대기 반복문(until)은 터미널을 붙잡는다. 횟수를 제한한다.
- 인스턴스는 켜 두기만 해도 무료 체험 시간이 줄어서 쓰고 나면 바로 정지한다.
- 부하를 올려 가며 재생하면 한계가 어디인지 보인다. 0.05에서는 여유, 0.1에서는 대기열, 0.2에서는 거부였다. 포화된 실행 뒤에는 서버가 한가해질 때까지(busy 0, queue_len 0) 기다린 뒤 다음 실행을 한다.
- 이 GPU는 일이 적어도 전력을 먹기 때문에(쉬는 상태 55W) 몰아서 쓸수록 요청당 에너지가 줄어든다.
- 계획을 세울 때는 도구의 설정 검사 규칙(같은 GPU 중복 금지)을 코드에서 먼저 확인하면 막다른 길을 피할 수 있다.
- 반응형 정책은 늘릴 때 부팅 지연만큼 늦고, 줄일 때 대기 시간이 없어 진동한다. 확장/축소를 평가할 때는 평균 지표만이 아니라 서버 수의 시간 변화를 같이 봐야 한다.
- 요약 표의 에너지는 반올림 값이라 요청당 에너지를 구할 때는 summary.json의 정확한 값을 써야 한다.
- 무료 GPU 인스턴스는 재고가 모자랄 때가 있어 시작이 막힐 수 있다. 정지 후 15일이 지나면 무료 시스템 디스크가 삭제되므로 결과는 그 전에 내려받는다.
