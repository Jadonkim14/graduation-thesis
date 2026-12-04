# QEMU VM 이전 실습 노트

같은 노트북의 WSL2에서 QEMU 두 인스턴스 사이로 실행 중인 VM을 옮기는 실습이다. 처음에는 RAM의 카운터가 B에서 이어지는지 확인했고, 이후 CPC 모의 추론을 실행하는 Ubuntu VM으로 실습을 확장했다. 최종 실험에서는 스트리밍 도중 VM을 옮긴 뒤에도 클라이언트가 재요청 없이 같은 HTTP 연결에서 data: [DONE]까지 수신했음을 확인했다.

## 0. 단계별 작업과 결과

| 단계 | 작업과 결과 |
| --- | --- |
| cpc-platform 첫 실행 | WSL2에서 cpc-platform 0.4.2, 커밋 28a8f86의 오프라인 스모크 테스트를 통과했다. 합성 요청 233건을 모두 처리했고 실패는 0건이었다. |
| QEMU VM 이전 | WSL2에서 QEMU 두 인스턴스를 A·B로 구성했다. A에서 카운터를 실행 중인 Linux VM을 B로 옮겼고, 3 → 4로 이어지는 것을 확인했다. |
| WSL 모의 추론 스트리밍 | WSL에서 cpc up -s tests/data/scenario.yaml로 서비스를 시작한 뒤, 게이트웨이에 stream: true, max_tokens: 1000으로 요청 1건을 보냈다. HTTP 200, sh-main-01, finish_reason: length, data: [DONE]을 확인했다. curl의 전체 수신 시간은 약 26초였다. |
| CPC 게스트 준비와 기준 실행 | Ubuntu 24.04 amd64 이미지를 내려받아 SHA-256을 검증하고, 게스트에 CPC를 구성했다. 이전 없이 스트리밍 요청 1건을 보내 HTTP 200, JSON 이벤트 64개, data: [DONE]을 확인했다. |
| 스트리밍 중 A→B 이전 | CPC가 응답을 보내는 도중 VM을 옮겼다. 클라이언트는 재요청 없이 같은 HTTP 연결에서 data: [DONE]까지 수신했다. |

## 1. cpc-platform 첫 실행

### 목적

[cpc-platform 저장소](https://github.com/X1ngChui/cpc-platform)의 모의 추론 서비스를 이후 VM 이전 실습에 사용하기 위해, 먼저 WSL2에서 오프라인 스모크 테스트를 실행해 서비스가 정상적으로 기동하고 합성 요청을 처리하는지 확인했다.

### 설치 및 실행 명령

환경은 WSL2 Ubuntu, Python 3.14.4, cpc-platform 0.4.2, 커밋 28a8f86이다. 처음에는 git clone이 GnuTLS recv error (-110)로 실패했다. HTTP/1.1과 얕은 복제로 다시 시도한 뒤 설치와 테스트를 완료했다.

~~~bash
git -c http.version=HTTP/1.1 clone --depth 1 https://github.com/X1ngChui/cpc-platform.git ~/cpc-platform &&
cd ~/cpc-platform &&
git rev-parse --short HEAD &&
python3 -m venv .venv &&
source .venv/bin/activate &&
python -m pip install -e '.[dev]' &&
python scripts/smoke_test.py --offline
~~~

| 명령 | 역할 |
| --- | --- |
| git -c http.version=HTTP/1.1 clone --depth 1 … ~/cpc-platform | GitHub 저장소를 ~/cpc-platform에 복제한다. -c http.version=HTTP/1.1은 이 명령에만 HTTP/1.1을 적용한다. 첫 복제에서 발생한 연결 오류에 대응하기 위해 사용했다. --depth 1은 최신 커밋 한 단계만 받아 복제량을 줄인다. |
| git rev-parse --short HEAD | 현재 체크아웃된 커밋의 짧은 해시를 출력한다. 이번 실습에서는 28a8f86을 확인했다. |
| python3 -m venv .venv | 프로젝트 전용 Python 가상환경을 .venv에 만든다. |
| source .venv/bin/activate | 현재 셸에서 가상환경을 활성화한다. 이후 python 명령은 이 가상환경의 Python을 사용한다. |
| python -m pip install -e '.[dev]' | 현재 디렉터리의 프로젝트를 편집 가능 모드(-e)로 설치하고, dev에 정의된 개발·테스트 의존성도 함께 설치한다. 편집 가능 모드에서는 소스 변경을 다시 설치하지 않고 실행에 반영할 수 있다. |
| python scripts/smoke_test.py --offline | 오프라인 스모크 테스트를 실행한다. 모의 추론과 모의 전력계를 사용해 서비스 기동, 합성 요청 처리, 전력 제한 및 장애 대응을 확인한다. [scripts/smoke_test.py](https://github.com/X1ngChui/cpc-platform/blob/28a8f86/scripts/smoke_test.py) |

### 스모크 테스트 결과

| 검증 항목 | 관찰 결과 | 실제 로그 |
| :--- | :--- | :--- |
| 서비스 기동 | 전력망 서비스, 5개 사이트, 게이트웨이, 컨트롤러가 모두 준비 상태에 도달 | [ok]   grid http://127.0.0.1:9000<br>[ok]   sh http://127.0.0.1:9101<br>[ok]   gd http://127.0.0.1:9102<br>[ok]   gz http://127.0.0.1:9103<br>[ok]   nm http://127.0.0.1:9104<br>[ok]   lab http://127.0.0.1:9105<br>[ok]   gateway http://127.0.0.1:8080<br>[ok]   controller http://127.0.0.1:9300 |
| 합성 요청 재생 | 30초 동안 233건 도착, 233건 처리, 실패 0건. 첫 토큰 지연 중앙값 82ms, 시설 에너지 0.3086kWh | arrived 233, served 233, failed 0, TTFT P50 0.082 s, facility energy 0.3086 kWh<br>[ok]   every request served (233/233) |
| 전력 제한 대응 | nm 사이트에 5.92kW 한도를 적용한 뒤 가동 서버가 1대로 줄었고, 테스트상 시설 전력은 1.54kW | [ok]   event injected: facility limit of site nm 5.92 kW<br>[ok]   site nm reduced to 1 online servers (0 draining)<br>[ok]   facility power 1.54 kW <= limit 5.92 kW |
| 전력 센서 장애 | 측정값 누락과 오류가 보고됐고, lab의 요청 처리는 계속됨. 센서 복구 후 측정값도 돌아옴 | [ok]   the power of lab is missing (device:gpu0), not replaced by another value<br>[ok]   /state of lab reports the meter fault and its reason<br>[ok]   lab keeps serving during the meter fault<br>[ok]   readings return with the meter |
| 사이트 장애 | sh 중단 후 게이트웨이가 사용 불가로 표시하고 컨트롤러가 제어 대상에서 제외함. 나머지 사이트가 추가 요청 15건 모두 처리 | [ok]   the gateway marks sh unavailable<br>[ok]   the controller excludes sh with the reason (result=applied)<br>[ok]   the other sites keep serving (15/15, sites ['gd', 'gz', 'lab', 'nm']) |

모든 검증 항목을 통과했으며, 실행 로그 마지막에 다음 성공 메시지가 출력되었다.

~~~text
Smoke test passed
~~~

## 2. QEMU VM 이전

### 목적

1절에서는 VM에 올릴 cpc-platform이 WSL2에서 정상적으로 실행되는지 확인했다. 다음 단계에서는 CPC를 VM에 올리기 전에, **QEMU로 VM을 옮겼을 때 실행 중이던 작업이 도착지에서 이어지는지** 먼저 검증했다. 
검증에는 게스트 메모리에만 값을 보관하는 카운터를 사용했다. 게스트를 새로 부팅하면 카운터는 1부터 시작하므로, **B의 첫 값이 A의 마지막 값에서 1 증가했는지** 보면 실행 상태가 이어졌는지 확인할 수 있다.

### 재현 절차

아래 명령은 WSL2의 x86_64 Ubuntu에서 실행한다.

APT의 패키지 목록을 갱신하고, VM을 실행하는 QEMU, 게스트에서 카운터를 실행하는 BusyBox, 초기 부팅 파일을 묶는 cpio, 커널 이미지를 내려받는 curl을 설치한다.

~~~bash
sudo apt update &&
sudo apt install -y qemu-system-x86 busybox-static cpio curl
~~~

졸업논문 저장소로 이동해 실습 폴더를 만들고, Alpine Linux 커널을 내려받은 뒤 그 커널로 카운터 VM 이전 실습을 실행한다.

~~~bash
cd ~/graduation-thesis &&
mkdir -p .local-analysis/vm-live-migration &&
curl --fail --location --retry 2 \
  --output .local-analysis/vm-live-migration/vmlinuz-virt.part \
  https://mirrors.aliyun.com/alpine/latest-stable/releases/x86_64/netboot-3.24.4/vmlinuz-virt &&
mv .local-analysis/vm-live-migration/vmlinuz-virt.part .local-analysis/vm-live-migration/vmlinuz-virt &&
python3 experiments/vm-live-migration/run.py .local-analysis/vm-live-migration/vmlinuz-virt
~~~

| 명령 | 역할 |
| --- | --- |
| curl --fail --location --retry 2 --output … | Alpine Linux 커널을 vmlinuz-virt.part에 내려받는다. HTTP 오류가 나면 실패로 처리하고, 리디렉션을 따라가며, 일시적인 오류가 발생하면 최대 두 번 재시도한다. |
| mv …/vmlinuz-virt.part …/vmlinuz-virt | 다운로드가 성공하면 임시 파일을 vmlinuz-virt로 바꾼다. 이렇게 하면 다운로드 도중에 끊긴 파일을 완료된 커널 이미지로 사용하는 일을 막을 수 있다. |
| python3 experiments/vm-live-migration/run.py …/vmlinuz-virt | 내려받은 커널로 QEMU 게스트를 부팅한다. 카운터를 실행 중인 VM을 A에서 B로 옮긴 뒤, B의 첫 카운터 값이 A의 마지막 값보다 1 큰지 확인한다. |

### 카운터 VM 이전 및 검증 흐름

[실행 스크립트](run.py)

1. BusyBox와 카운터 스크립트를 initramfs로 묶은 뒤, QEMU A에서 게스트를 부팅하고 카운터를 실행한다.
2. QEMU B를 이전 수신 대기 상태로 띄우고, QMP를 통해 A에 VM 이전을 요청한다.
3. 이전이 완료되면 A에서 VM 실행이 멈췄고 B에서 이어졌는지 확인한다. B의 첫 카운터 값이 A의 마지막 값보다 정확히 1 큰지 검사하고, 카운터 값과 QEMU 상태를 result.json에 저장한다.

### 실행 결과

A에서 마지막으로 출력한 카운터는 3이었고, B에서 처음 출력한 카운터는 4였다. B가 이전 직전의 실행 상태를 이어받았음을 확인했다.

~~~text
PASS: last counter on A = 3, first counter on B = 4
~~~

result.json의 주요 항목은 다음과 같다. QEMU는 이전이 완료됐고, A의 VM 실행은 중지됐으며 B에서는 실행 중이라고 보고했다.

~~~json
{
  "migration": {
    "status": "completed",
    "total-time": 610,
    "downtime": 10
  },
  "source": {
    "status": "postmigrate",
    "running": false
  },
  "destination": {
    "status": "running",
    "running": true
  }
}
~~~

[QEMU 이전 결과](results/20261128-152353-152937/result.json)

전체 이전에는 **610ms**가 걸렸고, VM이 일시정지한 시간은 **10ms**였다. 카운터 값은 실행마다 달라질 수 있으므로, 재현 시에는 A.serial.log의 마지막 값보다 B.serial.log의 첫 값이 정확히 1 큰지 확인한다. 로그는 .local-analysis/vm-live-migration/ 아래에 실행별로 저장된다.

## 3. WSL 모의 추론 스트리밍

### 목적

2절에서는 카운터를 통해 VM 이전 후에도 실행 중이던 작업이 B에서 이어지는지 확인했다. 이후 CPC 스트리밍 중에도 같은 HTTP 연결이 유지되는지 검증하기 위해, 먼저 CPC를 WSL에서 직접 실행했다. 게이트웨이에 스트리밍 요청 한 건을 보내 data: [DONE]까지 정상적으로 수신하는지 확인했다.

### 실행 명령

[1절](#1-cpc-platform-첫-실행)에서 설치한 가상환경을 활성화하고 서비스를 시작한다.

~~~bash
cd ~/cpc-platform &&
source .venv/bin/activate &&
cpc up -s tests/data/scenario.yaml
~~~

다른 WSL 터미널에서 게이트웨이로 요청 한 건을 보낸다. 

~~~bash
curl -i --no-buffer --max-time 120 \
  http://127.0.0.1:8080/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -H 'x-cpc-source: east' \
  -d '{"model":"cpc","stream":true,"max_tokens":1000,"messages":[{"role":"user","content":"hello"}]}'
~~~

| 명령 | 역할 |
| --- | --- |
| curl -i | 응답 본문과 함께 HTTP 상태 줄과 헤더를 출력한다. HTTP 200과 CPC가 선택한 사이트·노드를 확인할 수 있다. |
| --no-buffer | 응답을 모아 두지 않고 도착하는 대로 출력한다. 스트리밍 응답이 여러 조각으로 도착하는 모습을 확인할 수 있다. |
| --max-time 120 | 요청 시작부터 응답 수신 완료까지 최대 120초를 허용한다. |
| http://127.0.0.1:8080/v1/chat/completions | 같은 WSL 환경의 8080 포트에서 실행 중인 CPC 게이트웨이에 요청을 보낸다. |
| -H 'Content-Type: application/json' | 요청 본문이 JSON 형식임을 게이트웨이에 알린다. |
| -H 'x-cpc-source: east' | CPC가 요청을 배정할 때 사용할 출발지 값을 east로 지정한다. |
| -d '{…}' | JSON 본문을 담아 POST 요청을 보낸다. model: "cpc"를 지정하고, stream: true로 스트리밍을 요청하며, max_tokens: 1000으로 최대 출력 토큰 수를 제한한다. messages에는 사용자 메시지 hello를 담는다. |

### 실행 결과

HTTP 200, x-cpc-node: sh-main-01, finish_reason: length, data: [DONE]을 확인했다. curl의 전체 수신 시간은 약 26초였다. [WSL 직접 실행 로그](results/cpc-stream-baseline.log)

## 4. CPC 게스트 준비와 기준 실행

### 목적

3절에서 WSL에 직접 실행한 CPC는 스트리밍 응답을 끝까지 보냈다. 이번에는 이전 대상인 Ubuntu VM에 CPC를 설치하고, WSL 클라이언트가 실험용 네트워크를 통해 같은 요청을 정상적으로 완료하는지 확인했다. 이때 기록한 응답과 수신 시각을 이후 스트리밍 중 VM 이전 결과와 비교한다.

### Ubuntu 이미지 다운로드 및 SHA-256 검증

WSL에서 실행한다. 먼저 APT의 패키지 목록을 갱신하고, 초기 설정 이미지(seed.img)를 만드는 cloud-image-utils, 게스트 디스크(guest.qcow2)를 만드는 qemu-utils, 브리지와 TAP 인터페이스를 구성하는 iproute2를 설치한다.

~~~bash
sudo apt update &&
sudo apt install -y cloud-image-utils qemu-utils iproute2
~~~

Ubuntu 24.04 클라우드 이미지와 체크섬 목록을 내려받고, 이미지의 SHA-256 값이 목록과 일치하면 정식 파일명으로 저장한다.

~~~bash
cd ~/graduation-thesis &&
mkdir -p .local-analysis/vm-live-migration/cpc-guest &&
cd .local-analysis/vm-live-migration/cpc-guest &&
base=https://cloud-images.ubuntu.com/noble/current &&
image=noble-server-cloudimg-amd64.img &&
curl -fL --retry 2 -o SHA256SUMS "$base/SHA256SUMS" &&
curl -fL --retry 2 -o "$image.part" "$base/$image" &&
awk -v image="$image" '$2 == image || $2 == "*" image { print $1 "  " image ".part" }' SHA256SUMS | sha256sum --check &&
mv -- "$image.part" "$image"
~~~

| 명령 | 역할 |
| --- | --- |
| base=…, image=… | Ubuntu 이미지의 다운로드 주소와 파일명을 변수에 저장한다. |
| curl … -o SHA256SUMS "$base/SHA256SUMS" | Ubuntu에서 제공하는 SHA-256 체크섬 목록을 내려받는다. |
| curl … -o "$image.part" "$base/$image" | 클라우드 이미지를 .part가 붙은 임시 파일명으로 내려받는다. 두 curl 명령 모두 HTTP 오류 시 실패 처리하고(-f), 리디렉션을 따라가며(-L), 일시적 오류는 최대 두 번 재시도한다(--retry 2). |
| awk … SHA256SUMS | 목록에서 해당 이미지의 체크섬을 찾아, 검사할 파일명이 vmlinuz 등 다른 파일이 아닌 현재 다운로드한 "$image.part"를 가리키도록 출력한다. |
| sha256sum --check | .part 파일의 SHA-256 값을 계산해 앞에서 받은 체크섬과 비교한다. |
| mv -- "$image.part" "$image" | 체크섬 검사가 성공하면 .part를 떼어 noble-server-cloudimg-amd64.img로 저장한다. |

### 실행 결과

Ubuntu 24.04 amd64 클라우드 이미지의 SHA-256 검사에 성공해 noble-server-cloudimg-amd64.img를 게스트의 기반 이미지로 확보했다.

[Ubuntu 게스트 이미지](https://cloud-images.ubuntu.com/noble/current/) 

### 게스트 첫 부팅과 오류 해결

Ubuntu 이미지 다운로드와 SHA-256 검증을 마친 뒤, guest.qcow2가 없으면 아래 명령을 실행한다. 이 명령은 게스트 디스크를 만들고 초기 설정이 담긴 seed.img를 연결해 Ubuntu VM을 처음 부팅한다.

~~~bash
lab="$HOME/graduation-thesis/experiments/vm-live-migration" &&
cd "$HOME/graduation-thesis/.local-analysis/vm-live-migration/cpc-guest" &&
test ! -e guest.qcow2 &&
qemu-img create -f qcow2 -F qcow2 -b "$PWD/noble-server-cloudimg-amd64.img" guest.qcow2 12G &&
cloud-localds --network-config="$lab/guest-network.yaml" seed.img "$lab/guest-cloud-config.yaml" &&
qemu-system-x86_64 -machine pc,accel=tcg -cpu max -smp 2 -m 2048 -nographic \
  -drive file=guest.qcow2,format=qcow2,if=virtio \
  -drive file=seed.img,format=raw,if=virtio,readonly=on \
  -nic user,model=virtio-net-pci,mac=52:54:00:18:00:01
~~~

| 명령 또는 옵션 | 역할 |
| --- | --- |
| lab="$HOME/graduation-thesis/experiments/vm-live-migration" | guest-network.yaml과 guest-cloud-config.yaml이 있는 디렉터리 경로를 lab 변수에 저장한다. |
| test ! -e guest.qcow2 | guest.qcow2가 아직 없는지 확인한다. 이미 있으면 &&로 연결된 뒷부분은 실행되지 않는다. |
| qemu-img create -f qcow2 -F qcow2 -b "$PWD/…" guest.qcow2 12G | Ubuntu 원본 이미지를 기반으로 가상 용량이 12GB인 QCOW2 디스크를 만든다. -f는 새 디스크 형식, -F는 원본 이미지 형식, -b는 원본 이미지 경로를 지정한다. 게스트가 쓴 변경 사항은 guest.qcow2에 저장된다. |
| cloud-localds --network-config=… seed.img … | 네트워크 설정과 CPC 설치 설정을 seed.img에 담는다. 게스트의 cloud-init이 첫 부팅 때 이 설정을 읽는다. |
| qemu-system-x86_64 -machine pc,accel=tcg -cpu max -smp 2 -m 2048 -nographic | QEMU의 소프트웨어 에뮬레이션(TCG)으로 VM을 실행한다. 가상 CPU 모델은 max, 가상 CPU는 2개, 메모리는 2GiB로 설정하고 부팅 콘솔을 터미널에서 확인한다. |
| -drive file=guest.qcow2,format=qcow2,if=virtio | guest.qcow2를 VM의 부팅 디스크로 연결한다. |
| -drive file=seed.img,format=raw,if=virtio,readonly=on | seed.img를 읽기 전용 설정 디스크로 연결한다. |
| -nic user,model=virtio-net-pci,mac=52:54:00:18:00:01 | 지정한 MAC 주소의 가상 NIC를 연결한다. QEMU의 사용자 모드 네트워크를 통해 게스트가 첫 부팅 중 CPC 설치에 필요한 파일을 내려받을 수 있다. |

콘솔에 CPC_GUEST_READY: provisioning complete가 출력되고 QEMU가 자동 종료되면 게스트 초기 설정이 완료된 것이다.

### 첫 부팅 오류와 재시도

1. 첫 부팅에서 CPC 패키지 설치를 마친 뒤, 테스트 데이터를 준비하는 중 Illegal instruction (core dumped)가 발생했다.
2. 가상 CPU의 명령어 호환성 문제를 의심해 실패한 디스크를 보관하고, 새 게스트 디스크를 만든 뒤 -cpu max로 재시도했다.
3. CPC_GUEST_READY: provisioning complete 출력과 QEMU 자동 종료를 확인했다. 

### 실험 네트워크에서 부팅

WSL에 브리지 cpcbr0를 만들고, QEMU가 사용할 TAP 인터페이스 cpctap-a를 연결해 WSL 호스트와 게스트가 통신할 수 있게 한다. 실험 네트워크에서 호스트는 192.168.180.1, 게스트는 192.168.180.2를 사용한다.

처음 구성할 때는 ip route로 192.168.180.0/24가 기존 네트워크와 겹치는지 확인한 뒤, 겹치지 않으면 아래 명령을 실행한다. 두 인터페이스가 이미 구성되어 있으면 기존 설정을 그대로 사용한다.

~~~bash
sudo ip link add cpcbr0 type bridge &&
sudo ip addr add 192.168.180.1/24 dev cpcbr0 &&
sudo ip link set cpcbr0 up &&
sudo ip tuntap add dev cpctap-a mode tap user "$(id -un)" &&
sudo ip link set cpctap-a master cpcbr0 &&
sudo ip link set cpctap-a up
~~~

| 명령 | 역할 |
| --- | --- |
| sudo ip link add cpcbr0 type bridge | 가상 스위치 역할을 하는 브리지 cpcbr0를 만든다. |
| sudo ip addr add 192.168.180.1/24 dev cpcbr0 | 브리지에 WSL 호스트 측 IP 주소 192.168.180.1/24를 할당한다. |
| sudo ip link set cpcbr0 up | 브리지를 활성화한다. |
| sudo ip tuntap add dev cpctap-a mode tap user "$(id -un)" | QEMU가 사용할 TAP 인터페이스 cpctap-a를 만들고, 현재 WSL 사용자가 열 수 있도록 설정한다. |
| sudo ip link set cpctap-a master cpcbr0 | cpctap-a를 브리지 cpcbr0의 포트로 연결한다. |
| sudo ip link set cpctap-a up | TAP 인터페이스를 활성화한다. |

CPC가 설치된 guest.qcow2로 Ubuntu 게스트를 다시 부팅하고, 가상 NIC를 cpctap-a에 연결해 WSL 호스트에서 CPC 게이트웨이에 접속할 수 있게 한다.

~~~bash
cd ~/graduation-thesis/.local-analysis/vm-live-migration/cpc-guest &&
qemu-system-x86_64 -machine pc,accel=tcg -cpu max -smp 2 -m 2048 -nographic \
  -drive file=guest.qcow2,format=qcow2,if=virtio \
  -drive file=seed.img,format=raw,if=virtio,readonly=on \
  -nic tap,ifname=cpctap-a,script=no,downscript=no,model=virtio-net-pci,mac=52:54:00:18:00:02
~~~

| 명령 또는 옵션 | 역할 |
| --- | --- |
| qemu-system-x86_64 -machine pc,accel=tcg -cpu max -smp 2 -m 2048 -nographic | QEMU의 소프트웨어 에뮬레이션으로 VM을 실행한다. 가상 CPU 모델은 max, 가상 CPU는 2개, 메모리는 2GiB로 설정하고 콘솔을 터미널에 표시한다. |
| -drive file=guest.qcow2,format=qcow2,if=virtio | 첫 부팅을 마친 guest.qcow2를 부팅 디스크로 연결한다. |
| -drive file=seed.img,format=raw,if=virtio,readonly=on | 게스트 설정을 담은 seed.img를 읽기 전용으로 연결한다. |
| -nic tap,ifname=cpctap-a,… | 게스트의 가상 NIC를 WSL에 만들어 둔 cpctap-a에 연결한다. 이 TAP은 브리지 cpcbr0에 연결돼 있다. |
| script=no,downscript=no | QEMU가 TAP 연결이나 해제 시 별도의 설정 스크립트를 실행하지 않도록 한다. |
| model=virtio-net-pci,mac=52:54:00:18:00:02 | Virtio 가상 NIC를 사용하고, 게스트의 실험용 IP 설정과 일치하는 MAC 주소를 지정한다. |

부팅이 끝나면 등록된 CPC 서비스가 자동으로 시작된다. **WSL에서는 192.168.180.2:8080으로 게이트웨이에 접속**하고, 나머지 CPC 서비스는 게스트 내부에서 127.0.0.1을 사용한다.

### 스트리밍 요청 및 결과

새 WSL 터미널에서 게이트웨이 준비 상태를 먼저 확인한다.

~~~bash
curl -fsS --max-time 3 http://192.168.180.2:8080/readyz
~~~

VM을 이전하지 않은 상태에서 CPC 스트리밍 요청을 한 건 보내고, 응답 헤더·수신 시각·본문을 파일에 저장한 뒤 [DONE] 수신 여부를 확인한다. 

~~~bash
(
  set -o pipefail
  out="$HOME/graduation-thesis/.local-analysis/vm-live-migration/cpc-guest"
  curl --fail-with-body --no-buffer --silent --show-error --max-time 120 \
    --dump-header "$out/baseline.headers" \
    --trace-time --trace-ascii "$out/baseline.trace" \
    http://192.168.180.2:8080/v1/chat/completions \
    -H 'Content-Type: application/json' \
    -H 'x-cpc-source: east' \
    -d '{"model":"cpc","stream":true,"max_tokens":1000,"messages":[{"role":"user","content":"hello"}]}' \
    | tee "$out/baseline.sse" &&
  grep -Fx 'data: [DONE]' "$out/baseline.sse"
)
~~~

| 명령 또는 옵션 | 역할 |
| --- | --- |
| ( … ) | 블록을 서브셸에서 실행한다. pipefail 설정과 out 변수는 블록 안에서만 적용된다. |
| set -o pipefail | curl이 실패하면 tee가 성공해도 파이프라인 전체를 실패로 처리한다. |
| out="$HOME/…/cpc-guest" | 기준 실행 로그를 저장할 디렉터리를 지정한다. |
| curl --fail-with-body --no-buffer --silent --show-error --max-time 120 | HTTP 오류 시 응답 본문을 남기면서 실패 상태를 반환한다. 응답은 도착하는 대로 출력하고, 진행률 표시는 숨기되 오류 메시지는 표시한다. 요청에는 최대 120초를 허용한다. |
| --dump-header "$out/baseline.headers" | HTTP 200 등 응답 상태 줄과 헤더를 저장한다. |
| --trace-time --trace-ascii "$out/baseline.trace" | 송수신 기록에 시각을 붙여 저장한다. 이후 VM 이전 실험과 데이터 수신 간격을 비교하는 데 사용한다. |
| http://192.168.180.2:8080/v1/chat/completions | WSL 호스트에서 Ubuntu 게스트의 CPC 게이트웨이에 요청을 보낸다. |
| -H 'Content-Type: application/json', -H 'x-cpc-source: east' | 요청 본문 형식을 JSON으로 알리고 CPC에 요청 출발지를 east로 전달한다. |
| -d '{…}' | hello를 담은 POST 요청을 보낸다. stream: true로 스트리밍을 요청하고 max_tokens: 1000으로 최대 출력 토큰 수를 지정한다. |
| \| tee "$out/baseline.sse" | 스트리밍 응답을 터미널에 표시하면서 baseline.sse에도 저장한다. |
| grep -Fx 'data: [DONE]' "$out/baseline.sse" | 앞 단계가 성공하면 저장된 응답에서 data: [DONE]과 정확히 일치하는 줄을 찾아 출력한다. |

### 실행 결과

/readyz 응답에서 ready: true와 사용 가능한 사이트 4곳을 확인했다. 응답의 주요 필드는 다음과 같다.

~~~json
{"ready":true,"usable_sites":["gd","gz","nm","sh"]}
~~~

스트리밍 요청은 HTTP 200을 반환했고, sh-main-03 노드가 처리했다. [응답 헤더 로그](results/cpc-guest/baseline.headers)

~~~text
HTTP/1.1 200 OK
x-cpc-site: sh
x-cpc-node: sh-main-03
content-type: text/event-stream; charset=utf-8
~~~

응답에는 JSON 이벤트 64개가 있었고, 마지막 이벤트의 finish_reason은 length였다. 그 직후 data: [DONE]을 수신했다. [스트리밍 응답 로그](results/cpc-guest/baseline.sse)

~~~text
data: [DONE]
~~~

## 5. 스트리밍 중 A→B 이전

### 목적

4절에서는 Ubuntu 게스트에서 CPC 스트리밍 요청이 **VM 이전 없이 정상적으로 완료되는지** 확인하고, 응답 수신 시각을 기준으로 남겼다. 이번 절에서는 CPC가 응답을 보내는 중에 VM을 A에서 B로 옮겨도, **클라이언트가 재접속이나 재요청 없이 같은 HTTP 연결에서 data: [DONE]까지 받을 수 있는지** 검증한다.

또한 이전 전후의 응답 수신 간격을 기준 실행과 비교해, VM을 옮기는 동안 클라이언트가 얼마나 오래 다음 응답을 기다렸는지 확인한다.

### 실행 절차

기준 실행에 사용한 QEMU를 먼저 종료한다. QEMU 콘솔에서 Ctrl+a를 누른 뒤 c를 눌러 QEMU 모니터로 전환하고, system_powerdown을 입력한다.

WSL 프롬프트로 돌아오면 아래 명령을 실행한다. 4절에서 구성한 브리지 cpcbr0와 출발지 A의 TAP 인터페이스 cpctap-a를 재사용한다. 도착지 B용 cpctap-b를 같은 브리지에 연결한 뒤, run-cpc.py로 A와 B를 띄우고 CPC 스트리밍 도중 VM을 이전한다.

~~~bash
cd ~/graduation-thesis &&
(ip link show cpctap-b >/dev/null 2>&1 || sudo ip tuntap add dev cpctap-b mode tap user "$(id -un)") &&
sudo ip link set cpctap-b master cpcbr0 &&
sudo ip link set cpctap-b up &&
python3 experiments/vm-live-migration/run-cpc.py
~~~

| 명령 | 역할 |
| --- | --- |
| ip link show cpctap-b >/dev/null 2>&1 | cpctap-b가 이미 있는지 확인한다. 확인 결과와 오류 메시지는 화면에 표시하지 않는다. |
| \|\| sudo ip tuntap add dev cpctap-b mode tap user "$(id -un)" | 앞의 확인 명령이 실패하면 cpctap-b를 만들고, 현재 WSL 사용자가 사용할 수 있도록 설정한다. |
| sudo ip link set cpctap-b master cpcbr0 | cpctap-b를 출발지 A의 TAP이 연결된 브리지 cpcbr0에 연결한다. |
| sudo ip link set cpctap-b up | cpctap-b를 활성화한다. |
| python3 experiments/vm-live-migration/run-cpc.py | CPC 스트리밍을 시작하고 JSON 응답 이벤트 5개가 도착하면 A→B 이전을 요청한다. 이전 상태를 확인하고, 같은 요청이 data: [DONE]까지 도달했는지 검증한다. [실행 스크립트](run-cpc.py) |

run-cpc.py는 기존 게스트 디스크를 기반으로 임시 QCOW2 오버레이를 만든다. A와 수신 대기 중인 B는 같은 오버레이를 사용하고, 이전 시 QEMU가 디스크 잠금을 A에서 B로 넘긴다. 두 QEMU 인스턴스의 가상 NIC에는 같은 MAC 주소를 지정하고, 각 TAP을 같은 브리지에 연결해 이전 후에도 게스트 IP를 유지한다.

이전이 끝나면 A가 postmigrate, B가 running 상태인지 확인한다. 클라이언트가 기존 HTTP 요청에서 200 OK를 받고 재요청 없이 data: [DONE]까지 수신하면 성공이다. 이전 시간과 VM 일시정지 시간은 result.json에, 클라이언트의 데이터 수신 시각은 stream.trace에 남는다. 실패 시에는 같은 실행 폴더의 QEMU 및 curl 로그를 확인한다.

### 실행 결과

CPC가 스트리밍 응답을 보내는 도중 A→B 이전을 요청했다. 이전 후에도 같은 HTTP 요청에서 data: [DONE]까지 수신해 스크립트가 PASS를 출력했다.

~~~text
CPC ready on A. Starting one streaming request.
Stream active. Migrating A → B.
PASS: A → B completed and the same HTTP request reached [DONE].
~~~

QEMU는 이전 상태를 completed로 보고했다. A에서 VM 실행이 멈췄고, B에서는 실행 중이었다. [이전 결과 로그](results/cpc-guest/migration-20261203-093735-020011/result.json)

| result.json 항목 | 실제 값 |
| --- | --- |
| migration.status | completed |
| source_after | postmigrate, running: false |
| destination_after | running, running: true |
| http_status | HTTP/1.1 200 OK |
| stream.json_events | 64 |
| stream.done | true |

마지막 응답 이벤트의 finish_reason은 length였고, 바로 다음에 스트림 종료 표시가 도착했다. [스트리밍 응답 로그](results/cpc-guest/migration-20261203-093735-020011/stream.sse)

~~~text
data: {"id": "cmpl-3b68734d07c644f1", "object": "chat.completion.chunk", "created": 1796261950, "model": "cpc-emulated", "choices": [{"index": 0, "delta": {"content": " that for it as with was on"}, "finish_reason": "length"}]}

data: [DONE]
~~~

## 6. 결과 비교

| 측정 항목 | 이전 없는 기준 실행 | 스트리밍 중 A→B 이전 |
| --- | ---: | ---: |
| 첫 데이터부터 마지막 데이터 수신까지 | 26.529초 | 26.943초 |
| 연속 데이터 수신 블록 사이 최대 간격 | 503.048ms | 905.855ms |
| JSON 스트리밍 이벤트 | 64개 | 64개 |
| HTTP 응답과 스트리밍 종료 | 200, [DONE] | 200, [DONE] |

QEMU가 보고한 전체 이전 시간은 3.949초, VM 일시정지 시간은 35ms였다. 클라이언트 로그에서 연속된 Recv data 시각의 최대 간격은 기준 실행에서 약 503ms, 이전 실행에서 약 906ms였다. 이전 완료를 관측한 시점은 이전 실행의 최대 수신 간격 안에 있었다.

각 조건은 한 번씩 실행했고, 요청을 처리한 노드도 기준 실행에서는 sh-main-03, 이전 실행에서는 sh-main-00으로 달랐다. 약 403ms는 이번 두 실행에서 관찰한 최대 수신 간격의 차이다.

[기준 실행 수신 시각](results/cpc-guest/baseline.trace) · [이전 실행 수신 시각](results/cpc-guest/migration-20261203-093735-020011/stream.trace)

## 7. 결론

같은 WSL2 호스트의 QEMU 두 인스턴스 사이에서 실행 중인 VM을 이전했다. 카운터 실습에서는 A의 마지막 값 3에 이어 B에서 4가 출력돼, 이전 후에도 게스트의 실행 상태가 이어졌음을 확인했다. CPC 모의 추론 실습에서는 스트리밍 도중 VM을 이전한 뒤에도 클라이언트가 재요청 없이 같은 HTTP 연결에서 data: [DONE]까지 수신했다.

이 결과는 동일 호스트에서 실행한 모의 추론 요청 한 건에 대한 검증이다. 물리 호스트 간 이전과 실제 가속기 추론에서의 연결 유지 및 지연은 후속 실험에서 확인할 항목으로 남는다.
