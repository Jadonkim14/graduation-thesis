# 实验 2 运行记录：步骤 1\~7

本文由 AI 从韩文原文翻译 · [한국어](notes.md)

## 摘要

- 目的：把实验 1 搭好的主从结构放到单张 NVIDIA GPU 环境里运行，确认 GPU 推理和真实功率测量在 CPC 中能否正常工作。
- 做了什么：在阿里云 PAI DSW 免费试用实例（A10 一张，内存 29GiB）上用 vLLM 启动 Qwen2.5 1.5B，并用 cpc up 在一个进程中启动主节点（grid、gateway、controller）和从节点（站点代理 gpu1）。以三种请求率各 100 秒回放真实请求记录（azure-llm-2024-conv），并在 1 台真实服务器上再加 1 台模拟服务器，确认了服务器数按 1→2→1 变化的流程。
- 进行方式：与实验 1 相同。AI 按步骤写出命令并讲解，理解之后亲自执行再进入下一步。
- 已确认：DSW 免费试用实例里没有 Docker 守护进程，所以走了不用 Docker、直接运行 vLLM 的路径（路径 B）。发往网关的请求由从节点 gpu1-vllm0 处理（通过响应头确认）。回放真实请求记录并留下逐请求结果和功率的整个流程完整跑通。
- 主要结果：请求率 0.05（约每秒 3.6 个请求）的 SLO（TTFT 2 秒）达标率为 100%（364 个），0.1（约每秒 7.4 个）为 35.9%，0.2（约每秒 14.7 个）为 6.3%，并有 625 个被拒绝。极限在每秒约 4\~7 个请求之间。
- 功率：空载的 A10 为 9.53W，加载模型后空闲为 55W，生成期间为 149W（功率上限 150W）。负载变为 2 倍、4 倍时，100 秒回放的 IT 能耗为 0.0043、0.0046、0.0051kWh，几乎没有增加，所以越繁忙，每个请求的能耗越低（按设施功率计，每个请求 0.0147、0.0078、0.0075Wh）。
- 局限：对比模型与实验 1（0.5B）不同，所以无法给出 CPU 与 GPU 速度的精确倍数。每个请求率只跑了一次，每次只有 100 秒。能耗（约 1.2J/token）是用 1 秒间隔的功率估算的。
- 扩缩容：负载上升后，控制器判断目标为 2 台并开始启动（60 秒），期间队列最多积压到 42。第二台服务器开启后队列很快变为 0，但 30 秒后又做出减回 1 台的决定，紧接着尝试重启后又取消（振荡）。高负载（0.1）的 SLO 从 1 台时的 35.9% 提高到 59.2%，但仍不充分。
- 未确认：产生极限的原因（只有“输入很长的请求的 prefill 造成”这一假设）、高负载中失败的 1 个请求的原因（时间上与减少服务器的决定之后重合，但未能确认）、在 DSW 用资源配额方式（DinD）创建的话 Docker 是否可用。
- 方式变更：原计划在一张 GPU 上放两个 vLLM 来模拟扩缩容，但 CPC 配置检查禁止同一张 GPU 被重复指定，因而做不到，改为在同一站点增加一个模拟服务器池的场景来运行（见步骤 7）。第二台服务器的性能和功率是表中的值。
- 下一步：整理要问学长的问题（计划书第 7 节），论文用的实验用真实的多张 GPU 重新设计。

这是按[计划书](plan-zh.md)的步骤依次亲自执行的记录。每项工作按 做了什么 → 结果 → 含义 → 遇到的问题与解决 的顺序记录。

## 进展

| 步骤 | 内容 | 状态 |
|---|---|---|
| 步骤 1 | 创建 DSW 实例 | 完成（2026-12-13） |
| 步骤 2 | 环境检查，决定路径 A/B | 完成（2026-12-13） |
| 步骤 3 | vLLM 的 GPU 单独推理 | 完成（2026-12-13） |
| 步骤 4 | 安装 CPC、数据集、场景、启动主从节点（cpc up） | 完成（2026-12-16） |
| 步骤 5 | 通过网关发送 1 个请求并确认路由 | 完成（2026-12-16） |
| 步骤 6 | 用 cpc live 回放负载（请求率 0.05、0.1、0.2） | 完成（2026-12-16） |
| 步骤 7 | 确认扩缩容（1 台真实服务器 + 1 台模拟服务器） | 完成（2026-12-18） |
| 步骤 8 | 收集记录与整理，停止实例 | 完成（2026-12-18，实例只停止，没有删除） |

## 运行环境

| 项目 | 值 |
|---|---|
| 运行位置 | 阿里云 PAI DSW 免费试用实例（ecs.gn7i-c8g1.2xlarge） |
| GPU | NVIDIA A10 一张，23028MiB，功率上限 150W |
| 驱动·CUDA | 580.178.04，CUDA 13.0 |
| CPU·内存·磁盘 | 8 核，29GiB，98GB |
| Python | 3.12.3 |
| 镜像自带 torch | 2.7.0a0+7c8ec84dab.nv25.3（未改动） |
| vLLM | 0.35.0，在 venv-vllm 中（torch 2.14.0+cu130） |
| cpc-platform | 提交 28a8f86（v0.4.2），在 venv-cpc 中 |
| 模型 | Qwen2.5-1.5B-Instruct（检查点 2.88GiB），从 ModelScope 下载 |
| 工作目录 | `/mnt/workspace` |

## 步骤 1. 创建 DSW 实例

#### 做了什么

在阿里云免费试用中心领取 PAI-DSW 免费试用，在 PAI 控制台以公共资源类型、免费试用规格（A10 一张）创建了实例。

#### 含义

免费试用为 750 CU-Hour，A10 每小时约消耗 6.99 CU，所以实际可用时间约 107 小时。即使只是开着也会消耗，不用时就停止。

## 步骤 2. 环境检查

#### 做了什么

```bash
nvidia-smi
nvidia-smi --query-gpu=name,driver_version,memory.total,power.draw,power.limit --format=csv
nproc && free -h && df -h / /mnt
python3 --version
pip show vllm torch
which docker; docker version; docker info
ls -l /var/run/docker.sock /var/docker/proxy/docker-proxy.sock
```

#### 结果

- GPU 是 NVIDIA A10 一张，显存 23028MiB，驱动 580.178.04，CUDA 13.0，空闲功率以数字 9.96W 读出。
- CPU 8 核、内存 29GiB、磁盘 98GB 可用。Python 3.12.3，只有 torch，没有 vllm。
- docker 命令（客户端 28.1.0）存在，但出现 “Cannot connect to the Docker daemon”，也没有 docker.sock。
- 网络方面 GitHub、ModelScope、PyPI 可以访问，Hugging Face 被屏蔽。pip 使用阿里云内部镜像，vllm 文件（约 215MB）下载很快。

#### 含义

没有 Docker 守护进程，所以不能像实验 1 那样用 compose 启动容器的路径 A，而是直接运行 vLLM、用 cpc up 在一个进程中启动 CPC 的路径 B。此时服务器的开关由逻辑开关处理，无法确认真正开关进程的时间。因为 Hugging Face 被屏蔽，模型从 ModelScope 下载。

#### 遇到的问题与解决

pip 配置里有 `/etc/pip/constraint.txt`（环境变量 PIP_CONSTRAINT），固定了镜像的 torch 版本。vLLM 会安装自己所需的 torch，所以会冲突。为了不动镜像环境，另建了虚拟环境（venv），只在安装时执行 `unset PIP_CONSTRAINT`。

## 步骤 3. vLLM 的 GPU 单独推理

### 3-1. 安装 vLLM

#### 做了什么

```bash
python3 -m venv /mnt/workspace/venv-vllm
source /mnt/workspace/venv-vllm/bin/activate
unset PIP_CONSTRAINT
pip install vllm
pip install modelscope
```

#### 结果

安装了 vllm 0.35.0、torch 2.14.0+cu130，`torch.cuda.is_available()` 为 True。

### 3-2. 启动服务器并发送请求

#### 做了什么

```bash
export HF_HUB_OFFLINE=1
nohup vllm serve <模型本地路径> --served-model-name cpc --port 8000 \
  --max-model-len 8192 --gpu-memory-utilization 0.90 --max-num-seqs 32 \
  > /mnt/workspace/logs/vllm0.log 2>&1 &
curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
```

#### 结果

- 加载权重约 17 秒，引擎就绪（编译、分配 KV 缓存、预热）约 95 秒。日志显示 KV 缓存为 16.57GiB，可容纳 614,400 个 token。
- 请求正常响应，model 为 cpc，completion_tokens 为 32。回复在 max_tokens 处停止，所以 finish_reason 为 length。
- 启动服务器后 GPU 内存占用约 20GiB（设置为 0.90）。

#### 遇到的问题与解决

- 用模型名（Qwen/Qwen2.5-1.5B-Instruct）启动服务器时，引擎已经就绪，但之后 vLLM 去 huggingface.co 查询模型信息，卡在 “Network is unreachable” 和重试（1/5）上，服务器打不开。直接给出 ModelScope 下载的本地文件夹路径，并设置 `HF_HUB_OFFLINE=1` 解决。
- 等待服务器启动的 `until curl ...; do sleep 5; done` 循环在服务器没起来时一直不结束，占住了终端。用 Ctrl+C 结束，之后改用限制次数的 `for` 循环。服务器通过 `nohup` 单独运行，不受影响。

### 3-3. 速度与功率

#### 做了什么

以 1 秒间隔记录功率和 GPU 使用率，同时发送一次 512 token 的请求（`ignore_eos`）。

#### 结果

- 用时 4.234 秒，completion_tokens 512，约 121 tok/s。
- 功率先是 54.87W（0%），然后升到 123.15W、149.04W、149.05W、149.39W（均为 100%），结束后立刻是 89.67W（0%），再慢慢降下来。
- 约 142W 持续 4.2 秒生成 512 token，所以能耗估算约 1.2J/token。

#### 含义

仅一个请求，A10 就用到接近功率上限（150W）。要与实验 1 的 CPU（0.5B 模型，单独约 44 tok/s）直接比较速度，必须用同一模型。GPU 的优势在并发请求多的时候，所以这一对比在步骤 6 进行。

## 步骤 4. 启动 CPC 主节点和 GPU 从节点

### 4-1. 安装 CPC 与确认 nvml 传感器

#### 做了什么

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

#### 结果

nvml 传感器为 available，能读出 gpu0（NVIDIA A10）的功率、累计能耗（J）、使用率。rapl 和 ipmi 不可用。此时功率为 55.27W，使用率 0%。

#### 含义

与实验 1 的模拟功率计不同，这次的功率是实测值。CPU 功率无法测量，所以场景的 measurement 只用 nvml，并设 host: excluded。空闲状态在加载模型之前是 9.53W（实例停止后再启动时确认），加载之后是 55W，可见仅仅开着服务器就有功率差异。

### 4-2. 准备数据集

#### 做了什么

```bash
python examples/datasets/cn_grid/convert.py --start 2026-01-01 --end 2027-01-01
python examples/datasets/azure_llm.py --variant 2024-conv --zero-output fail
```

#### 结果

cn-grid-2026 生成了 9600 行（4 个省份）。azure-llm-2024-conv 在 DSW 上没能下载。

#### 遇到的问题与解决

- 第一次 azure 下载因 ReadTimeout 失败。尝试了 curl 断点续传（`-C -`），但 .part 文件是 0 字节。
- 检查后发现 github.com 主页可以打开，但传大文件的 release-assets.githubusercontent.com 和存放 2023 文件的 raw.githubusercontent.com（Connection reset）在 DSW 上被屏蔽。
- 所以把实验 1 中在笔记本（WSL2）上做好的 azure-llm-2024-conv（266MB）用 tar 打包，通过 JupyterLab 上传，并解压到 `~/.cache/cpc/datasets`。结果用上了与实验 1 完全相同的负载记录。

### 4-3. 编写并检查场景

#### 做了什么

把实验 1 的 CPU 站点换成只有一个 GPU 站点 gpu1 的场景 `/mnt/workspace/exp2/scenario.yaml`。upstream 为 `http://127.0.0.1:8000`（没有 container，逻辑开关），measurement 为 nvml。服务器类型表是临时值，只反映了步骤 3 的实测值：空闲功率 55W 和低负载时每 token 约 8ms。

```bash
cpc check -s /mnt/workspace/exp2/scenario.yaml
```

#### 结果

Scenario check passed.

### 4-4. 确认停止后恢复

实例停止后重新启动时，`/mnt/workspace` 中的两个 venv、cpc-platform，以及 `~/.cache/cpc/datasets` 中的 cn-grid 都保留着。只有运行中的 vLLM 服务器会被关掉。实例名称（pod）会变。删除的话这些内容可能消失，所以只停止。

### 4-5. 启动主节点和从节点（cpc up）

#### 做了什么

重新启动 vLLM 后（实例停止再启动后它是关闭的），在终端 2 用 cpc up 启动服务。服务器运行期间会占用该终端，所以检查和请求在终端 1 进行。

```bash
cpc up -s /mnt/workspace/exp2/scenario.yaml --log-dir /mnt/workspace/exp2/logs
```

#### 结果

grid 9000、站点代理 gpu1 9101、gateway 8080、controller 9300 启动，并输出 “site gpu1 power sensors: ['nvml']; host part: excluded”。日志存放在 /mnt/workspace/exp2/logs/ 下按时间命名的文件夹中。

#### 含义

实验 1 中拆成主节点 5 个容器和从节点 2 个容器启动的东西，这次由一个进程一起启动。实验 1 中模拟功率计的位置由 nvml 传感器取代。

## 步骤 5. 通过网关发送 1 个请求并确认路由

#### 做了什么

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

#### 结果

- grid 为 alive，gateway、controller、站点代理为 ready: true。gateway 的 usable_sites 中有 gpu1，各服务之间的累计错误均为 0。
- 站点状态为 nodes_on 1、槽位 32、queue_limit 128、平均处理时间估计（est_service_s）3.9 秒。it_power_w 61.1W，facility_power_w 76.38W（乘以 PUE 1.25 的值），power_scope 为 accelerators，energy_coverage 为 1.0。
- 请求为 200 OK，响应头带有 x-cpc-site gpu1、x-cpc-node gpu1-vllm0、x-cpc-route-reason nearest、x-cpc-queue-s 0.0000、x-cpc-service-s 0.2743。回复内容与 vLLM 单独推理时相同。

#### 含义

请求沿网关 → 站点 gpu1（站点代理）→ vLLM 的路径被处理，与实验 1 中用 cpu1-llm0 确认的流程相同。处理时间 0.2743 秒对应 32 token 约 117 tok/s，所以经过 CPC 路径与 vLLM 单独运行（约 121 tok/s）几乎没有速度差异。

## 步骤 6. 用 cpc live 回放负载

#### 做了什么

在 cpc up 运行的状态下以 --local 连接，回放 azure-llm-2024-conv 100 秒。改变请求率（rate-scale）会让请求集合本身改变，所以只在相同条件之间比较。从服务器空闲状态开始，饱和的运行之后会等服务器空闲后再进行下一次。

```bash
cpc live -s /mnt/workspace/exp2/scenario.yaml --local --duration 100 --rate-scale <值> \
  --out /mnt/workspace/exp2/results/live-<编号>
cpc compare <结果文件夹们>
```

#### 结果

| rate-scale | 到达 | 处理 | 拒绝 | SLO 达标 | TTFT 中位数（秒） | TTFT P99（秒） | IT 能耗（kWh） | 设施能耗（kWh） |
|---|---|---|---|---|---|---|---|---|
| 0.05（live-1） | 364 | 364 | 0 | 100.0% | 0.109 | 0.511 | 0.004 | 0.005 |
| 0.1（live-3） | 743 | 743 | 0 | 35.9% | 4.173 | 7.240 | 0.005 | 0.006 |
| 0.2（live-2） | 1467 | 842 | 625 | 6.3% | 16.765 | 19.579 | 0.005 | 0.006 |

费用为 0.007、0.007、0.008 CNY，碳排放为 0.003、0.003、0.004kg，100 秒内数值太小，没有解读价值。

#### 含义

- 到 0.05 为止不会产生队列，从 0.1 开始所有请求都要在队列里等几秒，TTFT 达到 4 秒以上。0.2 时站点队列被填满，出现拒绝。站点拒绝请求的标准是队列长度达到 queue_limit，而 queue_limit 为开启的槽位数（32）× queue_limit_per_slot（默认 4.0）= 128。这就是实验 1 中遗留为未确认事项的答案。
- 这一张 GPU 的极限在每秒约 4\~7 个请求之间。槽位（32）足够，但处理速度到了极限。原因是假设：azure 对话记录里混有输入很长的请求，前半部分计算（prefill）长时间占用 GPU。要确认，需要同时查看逐请求的输入输出长度和延迟。
- 即使负载变为 2 倍、4 倍，能耗也只是从 IT 0.0043 小幅增加到 0.0051kWh。因为 A10 在 0.05 时就已经在功率上限附近工作，空闲时也要吃 55W。所以每个请求的能耗从 0.0147Wh 降到 0.0078、0.0075Wh（结果 summary.json 的 wh_per_request，按设施功率计，除以已处理的请求数）。越集中使用，每个请求的能耗越低，这一点对能耗感知调度有意义。
- 与实验 1 的 CPU（请求率 0.002 时 2 个请求，0.006 时 SLO 90%）相比，在满足同样 SLO 的情况下处理的请求数相差 100 倍以上，但笔记本 CPU 的 0.5B 与 A10 的 1.5B 模型大小不同，所以不能说出精确倍数。

#### 遇到的问题与解决

compare 输出中的 failed 一栏把站点拒绝的请求（625 个）也算进去了。与 cpc live 摘要中的 failed 0、rejected by sites 625 个数相同。

## 步骤 7. 确认扩缩容（1 台真实服务器 + 1 台模拟服务器）

### 7-1. 方式变更

#### 做了什么

原本想在一张 GPU 上启动两个 vLLM（端口 8000、8001），并把场景的 upstream 增加为两个。检查 CPC 的配置检查代码（src/cpc/config.py 的 _check_site）后发现，同一个场景里把同一张 GPU 重复指定给两个 upstream 是被禁止的（duplicate upstream ids or accelerators）。这是因为每台服务器要分别读取自己 GPU 的功率。所以改为在同一站点 gpu1 再增加一个模拟（emulated）服务器池的场景（scenario-scale.yaml）。模拟服务器依据服务器类型表（功率、每 token 时间）来模拟，不需要 GPU。cpc check 通过。

#### 含义

可以确认的是决定服务器数量的判断（controller）、开关延迟（boot_s）、请求分配。局限是第二台服务器的性能和功率不是实测，而是表中的值。无法反映真实两张 GPU 时的结果，所以要作为论文结果使用，需要用真实的多张 GPU 重新实验。

### 7-2. 执行

#### 做了什么

重新启动实例（起初出现库存不足错误，后来启动成功），以本地路径重新启动 vLLM，并在只开一台服务器的状态下启动 cpc up。服务器数量变化每 5 秒按站点状态记录（poll.sh、nodes.log）。

```bash
cpc up -s /mnt/workspace/exp2/scenario-scale.yaml --initial-active 1 --log-dir /mnt/workspace/exp2/logs
cpc live -s /mnt/workspace/exp2/scenario-scale.yaml --local --duration 60 --rate-scale 0.02 --out /mnt/workspace/exp2/results/scale-1-low
cpc live -s /mnt/workspace/exp2/scenario-scale.yaml --local --duration 150 --rate-scale 0.1 --out /mnt/workspace/exp2/results/scale-2-high
cpc live -s /mnt/workspace/exp2/scenario-scale.yaml --local --duration 150 --rate-scale 0.02 --out /mnt/workspace/exp2/results/scale-3-low
```

#### 结果

| 运行 | 到达 | 处理 | SLO 达标 | TTFT 中位数（秒） | TTFT P99（秒） | IT 能耗（kWh） | 设施能耗（kWh） | 每个请求（Wh） |
|---|---|---|---|---|---|---|---|---|
| scale-1-low（0.02，60 秒） | 81 | 81 | 100% | 0.061 | 0.460 | 0.0020 | 0.0025 | 0.0313 |
| scale-2-high（0.1，150 秒） | 1118 | 1117 | 59.2% | 0.875 | 6.446 | 0.0085 | 0.0106 | 0.0095 |
| scale-3-low（0.02，150 秒） | 205 | 205 | 100% | 0.057 | 0.468 | 0.0055 | 0.0069 | 0.0338 |

- scale-2-high 中拒绝为 0 个，失败 1 个。从请求记录（requests.parquet）看，真实服务器（gpu1-vllm0）处理了 987 个，模拟服务器（gpu1-emu-00）处理了 130 个。路由原因为 nearest 561 个、overflow_wait_exceeded 556 个。
- 控制器时间线（controller 日志与 5 秒间隔的状态记录）：
  - 10:21:32 目标服务器数变为 2，开始启动模拟服务器（boot_s 60 秒）。这期间队列最多积压到 42。
  - 第二台服务器开启后，队列在几秒内降为 0。
  - 约 30 秒后的 10:23:02，又做出减回 1 台的决定（draining）。
  - 10:23:32 再次尝试启动，10:24:02 取消。
  - 负载降下来之后稳定在 1 台（nodes.log 末尾为 on 1）。

#### 含义

- 默认策略（reactive）的特点原样显现。增加时立刻判断，但因为启动延迟（60 秒），效果相应推后，这期间 SLO 受损。减少时没有等待时间（dwell），每个判断周期（30 秒）减一台，所以负载起伏时会反复开关（振荡）。
- 服务器 1 台时（步骤 6，相同请求率 0.1）SLO 35.9%、TTFT 中位数 4.17 秒，变成了 59.2%、0.875 秒，有所改善。不过运行时间分别是 100 秒和 150 秒，而且各只跑了一次，所以不是精确比较。
- 启动延迟和振荡是能耗感知调度算法中可以改进的地方。提前开启、减少时设置等待时间等想法由此而来。
- 每个请求的能耗在低负载（0.03Wh）时比高负载（0.0095Wh）大三倍左右。与步骤 6 趋势相同。模拟服务器的功率是表中的值，所以这些数值用来看趋势，不是绝对值。

#### 遇到的问题与解决

- 启动实例时出现 “ecs.gn7i-c8g1.2xlarge is not enough currently”（库存不足）错误。这是暂时的，等一等就启动了。除了重试，还可以在停止状态下更换规格（V100 为 14.553 CU/h）或换地域（需要重新搭建环境）。
- 高负载期间有 1 个请求失败。网关日志里留有 upstream_error（ReadError），时间与 draining 决定之后（约 10:23:14）重合，但并未确认这就是原因。作为未确认处理。
- 想用 pkill 关掉 5 秒间隔记录的循环却没能关掉，所以改成写成脚本（poll.sh），用进程号来关闭。

### 7-3. 结果文件

在 experiments/gpu-inference/results/ 下放了每次运行的 summary.json、timeseries.csv、decisions.jsonl、run.yaml、datapackage.yaml，以及 nodes.log、poll.sh、live 日志、控制器日志。体积较大的 gateway.jsonl 和 requests.parquet 没有放入仓库，需要的话在 DSW（/mnt/workspace/exp2/results）或下载的原始文件中。

## 经验

- DSW 免费试用（公共资源）没有 Docker 守护进程，只能走路径 B。
- 这个环境的网络只有 GitHub 主页、PyPI（阿里云镜像）、ModelScope 可靠，Hugging Face 和 GitHub 文件服务器被屏蔽。大文件从笔记本下载后上传更快。
- vLLM 用模型名启动会卡在 Hugging Face 查询上，所以使用本地路径和 `HF_HUB_OFFLINE=1`。
- 无限等待循环（until）会占住终端。要限制次数。
- 实例即使只是开着，免费试用时间也会减少，用完后立即停止。
- 逐步提高负载回放就能看出极限在哪。0.05 有余量，0.1 出现队列，0.2 出现拒绝。饱和运行之后，等服务器空闲（busy 0、queue_len 0）再进行下一次运行。
- 这张 GPU 即使任务很少也耗电（空闲 55W），所以越集中使用，每个请求的能耗越低。
- 制定计划时，先在代码中确认工具的配置检查规则（禁止重复指定同一 GPU），可以避免走进死胡同。
- 反应式策略在增加时受启动延迟拖累，在减少时因没有等待时间而振荡。评估扩缩容时，不能只看平均指标，还要同时看服务器数量随时间的变化。
- 摘要表里的能耗是四舍五入的值，所以计算每个请求的能耗时要用 summary.json 中的精确值。
- 免费 GPU 实例有时库存不足，可能无法启动。停止 15 天后免费系统盘会被删除，所以要在此之前下载结果。
