# 实验 1 计划书：主从节点通信与 CPU 推理

编写日期 2026-12-10 · 本文由 AI 从韩文原文翻译 · [한국어](plan.md)

## 1. 背景

- 根据老师与学长的讨论，暂缓 QEMU/虚拟机热迁移，研究方向定为在 Docker·K8s 之上处理请求路由与节点扩缩容的能耗感知调度。
- 本实验是学长布置的实践顺序中的第一步。顺序为：(1) 主从节点通信 + CPU 推理；(2) 在带 NVIDIA GPU 的服务器上进行 GPU 推理，并验证路由与扩缩容。本文档处理 (1)。
- 使用代码：学长提供的 [cpc-platform](https://github.com/X1ngChui/cpc-platform) v0.4.2（提交 28a8f86）
- 已完成：11 月在 WSL2（Python 3.14.4）中通过了 `python scripts/smoke_test.py --offline`（仅使用仿真服务器）。

## 2. 目标

1. 启动 CPC 的控制节点（主节点）与站点节点（从节点），确认从节点能连接到主节点。
2. 从节点的推理引擎使用 llama.cpp CPU 服务器，让一个请求沿 网关 → 站点代理 → llama.cpp 的路径完整处理完毕。
3. 记录命令、配置、响应与日志，以便在 GPU 实践中复用。

本实验不做的内容：GPU 推理、多个从节点、扩缩容（1→2→1）、策略比较、用 `cpc measure` 生成服务器类型。

## 3. 主从节点与 CPC 组件

| 角色 | CPC 组成 | 运行内容 | 端口 |
|---|---|---|---|
| 主节点 | 控制栈 control-stack | grid（电网信号、配置分发）、gateway（请求入口·路由）、controller（容量决策） | 9000 / 8080 / 9300 |
| 从节点 | 站点栈 site-stack（CPU） | site-agent（排队·派发·功率测量·容器启停）+ llm-0（llama.cpp） | 9100 / llm-0 为容器内部 8080 |

通信方式：

- 从节点的站点代理启动时，从 `CONTROL_URL`（主节点的 grid，9000）获取场景文件与地址文件（`GET /v1/config`）。场景文件与地址文件只放在主节点上。
- 主节点与从节点使用相同的 `CPC_ADMIN_TOKEN`。
- 站点代理若在启动期限（默认 120 秒）内无法连接主节点则退出。
- 网关按地址文件中的 `sites.<id>` 把请求转发给站点代理，站点代理再按场景中的 `upstreams[].url`（`http://llm-0:8080`）转发给 llama.cpp。
- 站点代理通过 Docker 套接字启停 llm-0 容器。

## 4. 结构图

```text
        [客户端: curl]
              │  POST /v1/chat/completions  (请求头 x-cpc-source)
              ▼
┌──────────── 主节点 (控制节点) ─────────────┐
│ gateway    :8080  接收请求并选择站点         │
│ grid       :9000  分发场景·地址，电网信号    │
│ controller :9300  容量（开启服务器数）决策   │
└───────────────┬────────────────────────────┘
                │ HTTP (endpoints.yaml 中的 sites.<id>)
                ▼
┌──────────── 从节点 (站点节点) ─────────────┐
│ site-agent :9100  排队·派发·功率测量·启停    │
│      │ HTTP (upstreams[].url)                │
│      ▼                                       │
│ llm-0 = llama.cpp server (CPU, GGUF 模型)    │
└────────────────────────────────────────────┘
```

## 5. 运行环境与功率测量方式

CPC 要求含真实服务器的站点必须配置功率测量（`measurement`）（`src/cpc/config.py` 第 504\~511 行）。CPU 从节点需要 ipmi（BMC）或 rapl（CPU·内存）传感器，但根据使用手册第 7 章，WSL2 中只有 nvml 可用。因此运行环境确定如下：

- 可以使用裸金属 Linux 服务器（支持 RAPL 或 IPMI）时：从节点直接使用文档中的 CPU 站点栈（`docker-compose.cpu.yml`）与 RAPL/IPMI 传感器。
- 无法使用时：在笔记本的 WSL2 中同时运行主节点与从节点，从节点按照 CPC 离线冒烟测试的做法，接入基于 command 传感器的模拟功率计（固定值）（参考 `scripts/smoke_test.py` 第 52\~53 行、第 149\~152 行）。此时去掉 compose 中的 `/dev/ipmi0`·powercap 挂载，或不用 compose 而直接运行 `cpc site`。

使用模拟功率计时的原则：

- 通信与推理是真实发生的，但**功率值没有意义，不作为结果使用。**
- 在实验记录与结果文件中注明"功率来自模拟功率计（固定值）"，向学长汇报时也如此说明。
- 真实的功率测量在第 2 个 GPU 实践中用 nvml 进行。

考虑过但未采用的方法：

| 方法 | 未采用的原因 |
|---|---|
| 把笔记本 GPU 的 nvml 读数接到 CPU 从节点 | 记录的是 GPU 而非 CPU 的功率，测量失真 |
| 云虚拟机 | 大多数云虚拟机不提供 RAPL（使用手册第 7 章） |
| 单独运行 llama.cpp，或只用仿真站点 | 不经过 CPC 路径或没有真实从节点，达不到目标 |

如果之后有外部功率计（智能插座·PDU 等），可以改为用 command 传感器读取真实功率（参考 `src/cpc/sensors/builtin.py` 第 255 行示例）。

## 6. 准备工作

| 项目 | 内容 |
|---|---|
| 操作系统 | Linux 或 WSL2 Ubuntu。仓库放在 Linux 文件系统内（`~/cpc-platform`） |
| Python | 3.10 及以上，仓库内 venv |
| cpc-platform | v0.4.2（28a8f86） |
| Docker | Docker + Docker Compose |
| CPC 镜像 | `ghcr.io/x1ngchui/cpc-platform:0.4.2` |
| llama.cpp 镜像 | `ghcr.io/ggml-org/llama.cpp:server` |
| 模型 | 文档示例 `Qwen/Qwen2.5-0.5B-Instruct-GGUF` 中的 `qwen2.5-0.5b-instruct-q4_k_m.gguf`，存放在主目录 `$HOME/models`（`/data/models` 属于 root，普通用户无权创建） |
| 服务器类型 cpu-llm | 与示例场景一样使用示意（illustrative）值。基于实测的生成（`cpc measure`）不在本次范围内 |
| 数据集 | 电网信号 cn-grid-2026、负载 azure-llm（按快速上手步骤准备） |

## 7. 实验步骤

### 步骤 0. 环境检查

```bash
cd ~/cpc-platform && git rev-parse --short HEAD   # 28a8f86
. .venv/bin/activate
python3 --version
nproc && free -h                                  # 记录 CPU 核数、内存 (决定 llama.cpp -t)
docker version && docker compose version
python scripts/smoke_test.py --offline            # "Smoke test passed"
cpc sensors --list                                # 记录可用的传感器
cpc sensors --types rapl                          # 记录结果
```

完成：冒烟测试通过，Docker 正常，传感器结果已记录。

### 步骤 1. llama.cpp CPU 单独推理

```bash
M=https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main
mkdir -p $HOME/models && curl -L -o $HOME/models/qwen2.5-0.5b-instruct-q4_k_m.gguf \
  $M/qwen2.5-0.5b-instruct-q4_k_m.gguf

docker run -d --name cpc-llm-test -p 127.0.0.1:8000:8080 -v $HOME/models:/models:ro \
  ghcr.io/ggml-org/llama.cpp:server \
  -m /models/qwen2.5-0.5b-instruct-q4_k_m.gguf --alias cpc --host 0.0.0.0 --port 8080 \
  -c 65536 --parallel 4 -t <步骤 0 的核数>
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
docker logs cpc-llm-test > llm-standalone.log 2>&1
docker rm -f cpc-llm-test
```

- 网关使用 8080，因此单独验证用的宿主机端口设为 8000。
- `-c` 平均分配给 `--parallel` 个槽。本实验是短请求，使用默认值（65536，4）。

完成：`/health` 有响应，返回生成的文本，日志已保存。

### 步骤 2. 启动主节点

在 `deploy/cloud/control-stack/` 中：

1. 在 `.env` 中写入 `CPC_ADMIN_TOKEN`（`python3 -c "import secrets; print(secrets.token_hex(16))"`）、`GRAFANA_PASSWORD`、`CPC_IMAGE=ghcr.io/x1ngchui/cpc-platform:0.4.2`。
2. 复制示例文件并修改。
   ```bash
   cp ../scenario.cloud.example.yaml scenario.yaml
   cp ../endpoints.cloud.example.yaml endpoints.yaml
   cp ../prometheus.cloud.example.yml prometheus.yml
   ```
3. 把 `scenario.yaml` 中的真实服务器站点改为 1 个 CPU 站点。
   ```yaml
   pools:
     - id: cpu
       profile: cpu-llm
       backend: openai
       upstreams:
         - {id: <site>-llm0, url: "http://llm-0:8080", container: cpc-llm-0, max_inflight: 4}
   ```
   `measurement` 按第 5 节的运行环境写为 RAPL/IPMI 或模拟功率计。`max_inflight` 与 llama.cpp 的 `--parallel`（4）一致。
4. 准备数据集并检查：
   ```bash
   cd ~/cpc-platform
   python examples/datasets/cn_grid/convert.py --start 2026-01-01 --end 2027-01-01
   python examples/datasets/azure_llm.py --variant 2024-conv --zero-output fail
   cpc check -s deploy/cloud/control-stack/scenario.yaml    # "Scenario check passed"
   ```
5. 启动：`docker compose up -d`

完成：

```bash
curl -s http://<主节点>:9000/healthz
curl -s http://<主节点>:8080/readyz
curl -s http://<主节点>:9300/readyz
docker compose ps
```

### 步骤 3. 启动从节点并连接主节点

在 `deploy/cloud/site-stack/` 中执行 `cp .env.example .env` 后：

| 变量 | 值 |
|---|---|
| `SITE_ID` | 场景中 CPU 站点的 id |
| `CONTROL_URL` | `http://<主节点>:9000` |
| `CPC_ADMIN_TOKEN` | 与主节点相同 |
| `CPC_IMAGE` | `ghcr.io/x1ngchui/cpc-platform:0.4.2` |
| `MODEL_DIR`、`MODEL_FILE` | `$HOME/models` 的绝对路径（如 `/home/<用户>/models`）、`qwen2.5-0.5b-instruct-q4_k_m.gguf` |
| `THREADS` | 步骤 0 的核数 |

```bash
docker compose -f docker-compose.cpu.yml up -d
docker compose -f docker-compose.cpu.yml logs -f site-agent
```

使用模拟功率计时，按第 5 节调整设备挂载。

完成：

```bash
curl -s http://<从节点>:9100/readyz
curl -s http://<从节点>:9100/state | python3 -m json.tool | head -30
```

### 步骤 4. 向网关发送 1 个请求

```bash
curl -i http://<主节点>:8080/v1/chat/completions -H "Content-Type: application/json" \
     -H "x-cpc-source: east" \
     -d '{"model": "cpc", "max_tokens": 32,
          "messages": [{"role": "user", "content": "hello"}]}'
```

- 通过响应头 `x-cpc-site`、`x-cpc-node`、`x-cpc-route-reason` 确认处理请求的站点与服务器。
- 再用 `"stream": true` 发送一次，确认流式响应。

### 步骤 5. 收集记录与清理

运行记录（[notes-zh.md](notes-zh.md)）中把本步骤合并到步骤 6。

从节点：

```bash
docker compose -f docker-compose.cpu.yml logs site-agent > site-agent.log
docker logs cpc-llm-0 > llm-0.log 2>&1
curl -s http://<从节点>:9100/state > site-state.json
```

主节点：复制 `control-stack/logs/gateway.jsonl`、`controller.jsonl`，并执行 `curl -s http://<主节点>:8080/state > gateway-state.json`。

实际上没有这些日志文件，因此改用 `docker logs` 和 `/state` 获取（notes-zh.md 6-2）。

清理：从节点 `docker compose -f docker-compose.cpu.yml down`，主节点 `docker compose down`。

### 步骤 6. 部署检查

运行记录（notes-zh.md）中与步骤 5 一起合并为步骤 6。

在主节点的 `control-stack/` 中：

```bash
python3 ../../../scripts/smoke_test.py --external -e endpoints.yaml -s scenario.yaml
```

## 8. 完成标准

| # | 标准 | 证据 |
|---|---|---|
| 1 | 主节点的 grid·gateway·controller 处于就绪状态 | `/healthz`、`/readyz` 响应 |
| 2 | 从节点从主节点获取配置后启动并处于就绪状态 | site-agent 日志、从节点 `/readyz` |
| 3 | 发往网关的 1 个请求返回 HTTP 200 | `curl -i` 输出 |
| 4 | 该请求由 CPU 从节点处理 | `x-cpc-node` 为真实上游 id，llm-0 日志中同一时刻的处理记录 |
| 5 | 命令·配置·响应·日志保存在仓库中 | 第 9 节的文件 |

## 9. 记录内容

放在 `experiments/cpu-inference/` 下：

| 文件 | 内容 |
|---|---|
| `plan.md`、`plan-zh.md` | 本计划书（韩文、中文） |
| `notes.md` | 实验记录：环境（OS、CPU、内存、Docker·镜像版本、提交）、各步骤的命令与结果、功率测量方式（实测/模拟功率计） |
| `config/scenario.yaml`、`config/endpoints.yaml` | 使用的配置（去除 IP·令牌） |
| `config/site.env.example` | 去除令牌后的从节点 `.env` |
| `results/<日期>/` | curl 响应（含响应头）、`site-agent.log`、`llm-0.log`、`gateway.jsonl`、`/state` JSON、`cpc sensors` 输出 |

管理令牌、服务器地址、个人信息不提交。

运行后的整理：没有创建 `config/` 和 `results/` 文件夹。记录只保留在笔记本上，主要数值已抄录到 notes.md。

## 10. 风险与对策

| 风险 | 对策 |
|---|---|
| WSL2 中从节点因传感器检查失败而退出 | 采用第 5 节的模拟功率计方式 |
| 模拟功率值混入结果 | 在记录中注明，功率数据不用于分析 |
| compose 的 `/dev/ipmi0` 挂载在无该设备的环境中失败 | 去掉该挂载或直接运行 `cpc site` |
| 端口冲突（8080、9000、9100、9300） | 单独验证的 llama.cpp 使用 8000，运行前检查端口 |
| 镜像·模型下载失败 | 使用 `HF_ENDPOINT=https://hf-mirror.com` 或 ModelScope |
| `CPC_ADMIN_TOKEN` 不一致、无法连接主节点 | 核对两边的 `.env`，查看 site-agent 日志 |
| CPU 推理太慢导致超时 | 使用 0.5B q4 模型，`max_tokens` 从小开始 |
| 上下文不足导致 400 | 从短请求开始，必要时调整 `-c` |
