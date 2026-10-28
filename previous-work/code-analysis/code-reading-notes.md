# 교수님 전달 코드 읽기 노트
## 학습 범위

- 대상: 10월 19일 받은 previous-work/code-analysis/HwGauge/ 자료.
- 목적: 요청 한 건이 처리되고 전력 데이터가 에너지 CSV로 기록되는 흐름을 코드와 연결해 설명하기.
- 12개 파일의 핵심 경로를 코드와 대화로 한 차례 살펴봤다. 빌드·실행·수정 검증은 하지 않았다.
- 파일 수보다 구성요소의 역할, 호출 관계, 데이터 흐름을 이해하는 데 집중한다.
## 전체 구성
```text
[추론 요청·응답]
벤치마크 → 프록시 → vLLM → 모델 추론
벤치마크 ← 프록시 ← vLLM ← 생성 결과

[전력 수집·에너지 계산]
하드웨어 ← HwGauge가 전력·이용률 등을 조회
HwGauge ← Prometheus가 지표를 주기적으로 가져와 시계열 저장
Prometheus ← 프록시가 요청 시작~종료 구간의 전력 조회
프록시 → 전력 적분 → 에너지 CSV 기록 시도
```
| 구성요소 | 역할 |
|---|---|
| 벤치마크 | 입력을 준비하고 실험용 추론 요청을 전송 |
| 프록시 | 요청 전달, 시작·종료 시각 기록, 전력 조회·에너지 계산 |
| vLLM | 모델을 실행해 답변과 Token 사용량 등을 반환 |
| HwGauge | 하드웨어의 전력·이용률 등을 수집해 외부에 제공 |
| Prometheus | 지표를 주기적으로 가져와 타임스탬프가 붙은 시계열 데이터로 저장 |

프록시는 요청별 에너지를 하드웨어에서 직접 읽는 것이 아니라, 요청 시간 구간의 전력을 이용해 계산한다. 다른 작업이 동시에 실행되면 그 전력이 함께 포함될 수 있다는 점은 측정 코드에서 추가로 살펴본다.
## 읽기 범위

| 순서 | 파일 | 살펴볼 내용 |
|---:|---|---|
| 1 | deploy2/sweep_benchmark.py | Token 길이 조합·입력 준비·추론 요청 |
| 2 | deploy2/vllm_proxy.py | 요청 전달·시간 기록·에너지 계산·CSV |
| 3 | deploy2/prometheus.yml | 수집 대상과 주기 |
| 4 | deploy2/docker-compose.yml | vLLM 실행과 포트·모델 설정 |
| 5 | HwGauge-Ascend/HwGauge/main.cpp | 시작·설정·수집기 등록 |
| 6 | HwGauge-Ascend/HwGauge/Exposer/Exposer.hpp | 수집기 관리 구조 |
| 7 | HwGauge-Ascend/HwGauge/Exposer/Exposer.cpp | 수집 반복·종료 |
| 8 | HwGauge-Ascend/HwGauge/Collector/GPUCollector/GPUCollector.hpp | GPU 수집기 타입 연결 |
| 9 | HwGauge-Ascend/HwGauge/Collector/Base/DeviceCollector.hpp | 공통 조회·출력 흐름 |
| 10 | HwGauge-Ascend/HwGauge/Collector/GPUCollector/NVML.hpp | GPU 백엔드 인터페이스 |
| 11 | HwGauge-Ascend/HwGauge/Collector/GPUCollector/NVML.cpp | 실제 하드웨어 조회 |
| 12 | HwGauge-Ascend/HwGauge/Collector/GPUCollector/GPUPrometheus.cpp | GPU 값을 Prometheus 지표로 출력 |

교수님 전달 폴더 기준으로 총 12개이며, 모두 코드와 노트로 한 차례 살펴봤다. 실행 검증은 아직 하지 않았다.

## sweep_benchmark.py

대상: previous-work/code-analysis/HwGauge/deploy2/sweep_benchmark.py
### 역할

입력·출력 Token 길이를 바꿔 가며 프록시에 추론 요청을 자동으로 보내는 실험 클라이언트다. 입력과 출력 길이에 따른 시간·에너지 차이를 살펴보기 위한 요청을 만든다. 이 파일 자체는 에너지를 계산하거나 에너지 CSV를 저장하지 않는다.
### 현재 설정

| 항목 | 값 또는 의미 |
|---|---|
| PROXY_URL | http://localhost:8080/v1/completions — 프록시 주소, 포트 8080 |
| MODEL_NAME | Qwen/Qwen2.5-7B-Instruct |
| CONTAINER_NAME | vllm-server — 토크나이저 코드를 실행할 컨테이너 |
| 입력·출력 목표 | 각각 128~2048, 간격 128로 16종류 |
| REPEATS | 조합당 1회 |
| 전체 요청 계획 | 16 × 16 × 1 = 256회 |
| COOLDOWN_SEC | 마지막 요청을 제외하고 요청 사이에 3초 대기 |
### 주요 함수와 연결
```text
run_sweep()
  ├─ product()로 입력·출력 길이의 모든 조합 생성
  ├─ get_prompt(n, rep)로 입력을 미리 준비
  │    └─ 캐시에 없으면 make_exact_prompt(n)
  │         └─ 컨테이너에서 _TOKENIZER_SCRIPT 실행
  └─ 조합별로 반복
       ├─ get_prompt(n, rep)로 캐시의 입력 재사용
       ├─ send_request(prompt, m)
       ├─ 실제 Token 수·소요 시간 출력
       └─ 다음 요청 전 3초 대기
```
- run_sweep(): 실험 준비와 순차 요청 전송을 관리한다.
- get_prompt(n_tokens, rep): 입력 길이·반복 번호를 키로 프롬프트를 캐시한다.
- make_exact_prompt(n_tokens): 컨테이너 안의 토크나이저로 입력을 만들고 출력 문자열을 가져온다.
- send_request(prompt, output_tokens): 프록시에 POST 요청을 보내고 JSON 응답을 반환한다. 예외가 나면 오류를 출력하고 None을 반환한다.
### HTTP 요청과 payload
```python
resp = requests.post(PROXY_URL, json=payload, timeout=600)
```
POST는 데이터를 보내 서버에 처리를 요청하는 HTTP 메서드다. 여기서는 프롬프트 등 요청 내용을 JSON 형식으로 프록시에 보내며, requests의 timeout을 600초로 설정한다.

| payload 항목 | 의미 |
|---|---|
| model | 사용할 추론 모델 지정 |
| prompt | 모델에 넣을 입력 문자열 |
| max_tokens, min_tokens | 같은 값으로 설정해 목표 출력 길이를 요청 |
| ignore_eos | EOS를 무시하도록 요청하는 옵션 |
| stream | False로 설정. 스트리밍 응답을 요청하지 않음 |

응답에서는 usage.prompt_tokens가 실제 입력 Token 수이고, usage.completion_tokens가 실제 출력 Token 수다. 목표 입력이 128인데 prompt_tokens가 130이면 실제 입력이 목표와 다른 것이다.
### 캐시를 쓰는 이유

_prompt_cache의 키는 (n_tokens, rep)다. 출력 길이는 키에 포함되지 않는다. 입력 길이와 반복 번호가 같으면 출력 길이가 달라도 같은 프롬프트를 사용한다.

run_sweep()은 요청 전송 전에 프롬프트를 미리 만들어 둔다. 따라서 이후 요청 반복문에서 get_prompt()를 다시 호출할 때는 캐시에서 가져온다.
### _TOKENIZER_SCRIPT는 주석이 아니다

삼중 따옴표로 감싼 여러 줄 문자열이며, 나중에 실행할 Python 코드를 담고 있다.

1. .format()으로 tokenizer_name, n_tokens 등의 빈칸을 채운다.
2. subprocess.run()이 docker exec를 통해 실행 중인 컨테이너 안에서 python3 -c script를 실행한다.
3. 컨테이너의 코드가 print(text)로 출력한 내용을 result.stdout으로 가져온다.

이는 추론 요청 단계가 아니라 입력 준비 단계다.
### Token 길이 확인 과정

무작위 Token ID 생성 → decode()로 문자열 변환 → encode()로 다시 토큰화 → actual과 목표 비교·조정.

문자열로 바꿨다가 다시 토큰화하면 개수가 달라질 수 있다. len(text)는 문자 수이며, 비교해야 할 Token 수는 actual이다.
### 주의할 점

- 최대 20회 시도해도 목표 길이에 도달하지 못하면 마지막 문자열을 그대로 출력한다. 함수 이름과 달리 목표 Token 수를 항상 보장하지 않는다.
- 준비 단계에서 확인한 Token 수와 서버가 보고한 실제 입력 Token 수가 같다고 가정하지 않는다.
- 실제 Token 수를 출력하지만 목표와의 일치를 자동 판정하거나 불일치 시 재시도하지 않는다.
- 3초 대기는 고정 시간이다. 실제 GPU가 유휴 상태인지 검사하지 않는다.
- 현재 반복 횟수가 1이므로 같은 조합의 측정 편차를 평가할 수 없다.
- 마지막 완료 문구는 개별 요청 실패가 있어도 출력된다. 에너지 CSV 저장 성공을 확인하는 코드도 아니다.
- 마지막 안내는 energy_results.csv와 약 15초를 언급한다. 실제 프록시는 llm_energy_data.csv에 기록을 시도하며 조회 전 2초 대기한다.
## vllm_proxy.py

대상: `previous-work/code-analysis/HwGauge/deploy2/vllm_proxy.py`
### 역할

벤치마크의 요청을 vLLM에 전달하고 요청 시작·종료 시각을 기록한다. 이후 Prometheus에서 해당 시간 구간의 GPU 전력을 조회해 에너지를 계산하고 CSV 저장을 시도한다.
### 주요 설정

| 항목 | 값 | 의미 |
|---|---|---|
| 프록시 포트 | `8080` | 벤치마크 요청을 받는 포트 |
| `VLLM_URL` | `http://localhost:8000` | 추론 요청 전달 대상 |
| `PROM_URL` | `http://localhost:9090` | 전력 데이터 조회 대상 |
| `POWER_METRIC` | `gpu_power_usage_watts` | 조회할 GPU 전력 지표 |
| `PROM_QUERY_DELAY` | `2` | 전력 조회 전 대기 시간, 초 |
| `PROM_STEP` | `"0.1"` | 전력 데이터 조회 간격, 초 |
| `LOG_FILE` | `llm_energy_data.csv` | 에너지 결과 저장 파일 |
### 1. 요청 수신과 전달

POST·GET 요청을 받아 URL 경로를 `path`로 전달한다.

프록시는 받은 요청의 메서드·본문·헤더를 이용해 vLLM에 전달한다.
### 2. 요청 시간 측정

`duration`에는 요청 본문 읽기, vLLM과의 통신, 추론 및 응답 대기가 포함된다. 모델 연산 시간만 따로 측정한 값은 아니다.
### 3. 응답 정보와 request_data

응답에서 `usage.total_tokens`와 `model`을 추출한다.
```python
request_data = {
    "timestamp": datetime.fromtimestamp(start_raw).isoformat(),
    "start_raw": start_raw,
    "end_raw": end_raw,
    "duration": duration,
    "tokens": tokens,
    "model": model_name
}
```
- `timestamp`: 사람이 읽을 수 있는 요청 시작 시각
- `start_raw`, `end_raw`: 전력 조회에 사용할 시작·종료 시각
- `duration`: 요청 소요 시간
- `tokens`: 총 Token 수
- `model`: 모델명

현재 입력·출력 Token 수는 각각 저장하지 않는다.
### 4. 백그라운드 에너지 계산

에너지 계산 작업을 예약한 뒤, 완료를 기다리지 않고 사용자에게 vLLM 응답을 반환한다.

백그라운드 작업은 2초 기다린 후 **기록해 둔 요청 시작~종료 구간**을 조회한다. 종료 후 2초 동안의 에너지를 계산하는 것이 아니다.
### 5. Prometheus 전력 조회
```python
params = {
    "query": POWER_METRIC,
    "start": start_time,
    "end": end_time,
    "step": PROM_STEP,
}
```
Prometheus의 `/api/v1/query_range`에 GET 요청을 보낸다. `step=0.1`은 조회 간격이며, 실제 하드웨어 값의 갱신 주기는 HwGauge 설정도 확인해야 한다.
```python
values = result["data"]["result"][0]["values"]
```
여러 시계열 중 첫 번째 것만 선택한다. 여러 GPU·노드의 값이 반환되면 실제 추론 대상인지 확인해야 한다.

각 샘플에서 시각과 전력값을 분리한다. `timestamps`의 단위는 초, `powers`의 단위는 W다.
### 6. 전력에서 에너지 계산

전력을 시간에 대해 적분하면 에너지가 된다.

| 샘플 수 | `integrate()`의 처리 |
|---:|---|
| 0개 | `0.0` 반환 |
| 1개 | 전력이 일정했다고 가정하고 요청 시간에 곱함 |
| 2개 이상 | `np.trapezoid(y, x)`로 사다리꼴 적분 |

샘플이 2개 이상일 때는 첫 샘플부터 마지막 샘플까지만 적분한다. 요청이 10~15초이고 샘플이 10.2~14.8초에 있으면, 양끝의 빈 구간을 보완하지 않는다.

평균 전력은 별도로 산술평균을 계산한다.
### 7. CSV 저장과 확인한 오류

`"a"`는 기존 파일 끝에 추가하는 모드이고, `writerow()`는 결과 한 행을 기록한다.

하지만 저장 목록에서 다음 키를 읽는다.

현재 `request_data`에는 두 키가 없다. 따라서 해당 경로에서 먼저 `"prompt_tokens"`에 대한 `KeyError`가 발생하고, 결과 행은 기록되지 않는다. 정적 코드에서 확인한 문제이며 실행으로 재현하지는 않았다.
### 주의할 점

- **추론 응답 성공과 에너지 CSV 저장 성공은 별개다.**
- 조회 실패·데이터 없음에도 에너지와 평균 전력을 `0.0`으로 반환하므로 실제 0과 구분되지 않는다.
- 조회 결과의 첫 번째 시계열만 사용한다.
- 적분 경계의 빈 구간을 보완하지 않는다.
- 유휴 전력을 차감하지 않는다.
- 백그라운드 작업이 끝나기 전에 프로세스가 종료되면 기록이 누락될 수 있다.
## prometheus.yml

대상: `previous-work/code-analysis/HwGauge/deploy2/prometheus.yml`
### 역할

Prometheus가 **어느 주소에서 지표를 얼마나 자주 가져올지** 설정한다. 가져온 지표는 타임스탬프가 붙은 시계열 데이터로 저장된다.
### 1. 수집 주기와 규칙 평가 주기
```yaml
global:
  scrape_interval: 100ms
  evaluation_interval: 100ms
```
| 항목 | 의미 |
|---|---|
| `scrape_interval` | 대상에서 지표를 가져오는 주기. 현재 0.1초 |
| `evaluation_interval` | 설정된 규칙을 평가하는 주기. 현재 0.1초 |

현재 `rule_files`의 파일 목록은 주석 처리돼 있어 활성화된 규칙 파일이 없다.
### 2. Prometheus 자체 지표 수집

Prometheus 자신의 운영 지표를 수집한다. 별도 경로 설정이 없으므로 기본 경로인 `/metrics`를 사용한다.
### 3. HwGauge 지표 수집
```yaml
- job_name: "hwgauge"
  static_configs:
    - targets: ["localhost:8001"]
```
HwGauge가 제공하는 전력·이용률 등의 하드웨어 지표를 가져온다.

| 항목 | 의미 |
|---|---|
| `job_name` | 수집 작업의 이름. 수집된 시계열의 `job` 레이블로 사용 |
| `static_configs` | 수집 대상을 설정 파일에 직접 지정 |
| `targets` | 지표를 제공하는 서버의 주소와 포트 |

실제 접근 주소는 기본 설정 기준으로 `http://localhost:8001/metrics`다.
### 4. 알림·규칙 설정

- `alerting`: Alertmanager 연결 설정 영역. 현재 실제 대상 주소가 지정돼 있지 않다.
- `rule_files`: 평가할 규칙 파일 목록. 현재 파일 경로가 모두 주석 처리돼 있다.
- `#`로 시작하는 줄은 주석이므로 설정으로 적용되지 않는다.
### 주의할 점

- **Prometheus의 수집 주기와 HwGauge의 측정·갱신 주기는 별개다.**
- HwGauge가 5초마다 갱신하면 Prometheus가 0.1초마다 가져와도 같은 값이 반복될 수 있다.
- 따라서 `scrape_interval: 100ms`만으로 실제 하드웨어를 100ms마다 새로 측정한다고 판단할 수 없다.
- `localhost`는 Prometheus가 실행되는 환경 자신을 가리킨다. 컨테이너에서 실행하면 호스트와 같은 주소를 뜻한다고 가정하면 안 된다.
- 주석의 설명과 실제 활성 설정을 구분하고, 최종 적용 여부는 실행 시 확인해야 한다.
## docker-compose.yml

대상: `previous-work/code-analysis/HwGauge/deploy2/docker-compose.yml`
### 역할

vLLM 추론 서버를 Docker 컨테이너로 실행하는 설정이다. 이 파일에는 `vllm-server` 서비스 하나만 정의돼 있다.

HwGauge·Prometheus·프록시·벤치마크는 별도로 실행해야 한다.
### 1. 서비스·이미지·컨테이너 이름

| 항목 | 의미 |
|---|---|
| `services` | 실행할 서비스 목록 |
| `vllm-server` | 서비스 이름 |
| `image` | 컨테이너를 만드는 데 사용할 프로그램 패키지 |
| `container_name` | 생성할 컨테이너 이름 |

컨테이너 이름은 `sweep_benchmark.py`의 `CONTAINER_NAME = "vllm-server"`와 연결된다. 벤치마크는 이 이름으로 컨테이너 안에서 토크나이저 코드를 실행한다.
### 2. GPU 사용 설정

NVIDIA GPU를 사용하며 GPU 1개를 요청하는 설정이다.
### 3. 포트 연결
```yaml
ports:
  - "8000:8000"
```
형식은 **`호스트 포트:컨테이너 내부 포트`**다.

`"9000:8000"`으로 바꾸면 호스트에서 실행되는 프록시의 `VLLM_URL`도 `http://localhost:9000`으로 바꿔야 한다. 컨테이너 내부 포트는 그대로 8000이다.
### 4. 모델 캐시 공유
```yaml
volumes:
  - ~/.cache/huggingface:/root/.cache/huggingface
```
형식은 **`호스트 경로:컨테이너 내부 경로`**다.

호스트의 Hugging Face 캐시 폴더를 컨테이너 안에서 사용할 수 있게 연결한다. 컨테이너를 삭제하고 새로 만들어도 호스트의 캐시는 남아 있어 재사용할 수 있다.
### 5. 공유 메모리

컨테이너의 공유 메모리 영역인 `/dev/shm` 크기를 설정한다. 여러 프로세스가 데이터를 주고받는 데 사용하는 공간이다.

**GPU 메모리(VRAM)를 16GB로 설정하는 옵션은 아니다.**
### 6. 환경변수

`environment`는 컨테이너 내부 프로그램에 전달할 환경변수를 지정한다.

- `HF_TOKEN`: Hugging Face 인증정보. 실제 값은 노트에 기록하지 않는다.
- `#`로 주석 처리된 환경변수는 적용되지 않는다.
### 7. 모델 실행 옵션

| 옵션 | 의미 |
|---|---|
| `--model Qwen/Qwen2.5-7B-Instruct` | 서버에서 불러올 모델 |
| `--max-model-len 32768` | 입력·출력을 합친 최대 문맥 길이 |
| `--gpu-memory-utilization 0.95` | vLLM의 GPU 메모리 사용 예산 비율 |
| `--dtype float16` | 계산에 사용할 자료형 |
| `--trust-remote-code` | 모델 저장소가 제공하는 사용자 정의 코드 실행 허용 |
| `--enforce-eager` | CUDA Graph를 사용하지 않고 eager 방식으로 실행 |

구분할 점:

- (예) 입력 30,000 + 출력 4,000 이면 총 34,000 Token이므로 설정된 문맥 길이를 초과한다.
- `0.95`는 GPU 연산 이용률을 95%로 유지한다는 뜻이 아니다.
- `7B`는 약 70억 개의 파라미터를 뜻하며, `float16`으로 바꿔도 파라미터 개수는 줄어들지 않는다.
- CUDA Graph는 GPU 연산 흐름을 기록했다가 재실행해 반복 실행의 지시 비용을 줄이는 기능이다.
### 8. 재시작 정책

컨테이너 종료 시 자동 재시작하는 정책이다. 사용자가 수동으로 중지하면 즉시 재시작하지 않는다.
### 주의할 점

- 이 파일만 실행해도 전체 측정 시스템이 실행되는 것은 아니다.
- `latest`는 고정된 버전을 뜻하지 않으므로 실행 환경을 재현하려면 실제 이미지 버전을 확인해야 한다.
- 호스트 포트를 바꾸면 프록시의 전달 주소도 함께 확인해야 한다.
- 인증 토큰은 학습 노트에 복사하지 않는다.
## main.cpp

대상: `previous-work/code-analysis/HwGauge/HwGauge-Ascend/HwGauge/main.cpp`
### 역할

HwGauge의 시작점이다. 실행 설정을 준비하고 수집기를 등록한 뒤, 반복 수집의 시작과 종료를 연결한다.
### 1. 빌드 기능과 실행 옵션 구분
```cpp
// 143~145줄
#ifdef HWGAUGE_USE_NVML
exposer->add_collector<hwgauge::GPUCollector>(cfg);
#endif
```
`#ifdef`는 조건부 컴파일이다. `HWGAUGE_USE_NVML` 매크로가 정의됐을 때만 GPU 수집기 등록 코드가 빌드에 포함된다.

- **빌드 설정:** 프로그램에 어떤 기능을 포함할지 결정
- **실행 옵션:** 포함된 기능을 어떤 설정으로 사용할지 결정

빌드에서 제외한 GPU 수집 기능은 실행 옵션만으로 켤 수 없다.
### 2. 수집 주기 설정 — 56~61줄

- 기본 수집 간격은 **5초**다.
- `-i` 또는 `--interval`로 지정한다.
- 단위는 **초**이며 양수인지 검사한다.
- `./hwgauge --interval 0.2`는 **0.2초 = 200ms** 간격을 뜻한다.

이 부분은 옵션을 등록하는 단계다. **127줄의 `CLI11_PARSE()`**에서 실제 실행 인수를 해석해 변수에 반영한다.
### 3. 파일 출력 설정 — 73~82줄

`CollectorConfig cfg`는 수집기에 전달할 설정 객체다.

| 옵션 | 역할 | 기본값 |
|---|---|---|
| `--outFile` | 파일 출력 활성화 | 꺼짐 |
| `--file-path` | 저장 경로 지정 | `metric.csv` |

**경로 지정과 출력 활성화는 별개다.**
### 4. Exposer 생성과 수집기 등록 — 138~157줄
```cpp
// 138줄
exposer = std::make_unique<hwgauge::Exposer>(
    std::chrono::duration<double>(interval_seconds));

// 144줄
exposer->add_collector<hwgauge::GPUCollector>(cfg);
```
- `Exposer` 생성 시 **얼마나 자주 수집할지** 전달한다.
- 수집기를 등록해 **무엇을 수집할지** 정한다.
- CPU·GPU·NPU 등은 빌드 조건에 따라 등록된다.
- 시스템·클러스터 수집기는 해당 조건 안에서 실행 플래그도 확인한다.

생성·등록·실행을 나누면 필요한 수집기를 모두 준비한 뒤 시작할 수 있다. 하드웨어 종류를 추가할 때도 반복 실행 코드와 구분해 다룰 수 있다.
### 5. 반복 수집 시작 — 172줄

수집기를 등록하는 것만으로 반복 수집이 시작되지는 않는다. `run()`을 호출해야 시작된다.

| 단계 | 의미 |
|---|---|
| 138줄: 생성 | 수집 주기 전달 |
| 139~157줄: 등록 | 수집 대상 구성 |
| 172줄: 실행 | 반복 수집 시작 |

실제 반복문은 `Exposer.cpp`에서 확인한다.
### 6. Ctrl+C 종료 요청 — 34~40줄, 162줄
```cpp
// 34~40줄
std::atomic<bool> g_stop_requested{false};

static void signal_handler(int signal)
{
    if (signal == SIGINT) {
        g_stop_requested.store(true, std::memory_order_relaxed);
    }
}
```
- 종료 요청 변수의 초기값은 `false`다.
- Ctrl+C로 `SIGINT`가 전달되면 `signal_handler()`가 호출된다.
- 처리 함수는 **종료 요청만 `true`로 표시**한다.
- 여기서 직접 `exposer->stop()`을 호출하지는 않는다.

`atomic`은 공유 변수에 대한 원자적 읽기·쓰기를 제공한다. 메모리 순서 옵션의 세부 의미는 추후 학습한다.
### 7. 종료 감시 스레드 — 163~170줄
```cpp
std::thread signal_watcher([&]{
    while (!g_stop_requested.load(std::memory_order_relaxed))
    {
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }
    spdlog::info("Stopping exposer");
    exposer->stop();
});
```
메인 스레드가 수집을 실행하는 동안 별도의 감시 스레드가 종료 요청을 확인한다.

**100ms는 종료 요청 확인 사이의 대기 간격이다. 하드웨어 수집 주기가 아니다.**
### 8. 종료 대기와 객체 해제 — 175~176줄
```cpp
signal_watcher.join();
exposer.reset();
```
- `join()`: 감시 스레드가 끝날 때까지 기다린다. 강제 종료하는 함수가 아니다.
- `reset()`: 소유한 `Exposer` 객체를 해제한다.

정상적인 Ctrl+C 종료 흐름은 다음과 같다.
## Exposer.cpp

대상: `previous-work/code-analysis/HwGauge/HwGauge-Ascend/HwGauge/Exposer/Exposer.cpp`
### 역할

`main.cpp`에서 등록한 수집기들을 주기적으로 호출한다. 하드웨어에서 값을 읽는 세부 작업은 각 수집기에 맡긴다.
### 1. 주요 함수

| 함수 | 줄 | 역할 |
|---|---:|---|
| `getNowTime()` | 14~32 | 기록용 현재 시각 문자열 생성 |
| `Exposer::run()` | 34~52 | 수집과 대기를 반복 |
| `Exposer::stop()` | 54~56 | 반복 종료 요청 |
| `Exposer::collect()` | 58~85 | 등록된 수집기를 순서대로 호출 |
### 2. 기록용 시각 생성 — 14~32줄

현재 시각을 다음 형태의 문자열로 만든다.

- `system_clock`: 날짜·시간을 나타내는 시계
- `std::localtime()`: 실행 환경의 로컬 시각으로 변환
- `setw(3)`와 `setfill('0')`: 밀리초를 세 자리로 표시
- `ss.str()`: 완성된 문자열 반환
### 3. 반복 수집 시작 — 34~42줄
```cpp
void Exposer::run()
{
    running.store(true, std::memory_order_release);
    using clock = std::chrono::steady_clock;

    auto next_tick = clock::now();

    while (running.load(std::memory_order_acquire)) {
        collect();
```
- `running`을 `true`로 설정해 반복을 시작한다.
- `next_tick`은 다음 수집 예정 시각을 관리한다.
- `running`이 `true`인 동안 `collect()`를 호출한다.
- **첫 수집은 한 주기를 기다리지 않고 바로 시작한다.**

`steady_clock`은 시스템 날짜 변경 등에 따라 시간이 거꾸로 가지 않는 시계다. 수집 간격을 관리하는 데 사용한다.

| 시계 | 이 코드에서의 용도 |
|---|---|
| `system_clock` | 기록에 넣을 날짜·시간 |
| `steady_clock` | 수집 주기와 대기 시간 관리 |
### 4. 수집 주기 유지 — 44~50줄
```cpp
next_tick += std::chrono::duration_cast<clock::duration>(interval);
auto now = clock::now();

if (now < next_tick)
{
    std::this_thread::sleep_until(next_tick);
}
```
매번 수집이 끝난 뒤 일정 시간만큼 쉬는 방식이 아니라, **예정 시각을 일정 간격으로 증가시키는 방식**이다.

예를 들어 주기가 1초이고 수집에 0.2초가 걸린다면:

수집 시간에 대기 시간까지 더해져 주기가 계속 늘어나는 것을 줄이려는 구조다.

다만 수집이 오래 걸려 예정 시각을 넘기면 대기하지 않는다. 밀린 시각을 건너뛰는 처리도 없으므로, **설정한 주기가 항상 보장되는 것은 아니다.**
### 5. 수집기 호출 — 58~68줄

- 한 수집 회차의 시작 시각을 만든다.
- `collectors`에 등록된 수집기를 순서대로 호출한다.
- 같은 회차의 수집기에는 동일한 `cur_time`을 전달한다.

위 순서는 `main.cpp`에서 해당 수집기가 모두 등록된 경우다.

**순차 호출이므로 같은 타임스탬프를 전달해도 실제 하드웨어 조회가 동시에 일어나는 것은 아니다.**
### 6. 수집 오류 처리 — 70~82줄

| 예외 | 처리 |
|---|---|
| `RecoverableError` | 오류를 기록하고 다음 수집기로 이동 |
| `FatalError` | 오류를 기록하고 `stop()` 호출 후 현재 수집 함수 종료 |

한 수집기의 복구 가능한 오류 때문에 다른 수집기까지 건너뛰지는 않는다.

이 경우에는 남은 수집기를 호출하지 않고 현재 회차를 끝낸다. 이 두 종류 외의 예외는 여기서 처리하지 않는다.
### 7. 회차별 공유 전력 정보 초기화 — 84줄

한 회차가 끝나면 공유 컨텍스트의 CPU·메모리·GPU·NPU 전력 값을 초기화한다.

다음 회차에서 이전 회차의 값이 남아 사용되지 않도록 하는 처리다. **CSV나 Prometheus의 저장 데이터를 삭제하는 것은 아니다.**

`FatalError` 처리에서 먼저 반환하면 이 초기화 줄에는 도달하지 않는다.
### 8. 반복 종료 요청 — 54~56줄
```cpp
void Exposer::stop() {
    running.store(false, std::memory_order_release);
}
```
`main.cpp`의 감시 스레드가 호출하는 함수다. 반복 조건인 `running`을 `false`로 바꾼다.

`stop()`은 현재 수집 작업이나 `sleep_until()`을 즉시 중단하지 않는다. 진행 중인 작업과 대기가 끝난 뒤 반복 조건을 확인하므로, 종료까지 시간이 걸릴 수 있다.
### 주의할 점

- `Exposer`는 수집 흐름을 관리하며, NVML·DCMI 등의 실제 조회는 수집기 내부에서 수행한다.
- 수집기는 순차 실행된다.
- 기록용 시각과 주기 관리용 시계가 다르다.
- 설정 주기보다 수집이 오래 걸리면 실제 주기가 달라질 수 있다.
- `stop()`은 종료 요청이며 즉시 강제 중단이 아니다.
- `FatalError`로 수집을 멈추더라도, `main.cpp`의 종료 감시 스레드가 자동으로 끝나는 것은 아니다. 전체 종료 경로는 별도로 확인해야 한다.
## Exposer.hpp

대상: `previous-work/code-analysis/HwGauge/HwGauge-Ascend/HwGauge/Exposer/Exposer.hpp`
### 역할

`Exposer` 클래스의 구조를 정의한다.

- 생성 시 수집 주기를 저장한다.
- `add_collector()`로 수집기를 생성하고 보관한다.
- 외부에서 호출할 `run()`·`stop()`을 공개한다.
- 반복 상태·수집 주기·수집기 목록을 관리한다.
### 1. 중복 포함 방지 — 1줄

하나의 번역 단위에서 이 헤더가 중복으로 처리되지 않도록 한다.
### 2. 클래스와 접근 범위 — 15~17줄, 41~46줄

| 접근 지정자 | 의미 |
|---|---|
| `public` | `main.cpp` 등 클래스 외부에서 접근 가능 |
| `private` | 클래스 내부에서만 직접 접근 가능 |

외부에서는 `run()`을 호출하지만, 수집기 목록이나 반복 상태를 직접 변경하지 않는다.
### 3. 생성자와 수집 주기 저장 — 18~19줄
```cpp
Exposer(std::chrono::duration<double> interval) :
    interval(interval) {}
```
`Exposer` 객체를 만들 때 받은 수집 주기를 멤버 변수에 저장한다.

`interval(interval)`은 **멤버 초기화 목록**이다.

이 생성자는 주기를 저장할 뿐, 반복 수집을 시작하지 않는다.
### 4. 수집기 등록 함수 — 21~26줄
```cpp
template<typename T, typename... Args>
void inline add_collector(Args&&... args)
{
    try
    {
        collectors.push_back(
            std::make_unique<T>(std::forward<Args>(args)...));
```
핵심 동작은 **전달받은 인수로 `T` 타입의 수집기를 생성하고 목록에 추가하는 것**이다.

`main.cpp`의 GPU 등록과 연결하면:

| 표현 | 이 호출에서의 의미 |
|---|---|
| `T` | `hwgauge::GPUCollector` |
| `args` | 수집기 생성자에 전달할 `cfg` |
| `make_unique<T>(...)` | 수집기 객체 생성과 소유권 관리 |
| `collectors.push_back(...)` | 수집기 목록 끝에 추가 |
### 5. 템플릿을 사용하는 이유 — 21~26줄

`T`를 바꾸면 같은 등록 함수로 여러 종류의 수집기를 생성할 수 있다.

- `typename T`: 생성할 수집기의 타입
- `typename... Args`: 생성자에 전달할 여러 인수의 타입
- `std::forward`: 전달받은 인수의 값 범주를 보존해 생성자로 넘기는 장치

현재는 **“수집기 종류와 생성 인수를 받아 생성하는 공통 함수”**로 이해하면 된다.

템플릿 함수는 사용하는 타입에 맞춰 컴파일돼야 하므로, 정의를 헤더에 두는 방식이 일반적이다.
### 6. 등록 중 오류 처리 — 28~36줄

| 예외 | 처리 |
|---|---|
| `RecoverableError` | 오류를 기록하고 등록 함수에서 돌아옴 |
| `FatalError` | 오류를 기록하고 `exit(EXIT_FAILURE)`로 프로그램 종료 |

수집기 생성 중 예외가 발생하면 `push_back()`을 완료하지 못하므로 해당 수집기는 목록에 추가되지 않는다.

`Exposer.cpp`의 오류 처리와는 발생 단계가 다르다.
### 7. 함수 선언 — 39~42줄

여기에는 함수의 인터페이스가 선언돼 있고, 본문은 `Exposer.cpp`에 있다.

- `run()`: 외부에서 반복 수집 시작
- `stop()`: 외부에서 반복 종료 요청
- `collect()`: 내부에서 한 회차의 수집 수행

외부는 `collect()`를 직접 호출하는 대신 `run()`을 통해 수집을 실행한다.
### 8. 멤버 변수 — 44~46줄
```cpp
std::atomic<bool> running = false;
std::chrono::duration<double> interval;
std::vector<std::unique_ptr<Collector>> collectors;
```
| 변수 | 역할 |
|---|---|
| `running` | 반복 실행 여부. 다른 스레드의 `stop()`과 공유 |
| `interval` | 생성자에서 받은 수집 주기 |
| `collectors` | 등록된 수집기들을 순서대로 보관 |

`collectors`의 타입을 나누면:

서로 다른 수집기를 공통 인터페이스로 다룬다. `Exposer.cpp`에서는 이 목록을 순회하며 각 객체의 `collect()`를 호출한다.

`unique_ptr`는 객체의 소유권을 단독으로 관리한다. `Exposer`가 소멸하면 목록과 그 안에서 소유한 수집기들도 해제된다.
### 주의할 점

- 헤더에도 생성자·템플릿 함수의 구현이 들어갈 수 있다.
- 수집기 등록과 반복 수집 시작은 별개다.
- `unique_ptr`는 객체의 수명·소유권을 관리하며, 수집기를 별도 스레드로 실행한다는 뜻은 아니다.
- `running`이 원자적 변수여도 `collectors`까지 동시 접근에 안전해지는 것은 아니다. 현재 흐름에서는 실행 전에 등록을 마친다.
## GPUCollector.hpp

대상: `previous-work/code-analysis/HwGauge/HwGauge-Ascend/HwGauge/Collector/GPUCollector/GPUCollector.hpp`
### 역할

**공통 수집 틀인 `DeviceCollector`에 GPU용 타입들을 연결하는 파일**이다.

직접 수집 반복문을 작성하거나 GPU 전력을 조회하지는 않는다. 반복 호출은 `Exposer`, 실제 하드웨어 조회는 `NVML`이 담당한다.
### 1. GPU 기능의 빌드 조건 — 3~67줄

`HWGAUGE_USE_NVML` 매크로가 정의됐을 때만 이 파일의 GPU 관련 코드가 빌드에 포함된다.
### 2. 출력 타입 선택 — 15~31줄

PostgreSQL·Prometheus·로컬 HTTP 기능의 빌드 여부에 따라 사용할 타입을 선택한다.

`using`은 타입에 별명을 붙이는 문법이다.

| 타입 별명 | 기능이 포함된 경우 | 제외된 경우 |
|---|---|---|
| `GPUDatabaseType` | `GPUDatabase` | `NullType` |
| `GPUPrometheusType` | `GPUPrometheus` | `NullType` |
| `GPUHttpApiType` | `HttpApi<GPULabel, GPUMetrics>` | `NullType` |

`NullType`은 기능이 없는 자리를 채우는 빈 타입이다.

**빌드에 기능이 포함됐다고 실행 시 출력이 자동으로 켜지는 것은 아니다.** 실제 사용 여부는 `DeviceCollector`에서 `cfg`의 활성화 설정도 확인한다.
### 3. GPUCollector 정의 — 34~36줄
```cpp
using GPUCollector = DeviceCollector<
    GPULabel, GPUMetrics, NVML,
    GPUDatabaseType, GPUCsvLogger,
    GPUPrometheusType, GPUHttpApiType
>;
```
별도의 `class GPUCollector`를 새로 만드는 대신, **GPU용 타입을 넣은 `DeviceCollector`에 `GPUCollector`라는 별명을 붙인다.**

| 템플릿 인수 | 역할 |
|---|---|
| `GPULabel` | GPU 인덱스·이름 등의 식별 정보 |
| `GPUMetrics` | 전력·이용률·주파수·온도 등의 측정값 |
| `NVML` | 실제 GPU 정보를 조회하는 백엔드 |
| `GPUDatabaseType` | PostgreSQL 출력 |
| `GPUCsvLogger` | CSV 출력 |
| `GPUPrometheusType` | Prometheus 지표 출력 |
| `GPUHttpApiType` | 로컬 HTTP API 출력 |

따라서 `main.cpp`의 다음 호출은:

GPU용으로 구성된 `DeviceCollector` 객체를 생성·등록하는 것이다.
### 4. GPU 터미널 출력 — 39~53줄

공통 `printMetric()` 함수의 **GPU 타입용 명시적 특수화**다. GPU 정보를 어떤 형식으로 출력할지 정의한다.

| 출력 항목 | 값 |
|---|---|
| `index`, `name` | GPU 식별 정보 |
| `util`, `memUtil` | GPU·메모리 이용률 |
| `gpuFreq`, `memFreq` | GPU·메모리 주파수 |
| `power` | 전력 |
| `temp` | 온도 |

이 함수는 전달받은 값을 출력한다. **이 함수 안에서 하드웨어를 새로 조회하지 않는다.**
### 5. 공유 GPU 전력 집계 — 56~63줄

수집된 GPU들의 전력을 공유 컨텍스트에 누적한다.

- `value_or(0.0)`: 기존 값이 없으면 0부터 시작한다.
- `m[i].powerUsage`: 각 GPU의 전력값을 더한다.
- `sharedPower.gpu_power`: 현재 회차의 GPU 합산 전력을 보관한다.

예를 들어 GPU 두 개의 전력이 각각 100W, 120W라면:

이 값은 **에너지(J)가 아니라 합산 전력(W)**이다. 앞서 읽은 `Exposer.cpp`의 84줄에서 수집 회차가 끝나면 공유 컨텍스트를 초기화한다.
### 주의할 점

- `GPUCollector`는 GPU용으로 구성한 템플릿 타입의 별명이다.
- 타입을 연결하는 것과 실제 객체를 생성하는 것은 다르다.
- 출력 기능의 빌드 여부와 실행 시 활성화 여부는 별개다.
- 이 파일의 전력 집계와 프록시의 에너지 적분은 서로 다른 작업이다.
- GPU 전력 집계 코드는 측정값을 그대로 더하므로, 실패값 처리 방식은 백엔드와 함께 확인해야 한다.
## DeviceCollector.hpp

대상: `previous-work/code-analysis/HwGauge/HwGauge-Ascend/HwGauge/Collector/Base/DeviceCollector.hpp`
### 역할

**하드웨어 값을 조회하고 활성화된 출력으로 전달하는 공통 수집 틀**이다.

GPU·CPU·NPU마다 반복되는 절차는 공통으로 작성하고, 실제 조회·출력 방법은 템플릿 인수로 전달받는다.
### 1. 공통 인터페이스와 템플릿 — 31~40줄

`Collector`를 상속해 공통 수집 인터페이스를 구현한다.

앞서 읽은 `GPUCollector`는 여기에 GPU용 타입을 넣은 별명이다.

| 템플릿 타입 | 역할 | GPU의 경우 |
|---|---|---|
| `LabelT` | 장치 식별 정보 | `GPULabel` |
| `MetricT` | 측정값 구조체 | `GPUMetrics` |
| `ImplT` | 실제 하드웨어 조회 | `NVML` |
| `DbT` | DB 출력 | `GPUDatabaseType` |
| `CsvT` | CSV 출력 | `GPUCsvLogger` |
| `PromT` | Prometheus 출력 | `GPUPrometheusType` |
| `HttpT` | HTTP API 출력 | `GPUHttpApiType` |
### 2. 생성자: 백엔드와 장치 목록 준비 — 43~48줄
```cpp
explicit DeviceCollector(const CollectorConfig& cfg)
    : impl(std::make_unique<ImplT>()),
      outTer(cfg.outTer),
      outFile(cfg.outFile)
{
    label_list = labels();
```
객체 생성 시 다음을 준비한다.

1. `ImplT` 백엔드 객체 생성. GPU라면 `NVML`이다.
2. 터미널·파일 출력 설정 저장.
3. 백엔드에서 장치 식별 정보 목록을 가져와 `label_list`에 저장.

장치 목록은 이 코드에서 **생성 시 한 번 조회**한다. 매 수집 회차마다 다시 만드는 구조는 아니다.
### 3. 생성자: 출력 모듈 준비 — 50~75줄

활성화된 출력 모듈의 객체를 생성하고 필요한 초기화를 수행한다.

| 줄 | 출력 | 준비 조건·동작 |
|---|---|---|
| 50~54 | CSV | `cfg.outFile`이면 경로를 전달해 생성·초기화 |
| 55~58 | Prometheus | 빌드에 포함되고 `cfg.pmEnable`이면 생성 |
| 59~66 | PostgreSQL | 빌드에 포함되고 `cfg.dbEnable`이면 생성·초기화 |
| 67~75 | HTTP API | 빌드에 포함되고 활성화됐으며 서버 객체가 있으면 생성·초기화 |

여기서 `cl`은 CSV 출력 객체다.

**출력 모듈 준비는 생성자에서, 매 회차의 데이터 출력은 `collect()`에서 한다.**
### 4. 실제 측정값 조회 — 80~84줄
```cpp
void collect(const std::string& cur_time) override
{
    auto metric_list = sample(label_list);

    setContextInfo(label_list, metric_list);
```
- `sample(label_list)`: 등록된 장치들의 현재 측정값을 가져온다.
- `metric_list`: 이번 회차의 측정값 목록.
- `setContextInfo()`: 측정값을 공유 컨텍스트에 반영한다.

GPU의 경우 앞서 읽은 특수화가 호출돼 GPU 전력을 합산한다.
### 5. 출력 순서 — 86~102줄

활성화된 출력만 실행하며, **여러 출력을 동시에 켤 수 있다.** 다만 호출은 같은 수집 흐름 안에서 순서대로 진행된다.

Prometheus 출력은 **내보낼 현재 지표를 갱신하는 것**이다. 이 함수가 Prometheus 서버로 과거 데이터를 보내 저장하는 것은 아니다. Prometheus 서버가 이후 지표를 가져간다.
### 6. 하드웨어 조회를 위임하는 함수 — 105~107줄

`DeviceCollector`는 실제 하드웨어 API를 직접 호출하지 않고 `impl`에 맡긴다.

GPU 경로는 다음과 같다.

이 구조 덕분에 공통 수집 흐름을 유지하면서 백엔드를 바꿀 수 있다.
### 7. 하드웨어별 보조 함수 — 15~21줄

여기서는 공통 함수 형태를 선언한다. GPU용 구체적인 동작은 `GPUCollector.hpp`에서 확인했다.

| 함수 | GPU에서의 동작 |
|---|---|
| `printMetric()` | GPU 식별 정보·측정값을 터미널에 출력 |
| `setContextInfo()` | GPU들의 전력을 공유 컨텍스트에 누적 |
### 8. 멤버 변수와 객체 수명 — 109~127줄

| 멤버 | 역할 |
|---|---|
| `impl` | 하드웨어 백엔드 객체 소유 |
| `label_list` | 장치 식별 정보 보관 |
| `outTer`, `outFile` | 터미널·파일 출력 활성화 여부 |
| `cl` | CSV 출력 객체 |
| `pmEnable`, `pm` | Prometheus 활성화 여부·출력 객체 |
| `dbEnable`, `db` | DB 활성화 여부·출력 객체 |
| `httpEnable`, `httpApi` | HTTP 활성화 여부·출력 객체 |

객체들은 `unique_ptr`로 소유한다. **78줄의 기본 소멸자**를 통해 수집기가 해제될 때 멤버 객체도 정리된다.
### 주의할 점

- 생성자는 백엔드·장치 목록·출력을 준비하고, `collect()`는 현재 측정값을 조회·출력한다.
- 각 출력마다 하드웨어를 다시 조회하지 않고, 한 번 얻은 `metric_list`를 공유한다.
- 수집 주기와 반복문은 이 파일에 없다. `Exposer`가 관리한다.
- 장치 목록과 측정값 목록의 순서·개수가 대응한다고 가정하고 인덱스로 접근한다.
- `collect()` 내부에는 예외 처리가 없다. 처리되지 않은 예외는 호출한 쪽으로 전달된다.
- 출력 도중 예외가 발생하면 그 뒤의 출력은 실행되지 않을 수 있다.
- `cur_time`은 `Exposer`에서 전달받은 회차 시각이며, 이 함수가 각 장치의 정확한 조회 순간을 따로 기록하는 것은 아니다.
## NVML.hpp와 NVML.cpp

대상:

- `previous-work/code-analysis/HwGauge/HwGauge-Ascend/HwGauge/Collector/GPUCollector/NVML.hpp`
- `previous-work/code-analysis/HwGauge/HwGauge-Ascend/HwGauge/Collector/GPUCollector/NVML.cpp`
### 역할

NVIDIA의 NVML API를 이용해 **GPU 식별 정보와 현재 지표를 조회하는 하드웨어 백엔드**다.

- `NVML.hpp`: 클래스 인터페이스와 상태 변수 선언
- `NVML.cpp`: 초기화·조회·정리 함수 구현

이 클래스가 별도로 반복하거나 CSV에 저장하는 것은 아니다.
### 1. 공개 인터페이스 — hpp 12~23줄

| 함수 | 역할 |
|---|---|
| `NVML()` | NVML 초기화 |
| `~NVML()` | 초기화 상태에 따라 NVML 종료 시도 |
| `name()` | 백엔드 이름 `"gpu"` 반환 |
| `labels()` | GPU 인덱스·이름 목록 조회 |
| `sample(labels)` | 목록에 있는 GPU의 측정값 조회 |

`DeviceCollector`가 이 인터페이스를 호출한다.
### 2. 초기화 — cpp 11~17줄
```cpp
NVML::NVML()
{
    nvmlReturn_t status = nvmlInit();
    if (status != NVML_SUCCESS) {
        throw hwgauge::FatalError("NVML initialization failed");
    }
}
```
- `nvmlInit()`으로 라이브러리를 초기화한다.
- API의 반환 상태를 `NVML_SUCCESS`와 비교한다.
- 실패하면 `FatalError`를 던진다.

수집기 생성 중 발생하므로 앞서 읽은 `Exposer::add_collector()`의 오류 처리로 연결된다.
### 3. 복사 금지와 이동 — hpp 15~19줄, cpp 28~48줄

- 복사 생성·대입은 금지한다.
- 이동 생성·대입은 허용한다.
- 이동 구현은 `initialized` 상태를 가져온 뒤 원래 객체의 상태를 `false`로 바꾼다.
- 이동 대입은 자신이 이미 초기화된 상태라면 먼저 `nvmlShutdown()`을 호출한다.

라이브러리 초기화·종료 책임을 관리하려는 구조다. 다만 아래의 초기화 상태 문제 때문에 현재 구현이 의도대로 동작하는지는 구분해야 한다.
### 4. GPU 식별 정보 조회 — cpp 50~84줄

| 줄 | API | 역할 |
|---|---|---|
| 55 | `nvmlDeviceGetCount()` | 조회 가능한 GPU 개수 |
| 64 | `nvmlDeviceGetHandleByIndex()` | 해당 GPU의 핸들 |
| 70 | `nvmlDeviceGetName()` | GPU 이름 |

**핸들(handle)**은 API에서 특정 GPU를 지정할 때 사용하는 식별 수단이다.

여기서는 식별 정보를 준비한다. 전력·이용률 같은 측정값은 `sample()`에서 가져온다.

개수·핸들·이름 조회에 실패하면 `FatalError`를 던진다.
### 5. 측정 대상 선택 — cpp 86~101줄

전달받은 `label.index`로 각 GPU를 선택한다. 매 회차 GPU 개수를 다시 세는 방식이 아니라, **준비된 장치 목록을 순회**한다.

핸들 조회에 실패하면 `RecoverableError`를 던진다. 예외가 함수 밖으로 전달되므로 그 회차의 GPU 측정값 목록은 정상 반환되지 않는다.
### 6. 실제 지표 조회 — cpp 103~162줄

| 줄 | API | 저장할 값 |
|---|---|---|
| 106 | `nvmlDeviceGetUtilizationRates()` | GPU·메모리 이용률 |
| 122 | `nvmlDeviceGetClockInfo(..., NVML_CLOCK_SM, ...)` | GPU SM 클록 |
| 133 | `nvmlDeviceGetClockInfo(..., NVML_CLOCK_MEM, ...)` | 메모리 클록 |
| 144 | `nvmlDeviceGetPowerUsage()` | GPU 전력 |
| 156 | `nvmlDeviceGetTemperature()` | GPU 온도 |

각 API는 반환 상태를 검사한다. 이 구간에서는 개별 지표 조회에 실패하면 경고를 남기고 해당 값을 **`-1.0`**으로 설정한 뒤 다음 지표 조회를 계속한다.
### 7. 전력 단위 변환 — cpp 141~150줄
```cpp
unsigned int power;
double power_usage;

status = nvmlDeviceGetPowerUsage(handle, std::addressof(power));
```
`std::addressof(power)`로 변수의 주소를 전달한다. API는 조회한 전력값을 그 변수에 기록한다.
```cpp
// 150줄
else power_usage = power / 1e3;  // mW -> W
```
반환된 밀리와트 값을 와트로 변환한다.

여기서 얻는 것은 **전력(W)**이다. 요청 구간의 **에너지(J)** 계산은 프록시의 적분 단계에서 수행한다.
### 8. 측정값 목록 반환 — cpp 164~174줄

GPU 한 개의 측정값을 `GPUMetrics`로 묶어 목록에 추가한다. 장치 목록을 순회한 순서대로 측정값 목록이 만들어진다.

반환 후 `DeviceCollector`가 공유 전력 집계와 출력을 수행한다.
### 9. 종료 처리와 확인한 문제

**hpp 26줄:**

**cpp 19~26줄:**
```cpp
NVML::~NVML() {
    if (initialized) {
        nvmlReturn_t status = nvmlShutdown();
        // 실패하면 FatalError
    }
}
```
의도는 초기화된 객체가 해제될 때 NVML을 종료하는 것이다.

하지만 **현재 생성자는 `nvmlInit()` 성공 후에도 `initialized = true`를 설정하지 않는다.** 따라서 보이는 코드의 일반적인 생성·소멸 경로에서는 이 플래그가 `false`로 남아 종료 호출을 건너뛴다.

또 소멸자에서 예외를 던지는 구현은 프로그램 종료로 이어질 수 있어 검토가 필요하다. 두 내용 모두 정적 코드에서 확인한 사항이며 수정·실행 검증은 하지 않았다.
### 오류 처리 구분

| 발생 위치 | 처리 | 영향 |
|---|---|---|
| 초기화·장치 목록 조회 | `FatalError` | 수집기 등록 단계 실패 |
| 측정 중 GPU 핸들 조회 | `RecoverableError` | 현재 GPU 수집 호출 중단 |
| 개별 이용률·클록·전력·온도 조회 | 경고와 `-1.0` | 다른 지표 조회 계속 |

**`-1.0`은 실제 측정값이 아니라 실패 표시다.** 이후 집계·출력이 이를 어떻게 처리하는지 확인해야 한다. 앞서 본 GPU 공유 전력 집계는 값을 그대로 더하므로 실패값이 합계에 들어갈 수 있다.
## GPUPrometheus.cpp

대상: `previous-work/code-analysis/HwGauge/HwGauge-Ascend/HwGauge/Collector/GPUCollector/GPUPrometheus.cpp`
### 역할

**GPU 측정값을 Prometheus 지표로 등록하고 갱신하는 출력 모듈**이다.

NVML이 측정한 값을 받아 지표 이름·GPU 식별 레이블과 연결한다.

이 파일이 직접 GPU를 조회하거나 Prometheus 서버로 데이터를 전송하는 것은 아니다.
### 1. 빌드 조건 — 1줄

GPU 수집과 Prometheus 출력 기능이 **모두 빌드에 포함됐을 때** 이 구현을 사용한다.

실행 시 출력 활성화 여부는 앞서 읽은 `DeviceCollector`가 `cfg.pmEnable`로 확인한다.
### 2. 생성자와 Registry — 7~11줄

`main.cpp`에서 준비한 Registry를 전달받아 사용한다.

**Registry는 내보낼 지표를 등록·관리하는 객체**다. 과거 데이터를 저장하는 Prometheus 서버와 구분한다.
### 3. Gauge 지표 등록 — 12~37줄
```cpp
// 34~37줄
powerUsageFamily = &prometheus::BuildGauge()
    .Name("gpu_power_usage_watts")
    .Help("GPU power usage in watts")
    .Register(registry_ref);
```
| 호출 | 역할 |
|---|---|
| `BuildGauge()` | Gauge 지표 생성 준비 |
| `Name()` | 지표 이름 지정 |
| `Help()` | 지표 설명 지정 |
| `Register()` | Registry에 지표 모음 등록 |

**Gauge**는 전력·온도처럼 오르거나 내려갈 수 있는 값을 표현하는 지표다.

**Family**는 같은 지표 이름 아래에서 레이블이 다른 값들을 묶는 단위다. 예를 들어 GPU별 전력값을 하나의 전력 Family에서 관리한다.
### 4. 등록하는 지표 목록

| 등록 줄 | 지표 이름 | 전달할 측정값 |
|---|---|---|
| 12~15 | `gpu_utilization_percent` | `gpuUtilization` |
| 17~20 | `gpu_memory_utilization_percent` | `memoryUtilization` |
| 22~25 | `gpu_frequency_mhz` | `gpuFrequency` |
| 28~31 | `gpu_memory_frequency_mhz` | `memoryFrequency` |
| 34~37 | `gpu_power_usage_watts` | `powerUsage` |

NVML에서 온도도 읽지만, **이 파일에는 GPU 온도 지표를 등록·갱신하는 코드가 없다.** 수집한 모든 항목이 모든 출력에 포함되는 것은 아니다.
### 5. GPU별 측정값 선택 — 40~46줄

장치 식별 정보와 측정값을 같은 인덱스로 꺼낸다.

`const` 참조로 받아 불필요한 복사를 피하고, 전달받은 데이터를 수정하지 않는다.
### 6. GPU 레이블 구성 — 49~53줄
```cpp
std::map<std::string, std::string> labels =
{
    {"index", std::to_string(label.index)},
    {"name", label.name}
};
```
GPU를 구분할 두 레이블을 만든다.

| 레이블 | 의미 |
|---|---|
| `index` | GPU 인덱스 |
| `name` | GPU 이름 |

예를 들어 다음과 같은 형태로 지표를 구분할 수 있다. 아래 값은 설명용 예시다.
```text
gpu_power_usage_watts{index="0",name="Example GPU"} 125
gpu_power_usage_watts{index="1",name="Example GPU"} 110
```
같은 모델의 GPU라도 `index`가 다르면 별도 시계열이 된다.
### 7. 지표 값 갱신 — 56~60줄
```cpp
gpuUtilizationFamily->Add(labels).Set(metric.gpuUtilization);
memoryUtilizationFamily->Add(labels).Set(metric.memoryUtilization);
gpuFrequencyFamily->Add(labels).Set(metric.gpuFrequency);
memoryFrequencyFamily->Add(labels).Set(metric.memoryFrequency);
powerUsageFamily->Add(labels).Set(metric.powerUsage);
```
- `Add(labels)`: 해당 레이블 조합의 지표를 가져오거나 생성한다.
- `Set(value)`: 지표의 현재 값을 설정한다.

**`Add()`는 여기서 전력값을 더한다는 뜻이 아니다.** 값의 갱신은 `Set()`이 담당한다.

이 객체는 현재 지표를 관리하고, 과거 시계열 저장은 Prometheus 서버가 수집하면서 수행한다.
### 8. 프록시와 연결되는 전력 지표

앞서 읽은 프록시의 설정과 이름이 연결된다.
### 주의할 점

- **Registry, 지표를 노출하는 HTTP 서버, 시계열을 저장하는 Prometheus 서버는 역할이 다르다.**
- 이 파일은 GPU별 지표를 만들며 전체 GPU 전력을 합산하지 않는다.
- 프록시가 조회 결과의 첫 번째 시계열만 사용하면, 여러 GPU 중 어느 값을 선택했는지 확인해야 한다.
- 측정 실패를 나타내는 `-1.0`을 걸러내는 코드가 없다. 전달된 값이 그대로 Gauge에 설정된다.
- 장치 목록과 측정값 목록의 순서·개수가 대응한다고 가정한다.
- 27줄·33줄의 주석은 실제 등록 지표와 맞지 않는다. 실제 동작은 `Name()`과 `Set()`을 기준으로 읽는다.
- 이 파일에서는 포트를 지정하지 않는다. HTTP 지표 서버의 주소 설정은 `main.cpp` 쪽에서 다룬다.
### 여기까지 연결한 전체 흐름
```text
main.cpp
  → Exposer 생성·GPUCollector 등록
  → run()

Exposer
  → 주기적으로 수집기 호출

DeviceCollector
  → NVML에서 측정값 조회
  → GPUPrometheus에 전달

GPUPrometheus
  → GPU별 전력 지표 갱신

Prometheus 서버
  → 지표 수집·시계열 저장

프록시
  → 요청 시간 구간 조회·적분·CSV 저장 시도
```
