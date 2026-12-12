<div align="center">
  <img src=".github/assets/opencard-hero.png" alt="OpenCard Agent：从自然语言需求到 OpenHarmony 服务卡片" width="100%">

  <h1>OpenCard Agent</h1>
  <p><strong>把自然语言需求，生成可构建的 OpenHarmony 服务卡片</strong></p>

  <a href="OpenCard-Agent/README.md">项目说明</a> ·
  <a href="OpenCard-Agent/workflows/card-generation/demos.md">查看演示</a> ·
  <a href="OpenCard-Agent/docs/collaborator-quickstart.md">开始试跑</a> ·
  <a href="TEST.md">参与验收</a>

  <br><br>
  <img src="https://img.shields.io/badge/OpenHarmony-API%2020-0A8F78?style=flat-square" alt="OpenHarmony API 20">
  <img src="https://img.shields.io/badge/ArkTS-Service%20Cards-3178C6?style=flat-square" alt="ArkTS service cards">
  <img src="https://img.shields.io/badge/Workflow-Multi--Agent-6554C0?style=flat-square" alt="Multi-agent workflow">
</div>

---

## 项目简介

OpenCard Agent 面向 OpenHarmony 服务卡片生成：输入自然语言描述，由需求与布局 Agent 交换结构化结果，再由生成器按内容和视口组织卡片工程，输出 **2×2、2×4、4×4** 三种规格及构建证据。

## 生成流程

```mermaid
flowchart LR
    A[自然语言需求] --> B[需求 Agent]
    B --> C[结构化需求]
    C --> D[布局 Agent]
    D --> E[卡片工程生成]
    E --> F[OpenHarmony SDK 编译]
    F --> G[源码、HAP 与构建证据]
```

## 项目入口

| 想了解 | 从这里开始 |
| --- | --- |
| 快速体验和固定响应演示 | [演示与复现说明](OpenCard-Agent/workflows/card-generation/demos.md) |
| 在本机运行完整工作流 | [工作流用法](OpenCard-Agent/workflows/card-generation/README.md) · [后端安装与检查](OpenCard-Agent/backend/README.md) |
| 了解设计与 Agent 协议 | [架构说明](OpenCard-Agent/docs/design/README.md) · [模块分工](OpenCard-Agent/docs/development/README.md) |
| 查看已构建的工程样例 | [基准卡片](OpenCard-Agent/examples/baseline-card/) · [生成的学习卡](OpenCard-Agent/examples/generated-study-card/) |
| 首次参与协作或验收 | [同门试跑指南](OpenCard-Agent/docs/collaborator-quickstart.md) · [测试反馈说明](TEST.md) |

## 已验证结果

- 工作流使用真实 DeepSeek 生成，并完成 OpenHarmony API 20 SDK 编译与旅行卡六视口人工预览。
- 固定响应可复现旅行卡与学习卡长文本案例，无需模型密钥；演示步骤和证据见[复现说明](OpenCard-Agent/workflows/card-generation/demos.md)。
- [第一份生成卡片源码](OpenCard-Agent/examples/generated-study-card/)已真实编译；详细过程见[生成报告](OpenCard-Agent/docs/development/generator-report.md)。

验证结果对应文档记录的环境与案例。真机运行、签名及其他设备兼容性请查看[项目说明](OpenCard-Agent/README.md)中的验证边界。

## 目录速览

```text
.
├── .github/assets/       README 横幅素材
├── OpenCard-Agent/       主要工程、工作流、设计文档与样例
├── 结题材料/              项目交付与答辩材料
├── README.md             仓库首页
└── TEST.md               协作试跑与反馈入口
```

<div align="center">
  <sub>OpenCard Agent · 自然语言生成 OpenHarmony 服务卡片</sub>
</div>
