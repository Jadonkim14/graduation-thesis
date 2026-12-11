# 毕业论文

本文由 AI 从韩文原文翻译 · [한국어](README.md)

以大语言模型推理的能耗感知调度为主题的本科毕业论文研究记录。

## 研究方向

- 最初研究的是通过虚拟机迁移把正在运行的任务转移到其他服务器。
- 自 2026-12-10 起暂缓虚拟机迁移，方向改为在 Docker/Kubernetes 之上处理请求路由与节点扩缩容。实验使用 CPC 平台。

## 进展

- 阅读了前人论文，整理了其中的硬件监控、能耗建模和 TCES 调度方法。
- 分析了 HwGauge 的数据采集与推理能耗测量代码。确认在 WSL 中系统采集器会把内存指标记录到 CSV。
- 在一台 WSL2 主机上进行了 QEMU 热迁移实践。在 CPC 模拟推理过程中迁移虚拟机后，客户端无需重新发送请求，就在同一条 HTTP 连接上收到了完整的流式响应。
- 实验 1 完成（2026-12-11）：在一台笔记本上确认了主从节点通信与 CPU 推理，并回放了真实请求记录。功率来自固定值的模拟功率计，能耗值不作为结果使用。

## 下一步

- 实验 2：在 NVIDIA GPU 服务器上进行 GPU 推理，并验证请求路由与节点扩缩容。

## 文档导航

- [前人研究与代码分析](previous-work/README-zh.md)
- [QEMU 热迁移实践](experiments/vm-live-migration/README-zh.md)：[한국어](experiments/vm-live-migration/qemu-live-migration-lab.md) · [中文](experiments/vm-live-migration/qemu-live-migration-lab-zh.md)
- [实验 1：主从节点通信与 CPU 推理](experiments/cpu-inference/README-zh.md)
  - 计划书：[한국어](experiments/cpu-inference/plan.md) · [中文](experiments/cpu-inference/plan-zh.md)
  - 运行记录（步骤 0–6，开头有摘要）：[한국어](experiments/cpu-inference/notes.md) · [中文](experiments/cpu-inference/notes-zh.md)
