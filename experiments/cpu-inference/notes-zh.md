# 实验 1 运行记录：步骤 0\~6

[한국어](notes.md) · 本文由 AI 从韩文原文翻译，可能有翻译腔。内容以韩文原文 notes.md 为准。

## 摘要

- 目的：确认主节点（接收请求·决策）与从节点（CPU 推理）能够通信并处理真实请求。
- 做了什么：在一台笔记本（WSL2，16 核，内存 7.1GiB）上启动了主节点 5 个容器和从节点 2 个容器。模型为 Qwen2.5 0.5B（q4）。把真实请求记录（azure-llm-2024-conv）按降低后的请求率每次回放 100 秒。
- 进行方式：AI 按步骤写出命令并讲解，理解内容后亲自执行，再进入下一步。AI 协助编写命令、讲解、解读结果和整理文档。
- 目前理解的部分：大致理解了主节点和从节点如何连接、请求如何被处理和记录的整体流程。
- 已确认：发往网关的请求由从节点 cpu1-llm0 处理（通过响应头确认）。回放真实请求记录并留下逐请求结果的整个流程完整跑通。
- 主要结果：在服务器空闲且笔记本接着充电器时，请求率 0.002 的 SLO（TTFT 2 秒）达标率为 100%（2 次），0.006 为 90%，0.004 为 38%，0.01 为 51%。
- 如果在上一次运行积压的请求还没处理完时就开始下一次运行，结果会明显变差。因此每次运行前都等服务器空闲下来。
- 假设：在电池供电时，同样负载下 SLO 降到 20%（仅 1 次）。未达标的请求主要是输入很长的请求（最长 7835 token），我们认为长请求会拖慢后面跟着的请求。
- 局限：功率来自固定 120W 的模拟功率计，能耗·成本·碳排放的数值没有意义。只有一台笔记本，需要仿真站点的部署检查（冒烟测试）没能完整运行。
- 未确认：站点拒绝请求的标准，网关累计 273 个错误的发生时间与原因。
- 下一步：在实验 2 中用 NVIDIA GPU 服务器验证 GPU 推理以及路由·扩缩容。

这是按[计划书](plan-zh.md)的步骤依次亲自执行的记录。每项工作按 做了什么 → 结果 → 含义 → 遇到的问题与解决 的顺序记录。

## 进展

| 步骤 | 内容 | 状态 |
|---|---|---|
| 步骤 0 | 环境检查 | 完成（2026-12-10） |
| 步骤 1 | llama.cpp CPU 单独推理 | 完成（2026-12-10） |
| 步骤 2 | 启动主节点 | 完成（2026-12-11） |
| 步骤 3 | 启动从节点并连接主节点 | 完成（2026-12-11） |
| 步骤 4 | 通过网关发送第一个请求 | 完成（2026-12-11） |
| 步骤 5 | 用 cpc live 回放负载并解读 | 完成（2026-12-11） |
| 步骤 6 | 部署检查与记录收集 | 完成（2026-12-11）。由于实验环境（一台笔记本）的限制，冒烟测试没能完整运行 |

## 运行环境（2026-12-10）

| 项目 | 值 |
|---|---|
| 运行位置 | 笔记本 WSL2 |
| Python | 3.14.4 |
| CPU | 16 核（`nproc`） |
| 内存 | 7.1GiB（可用 5.9GiB），交换空间 2GiB（`free -h`） |
| cpc-platform | 提交 28a8f86 |
| Docker | Docker Engine 29.10.1（Docker Desktop 4.102.0），Compose v5.8.1 |
| llama.cpp 镜像 | `ghcr.io/ggml-org/llama.cpp:server`，digest `sha256:a43fd2e2f8bb0caf7cf5ba80cbd017e4ba350ee72cfa91dcde8777b6950b444b` |
| 模型 | `qwen2.5-0.5b-instruct-q4_k_m.gguf`（468.6MB），存放在 `~/models` |

## 步骤 0. 环境检查

### 0-1. 检查代码·Python·硬件·Docker

#### 做了什么

```bash
cd ~/cpc-platform && git rev-parse --short HEAD
. .venv/bin/activate
python3 --version
nproc && free -h
docker version && docker compose version
```

#### 结果

- 提交 28a8f86，Python 3.14.4，CPU 16 核，内存 7.1GiB（可用 5.9GiB），交换空间 2GiB。
- 一开始在 WSL 中找不到 docker 命令。

#### 遇到的问题与解决

- 原因：Docker Desktop 的 WSL 集成没有打开。
- 解决：在 Docker Desktop 的 Settings → Resources → WSL integration 中打开所用的发行版，点击 Apply & restart。之后 `docker version && docker compose version` 正常输出（Engine 29.10.1，Compose v5.8.1）。

#### 含义

- 与 11 月实践时相同的提交和 Python 环境仍然保留着。
- 因为是 16 核，步骤 1 中把 llama.cpp 线程数定为 `-t 16`。
- Docker 不是 WSL 里单独的引擎，而是通过 Docker Desktop 的 WSL 集成来使用。

### 0-2. 离线冒烟测试

#### 做了什么

```bash
python scripts/smoke_test.py --offline
```

#### 结果

| 检查项目 | 结果 |
|---|---|
| 服务启动 | 8 个服务（grid、sh、gd、gz、nm、lab、gateway、controller）全部 ok |
| 请求处理 | 处理 233/233，失败 0，TTFT P50 0.084s，设施能耗 0.2938kWh |
| 控制器·能耗指标 | 控制器决策已应用，能耗指标 ok |
| 需求响应事件 | 对站点 nm 设 5.92kW 上限 → 运行服务器减为 1 台，1.54kW |
| 传感器故障 | lab 功率计故障场景 ok |
| 站点故障 | sh 中断场景 ok |

最后一行是 "Smoke test passed"。

#### 含义

- 与 11 月的结果（233/233，TTFT P50 0.082s）处于同一水平，平台本身工作正常。之后的步骤如果出问题，应先查新加入的配置（llama.cpp、从节点设置），而不是平台本身。

### 0-3. 检查功率传感器

#### 做了什么

```bash
cpc sensors --list
cpc sensors --types rapl
```

#### 结果

- `cpc sensors --list`：列出 nvml、rapl、ipmi、command 四种。
- `cpc sensors --types rapl`：初始化失败。
  ```text
  rapl: no package / dram / psys domain under /sys/class/powercap
  ```

#### 含义

- 亲自确认了 WSL2 中没有 CPU 功率传感器（RAPL）。
- 因此按[计划书](plan-zh.md)第 5 节的方针，确定在 WSL2 中给从节点接入基于 command 传感器的模拟功率计（固定值）。此时功率值不作为结果使用。

## 步骤 1. llama.cpp CPU 单独推理

### 1-1. 下载模型

#### 做了什么

按计划书尝试创建 `/data/models`。

```bash
mkdir -p /data/models
```

#### 遇到的问题与解决

- 出现 `mkdir: Permission denied`。`/data` 属于 root，普通用户无法创建。
- 把模型位置改为主目录下的 `~/models`。

```bash
M=https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main
mkdir -p ~/models && curl -L -o ~/models/qwen2.5-0.5b-instruct-q4_k_m.gguf \
  $M/qwen2.5-0.5b-instruct-q4_k_m.gguf
```

#### 结果

- 468.6MB 下载成功（约 19 分钟）。

#### 含义

- 之后所有命令中的模型路径都使用 `$HOME/models`。计划书的准备工作表以及步骤 1·3 的命令也改成了这个路径。

### 1-2. 拉取 llama.cpp 镜像

#### 做了什么

直接用 `docker run ... ghcr.io/ggml-org/llama.cpp:server` 运行。

#### 遇到的问题与解决

- 拉取镜像时出现 `error from registry: denied`。
- 用 `docker logout ghcr.io` 清除 ghcr.io 的登录信息后，再执行 `docker pull ghcr.io/ggml-org/llama.cpp:server` 就能拉取了。
- 原因可能是以前保存的 ghcr.io 登录信息，但没有最终确认。

#### 结果

- 镜像 digest：`sha256:a43fd2e2f8bb0caf7cf5ba80cbd017e4ba350ee72cfa91dcde8777b6950b444b`

#### 含义

- 公开镜像无需登录即可拉取。如果再出现同样的错误，先执行 `docker logout ghcr.io`。

### 1-3. 运行 llama.cpp 服务器

#### 做了什么

```bash
docker run -d --name cpc-llm-test -p 127.0.0.1:8000:8080 -v $HOME/models:/models:ro \
  ghcr.io/ggml-org/llama.cpp:server \
  -m /models/qwen2.5-0.5b-instruct-q4_k_m.gguf --alias cpc --host 0.0.0.0 --port 8080 \
  -c 65536 --parallel 4 -t 16
```

#### 结果

在容器日志中确认了以下内容。

| 日志项 | 值 | 含义 |
|---|---|---|
| `n_threads` | 16 | `-t 16` 已生效 |
| `n_slots` | 4 | 4 个并发请求槽位（`--parallel 4`） |
| `n_ctx_slot` | 16384 | 总上下文 65536 平均分给 4 个槽位 |
| `model loaded` | | 模型加载完成 |
| `listening on http://0.0.0.0:8080` | | 在容器内的 8080 端口等待 |

同时出现的警告与判断：

| 警告 | 判断 |
|---|---|
| 命令参数覆盖了 `LLAMA_ARG_HOST`/`LLAMA_ARG_PORT` 环境变量 | 这是预期行为，没有问题 |
| 没有 API 密钥，CORS 全部允许 | 只暴露在主机的 127.0.0.1:8000，没有问题 |
| 模型中有 control-looking token 的警告 | 与模型分词器有关的警告，对响应没有影响 |

#### 含义

- 通过 `n_ctx_slot` 16384 确认了一个槽位能容纳的长度。从节点场景中的 `max_inflight` 与槽位数一致，设为 4 即可。

### 1-4. 状态检查与推理请求

#### 做了什么

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
```

#### 结果

- `/health`：`{"status":"ok"}`
- 对话响应：

| 项目 | 值 |
|---|---|
| 响应内容 | "Hello! It's nice to meet you. How may I assist you today?" |
| `finish_reason` | stop（在达到最大长度 32 之前自行结束） |
| token 数 | 提示 30，生成 17，合计 47 |
| 提示处理 | 80.751ms，每秒 371.5 token |
| 生成 | 362.375ms，每秒 44.15 token（每 token 22.65ms） |

#### 含义

- 仅用这台笔记本的 CPU，0.5B q4 模型就能正常回答。短请求在 0.5 秒内完成。
- 用模型名 cpc（`--alias cpc`）可以发送 OpenAI 兼容请求。步骤 4 经过网关时也使用同一个名字。
- 每 token 约 23ms 这个值，之后确定服务器类型 cpu-llm 的表格时可以参考（本次实验使用临时值）。

### 1-5. 保存记录与清理

#### 做了什么

- 再发送一次请求，把响应保存为文件。
- 保存了容器日志。
- 用 `docker rm -f cpc-llm-test` 删除了容器。

#### 结果

| 文件（笔记本本地） | 大小 | 内容 |
|---|---|---|
| `~/notes/exp1/standalone-response.json` | 735 字节 | 对话响应 JSON |
| `~/notes/exp1/llm-standalone.log` | 3076 字节 | llama.cpp 容器日志 |

这两个文件只在笔记本上，没有上传到仓库。响应的主要数值已抄录在 1-4 中。

## 步骤 0·1 中确定的事项

| 项目 | 决定 |
|---|---|
| Docker | 通过 Docker Desktop 的 WSL 集成使用 |
| 功率测量 | WSL2 中没有 RAPL，因此使用模拟功率计（command 传感器），功率值不作为结果使用 |
| 模型路径 | `$HOME/models`（`/data/models` 因权限问题不使用） |
| llama.cpp 设置 | `-t 16`、`--parallel 4`、`-c 65536`（每槽位 16384） |
| ghcr.io 镜像 | 拉取被拒绝时，先 `docker logout ghcr.io` 再重新拉取 |

## 步骤 2. 启动主节点

工作位置：`~/cpc-platform/deploy/cloud/control-stack/`

### 2-1. 生成数据集

#### 做了什么

```bash
cd ~/cpc-platform
python examples/datasets/azure_llm.py --variant 2024-conv --zero-output fail
python examples/datasets/cn_grid/convert.py --start 2026-01-01 --end 2027-01-01
```

计划书中写的是 2023-conv，实际使用的是 2024-conv。

#### 结果

| 数据集 | 内容 |
|---|---|
| azure-llm-2024-conv | 请求记录 27,303,999 条（原始数据下载约 1.1GB） |
| cn-grid-2026 | 2026 年电网数据，4 个省 9600 行 |

两者都保存在 `~/.cache/cpc/datasets`。

#### 含义

- 负载（用户请求何时来、来多少）和电网信号（各时段的电力状况）都准备好了。主节点读取这两份数据来运行场景。
- 为了让容器能找到这些数据，在 `.env` 中以绝对路径写入了 `CPC_DATA_DIR=$HOME/.cache/cpc/datasets`。

### 2-2. 修改配置文件

#### 做了什么

| 文件 | 修改内容 |
|---|---|
| `.env` | `CPC_ADMIN_TOKEN`、`GRAFANA_PASSWORD`、`CPC_IMAGE=ghcr.io/x1ngchui/cpc-platform:0.4.2`、`CPC_DATA_DIR` |
| `scenario.yaml` | 把真实服务器站点改为一个 CPU 站点 cpu1 |
| `endpoints.yaml` | 站点名改为与场景相同的 cpu1，地址写为 WSL IP 172.23.204.175 |
| `prometheus.yml` | `cpc-site` 采集目标改为 172.23.204.175:9100 一个，删除 node 相关项 |

`endpoints.yaml` 中写的地址：

| 服务 | 地址 |
|---|---|
| grid | 172.23.204.175:9000 |
| gateway | 172.23.204.175:8080 |
| controller | 172.23.204.175:9300 |
| 站点 cpu1（从节点） | 172.23.204.175:9100 |

#### 含义

- 主节点和从节点虽然在同一台笔记本上，但容器之间不是通过 localhost，而是通过 WSL IP 互相找到对方。
- 令牌和密码的值不写在本文档中。

### 2-3. 启动

#### 做了什么

```bash
docker compose up -d
docker compose ps
```

#### 结果

- 主节点 5 个容器（gateway、grid、controller、prometheus、grafana）全部 Up。
- 请求 `/health` 返回 Not Found。只是没有这个路径，服务器已经响应，因此属于正常（计划书中的检查路径是 `/healthz`、`/readyz`）。
- 从节点还没启动时，controller 日志中出现 `upstream site:cpu1` ConnectError 和 `no_site_available` 警告。因为还没启动从节点，这是预期的状态。

#### 含义

- 主节点一侧（接收请求、电网信号、决策、指标采集与界面）已全部就绪。现在只需要接上干活的从节点。

### 遇到的问题与解决

| 问题 | 原因 | 解决 |
|---|---|---|
| 拉取镜像耗时很长 | cpc-platform:0.4.2 镜像很大 | 等了约 16 分钟。以前出现过的 denied 与步骤 1 一样，用 `docker logout ghcr.io` 解决 |
| 端口冲突 | Windows 已经占用了 9090、3000 端口 | 把 `docker-compose.yml` 第 53 行改为 `127.0.0.1:9091:9090`，第 64 行改为 `127.0.0.1:3001:3000`，只改外部端口（只改本地文件） |
| gateway 不断重启 | 一开始 `endpoints.yaml` 的站点名误写为 sh（说明有误）。日志：`sites [sh] differ from the scenario [cpu1]` | 改为与场景相同的 cpu1 |

#### 学到的东西

- `sed -i` 不是修改文件，而是**新建一个文件替换掉原文件**。这样挂载到容器（bind mount）的文件会继续看到旧文件。所以用 `docker compose restart` 不会反映修改，需要 `docker compose down` 后再 `docker compose up -d`。
- 站点名在 `scenario.yaml`、`endpoints.yaml` 和从节点 `.env` 的 `SITE_ID` 中必须完全一致。
- 之后 Prometheus 用 127.0.0.1:9091，Grafana 用 127.0.0.1:3001 打开。

## 步骤 3. 启动从节点并连接主节点

工作位置：`~/cpc-platform/deploy/cloud/site-stack/`

### 3-1. 制作 WSL2 用的 compose 文件

#### 做了什么

- 原文件 `docker-compose.cpu.yml` 会把 `/dev/ipmi0`（IPMI 功率传感器）和 `/sys/devices/virtual/powercap`（RAPL）挂载到容器中。WSL2 中两者都没有，所以无法直接启动。
- 场景使用模拟功率计（fake-meter，始终 `echo 120`，即固定 120W），所以不需要这两行。制作了只去掉这两行的副本 `docker-compose.wsl.yml`。原文件保持不变，副本只在笔记本上。

#### 含义

- 步骤 0-3 中确认的"WSL2 没有 RAPL"在这里真正遇到了。多亏了模拟功率计的方针，只需去掉设备挂载即可。功率值是固定值，不作为结果使用。

### 3-2. 编写 .env 并启动

#### 做了什么

| 变量 | 值 |
|---|---|
| `SITE_ID` | cpu1 |
| `CONTROL_URL` | `http://172.23.204.175:9000` |
| `CPC_IMAGE` | `ghcr.io/x1ngchui/cpc-platform:0.4.2` |
| `MODEL_DIR` | `~/models` |
| `MODEL_FILE` | `qwen2.5-0.5b-instruct-q4_k_m.gguf`（491MB，与步骤 1 相同的文件） |
| `THREADS` | 8 |
| `CPC_ADMIN_TOKEN` | 与主节点 `.env` 相同的值（不写出具体值） |

```bash
docker compose -f docker-compose.wsl.yml up -d
docker compose -f docker-compose.wsl.yml logs -f site-agent
```

#### 结果

- site-agent 容器 Up。
- 日志：`site cpu1 power sensors: [fake-meter]`（识别到了模拟功率计）
- 01:11:55 controller 日志：`upstream site:cpu1 recovered`（主节点找到了从节点）
- 推理容器 cpc-llm-0 为 healthy。

#### 含义

- 步骤 2 中出现的 ConnectError 变成了 recovered。这意味着主节点和从节点第一次连上了。
- 从节点由站点代理（与主节点通信的部分）和 llama.cpp 容器（实际做推理的部分）两部分组成。

### 遇到的问题与解决

| 问题 | 解决 |
|---|---|
| 原 compose 需要 IPMI·RAPL 设备 | 使用去掉这两行的 `docker-compose.wsl.yml` 副本 |
| 电脑关机再开机后，docker 命令报 npipe … dockerDesktopLinuxEngine 错误 | 先启动 Docker Desktop |

#### 学到的东西

- 电脑重新开机后，**先打开 Docker Desktop**。
- 如果 WSL IP 不变（172.23.204.175），配置文件不需要修改。IP 变了的话，修改 `endpoints.yaml`、`prometheus.yml` 和从节点 `.env` 中的地址，然后 down 再 up -d。

## 步骤 4. 通过网关发送第一个请求

#### 做了什么

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 40,
       "messages": [{"role": "user", "content": "Introduce yourself in one sentence."}]}'
```

- 0.5B 模型的韩语回答不准确，所以用英语提问。

#### 结果

| 项目 | 值 |
|---|---|
| 响应 | 正常响应 |
| `finish_reason` | length（达到最大长度 40 被截断） |
| 生成速度 | 每秒约 88 token |
| 提示处理 | 每秒约 383 token |

请求路径：网关（8080）→ 站点代理（cpu1）→ 推理容器 cpc-llm-0。

#### 含义

- 用户只向主节点的网关发请求，实际推理由从节点完成。实验 1 的核心"主从节点通信 + CPU 推理"完整跑通了一次。
- `finish_reason` 为 length 不是错误，而是因为 `max_tokens` 给得小。
- 生成速度比步骤 1（约 44 token/秒）快。由于问题、输出长度、线程数（16 → 8）都不同，不能直接比较。只有 1 个请求，差异原因尚不清楚。
- 计划书中的响应头检查和流式请求一开始没有做，在进入步骤 5 之前补充确认了。

#### 补充确认（2026-12-11）

| 项目 | 值 |
|---|---|
| 1 个流式请求的 TTFT（到第一个 token 的时间） | 0.06 秒 |
| `x-cpc-site` | cpu1 |
| `x-cpc-node` | cpu1-llm0 |
| 路由原因 | nearest |

- 通过响应头确认了请求发到了站点 cpu1 的推理服务器 llm0。计划书完成标准第 3·4 条的证据已补齐。

## 步骤 2\~4 中确定的事项

| 项目 | 决定 |
|---|---|
| 站点名 | cpu1（场景、endpoints、从节点 `SITE_ID` 全部一致） |
| 地址 | WSL IP 172.23.204.175 |
| 端口 | Prometheus 外部 9091，Grafana 外部 3001（因为被 Windows 占用） |
| 从节点 compose | `docker-compose.wsl.yml`（去掉 IPMI·RAPL 设备挂载的本地副本） |
| 配置生效 | 修改挂载的文件后，不用 restart，而是 down → up -d |
| 数据集 | azure-llm-2024-conv、cn-grid-2026（`~/.cache/cpc/datasets`） |

## 步骤 5. 用 cpc live 回放负载并解读

计划书中的步骤 5 是记录收集，但在那之前先做了把真实请求记录（azure-llm-2024-conv）送入主从节点的运行。记录收集与部署检查推迟到了步骤 6。

工作位置：`~/cpc-platform`（激活虚拟环境 `.venv`，`CPC_DATA_DIR=$HOME/.cache/cpc/datasets`）

### 5-1. 运行前检查

#### 做了什么

```bash
cpc check -s deploy/cloud/control-stack/scenario.yaml --duration-s 120 --rate-scale 0.005
```

#### 结果

| 项目 | 值 |
|---|---|
| 站点 | cpu1，服务器 1 台，槽位 4 个 |
| 服务器类型 | cpu-llm，空闲·峰值功率都是 120W（模拟功率计固定值） |
| 负载 | 120 秒内 41 条 |
| 平均长度 | 输入 1306.7 token，输出 53.8 token |
| SLO | TTFT 2 秒（`scenario.yaml` 中设定的值） |

#### 含义

- `--rate-scale` 是乘在原始请求记录请求率上的倍率。原始请求非常多，所以要大幅缩小，让一台笔记本的 CPU 能承受。
- SLO 是"第一个 token 必须在 2 秒内出来"的标准。之后结果中的 SLO 比例就是满足这一标准的请求所占比例。

### 5-2. 运行 cpc live

#### 做了什么

```bash
cpc live -s deploy/cloud/control-stack/scenario.yaml \
  -e deploy/cloud/control-stack/endpoints.yaml \
  --duration 100 --duration-s 120 --rate-scale R --out results/NAME
```

R 填请求率倍率，NAME 填结果文件夹名。

#### 结果

结果文件夹中会生成以下文件。

| 文件 | 内容 |
|---|---|
| `summary.json` | 处理条数、拒绝条数、SLO 比例、TTFT 百分位等摘要 |
| `requests.parquet` | 逐请求记录（输入·输出 token、TTFT、是否处理、是否满足 SLO） |
| `timeseries.csv` | 各时段指标 |
| `decisions.jsonl` | 控制器的决策（开启服务器数、队列长度、忙碌槽位数等） |
| `run.yaml`、`datapackage.yaml` | 运行设置与数据说明 |

#### 遇到的问题与解决

| 问题 | 解决 |
|---|---|
| 用 `--duration 150` 时出现 `covers only 109 s` 错误 | 转换后的负载区间只有 109 秒，无法运行更长时间。改为 `--duration 100` |
| 无法读取 `requests.parquet` | 在虚拟环境中安装 pandas（pyarrow 已有） |

### 5-3. 运行结果

所有运行中路由都是 nearest，容量调节都是 reactive，服务器始终开着 1 台，网关队列为 0。功率来自固定 120W 的模拟功率计，所以**能耗、成本、碳排放的数值没有意义。**

| # | 请求率 | 电源 | 到达 | 拒绝 | SLO 达标 | TTFT P50 | TTFT P99 | 备注 |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.005 | 电池 | 34 | 0 | 23.53% | 7.57 秒 | 44.0 秒 | 第一次运行 |
| 2 | 0.002 | 电池 | 10 | 0 | 20% | 6.55 秒 | 29.7 秒 | |
| 3 | 0.002 | 接充电器 | 10 | 0 | 100% | 0.072 秒 | 0.287 秒 | 与 2 只有电源状态不同 |
| 4 | 0.02 | 接充电器 | 133 | 98 | 0% | 75.6 秒 | | 只处理了 35 条 |
| 5a | 0.006 | 接充电器 | 40 | 0 | 0% | 29.2 秒 | | 紧接 4 连续运行 |
| 5b | 0.01 | 接充电器 | 67 | 25 | 7.14% | 42.7 秒 | | 紧接 5a 连续运行 |
| 6 | 0.002 | 接充电器 | 10 | 0 | 100% | 0.246 秒 | 1.186 秒 | 在服务器空闲时重新运行 |
| 7a | 0.004 | 接充电器 | 26 | 0 | 38.46% | 5.27 秒 | 28.2 秒 | 每次都等到空闲 |
| 7b | 0.006 | 接充电器 | 40 | 0 | 90% | 0.22 秒 | 9.26 秒 | 〃 |
| 7c | 0.01 | 接充电器 | 67 | 10 | 50.88% | 1.05 秒 | 75.2 秒 | 〃 |

拒绝是由站点而不是网关做出的。空格表示没有记录的值。

#### 各次运行观察到的情况

- 运行 2（电池，0.002）：输入长度为 315\~7835 token，差异很大。7835 token 的请求 TTFT 为 30 秒，同一时期进来的短请求也花了 18\~26 秒。在 `decisions.jsonl` 中，服务器是开着的，队列为 0，忙碌槽位最多 3 个。
- 运行 4（0.02）：从 llama.cpp 日志看，运行结束后请求仍在继续处理，每个耗时 20\~95 秒。说明积压的请求还留着。
- 运行 5：在运行 4 留下的请求处理完之前，就以 120 秒间隔接着运行。请求率更低结果却更差，判断为被上一次运行的残留负载污染，结果作废。
- 运行 6：在与运行 3 相同的条件下再次得到 SLO 100%。llama.cpp 日志中每个请求的生成 token 为 3\~39 个，与负载记录的输出长度一致。之前日志中看到的 300\~435 token 的生成，应该是在更高请求率下混入了记录上输出较长的请求。
- 运行 7：如下所示，等到服务器空闲后逐个运行（`wait_idle`：cpc-llm-0 的 CPU 使用率降到 5% 以下后再等 20 秒）。三次运行中都包含输入 7835\~7891 token 的同一个长请求。

| 请求率 | 处理 | 未达 SLO | 已处理请求平均输入 | 慢请求平均输入 | 最大输入 |
|---|---|---|---|---|---|
| 0.004 | 26 | 16 | 1512 | 1851 | 7835 |
| 0.006 | 40 | 4 | 1594 | 2770 | 7835 |
| 0.01 | 57 | 28 | 1644 | 1854 | 7891 |

- 请求率从 0.004 → 0.006 → 0.01 提高，SLO 达标率却是 38% → 90% → 51%，并没有随负载朝一个方向变化。

#### 从 llama.cpp 日志看到的速度

| 项目 | 值 |
|---|---|
| 输入处理速度 | 每秒 250\~464 token |
| 多个槽位同时处理时的生成速度 | 每秒 4\~28 token |

- 步骤 1 的每秒 44 token 和步骤 4 的每秒 88 token 分别是在电池还是接充电器的状态下得到的，没有记录，无法得知。

### 5-4. 解读

把已确认的事实与假设分开写。

#### 已确认

- 主节点的网关和控制器回放真实请求记录，从节点的 llama.cpp 用 CPU 处理，结果按请求留下记录，这个流程完整跑通了。
- 如果上一次运行积压的请求还在，下一次运行的结果会明显变差（运行 5）。
- 在相同条件下（0.002，接充电器，服务器空闲）两次得到 SLO 100%（运行 3、6）。
- 这些运行中服务器只开着 1 台，网关队列为 0。也就是说，慢请求不是因为在网关排队造成的。

#### 假设（未确定）

- 假设 1：笔记本用电池供电时 CPU 速度大幅下降，TTFT 变长。同样负载下，电池时 SLO 20%，接充电器时 100%。但电池只有 1 次、接充电器只有 2 次，需要更多重复。
- 假设 2：100 秒内只有几十个请求，且输入长度差异很大（315\~7835 token），一个长输入请求在处理时，后面跟着的请求也一起变慢。运行 2 和运行 7 中"慢请求的平均输入大于整体平均"支持这一点，但没有直接确认原因。
- 假设 3：改变 `--rate-scale` 不只是增加请求数量，被抽到的请求本身也会变化。因此哪个长请求在什么时候进来会改变，负载与 SLO 的关系也就不呈单一方向。

#### 一开始提出但不成立的解释

- "模型不受限制地生成很长的输出所以慢"：运行 6 中每个请求的生成 token 为 3\~39 个，与记录的输出长度一致，所以这个解释不成立。
- "整体饱和导致排队"：网关队列始终为 0，运行 2 中忙碌槽位最多也只有 3 个（共 4 个）。低请求率下的慢响应用这个解释说不通。不过在高请求率下（运行 4）站点拒绝请求，说明超出了处理能力。

### 5-5. 为下一次实验整理

- 每次运行前，等服务器空闲下来再开始（`wait_idle` 方式）。
- 笔记本在接着充电器的状态下运行，并把电源状态记录下来。
- 在实验 2 中比较策略时，每次都清空服务器，对同一组请求只改变策略来运行。

## 步骤 6. 部署检查与记录收集

计划书中步骤 5 是记录收集、步骤 6 是部署检查，但 notes.md 的步骤 5 已经用于 cpc live 运行，所以把这两项合并为步骤 6。

### 6-1. 部署检查（冒烟测试 --external）

#### 做了什么

运行前用 `docker stats` 看推理容器是否空闲。cpc-llm-0 的 CPU 使用率为 0.49%，内存为 3.9GiB/7.1GiB。

```bash
cd ~/cpc-platform/deploy/cloud/control-stack
. ../../../.venv/bin/activate
python3 ../../../scripts/smoke_test.py --external -e endpoints.yaml -s scenario.yaml
```

#### 结果

- 检查 1（就绪状态）通过。grid 9000、gateway 8080、controller 9300、cpu1 9100 全部 ok。
- 接着在 `main()` 中调用 `basic_checks` 的地方（第 298 行附近）中断。

```text
[s.id for s in scn.sites if not s.real][-1]
IndexError: list index out of range
```

部署检查没能完整运行。没有修改脚本。

#### 原因确认

阅读了公开仓库 x1ngchui/cpc-platform v0.4.2 的 `scripts/smoke_test.py`。确认笔记本上的 `~/cpc-platform` 的 `git describe --tags` 也是 v0.4.2，6 个参数定义（`add_argument`）相同。

- 参数只有 `-s`、`-e`、`--external`、`--duration`（默认 30）、`--rate-scale`、`--offline`，没有针对只有一个站点的配置的选项。
- `--external` 假设场景中至少有一个仿真（非 real）站点。上面的代码选取仿真站点列表中的最后一个，而我们的场景只有一个真实站点 cpu1（backend openai），列表为空，因此失败。
- 根据阅读代码的结果（没有实际运行），检查 1（就绪状态）、2（用 cpc live 处理所有请求）、3（控制器决策已应用）以及 4 中的 grid 价格·碳指标与仿真站点无关。只有站点功率指标检查（4）和检查 5（需求响应事件后遵守功率上限）需要仿真站点。
- 文档中没有一台笔记本（单节点）配置的说明。指南 7.6 建议 2\~3 台 GPU 服务器加一个控制节点。

#### 含义

不修改脚本的话，有两条路可走。

| 方法 | 内容 | 判断 |
|---|---|---|
| (a) | 在场景中添加仿真站点，并在主节点上启动它的代理 | 会扰动目前运行良好的配置，因此不做 |
| (b) | 整理为：用步骤 5 的 cpc live 已经确认了相当于检查 2\~3 的内容 | 这次按这种方式整理 |

检查 1 实际通过了，相当于检查 2\~3 的内容（从节点处理了进入网关的请求，控制器决策有记录）保留在步骤 5 的结果文件中。站点功率检查和需求响应检查这次没能确认。不过这两项依赖功率值，而我们的功率计固定为 120W，即使运行了意义也不大。

### 6-2. 记录收集

#### 做了什么

保存到 `~/notes/exp1/step6`。容器日志用 `docker logs --tail 200` 获取，状态从从节点 9100 和网关 8080 的 `/state` 获取。

#### 结果

| 文件（笔记本本地） | 大小 | 来源 |
|---|---|---|
| `llm0.log` | 23,589 字节 | 推理容器 cpc-llm-0 日志 |
| `site-agent.log` | 24,400 字节 | site-agent 日志 |
| `controller.log` | 2,894 字节 | controller 日志 |
| `gateway.log` | 418 字节 | gateway 日志 |
| `worker-state.json` | 1,029 字节 | 从节点 9100 `/state` |
| `gateway-state.json` | 673 字节 | 网关 8080 `/state` |

- 查找计划书中写的主节点 `logs/` 文件夹，`~/cpc-platform/logs` 中只有 11 月 28 日的一个文件夹（20261128-153056，冒烟测试）。与今天的运行无关。
- 今天的 cpc live 结果在 `~/cpc-platform/results` 下。
- 这些文件只在笔记本上，没有上传到仓库。主要数值抄录在下面。

### 6-3. 保存的状态内容

#### 从节点 /state

| 项目 | 值 |
|---|---|
| 站点、后端 | cpu1、openai |
| 服务器数 | 总计 1，开启 1，启动中 0，排空中 0 |
| 槽位 | 每台服务器 4，忙碌槽位 0 |
| 队列 | 长度 0，上限 16 |
| 功率上限比例（`cap_ratio`） | 1.0（最小 0.5） |
| 功率 | IT 120W，设施 150W，PUE 1.25，范围 node |
| 累计 IT 能耗 | 1,199,214.8J（coverage 1.0） |
| 预计处理时间 | 13.011 秒 |
| 传感器 | fake-meter 正常，错误 0，最后一次成功在 0.06 秒前，sample_coverage 1.0 |
| 服务器 cpu1-llm0 | 状态 on，功率来源 sensors，无最近错误 |

- 功率来自模拟功率计（固定 120W），所以能耗值没有意义。
- 队列上限 16 看起来与下面参考事项第 6 条（站点拒绝请求的标准，未确认）有关。尚未确认。

#### 网关 /state

| 项目 | 值 |
|---|---|
| 策略 | nearest，无权重 |
| 请求率估计 | 各区域·各站点都在 1e-253 量级（实际为 0，请求已停止） |
| 各区域到 cpu1 的 RTT | east 4.52ms，south 21.74ms，north 19.93ms |
| 站点 cpu1 | 负载 0，预计等待 0 秒，可用 |
| 上游 grid | 正常，错误 0 |
| 上游 site:cpu1 | 正常，累计错误 273，连续错误 0 |
| site:cpu1 最近错误 | `RemoteProtocolError: Server disconnected without sending a response.` |
| 时钟（signal_time） | 2026-07-16 20:01（+08:00），持续走动 |

- 时钟是场景时间，与实际日期不同，以 12 倍速走动。

#### controller 日志末尾

```text
2026-12-11 01:11:25,975 WARNING cpc.controller: control period skipped: no_site_available {}
2026-12-11 01:11:55,985 INFO cpc.health: upstream site:cpu1 recovered
```

在此之前（从 01:09:49 起）也有同样的 no_site_available 警告，间隔约 30 秒。

这条记录表示在从节点启动之前一直出现 no_site_available 警告，01:11:55 找到了 cpu1。与步骤 3 中看到的是同一件事。

#### 已确认的与尚不清楚的

- 已确认：收集时从节点和网关都正常，服务器空闲（忙碌槽位 0，队列 0），当前连续错误为 0。
- 尚不清楚：网关发往 cpu1 的请求累计 273 个错误是何时、为何积累的。推测是在步骤 5 的过载运行（运行 4、5b、7c）中连接断开或站点拒绝而积累的，但没有在日志中对照时间。

### 6-4. 清理

#### 做了什么

```bash
cd ~/cpc-platform/deploy/cloud/site-stack
docker compose -f docker-compose.wsl.yml down
cd ~/cpc-platform/deploy/cloud/control-stack
docker compose down
docker ps
```

#### 结果

- 2026-12-11 关闭了从节点 2 个容器（cpc-llm-0、site-agent）、主节点 5 个容器（grafana、grid、gateway、controller、prometheus）以及各自的网络。`docker ps` 中没有剩余容器。
- 运行结果（`~/cpc-platform/results`）、记录（`~/notes/exp1`）以及配置文件（`.env`、`scenario.yaml`、`endpoints.yaml`、`docker-compose.wsl.yml` 等）都原样保留在磁盘上。

#### 重新启动时

先打开 Docker Desktop。然后按主节点、从节点的顺序启动。

```bash
cd ~/cpc-platform/deploy/cloud/control-stack
docker compose up -d
cd ~/cpc-platform/deploy/cloud/site-stack
docker compose -f docker-compose.wsl.yml up -d
```

## 实验 1 目的是否达成

实验 1 的目的是确认主从节点通信与 CPU 推理能够运行。步骤 3 中主节点找到了从节点，步骤 4 中发往网关的请求由从节点（cpu1-llm0）处理，步骤 5 中回放真实请求记录并留下了逐请求结果。步骤 6 的部署检查（冒烟测试）因为没有仿真站点而中途停止，但相当于其前半部分的内容已在步骤 3\~5 中确认。因此整理为**目的已达成**。由于使用模拟功率计，能耗值没有意义，这是计划阶段就预料到的局限。

## 参考事项

记录实验 1 进行过程中确定的做法，以及尚未确认的事项。关于实验 2 的问题，在开始实验 2 时另行整理。

1. SLO 没有调整，直接使用了 `scenario.yaml` 中设定的 TTFT 2 秒。在服务器空闲且笔记本接着充电器时，请求率 0.002 两次都是 100% 达标，0.006 为 90%，0.004 为 38%，0.01 为 51%。未达标的请求主要是输入很长的请求。按日志中的输入处理速度（每秒 250\~464 token）计算，7835 token 的输入到第一个 token 需要 17\~31 秒，因此这类请求在这台 CPU 上无法满足 2 秒。
2. 两次运行之间，等 cpc-llm-0 的 CPU 使用率降到 5% 以下后再等 20 秒，以清空服务器（`wait_idle`）。
3. 改变 `--rate-scale` 会改变被抽到的请求本身。因此决定在比较策略时固定请求率倍率，对同一组请求只改变策略来运行。没有过滤输入长度。
4. 运行时笔记本接着充电器，并把电源状态记录下来。
5. 部署检查（`smoke_test.py --external`）确认到检查 1（就绪状态），相当于检查 2\~3 的内容用步骤 5 的 cpc live 代替确认。需要仿真站点的功率指标·需求响应检查没有做。
6. 未确认：站点拒绝请求的标准。推测与从节点 `/state` 中的队列上限 16（或以 4 个槽位为准的 `max_inflight`）有关，但没有确认。需要时通过代码确认。
7. 未确认：网关 `/state` 中 site:cpu1 累计 273 个错误（`RemoteProtocolError: Server disconnected without sending a response.`）的发生时间与原因。推测是在步骤 5 的过载运行中积累的，但没有在日志中对照时间。需要时再确认。
