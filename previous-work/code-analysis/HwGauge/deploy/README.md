# vLLM 推理任务能耗检测系统说明文档

本方案通过在 **用户** 与 **vLLM 推理服务器** 之间部署一个高性能反向代理（Reverse Proxy），实现了对**单个** LLM 请求的能耗捕获。

## 1. 系统架构与原理

### 1.1 工作流程
![系统架构图](arch.png)
1.  **请求拦截与计时**：代理服务器（`vllm_proxy.py`）接收用户请求时记录 `start_time`，并在 vLLM 返回响应后记录 `end_time`。
2.  **异步数据采集**：为了不增加推理延迟，代理通过异步任务（Background Task）在请求结束后等待约 **15秒**，确保 Prometheus 已完成该时段的数据抓取。
3.  **能耗计算**：代理向 Prometheus 发起范围查询（Range Query），获取该时间窗口内的所有功率样本。
4.  **数值积分**：使用梯形法则对功率曲线求面积，得到该任务的总能耗。

### 1.2 核心计算逻辑
系统根据采集到的样本点进行数值积分，得到任务消耗的能量：

$$Energy = \int_{t_{start}}^{t_{end}} P(t) \,dt$$

---

## 2. 组件详细说明

| 组件名称 | 实现文件 / 工具 | 职能描述 |
| :--- | :--- | :--- |
| **用户模拟器** | `test_vllm.py` | 模拟真实业务压力，支持带上下文的翻译任务测试。 |
| **反向代理** | `vllm_proxy.py` | 基于 FastAPI 实现，负责请求转发、Token 解析及能耗后台计算。 |
| **推理引擎** | `vLLM` | 提供高效的 LLM 推理服务。 |
| **功率采集** | `hwgauge` | Prometheus Exporter，负责实时读取硬件（GPU/系统）功率指标。 |
| **监控数据库** | `Prometheus` | 存储硬件功率的时序数据，供代理服务器回溯查询。 |

---

## 3. 部署与启动流程

请严格按照以下顺序启动服务，以确保监控链路的完整性：

### Step 1：启动功率采集 (hwgauge)
首先启动 Prometheus Client，用于拉取硬件功率数据。
```bash
# 默认监听的 8000 端口与 vLLM 冲突，须手动指定端口
./hwgauge -a 127.0.0.1:8001
```
注意：若预编译版本在当前环境下不可用，请参考开源项目 [X1ngChui/HwGauge](https://github.com/X1ngChui/HwGauge) 自行编译。

### Step 2：启动监控数据库 (Prometheus)
启动 Prometheus 服务，确保其配置文件中已包含对 `hwgauge` 的抓取任务。
```bash
cd prometheus
./prometheus --config.file=prometheus.yml
```

### Step 3：启动推理引擎 (vLLM)
启动后端的推理服务，通常监听在 **8000** 端口。


### Step 4：启动能耗监控代理 (Proxy)
首先安装依赖库。
```bash
pip install requirements.txt
```

代理将监听 **8080** 端口，作为用户访问的统一入口。
```bash
python vllm_proxy.py
```

### Step 5：执行测试 (Client)
运行测试脚本，模拟用户向代理发送请求。
```bash
python test_vllm.py
```

---

## 4. 记录结果

任务执行完成后，系统会自动在目录下生成（或追加）`llm_energy_data.csv`。该文件记录了每条请求的能耗表现。
