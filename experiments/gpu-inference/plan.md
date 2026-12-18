# 실험 2 계획서: GPU 한 장에서 CPC 추론과 라우팅 확인

작성일 2026-12-11 · 상태: 단계 1\~7 실행 완료(2026-12-18), 실제 실행에 맞춰 정정함. 실행 기록은 [notes.md](notes.md)

## 1. 배경

- 선배가 정한 실습 순서는 (1) 마스터/워커 통신 + CPU 추론, (2) NVIDIA GPU 서버에서 GPU 추론 + 라우팅·확장/축소 확인이다. (1)은 실험 1(experiments/cpu-inference)에서 끝냈고, 이 문서는 (2)의 첫 부분을 다룬다.
- 이번 단계는 GPU 한 장으로 GPU 환경과 vLLM에 익숙해지는 단계다. 논문 결과가 아니라 공부용이므로, 확장/축소(1→2→1)도 진짜 GPU 서버 한 대에 모의 서버 한 대를 더해 흉내 내어 해 본다(6절).
- GPU는 알리바바 클라우드 PAI의 무료 체험 DSW(A10 한 장)를 썼다.
- 사용 코드: cpc-platform v0.4.2 (커밋 28a8f86), 실험 1과 같다.

## 2. 목표

1. DSW에서 A10 인스턴스를 만들고, GPU·Docker·네트워크 조건을 점검해 어떤 방식으로 CPC를 띄울지 정한다.
2. vLLM으로 GPU 단독 추론을 확인한다.
3. CPC 마스터와 GPU 워커(사이트 에이전트 + vLLM)를 띄우고, 게이트웨이 → 사이트 에이전트 → vLLM 경로로 요청을 처리한다.
4. 실험 1에서는 의미가 없었던 전력값을 이번에는 nvml로 실제 측정해 기록한다.
5. 짧은 워크로드 재생(cpc live)으로 라우팅이 정상인지 확인하고 기록을 남긴다.
6. 진짜 서버(vLLM, A10 한 장) 한 대에 모의 서버 한 대를 더해, 확장/축소(1→2→1)가 어떻게 동작하는지 흐름을 익힌다.

이번 실험에서 하지 않는 것: 실제 GPU 여러 장, 정책 비교, cpc measure로 서버 유형 생성.

## 3. 실험 1과 달라지는 점

| 항목 | 실험 1 | 실험 2 |
|---|---|---|
| 실행 장소 | 노트북 WSL2 | 알리바바 PAI DSW (A10 24GB 한 장) |
| 추론 엔진 | llama.cpp (CPU, GGUF) | vLLM (GPU) |
| 워커 실행 | docker-compose.cpu.yml | Docker 없이 vLLM 직접 실행 + cpc up (경로 B) |
| 전력 측정 | 가짜 전력계(고정값) | nvml (GPU 전력만, host: excluded) |
| 모델 | Qwen2.5-0.5B Q4 GGUF | Qwen2.5-1.5B-Instruct (ModelScope) |

## 4. 가장 큰 불확실성: DSW에서 Docker를 쓸 수 있는가

CPC의 GPU 사이트 스택은 Docker를 전제로 한다. 사이트 에이전트가 Docker 소켓으로 vLLM 컨테이너를 켜고 끈다. 그런데 DSW는 그 자체가 컨테이너 안의 노트북 환경이다.

알리바바 문서("在DSW中使用Docker")에 따르면 DSW 안에서 Docker를 쓰려면 인스턴스를 만들 때 자원 쿼터(资源配额) 방식을 고르고 多容器隔离(DinD) 스위치를 켜야 한다. 무료 체험은 공용 자원(公共资源)으로 만들기 때문에 Docker가 안 될 가능성이 높다. 또 Docker가 되더라도 Docker Hub 이미지는 기본으로 받을 수 없고, --privileged 같은 옵션은 막혀 있으며, 재시작하면 하위 컨테이너와 이미지가 사라진다.

그래서 단계 2에서 실제로 확인한 뒤 경로를 골랐다. 결과: 무료 체험(공용 자원) 인스턴스에는 Docker 데몬이 없어서 경로 B로 진행했다.

- 경로 A (Docker 가능): 실험 1과 같이 control-stack, site-stack을 compose로 띄운다.
- 경로 B (Docker 불가): Docker 없이 실행한다. vLLM은 DSW 안에서 프로세스로 직접 띄우고, CPC는 cpc up(모든 서비스를 한 프로세스로 실행)으로 띄운다. 시나리오의 upstream에서 container를 빼면 서버 on/off는 컨테이너 대신 논리 스위치로 처리된다(src/cpc/config.py 253행). 이 경우 서버를 실제로 끄고 켜는 동작은 확인할 수 없으므로 기록에 밝힌다.

경로 B에서는 마스터와 워커가 같은 DSW 안에 함께 있게 된다. 노트북 마스터 + DSW 워커 구성은 DSW로 들어오는 연결이 어려워 이번에는 하지 않는다.

다른 대안(쓰지 않았음): DSW에서 Docker가 안 되고 경로 B도 막히면, Docker를 쓸 수 있는 VM형 GPU 대여(예: 알리바바 ECS GPU 인스턴스, 다른 클라우드의 GPU VM)나 CloudLab 같은 연구용 베어메탈을 쓴다.

## 5. 실행 단계

### 단계 1. GPU 환경 확보 (무료 체험 수령, DSW 인스턴스 생성)

1. 알리바바 클라우드 계정 실명 인증을 확인한다.
2. free.aliyun.com 에서 PAI-DSW 무료 체험을 받는다(立即试用). DSW/DLC/EAS를 한 번도 쓴 적 없는 계정만 받을 수 있고, 체험은 인스턴스를 만들기 전에 받아야 한다.
3. PAI 콘솔에서 리전(상하이 또는 항저우)을 고르고 워크스페이스를 만든다(기본 워크스페이스면 됨).
4. 交互式建模(DSW) → 새 인스턴스: 자원 유형 公共资源, 사양은 免费试用 탭의 ecs.gn7i-c8g1.2xlarge(A10 1장, 8 vCPU, 30GiB, 显存 24GB), 이미지는 공식 GPU 이미지(pytorch 2.7 cu128 계열을 의도했고 vLLM은 들어 있지 않았다), 시스템 디스크는 무료 범위(100GB)를 넘지 않게 한다.
5. 인스턴스가 실행 중이 되면 JupyterLab의 터미널을 연다.
6. 바로 nvidia-smi 한 줄로 GPU가 보이는지만 확인하고, 다음 단계로 넘어가지 않을 거면 정지한다.

비용 주의: 체험은 750 CU-Hour, 3개월이다. A10은 시간당 약 6.99 CU를 쓰므로 실제 사용 시간은 약 107시간이다. 켜 두기만 해도 소모되고, 체험이 끝난 뒤 켜져 있으면 종량제로 과금된다. 쓰지 않을 때는 반드시 정지한다. 사용량은 비용 센터의 我的试用 페이지에서 본다.

완료(2026-12-11): 인스턴스 생성, nvidia-smi에 A10 표시, 정지 방법 확인. 정지하면 무료 시스템 디스크가 15일 뒤 삭제되므로 그 전에 결과를 내려받는다.

### 단계 2. 환경 점검 (경로 A/B 결정)

```bash
nvidia-smi                                   # GPU, 드라이버, CUDA 버전, 전력(Power) 칸이 숫자로 나오는지
nvidia-smi --query-gpu=power.draw --format=csv
nproc && free -h && df -h
python3 --version
pip show vllm torch 2>/dev/null | grep -E "Name|Version"
which docker && docker version && docker info | head -20   # 경로 A/B 판단
curl -sI https://github.com | head -1
curl -sI https://modelscope.cn | head -1
curl -sI https://huggingface.co | head -1
```

완료(2026-12-13): 경로 B 결정(Docker 데몬 없음), 모델은 ModelScope(Hugging Face는 막힘), nvml 전력값 읽힘(쉬는 상태 9.96W). pip은 알리바바 미러이고 PIP_CONSTRAINT가 이미지의 torch를 고정해서 별도 venv와 unset PIP_CONSTRAINT가 필요했다.

### 단계 3. vLLM GPU 단독 추론

- vLLM 전용 venv(venv-vllm)에 vLLM 0.35.0을 설치하고, 경로 B로 직접 띄운다. 모델은 Qwen2.5-1.5B-Instruct로 작게 시작했고 7B로는 올리지 않았다.
- 모델 이름으로 띄우면 Hugging Face 조회에서 멈추므로, ModelScope가 받은 로컬 폴더 경로와 HF_HUB_OFFLINE=1을 쓴다.

```bash
HF_HUB_OFFLINE=1 vllm serve <ModelScope 모델 로컬 경로> \
  --served-model-name cpc --port 8000 --max-model-len 8192 \
  --gpu-memory-utilization 0.90 --max-num-seqs 32
curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
```

완료(2026-12-13): 512토큰 4.23초(약 121 tok/s), 생성 중 전력 약 149W, 약 1.2J/토큰(어림).

### 단계 4. CPC 마스터와 GPU 워커 기동

- 시나리오: 실제 사이트 하나(gpu1), pool profile은 gpu-server(임시 값), upstream은 단계 3의 vLLM 주소, max_inflight는 --max-num-seqs와 맞춘다. measurement는 {sensors: [{type: nvml}], host: excluded}.
- 경로 B: upstream에서 container를 빼고 cpc up -s scenario.yaml 로 기동했다(경로 A는 쓰지 않음).
- 데이터셋: cn-grid-2026은 DSW에서 만들었다. azure-llm-2024-conv는 DSW에서 GitHub 파일 서버가 막혀 받지 못해서, 노트북에 있던 것을 tar로 묶어 JupyterLab 업로드로 올렸다.

완료(2026-12-16): cpc check 통과, 사이트 에이전트·게이트웨이·컨트롤러 readyz, 사이트 상태에 upstream healthy.

### 단계 5. 게이트웨이로 요청 1건과 라우팅 확인

게이트웨이 8080의 /v1/chat/completions(model: cpc)로 요청을 보내고, 응답 헤더와 사이트 에이전트 state로 요청이 GPU 사이트로 갔는지 확인한다. 스트리밍 요청은 따로 하지 않았다.

완료(2026-12-16): 응답 헤더 x-cpc-site gpu1, x-cpc-node gpu1-vllm0, 처리 시간 0.2743초, 사이트 상태의 IT 전력 61.1W.

### 단계 6. 짧은 워크로드 재생 (cpc live)

실험 1처럼 100초(--duration 100)로 azure 워크로드를 재생하고 결과 패키지를 남긴다. 요청률(rate-scale)을 0.05, 0.1, 0.2로 바꿔 세 번 돌려서 한계를 찾았다. 모델이 달라서 실험 1(CPU)과 정확한 배수 비교는 하지 않는다. 전력은 이번에는 실측값이다.

완료(2026-12-16): 한계는 초당 약 4\~7건, 0.05는 SLO 100%, 0.1은 35.9%, 0.2는 6.3%(거부 625건). 에너지는 부하가 늘어도 거의 늘지 않아 요청당 에너지가 줄었다.

### 단계 7. 확장/축소 흉내 (진짜 서버 1대 + 모의 서버 1대)

처음에는 GPU 한 장에서 vLLM을 두 개 띄우려 했으나, CPC 설정 검사가 같은 GPU를 두 upstream에 중복 지정하는 것을 막는다(src/cpc/config.py의 _check_site, duplicate upstream ids or accelerators). 서버마다 자기 GPU의 전력을 따로 읽는 구조이기 때문이다. 그래서 같은 사이트에 모의(emulated) 서버 풀을 하나 더 둔다. 모의 서버는 서버 유형 표(전력, 토큰당 시간)로 흉내 내는 서버라 GPU가 필요 없다.

- 시나리오: 단계 4의 시나리오에 풀을 하나 추가한다(backend: emulated, count: 1, profile은 gpu-server). 사이트 gpu1은 진짜 풀(vLLM 한 대)과 모의 풀(한 대)로 서버 두 대를 가진다.
- 기동: 시작할 때 서버 한 대만 켜도록 cpc up에 --initial-active 1을 준다. 서버 수 변화를 5초마다 사이트 상태(nodes_on, nodes_booting, nodes_draining, busy, queue_len)로 기록한다.
- 부하: 낮음 → 높음 → 낮음으로 cpc live를 이어서 세 번 돌린다(예: 요청률 0.02로 60초, 0.1로 150초, 0.02로 150초).
- 예상(실행 전에 세운 것): 기본 정책(reactive)은 필요한 서버 수를 (초당 도착 요청 수 × 평균 처리 시간, 또는 처리 중과 대기 중 요청 수 중 큰 값) ÷ (슬롯 32 × 목표 사용률 0.6)의 올림으로 정한다. 단계 5의 평균 처리 시간 추정 3.9초를 쓰면 초당 약 4.9건을 넘을 때 2대가 필요하다고 판단해야 하고, 켜는 데는 boot_s 60초가 걸리며, 부하가 줄면 판단 주기(30초)마다 한 대씩 줄어야 한다.
- 확인할 것: 서버 수가 1→2→1로 바뀌는 시점과 예상의 차이, 켜지는 동안(booting)의 요청 처리, 요청이 진짜 서버와 모의 서버에 나뉘는지, 모의 서버가 켜진 구간의 전력과 요청당 에너지.
- 경로 B에서는 진짜 서버의 on/off가 논리 스위치라 vLLM 프로세스는 계속 떠 있다. 모의 서버의 켜기·끄기는 boot_s에 따라 모사된다.

이 방식의 한계: 두 번째 서버의 성능과 전력이 실측이 아니라 서버 유형 표 값이다. 실제 GPU 두 장일 때의 처리량·지연·전력은 반영하지 못하므로, 논문 결과로 쓰려면 실제 GPU 여러 장(또는 서버 여러 대)으로 다시 실험해야 한다.

완료(2026-12-18): 서버 수 변화 기록(nodes.log), 요청이 진짜 서버 987건과 모의 서버 130건으로 나뉨, 한계를 notes.md에 적음. 실제로는 1→2로 늘어난 뒤 약 30초 만에 다시 줄이는 결정이 나와 켰다 껐다 하는 진동이 있었다(예상과의 차이). 자세한 내용은 notes.md 단계 7.

### 단계 8. 기록 수집과 정리

로그, 상태, 결과를 내려받고(DSW는 정지 후 15일이 지나면 시스템 디스크가 삭제됨) notes.md에 단계별로 기록한다. 마지막에 인스턴스를 정지하고, 더 쓰지 않으면 삭제한다. 결과는 experiments/gpu-inference/results/에 요약 파일 위주로 두었다.

## 6. 확장/축소를 모의 서버로 하는 이유와 후속

- 이번 실험은 공부용이라 흐름을 익히는 것이 목적이다. 그래서 GPU 두 장을 구하지 않고, 진짜 서버 한 대에 모의 서버 한 대를 더해 확장/축소를 흉내 낸다(단계 7).
- 한 GPU에 vLLM 두 개를 올리는 방식은 CPC 설정 검사가 막아서 쓸 수 없다.
- 논문에 쓸 결과가 필요해지면 실제 GPU 여러 장으로 다시 실험한다. 그때 쓸 곳은 학교 GPU 서버, 클라우드 GPU VM, CloudLab 등을 선배와 정한다.

## 7. 선배에게 물을 것 (실험 2)

1. GPU 한 장(DSW, Docker 없을 수 있음)으로 하는 이번 단계 범위가 괜찮은지.
2. 확장/축소를 진짜 서버 1대 + 모의 서버 1대로 확인해도 되는지, 논문용 실험을 할 때 GPU 수와 학교 서버 사용 가능 여부.
3. 경로 B(cpc up, 논리 스위치)로 해도 라우팅 확인으로 인정되는지.

## 참고

- PAI 무료 체험 안내: https://help.aliyun.com/zh/pai/getting-started/free-trial-guide
- DSW에서 Docker 사용: https://help.aliyun.com/zh/pai/using-docker-in-dsw
