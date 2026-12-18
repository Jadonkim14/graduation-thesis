# 实验 2：在单张 GPU 上确认 CPC 推理与路由

本文由 AI 从韩文原文翻译 · [한국어](README.md)

在阿里云 PAI DSW 免费试用实例（A10 一张）上启动 vLLM 和 CPC，确认 GPU 推理、真实功率测量、请求记录回放以及服务器数扩缩容（1 台真实服务器 + 1 台模拟服务器）流程的实验。

| 文档 | 한국어 | 中文 |
|---|---|---|
| 计划书 | [plan.md](plan.md) | [plan-zh.md](plan-zh.md) |
| 运行记录（步骤 1\~7，开头有摘要） | [notes.md](notes.md) | [notes-zh.md](notes-zh.md) |

- 场景文件：[scenario-gpu1.yaml](scenario-gpu1.yaml)（1 台真实服务器）、[scenario-gpu1-scale.yaml](scenario-gpu1-scale.yaml)（1 台真实服务器 + 1 台模拟服务器）
- 结果文件：[results/](results/)。放有每次运行的 summary.json、timeseries.csv、decisions.jsonl，以及服务器数记录（nodes.log）和日志。体积较大的 gateway.jsonl 和 requests.parquet 没有放入。
- DSW 中没有 Docker，所以不用 Docker，直接运行 vLLM，并用 cpc up 启动 CPC（路径 B）。第二台服务器的性能和功率是表中的值，要作为论文结果使用，需要用真实的多张 GPU 重新实验。
- 中文文档为 AI 翻译，以韩文原文为准。
