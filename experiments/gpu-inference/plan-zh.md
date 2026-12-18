# 实验 2 计划书：在单张 GPU 上确认 CPC 推理与路由

编写日期 2026-12-11 · 本文由 AI 从韩文原文翻译 · [한국어](plan.md)

状态：步骤 1\~7 已执行完毕（2026-12-18），并已按实际执行情况修正。运行记录见 [notes-zh.md](notes-zh.md)

## 1. 背景

- 学长安排的实践顺序是：(1) 主从节点通信 + CPU 推理；(2) 在 NVIDIA GPU 服务器上进行 GPU 推理，并确认路由与扩缩容。(1) 已在实验 1（experiments/cpu-inference）中完成，本文档处理 (2) 的第一部分。
- 这一步是用单张 GPU 熟悉 GPU 环境和 vLLM。因为是学习用而不是论文结果，所以扩缩容（1→2→1）也用一台真实 GPU 服务器加一台模拟服务器来模拟（第 6 节）。
- GPU 使用的是阿里云 PAI 免费试用的 DSW（A10 一张）。
- 使用的代码：cpc-platform v0.4.2（提交 28a8f86），与实验 1 相同。

## 2. 目标

1. 在 DSW 创建 A10 实例，检查 GPU、Docker、网络条件，决定用什么方式启动 CPC。
2. 用 vLLM 确认 GPU 单独推理。
3. 启动 CPC 主节点和 GPU 从节点（站点代理 + vLLM），请求沿网关 → 站点代理 → vLLM 的路径被处理。
4. 实验 1 中没有意义的功率值，这次用 nvml 实际测量并记录。
5. 通过短时间的负载回放（cpc live）确认路由正常并留下记录。
6. 在一台真实服务器（vLLM，A10 一张）上再加一台模拟服务器，熟悉扩缩容（1→2→1）的运作流程。

本次实验不做的事：真实的多张 GPU、策略对比、用 cpc measure 生成服务器类型。

## 3. 与实验 1 的不同之处

| 项目 | 实验 1 | 实验 2 |
|---|---|---|
| 运行位置 | 笔记本 WSL2 | 阿里云 PAI DSW（A10 24GB 一张） |
| 推理引擎 | llama.cpp（CPU，GGUF） | vLLM（GPU） |
| 从节点运行方式 | docker-compose.cpu.yml | 不用 Docker，直接运行 vLLM + cpc up（路径 B） |
| 功率测量 | 模拟功率计（固定值） | nvml（仅 GPU 功率，host: excluded） |
| 模型 | Qwen2.5-0.5B Q4 GGUF | Qwen2.5-1.5B-Instruct（ModelScope） |

## 4. 最大的不确定性：DSW 里能不能用 Docker

CPC 的 GPU 站点栈以 Docker 为前提。站点代理通过 Docker socket 开关 vLLM 容器。但 DSW 本身就是容器里的笔记本环境。

根据阿里云文档（“在DSW中使用Docker”），要在 DSW 里用 Docker，创建实例时必须选择资源配额（资源配额）方式并打开多容器隔离（DinD）开关。免费试用使用公共资源（公共资源）创建，所以 Docker 很可能用不了。即使 Docker 可用，默认也无法拉取 Docker Hub 镜像，--privileged 之类的选项被禁用，重启后子容器和镜像会消失。

因此在步骤 2 中实际确认后再选路径。结果：免费试用（公共资源）实例没有 Docker 守护进程，所以走了路径 B。

- 路径 A（Docker 可用）：与实验 1 一样，用 compose 启动 control-stack 和 site-stack。
- 路径 B（Docker 不可用）：不用 Docker 运行。vLLM 在 DSW 里作为进程直接启动，CPC 用 cpc up（所有服务在一个进程中运行）启动。在场景的 upstream 中去掉 container，服务器开关就由逻辑开关代替容器处理（src/cpc/config.py 第 253 行）。这种情况下无法确认真正关闭和启动服务器的动作，需要在记录中说明。

路径 B 中主节点和从节点同在一个 DSW 内。笔记本主节点 + DSW 从节点的方案因为难以从外部连入 DSW，这次不做。

其他备选（未使用）：如果 DSW 不能用 Docker、路径 B 也走不通，就使用能用 Docker 的 VM 型 GPU 租用（如阿里云 ECS GPU 实例、其他云的 GPU VM）或 CloudLab 之类的科研裸金属。

## 5. 执行步骤

### 步骤 1. 获取 GPU 环境（领取免费试用，创建 DSW 实例）

1. 确认阿里云账号已完成实名认证。
2. 在 free.aliyun.com 领取 PAI-DSW 免费试用（立即试用）。只有从未使用过 DSW/DLC/EAS 的账号才能领取，且必须在创建实例之前领取试用。
3. 在 PAI 控制台选择地域（上海或杭州）并创建工作空间（默认工作空间即可）。
4. 交互式建模（DSW）→ 新建实例：资源类型选公共资源，规格选免费试用页签中的 ecs.gn7i-c8g1.2xlarge（A10 1 张，8 vCPU，30GiB，显存 24GB），镜像选官方 GPU 镜像（原本想选 pytorch 2.7 cu128 系列，实际里面没有 vLLM），系统盘不要超出免费范围（100GB）。
5. 实例运行后打开 JupyterLab 的终端。
6. 只用 nvidia-smi 一行确认能看到 GPU，如果不继续下一步就停止实例。

费用注意：试用额度为 750 CU-Hour，3 个月。A10 每小时约消耗 6.99 CU，所以实际可用时间约 107 小时。即使只是开着也会消耗，试用结束后如果还开着会按量计费。不用时务必停止。用量在费用中心的“我的试用”页面查看。

完成（2026-12-11）：实例已创建，nvidia-smi 显示 A10，已确认停止方法。停止后免费系统盘会在 15 天后被删除，所以要在此之前下载结果。

### 步骤 2. 环境检查（决定路径 A/B）

```bash
nvidia-smi                                   # GPU、驱动、CUDA 版本，Power 一栏是否显示数字
nvidia-smi --query-gpu=power.draw --format=csv
nproc && free -h && df -h
python3 --version
pip show vllm torch 2>/dev/null | grep -E "Name|Version"
which docker && docker version && docker info | head -20   # 判断路径 A/B
curl -sI https://github.com | head -1
curl -sI https://modelscope.cn | head -1
curl -sI https://huggingface.co | head -1
```

完成（2026-12-13）：决定走路径 B（没有 Docker 守护进程）；模型从 ModelScope 下载（Hugging Face 被屏蔽）；nvml 功率值可读（空闲时 9.96W）。pip 使用阿里云镜像，PIP_CONSTRAINT 固定了镜像的 torch 版本，所以需要单独的 venv 并在安装时 unset PIP_CONSTRAINT。

### 步骤 3. vLLM 的 GPU 单独推理

- 创建 vLLM 专用 venv（venv-vllm）并安装 vLLM 0.35.0，按路径 B 直接启动。模型先从较小的 Qwen2.5-1.5B-Instruct 开始，没有升级到 7B。
- 用模型名启动会卡在 Hugging Face 查询上，所以使用 ModelScope 下载的本地文件夹路径和 HF_HUB_OFFLINE=1。

```bash
HF_HUB_OFFLINE=1 vllm serve <ModelScope 模型本地路径> \
  --served-model-name cpc --port 8000 --max-model-len 8192 \
  --gpu-memory-utilization 0.90 --max-num-seqs 32
curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "cpc", "max_tokens": 32, "messages": [{"role": "user", "content": "hello"}]}'
```

完成（2026-12-13）：512 token 用时 4.23 秒（约 121 tok/s），生成期间功率约 149W，约 1.2J/token（估算）。

### 步骤 4. 启动 CPC 主节点和 GPU 从节点

- 场景：一个真实站点（gpu1），pool profile 为 gpu-server（临时值），upstream 为步骤 3 的 vLLM 地址，max_inflight 与 --max-num-seqs 保持一致。measurement 为 {sensors: [{type: nvml}], host: excluded}。
- 路径 B：upstream 中去掉 container，用 cpc up -s scenario.yaml 启动（没有用路径 A）。
- 数据集：cn-grid-2026 在 DSW 上生成。azure-llm-2024-conv 在 DSW 上因 GitHub 文件服务器被屏蔽而下载不了，所以把笔记本上已有的文件用 tar 打包，通过 JupyterLab 上传。

完成（2026-12-16）：cpc check 通过，站点代理、网关、控制器的 readyz 正常，站点状态中 upstream healthy。

### 步骤 5. 通过网关发送 1 个请求并确认路由

向网关 8080 的 /v1/chat/completions（model: cpc）发送请求，通过响应头和站点代理 state 确认请求到了 GPU 站点。没有单独做流式请求。

完成（2026-12-16）：响应头 x-cpc-site gpu1、x-cpc-node gpu1-vllm0，处理时间 0.2743 秒，站点状态中的 IT 功率 61.1W。

### 步骤 6. 短时间负载回放（cpc live）

与实验 1 一样用 100 秒（--duration 100）回放 azure 负载并留下结果包。把请求率（rate-scale）分别设为 0.05、0.1、0.2 跑三次来寻找极限。由于模型不同，不与实验 1（CPU）做精确的倍数对比。这次的功率是实测值。

完成（2026-12-16）：极限约为每秒 4\~7 个请求，0.05 时 SLO 100%，0.1 时 35.9%，0.2 时 6.3%（拒绝 625 个）。负载增加时能耗几乎不增加，所以每个请求的能耗下降。

### 步骤 7. 模拟扩缩容（一台真实服务器 + 一台模拟服务器）

起初想在一张 GPU 上启动两个 vLLM，但 CPC 的配置检查禁止把同一张 GPU 指定给两个 upstream（src/cpc/config.py 的 _check_site，duplicate upstream ids or accelerators）。这是因为每台服务器要单独读取自己 GPU 的功率。所以在同一站点再加一个模拟（emulated）服务器池。模拟服务器依据服务器类型表（功率、每 token 时间）来模拟，不需要 GPU。

- 场景：在步骤 4 的场景上增加一个池（backend: emulated，count: 1，profile 为 gpu-server）。站点 gpu1 由真实池（一台 vLLM）和模拟池（一台）共两台服务器组成。
- 启动：给 cpc up 加 --initial-active 1，开始时只打开一台服务器。服务器数量变化每 5 秒按站点状态（nodes_on、nodes_booting、nodes_draining、busy、queue_len）记录。
- 负载：按低 → 高 → 低连续跑三次 cpc live（例如请求率 0.02 跑 60 秒，0.1 跑 150 秒，0.02 跑 150 秒）。
- 预期（执行前制定的）：默认策略（reactive）按（每秒到达请求数 × 平均处理时间，或处理中与排队中的请求数，取较大者）÷（槽位 32 × 目标利用率 0.6）向上取整来确定所需服务器数。使用步骤 5 的平均处理时间估计 3.9 秒，每秒超过约 4.9 个请求时应判断需要 2 台，启动需要 boot_s 60 秒，负载降低后每个判断周期（30 秒）减少一台。
- 要确认的内容：服务器数 1→2→1 变化的时点与预期的差异，启动过程中（booting）的请求处理，请求是否分到真实服务器和模拟服务器上，模拟服务器开启期间的功率和每个请求的能耗。
- 路径 B 中真实服务器的开关是逻辑开关，所以 vLLM 进程一直在运行。模拟服务器的开关按 boot_s 来模拟。

这种方式的局限：第二台服务器的性能和功率不是实测，而是服务器类型表中的值。无法反映真实两张 GPU 时的吞吐、延迟、功率，所以如果要作为论文结果使用，需要用真实的多张 GPU（或多台服务器）重新实验。

完成（2026-12-18）：已记录服务器数量变化（nodes.log），请求被分到真实服务器 987 个和模拟服务器 130 个，局限已写入 notes-zh.md。实际情况是从 1 增加到 2 后，约 30 秒就又做出了减少的决定，出现了反复开关的振荡（与预期的差异）。详见 notes-zh.md 步骤 7。

### 步骤 8. 收集记录与整理

下载日志、状态、结果（DSW 停止 15 天后系统盘会被删除），并按步骤写入 notes-zh.md。最后停止实例，如果不再使用就删除。结果以摘要文件为主放在 experiments/gpu-inference/results/ 中。

## 6. 为什么用模拟服务器做扩缩容及后续

- 这次实验是学习用，目的是熟悉流程。所以不去找两张 GPU，而是在一台真实服务器上再加一台模拟服务器来模拟扩缩容（步骤 7）。
- 在一张 GPU 上放两个 vLLM 的方式会被 CPC 配置检查拦住，不能用。
- 如果需要论文用的结果，就用真实的多张 GPU 重新实验。届时用学校 GPU 服务器、云 GPU VM、CloudLab 等中的哪一种，与学长商定。

## 7. 要问学长的问题（实验 2）

1. 用单张 GPU（DSW，可能没有 Docker）做的这一步范围是否合适。
2. 扩缩容用一台真实服务器 + 一台模拟服务器来确认是否可以，做论文实验时 GPU 数量以及能否使用学校服务器。
3. 用路径 B（cpc up，逻辑开关）做，是否也算完成了路由确认。

## 参考

- PAI 免费试用说明：https://help.aliyun.com/zh/pai/getting-started/free-trial-guide
- 在 DSW 中使用 Docker：https://help.aliyun.com/zh/pai/using-docker-in-dsw
