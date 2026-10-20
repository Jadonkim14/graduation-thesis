# Docker Compose 및 추론 서버 구성

#### 요약

두 Compose 파일은 NVIDIA GPU에서 Qwen 모델을 실행하는
vLLM 추론 서버(推理服务器)의 배포 설정(部署配置)이다.

vLLM은 모델을 불러오고 요청을 받아 추론(推理)을 수행한 뒤
결과를 반환하는 소프트웨어이다.

두 파일에는 vLLM 서비스만 정의되어 있다.
HwGauge, Prometheus, 에너지 측정 프록시(代理)는 별도로 실행해야 한다.

#### 공통 설정

| 항목 | 의미 |
|---|---|
| image | vllm/vllm-openai:latest 이미지(镜像) 사용 |
| container_name | 컨테이너(容器) 이름은 vllm-server |
| GPU 설정 | NVIDIA GPU 1개 사용 요청 |
| ports: 8000:8000 | 호스트(宿主机)의 8000번 포트(端口)를 컨테이너의 8000번 포트에 연결 |
| volumes | 호스트의 Hugging Face 모델 캐시(模型缓存)를 컨테이너와 공유 |
| shm_size: 16gb | 컨테이너의 공유 메모리(共享内存) 공간을 16GB로 설정 |
| restart: always | 자동 재시작 정책(自动重启策略) |

shm_size는 GPU 메모리(显存)의 용량을 설정하는 항목이 아니다.

#### 두 파일의 차이

| 항목 | docker-compose.yaml | deploy2/docker-compose.yml |
|---|---|---|
| 모델 | Qwen2.5-7B-Instruct-GPTQ-Int4 | Qwen2.5-7B-Instruct |
| 양자화(量化) | GPTQ 4비트 양자화 모델 | 별도 양자화 표기 없음 |
| 최대 문맥 길이(最大上下文长度) | 16,384 Token | 32,768 Token |
| GPU 메모리 사용 비율(显存使用比例) 설정 | 0.9 | 0.95 |
| 연산 자료형(计算数据类型) | float16 | float16 |
| runner | pooling 명시 | 별도 지정 없음 |
| enforce-eager | 없음 | 사용 |
| trust-remote-code | 없음 | 사용 |
| NVIDIA runtime 명시 | 없음 | 있음 |
| Attention backend 환경변수(环境变量) | XFORMERS 지정 | 관련 줄은 주석 처리 |
| NCCL P2P 비활성화 | 적용 | 관련 줄은 주석 처리 |

양자화 방식과 연산 자료형은 구분해야 한다.
GPTQ 4비트 모델에서도 dtype을 float16으로 지정할 수 있다.

두 파일은 같은 컨테이너 이름과 호스트 포트를 사용하므로
동시에 실행하면 충돌한다.

#### 주요 실행 옵션

- --max-model-len:
  입력과 출력을 합친 최대 문맥 길이(最大上下文长度).

- --gpu-memory-utilization:
  vLLM 인스턴스가 사용할 GPU 메모리 비율 설정.
  GPU 연산 이용률(GPU计算利用率)을 뜻하지 않는다.

- --enforce-eager:
  CUDA Graph를 사용하지 않고 즉시 실행(即时执行, Eager)을 강제한다.

- --trust-remote-code:
  모델 저장소(模型仓库)가 제공하는 커스텀 코드의 실행을 허용한다.

- --runner pooling:
  pooling 유형의 모델 실행기(模型运行器)를 지정한다.
  출력 Token 생성 실험과의 적합성은 추가 확인이 필요하다.

#### 용어 설명

- 이미지(镜像, Image):
  프로그램과 실행에 필요한 환경을 담은 패키지.

- 컨테이너(容器, Container):
  이미지를 바탕으로 만들어 실행하는 격리된 공간(隔离空间).
  호스트 컴퓨터의 하드웨어 자원을 사용한다.

- Docker:
  이미지와 컨테이너를 관리하는 도구.

- Docker Compose:
  컨테이너의 이미지, 자원, 연결, 실행 옵션 등을 정의하고
  실행하는 도구. .yaml과 .yml은 같은 형식이다.

- vLLM:
  LLM을 불러오고 추론 요청(推理请求)을 처리하는 소프트웨어.

- Qwen:
  입력을 처리하고 답변을 생성하는 AI 모델.

- 즉시 실행(即时执行, Eager):
  연산을 요청할 때마다 실행하는 방식.

- CUDA Graph:
  GPU 연산 흐름을 기록해 두고 재실행하여
  반복적인 실행 지시 비용(启动开销)을 줄이는 기술.

#### 전체 시스템에서의 역할

| 구성요소 | 역할 |
|---|---|
| 실험 Python 코드 | 입력·출력 Token 길이를 바꾸며 요청 전송 |
| 프록시(代理) | 요청 전달, 시간·Token 기록 및 에너지 계산 |
| vLLM | Qwen 모델을 이용한 실제 추론 수행 |
| HwGauge | GPU 등 하드웨어의 전력(功率) 측정 |
| Prometheus | 전력 시계열 데이터(时间序列数据) 저장 및 조회 |

이 두 Compose 파일은 위 구성 중 vLLM의 실행을 담당한다.

#### HwGauge 빌드와 실행

- 빌드 시 설정(编译时配置)은 프로그램에 포함할 기능을 결정한다.
- 실행 시 설정(运行时配置)은 수집 간격·출력 여부 등 사용 방법을 결정한다.
- 빌드에서 제외한 기능은 실행 인수만으로 활성화할 수 없다.
- 수집 백엔드(采集后端)와 출력 방식(输出方式)은 따로 선택한다.
  예: NVML로 GPU 지표를 수집하고 CSV로만 저장할 수 있다.

#### 문서와 코드의 차이

HwGauge-Ascend/HwGauge/main.cpp에서 확인한 내용:

- 기본 수집 간격(默认采集间隔): 5초
- --interval의 단위: 초

인수인계 문서의 기본 100ms 설명과 다르므로,
실행 설정은 해당 버전의 코드를 기준으로 확인한다.

#### 미해결 질문

- 두 Compose 파일 중 실제 실험에 사용한 것은 무엇인가?
- 루트 파일의 --runner pooling은 출력 Token 생성 실험의 목적과 맞는가?
- deploy2에서 --enforce-eager를 사용한 이유는 무엇인가?
- latest로 지정된 vLLM 이미지의 실제 실험 당시 버전은 무엇인가?
