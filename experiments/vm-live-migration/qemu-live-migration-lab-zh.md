# QEMU 虚拟机热迁移实验笔记

本文由 AI 从韩文原文翻译 · [한국어](qemu-live-migration-lab.md)

本实验在同一台笔记本电脑的 WSL2 环境中，将正在运行的虚拟机从一个 QEMU 实例迁移到另一个 QEMU 实例。首先验证 RAM 中的计数器能否在 B 上继续运行，随后将实验扩展到运行 CPC 模拟推理服务的 Ubuntu 虚拟机。最终实验确认，在流式响应过程中迁移虚拟机后，客户端无需重新发送请求，即可通过同一条 HTTP 连接接收到 data: [DONE]。

## 0. 各阶段任务与结果

| 阶段 | 任务与结果 |
| --- | --- |
| cpc-platform 首次运行 | 在 WSL2 中通过了 cpc-platform 0.4.2（提交 28a8f86）的离线冒烟测试。233 个合成请求均处理成功，失败 0 个。 |
| QEMU 虚拟机迁移 | 在 WSL2 中启动 QEMU 实例 A 和 B，将正在运行计数器的 Linux 虚拟机从 A 迁移到 B，并确认计数值从 3 继续到 4。 |
| WSL 模拟推理流式响应 | 在 WSL 中使用 cpc up -s tests/data/scenario.yaml 启动服务，随后向网关发送 1 个请求，设置 stream: true 和 max_tokens: 1000。确认了 HTTP 200、sh-main-01、finish_reason: length 和 data: [DONE]。curl 的总接收时间约为 26 秒。 |
| CPC 虚拟机准备与基准运行 | 下载 Ubuntu 24.04 amd64 镜像并校验 SHA-256，在虚拟机内配置 CPC。在不进行迁移的情况下发送 1 个流式请求，确认了 HTTP 200、64 个 JSON 事件和 data: [DONE]。 |
| 流式响应期间的 A→B 迁移 | 在 CPC 发送响应期间迁移虚拟机。客户端无需重新发送请求，即可在同一条 HTTP 连接上接收到 data: [DONE]。 |

## 1. cpc-platform 首次运行

### 目的

为了在后续虚拟机迁移实验中使用 [cpc-platform 仓库](https://github.com/X1ngChui/cpc-platform)提供的模拟推理服务，先在 WSL2 中运行离线冒烟测试，确认服务能够正常启动并处理合成请求。

### 安装与运行命令

实验环境为 WSL2 Ubuntu、Python 3.14.4、cpc-platform 0.4.2（提交 28a8f86）。首次执行 git clone 时遇到 GnuTLS recv error (-110)。改用 HTTP/1.1 和浅克隆重试后，完成了安装和测试。

~~~bash
git -c http.version=HTTP/1.1 clone --depth 1 https://github.com/X1ngChui/cpc-platform.git ~/cpc-platform &&
cd ~/cpc-platform &&
git rev-parse --short HEAD &&
python3 -m venv .venv &&
source .venv/bin/activate &&
python -m pip install -e '.[dev]' &&
python scripts/smoke_test.py --offline
~~~

| 命令 | 作用 |
| --- | --- |
| git -c http.version=HTTP/1.1 clone --depth 1 … ~/cpc-platform | 将 GitHub 仓库克隆到 ~/cpc-platform。-c http.version=HTTP/1.1 仅对本次命令启用 HTTP/1.1，用于应对首次克隆时的连接错误。--depth 1 只获取最新一层提交，以减少下载量。 |
| git rev-parse --short HEAD | 输出当前检出的提交短哈希。本次实验确认其为 28a8f86。 |
| python3 -m venv .venv | 在 .venv 中创建项目专用的 Python 虚拟环境。 |
| source .venv/bin/activate | 在当前 shell 中激活虚拟环境。此后执行的 python 命令使用该环境中的 Python。 |
| python -m pip install -e '.[dev]' | 以可编辑模式（-e）安装当前目录中的项目，同时安装 dev 中定义的开发和测试依赖。可编辑模式下，修改源代码后可以直接运行。 |
| python scripts/smoke_test.py --offline | 运行离线冒烟测试。使用模拟推理服务和模拟电表，验证服务启动、合成请求处理、功率限制及故障应对。[scripts/smoke_test.py](https://github.com/X1ngChui/cpc-platform/blob/28a8f86/scripts/smoke_test.py) |

### 冒烟测试结果

| 验证项目 | 观察结果 | 实际日志 |
| :--- | :--- | :--- |
| 服务启动 | 电网服务、5 个站点、网关和控制器均进入就绪状态 | [ok]   grid http://127.0.0.1:9000<br>[ok]   sh http://127.0.0.1:9101<br>[ok]   gd http://127.0.0.1:9102<br>[ok]   gz http://127.0.0.1:9103<br>[ok]   nm http://127.0.0.1:9104<br>[ok]   lab http://127.0.0.1:9105<br>[ok]   gateway http://127.0.0.1:8080<br>[ok]   controller http://127.0.0.1:9300 |
| 合成请求回放 | 30 秒内到达 233 个请求，处理 233 个，失败 0 个。首令牌延迟中位数为 82ms，设施用电量为 0.3086kWh | arrived 233, served 233, failed 0, TTFT P50 0.082 s, facility energy 0.3086 kWh<br>[ok]   every request served (233/233) |
| 功率限制应对 | 对 nm 站点施加 5.92kW 的功率上限后，运行中的服务器减至 1 台，测试中的设施功率为 1.54kW | [ok]   event injected: facility limit of site nm 5.92 kW<br>[ok]   site nm reduced to 1 online servers (0 draining)<br>[ok]   facility power 1.54 kW <= limit 5.92 kW |
| 电表故障 | 系统报告测量值缺失及故障，lab 继续处理请求。电表恢复后，测量数据也恢复了 | [ok]   the power of lab is missing (device:gpu0), not replaced by another value<br>[ok]   /state of lab reports the meter fault and its reason<br>[ok]   lab keeps serving during the meter fault<br>[ok]   readings return with the meter |
| 站点故障 | sh 停止运行后，网关将其标记为不可用，控制器将其移出控制范围。其余站点处理了全部 15 个追加请求 | [ok]   the gateway marks sh unavailable<br>[ok]   the controller excludes sh with the reason (result=applied)<br>[ok]   the other sites keep serving (15/15, sites ['gd', 'gz', 'lab', 'nm']) |

所有验证项目均通过，运行日志最后输出以下成功消息。

~~~text
Smoke test passed
~~~

## 2. QEMU 虚拟机迁移

### 目的

第 1 节确认了计划部署到虚拟机的 cpc-platform 可以在 WSL2 中正常运行。将 CPC 部署到虚拟机之前，先验证通过 QEMU 迁移虚拟机后，正在执行的任务能否在目的端继续运行。
验证使用了仅在虚拟机内存中保存计数值的计数器。虚拟机重新启动时，计数器会从 1 开始，因此只需检查 B 的第一个计数值是否比 A 的最后一个计数值大 1，即可判断执行状态是否延续。

### 复现步骤

以下命令在 WSL2 的 x86_64 Ubuntu 中执行。

更新 APT 软件包列表，并安装运行虚拟机的 QEMU、在虚拟机中运行计数器的 BusyBox、打包启动所需文件的 cpio，以及下载内核镜像的 curl。

~~~bash
sudo apt update &&
sudo apt install -y qemu-system-x86 busybox-static cpio curl
~~~

进入毕业论文仓库，创建实验目录并下载 Alpine Linux 内核，然后使用该内核运行计数器虚拟机迁移实验。

~~~bash
cd ~/graduation-thesis &&
mkdir -p .local-analysis/vm-live-migration &&
curl --fail --location --retry 2 \
  --output .local-analysis/vm-live-migration/vmlinuz-virt.part \
  https://mirrors.aliyun.com/alpine/latest-stable/releases/x86_64/netboot-3.24.4/vmlinuz-virt &&
mv .local-analysis/vm-live-migration/vmlinuz-virt.part .local-analysis/vm-live-migration/vmlinuz-virt &&
python3 experiments/vm-live-migration/run.py .local-analysis/vm-live-migration/vmlinuz-virt
~~~

| 命令 | 作用 |
| --- | --- |
| curl --fail --location --retry 2 --output … | 将 Alpine Linux 内核下载到 vmlinuz-virt.part。遇到 HTTP 错误时以失败结束，跟随重定向，并在遇到临时错误时最多重试两次。 |
| mv …/vmlinuz-virt.part …/vmlinuz-virt | 下载成功后，将临时文件重命名为 vmlinuz-virt，以免把下载中断的不完整文件当作内核镜像使用。 |
| python3 experiments/vm-live-migration/run.py …/vmlinuz-virt | 使用下载的内核启动 QEMU 虚拟机。将运行计数器的虚拟机从 A 迁移到 B，并检查 B 的第一个计数值是否比 A 的最后一个值大 1。 |

### 计数器虚拟机迁移与验证流程

[运行脚本](run.py)

1. 将 BusyBox 和计数器脚本打包到 initramfs 中，然后在 QEMU A 中启动虚拟机并运行计数器。
2. 启动 QEMU B，让它等待接收迁移数据，再通过 QMP 向 A 发出虚拟机迁移请求。
3. 迁移完成后，确认虚拟机已在 A 上停止执行并在 B 上继续运行。检查 B 的第一个计数值是否恰好比 A 的最后一个值大 1，并将计数值和 QEMU 状态保存到 result.json。

### 运行结果

A 最后输出的计数值为 3，B 首次输出的计数值为 4，由此确认 B 延续了迁移前的执行状态。

~~~text
PASS: last counter on A = 3, first counter on B = 4
~~~

以下是 result.json 的主要字段。QEMU 报告迁移已完成，虚拟机已在 A 上停止执行，并在 B 上运行。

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

[QEMU 迁移结果](results/20261128-152353-152937/result.json)

迁移总耗时为 610ms，虚拟机暂停时间为 10ms。计数值可能随运行而变化，复现时应确认 B.serial.log 的第一个值恰好比 A.serial.log 的最后一个值大 1。每次运行的日志分别保存在 .local-analysis/vm-live-migration/ 下。

## 3. WSL 模拟推理流式响应

### 目的

第 2 节通过计数器确认了虚拟机迁移后，正在执行的任务能在 B 上继续运行。为后续验证 CPC 在流式响应期间迁移后能否维持同一条 HTTP 连接，先在 WSL 中直接运行 CPC，向网关发送 1 个流式请求，确认客户端能正常接收到 data: [DONE]。

### 运行命令

激活[第 1 节](#1-cpc-platform-首次运行)中创建的虚拟环境并启动服务。

~~~bash
cd ~/cpc-platform &&
source .venv/bin/activate &&
cpc up -s tests/data/scenario.yaml
~~~

在另一个 WSL 终端中向网关发送 1 个请求。

~~~bash
curl -i --no-buffer --max-time 120 \
  http://127.0.0.1:8080/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -H 'x-cpc-source: east' \
  -d '{"model":"cpc","stream":true,"max_tokens":1000,"messages":[{"role":"user","content":"hello"}]}'
~~~

| 命令 | 作用 |
| --- | --- |
| curl -i | 在响应正文之外，同时输出 HTTP 状态行和响应头，可用来确认 HTTP 200 和 CPC 选定的站点及节点。 |
| --no-buffer | 响应数据到达时立即输出，便于观察分批到达的流式响应。 |
| --max-time 120 | 从发起请求到收完响应，最多允许 120 秒。 |
| http://127.0.0.1:8080/v1/chat/completions | 将请求发送到同一 WSL 环境中监听 8080 端口的 CPC 网关。 |
| -H 'Content-Type: application/json' | 告知网关请求正文采用 JSON 格式。 |
| -H 'x-cpc-source: east' | 将 CPC 分配请求时使用的来源设为 east。 |
| -d '{…}' | 发送带 JSON 正文的 POST 请求。model: "cpc" 指定模型，stream: true 启用流式响应，max_tokens: 1000 限制最大输出令牌数。messages 包含用户消息 hello。 |

### 运行结果

确认了 HTTP 200、x-cpc-node: sh-main-01、finish_reason: length 和 data: [DONE]。curl 的总接收时间约为 26 秒。[WSL 直接运行日志](results/cpc-stream-baseline.log)

## 4. CPC 虚拟机准备与基准运行

### 目的

第 3 节中，直接在 WSL 中运行的 CPC 成功发送了完整的流式响应。本节将 CPC 安装到待迁移的 Ubuntu 虚拟机中，确认 WSL 客户端能否通过实验网络正常完成同样的请求。记录的响应内容和接收时间用于与后续流式响应期间的虚拟机迁移结果进行比较。

### 下载 Ubuntu 镜像并校验 SHA-256

在 WSL 中执行。先更新 APT 软件包列表，再安装用于创建初始配置镜像（seed.img）的 cloud-image-utils、用于创建虚拟机磁盘（guest.qcow2）的 qemu-utils，以及用于配置网桥和 TAP 接口的 iproute2。

~~~bash
sudo apt update &&
sudo apt install -y cloud-image-utils qemu-utils iproute2
~~~

下载 Ubuntu 24.04 云镜像及其校验和列表。镜像的 SHA-256 值与列表中的值一致后，以正式文件名保存镜像。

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

| 命令 | 作用 |
| --- | --- |
| base=…, image=… | 将 Ubuntu 镜像的下载地址和文件名分别存入变量。 |
| curl … -o SHA256SUMS "$base/SHA256SUMS" | 下载 Ubuntu 提供的 SHA-256 校验和列表。 |
| curl … -o "$image.part" "$base/$image" | 将云镜像下载为带 .part 后缀的临时文件。两条 curl 命令均在遇到 HTTP 错误时以失败结束（-f），跟随重定向（-L），遇到临时错误时最多重试两次（--retry 2）。 |
| awk … SHA256SUMS | 在列表中找到对应镜像的校验和，并将输出中的待校验文件名设为本次下载的 "$image.part"，以便校验该临时文件。 |
| sha256sum --check | 计算 .part 文件的 SHA-256 值，并与上一步得到的校验和比较。 |
| mv -- "$image.part" "$image" | 校验成功后去掉 .part 后缀，将文件保存为 noble-server-cloudimg-amd64.img。 |

### 运行结果

Ubuntu 24.04 amd64 云镜像通过了 SHA-256 校验，获得虚拟机的基础镜像 noble-server-cloudimg-amd64.img。

[Ubuntu 虚拟机镜像](https://cloud-images.ubuntu.com/noble/current/)

### 虚拟机首次启动与故障处理

下载 Ubuntu 镜像并完成 SHA-256 校验后，如果 guest.qcow2 尚不存在，则执行以下命令。命令会创建虚拟机磁盘，连接包含初始配置的 seed.img，并首次启动 Ubuntu 虚拟机。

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

| 命令或选项 | 作用 |
| --- | --- |
| lab="$HOME/graduation-thesis/experiments/vm-live-migration" | 将 guest-network.yaml 和 guest-cloud-config.yaml 所在的目录路径存到 lab 变量中。 |
| test ! -e guest.qcow2 | 检查 guest.qcow2 是否不存在。若文件已存在，通过 && 连接的后续命令就不会执行。 |
| qemu-img create -f qcow2 -F qcow2 -b "$PWD/…" guest.qcow2 12G | 以 Ubuntu 原始镜像为基础，创建虚拟容量为 12GB 的 QCOW2 磁盘。-f 指定新磁盘格式，-F 指定基础镜像格式，-b 指定基础镜像路径。虚拟机写入的变更保存在 guest.qcow2 中。 |
| cloud-localds --network-config=… seed.img … | 将网络配置和 CPC 安装配置写入 seed.img。虚拟机中的 cloud-init 在首次启动时读取这些配置。 |
| qemu-system-x86_64 -machine pc,accel=tcg -cpu max -smp 2 -m 2048 -nographic | 通过 QEMU 软件模拟（TCG）运行虚拟机。使用 max 虚拟 CPU 型号，配置 2 个虚拟 CPU 和 2GiB 内存，并在终端中查看启动控制台。 |
| -drive file=guest.qcow2,format=qcow2,if=virtio | 将 guest.qcow2 连接为虚拟机的启动磁盘。 |
| -drive file=seed.img,format=raw,if=virtio,readonly=on | 将 seed.img 作为只读配置磁盘连接到虚拟机。 |
| -nic user,model=virtio-net-pci,mac=52:54:00:18:00:01 | 连接使用指定 MAC 地址的虚拟网卡。QEMU 的用户模式网络让虚拟机能够在首次启动期间下载安装 CPC 所需的文件。 |

控制台输出 CPC_GUEST_READY: provisioning complete 且 QEMU 自动退出，表示虚拟机的初始配置已完成。

### 首次启动错误与重试

1. 首次启动时，CPC 软件包安装完成后，在准备测试数据的过程中出现了 Illegal instruction (core dumped)。
2. 怀疑虚拟 CPU 存在指令兼容性问题，因此保留了失败时使用的磁盘，重新创建虚拟机磁盘，并使用 -cpu max 重试。
3. 确认控制台输出 CPC_GUEST_READY: provisioning complete，随后 QEMU 自动退出。

### 在实验网络中启动

在 WSL 中创建网桥 cpcbr0，并接入供 QEMU 使用的 TAP 接口 cpctap-a，使 WSL 宿主机能够与虚拟机通信。实验网络中，宿主机使用 192.168.180.1，虚拟机使用 192.168.180.2。

首次配置时，使用 ip route 检查 192.168.180.0/24 是否与现有网段重叠。确认无重叠后再执行以下命令。如果两个接口均已配置，可直接复用原有配置。

~~~bash
sudo ip link add cpcbr0 type bridge &&
sudo ip addr add 192.168.180.1/24 dev cpcbr0 &&
sudo ip link set cpcbr0 up &&
sudo ip tuntap add dev cpctap-a mode tap user "$(id -un)" &&
sudo ip link set cpctap-a master cpcbr0 &&
sudo ip link set cpctap-a up
~~~

| 命令 | 作用 |
| --- | --- |
| sudo ip link add cpcbr0 type bridge | 创建充当虚拟交换机的网桥 cpcbr0。 |
| sudo ip addr add 192.168.180.1/24 dev cpcbr0 | 为网桥分配 WSL 宿主机侧 IP 地址 192.168.180.1/24。 |
| sudo ip link set cpcbr0 up | 启用网桥。 |
| sudo ip tuntap add dev cpctap-a mode tap user "$(id -un)" | 创建供 QEMU 使用的 TAP 接口 cpctap-a，允许当前 WSL 用户打开该接口。 |
| sudo ip link set cpctap-a master cpcbr0 | 将 cpctap-a 作为网桥 cpcbr0 的端口接入。 |
| sudo ip link set cpctap-a up | 启用 TAP 接口。 |

使用已安装 CPC 的 guest.qcow2 重新启动 Ubuntu 虚拟机，将虚拟网卡连接到 cpctap-a，让 WSL 宿主机能够访问 CPC 网关。

~~~bash
cd ~/graduation-thesis/.local-analysis/vm-live-migration/cpc-guest &&
qemu-system-x86_64 -machine pc,accel=tcg -cpu max -smp 2 -m 2048 -nographic \
  -drive file=guest.qcow2,format=qcow2,if=virtio \
  -drive file=seed.img,format=raw,if=virtio,readonly=on \
  -nic tap,ifname=cpctap-a,script=no,downscript=no,model=virtio-net-pci,mac=52:54:00:18:00:02
~~~

| 命令或选项 | 作用 |
| --- | --- |
| qemu-system-x86_64 -machine pc,accel=tcg -cpu max -smp 2 -m 2048 -nographic | 通过 QEMU 软件模拟运行虚拟机。使用 max 虚拟 CPU 型号，配置 2 个虚拟 CPU 和 2GiB 内存，并将控制台显示在终端中。 |
| -drive file=guest.qcow2,format=qcow2,if=virtio | 将已完成首次启动的 guest.qcow2 连接为启动磁盘。 |
| -drive file=seed.img,format=raw,if=virtio,readonly=on | 以只读方式连接存有虚拟机配置的 seed.img。 |
| -nic tap,ifname=cpctap-a,… | 将虚拟机的虚拟网卡连接到 WSL 中已创建的 cpctap-a。该 TAP 接口已接入网桥 cpcbr0。 |
| script=no,downscript=no | 配置 QEMU，使其在连接或断开 TAP 接口时无需运行单独的配置脚本。 |
| model=virtio-net-pci,mac=52:54:00:18:00:02 | 使用 Virtio 虚拟网卡，并指定与虚拟机实验 IP 配置匹配的 MAC 地址。 |

启动完成后，已注册的 CPC 服务会自动运行。从 WSL 通过 192.168.180.2:8080 访问网关，其余 CPC 服务在虚拟机内使用 127.0.0.1。

### 流式请求与结果

在新的 WSL 终端中先检查网关是否就绪。

~~~bash
curl -fsS --max-time 3 http://192.168.180.2:8080/readyz
~~~

在不迁移虚拟机的情况下发送 1 个 CPC 流式请求，将响应头、接收时间和响应正文保存到文件，然后确认是否收到了 [DONE]。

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

| 命令或选项 | 作用 |
| --- | --- |
| ( … ) | 在子 shell 中运行命令块。pipefail 设置和 out 变量仅在该命令块内生效。 |
| set -o pipefail | 如果 curl 失败，即使 tee 成功，也将整个管道视为失败。 |
| out="$HOME/…/cpc-guest" | 指定基准运行日志的保存目录。 |
| curl --fail-with-body --no-buffer --silent --show-error --max-time 120 | 出现 HTTP 错误时，保留响应正文并返回失败状态。收到响应数据后立即输出，隐藏进度显示但保留错误消息。请求最多允许 120 秒。 |
| --dump-header "$out/baseline.headers" | 保存 HTTP 200 等响应状态行和响应头。 |
| --trace-time --trace-ascii "$out/baseline.trace" | 为收发记录加上时间戳并保存，用于后续比较虚拟机迁移前后的数据接收间隔。 |
| http://192.168.180.2:8080/v1/chat/completions | 从 WSL 宿主机向 Ubuntu 虚拟机中的 CPC 网关发送请求。 |
| -H 'Content-Type: application/json', -H 'x-cpc-source: east' | 指定请求正文为 JSON 格式，并将请求来源 east 传给 CPC。 |
| -d '{…}' | 发送包含 hello 的 POST 请求。stream: true 启用流式响应，max_tokens: 1000 指定最大输出令牌数。 |
| \| tee "$out/baseline.sse" | 在终端中显示流式响应，同时保存到 baseline.sse。 |
| grep -Fx 'data: [DONE]' "$out/baseline.sse" | 如果上一步成功，在保存的响应中查找与 data: [DONE] 完全一致的行并输出。 |

### 运行结果

/readyz 返回 ready: true，并列出 4 个可用站点。响应的主要字段如下。

~~~json
{"ready":true,"usable_sites":["gd","gz","nm","sh"]}
~~~

流式请求返回 HTTP 200，由 sh-main-03 节点处理。[响应头日志](results/cpc-guest/baseline.headers)

~~~text
HTTP/1.1 200 OK
x-cpc-site: sh
x-cpc-node: sh-main-03
content-type: text/event-stream; charset=utf-8
~~~

响应包含 64 个 JSON 事件，最后一个事件的 finish_reason 为 length，随后收到了 data: [DONE]。[流式响应日志](results/cpc-guest/baseline.sse)

~~~text
data: [DONE]
~~~

## 5. 流式响应期间的 A→B 迁移

### 目的

第 4 节确认了 Ubuntu 虚拟机中的 CPC 流式请求在不迁移虚拟机时可以正常完成，并记录了响应接收时间作为基准。本节验证在 CPC 发送响应期间将虚拟机从 A 迁移到 B 后，客户端能否无需重新连接或重新发送请求，在同一条 HTTP 连接上接收到 data: [DONE]。

同时，将迁移前后的响应接收间隔与基准运行进行比较，观察迁移过程中客户端等待下一批响应数据的时间。

### 执行步骤

先关闭基准运行使用的 QEMU。在 QEMU 控制台按 Ctrl+a，再按 c 切换到 QEMU 监控器，然后输入 system_powerdown。

返回 WSL 命令行后，执行以下命令。复用第 4 节配置的网桥 cpcbr0 和源端 A 的 TAP 接口 cpctap-a。将目的端 B 使用的 cpctap-b 接入同一网桥，再用 run-cpc.py 启动 A 和 B，并在 CPC 流式响应期间迁移虚拟机。

~~~bash
cd ~/graduation-thesis &&
(ip link show cpctap-b >/dev/null 2>&1 || sudo ip tuntap add dev cpctap-b mode tap user "$(id -un)") &&
sudo ip link set cpctap-b master cpcbr0 &&
sudo ip link set cpctap-b up &&
python3 experiments/vm-live-migration/run-cpc.py
~~~

| 命令 | 作用 |
| --- | --- |
| ip link show cpctap-b >/dev/null 2>&1 | 检查 cpctap-b 是否已存在，将检查结果和错误消息都重定向到 /dev/null。 |
| \|\| sudo ip tuntap add dev cpctap-b mode tap user "$(id -un)" | 如果前面的检查命令失败，则创建 cpctap-b，并允许当前 WSL 用户使用该接口。 |
| sudo ip link set cpctap-b master cpcbr0 | 将 cpctap-b 接入源端 A 的 TAP 接口所在网桥 cpcbr0。 |
| sudo ip link set cpctap-b up | 启用 cpctap-b。 |
| python3 experiments/vm-live-migration/run-cpc.py | 启动 CPC 流式请求，在收到 5 个 JSON 响应事件后发出 A→B 迁移请求。检查迁移状态，并验证同一请求是否接收到 data: [DONE]。[运行脚本](run-cpc.py) |

run-cpc.py 以现有虚拟机磁盘为基础创建临时 QCOW2 写时复制层（overlay）。A 与等待接收迁移数据的 B 共用该层，迁移时由 QEMU 将磁盘锁从 A 交接给 B。两个 QEMU 实例的虚拟网卡使用相同的 MAC 地址，各自的 TAP 接口接入同一网桥，使虚拟机在迁移后保持原有 IP 地址。

迁移完成后，确认 A 为 postmigrate 状态、B 为 running 状态。如果客户端通过原来的 HTTP 请求收到 200 OK，并且无需重新发送请求即可接收到 data: [DONE]，则判定实验成功。迁移时间和虚拟机暂停时间记录在 result.json 中，客户端接收数据的时间记录在 stream.trace 中。若执行失败，查看同一运行目录中的 QEMU 和 curl 日志。

### 运行结果

在 CPC 发送流式响应期间发出 A→B 迁移请求。迁移后，同一个 HTTP 请求仍接收到了 data: [DONE]，脚本输出 PASS。

~~~text
CPC ready on A. Starting one streaming request.
Stream active. Migrating A → B.
PASS: A → B completed and the same HTTP request reached [DONE].
~~~

QEMU 报告迁移状态为 completed。虚拟机已在 A 上停止执行，并在 B 上运行。[迁移结果日志](results/cpc-guest/migration-20261203-093735-020011/result.json)

| result.json 字段 | 实际值 |
| --- | --- |
| migration.status | completed |
| source_after | postmigrate, running: false |
| destination_after | running, running: true |
| http_status | HTTP/1.1 200 OK |
| stream.json_events | 64 |
| stream.done | true |

最后一个响应事件的 finish_reason 为 length，紧接着收到了流结束标记。[流式响应日志](results/cpc-guest/migration-20261203-093735-020011/stream.sse)

~~~text
data: {"id": "cmpl-3b68734d07c644f1", "object": "chat.completion.chunk", "created": 1796261950, "model": "cpc-emulated", "choices": [{"index": 0, "delta": {"content": " that for it as with was on"}, "finish_reason": "length"}]}

data: [DONE]
~~~

## 6. 结果比较

| 测量指标 | 无迁移基准运行 | 流式响应期间 A→B 迁移 |
| --- | ---: | ---: |
| 从收到首批数据到收到最后一批数据 | 26.529 秒 | 26.943 秒 |
| 相邻数据接收记录的最大时间间隔 | 503.048ms | 905.855ms |
| JSON 流式事件数 | 64 个 | 64 个 |
| HTTP 响应与流结束标记 | 200、[DONE] | 200、[DONE] |

QEMU 报告的迁移总耗时为 3.949 秒，虚拟机暂停时间为 35ms。客户端日志中，相邻 Recv data 记录的最大时间间隔在基准运行中约为 503ms，在迁移运行中约为 906ms。观测到迁移完成的时间落在迁移运行的最大接收间隔内。

两种条件各运行了一次，处理请求的节点也不同，基准运行由 sh-main-03 处理，迁移运行由 sh-main-00 处理。约 403ms 是这两次运行中观测到的最大接收间隔之差。

[基准运行接收时间](results/cpc-guest/baseline.trace) · [迁移运行接收时间](results/cpc-guest/migration-20261203-093735-020011/stream.trace)

## 7. 结论

本实验在同一台 WSL2 宿主机上的两个 QEMU 实例之间迁移了正在运行的虚拟机。在计数器实验中，A 最后输出 3，B 紧接着输出 4，表明迁移后虚拟机延续了原有执行状态。在 CPC 模拟推理实验中，虚拟机在流式响应期间完成迁移，客户端无需重新发送请求，即可在同一条 HTTP 连接上接收到 data: [DONE]。

本结果来自同一宿主机上的一次模拟推理请求。跨物理宿主机迁移和使用真实加速器进行推理时的连接连续性与延迟，仍需在后续实验中验证。
