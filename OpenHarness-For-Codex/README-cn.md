<p align="center">
  <img src="https://raw.githubusercontent.com/thu-nmrc/OpenHarness/main/assets/openharness-banner.png" alt="OpenHarness Banner" width="800"/>
</p>

<h1 align="center">⚙️ OpenHarness For Codex</h1>

<p align="center"><b>让你的 Agent 充当产品负责人，让 Codex 负责编写代码。你只需要描述自己想做什么。</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/build-passing-success" alt="Build Status"/>
  <img src="https://img.shields.io/badge/release-2026.03.31-blue" alt="Release"/>
  <img src="https://img.shields.io/badge/license-BSL%201.1-green" alt="License"/>
  <img src="https://img.shields.io/badge/requires-Codex%20CLI-orange" alt="Requires Codex CLI"/>
</p>

> **“你不是开发者。你是架构师。Codex 是你的双手。”**

**OpenHarness For Codex** 是 OpenHarness 框架的一个专门变体，面向 **AI 驱动的软件开发** 场景设计。它会把你的 Agent 变成一个 **产品负责人 + 验证者**，同时把所有实际编码工作交给 [Codex CLI](https://github.com/openai/codex)。最终你会得到一个可以 24/7 持续运行的全自动多轮开发闭环，直到项目通过验证为止。

---

## 🤔 为什么要用 OpenHarness For Codex？

大多数“AI 写代码”工作流大概都是这样：你让 AI 写代码，它看起来像是对的；你运行一下，结果报错；你再把错误贴回去；然后重复这个过程，而且全靠手动。

**OpenHarness For Codex 会把这整个循环自动化：**

| 能力 | 没有 OpenHarness For Codex | 使用 OpenHarness For Codex |
|---|---|---|
| 多轮迭代 | 手动复制粘贴 | 全自动 |
| 错误诊断 | 你自己读日志 | Agent 提取错误并反馈给 Codex |
| 服务验证 | 你手动运行和检查 | `harness_service.py` + `harness_eval.py` |
| 跨会话恢复 | 每次都从头开始 | 通过 `heartbeat.md` 断点续跑 |
| 完成标准 | 主观判断“看起来可以” | 机器可验证的评估报告 |

---

## 🏛️ 架构

这个框架强制执行一种严格的 **双角色分离**：

| 角色 | 执行者 | 职责 | 硬性约束 |
|---|---|---|---|
| **需求方 + 验证方** | 你的 Agent | 读取需求、设计架构、编写文档、构造 Prompt、启动/停止服务、检查日志、评估质量、驱动迭代 | **绝不能直接编写业务代码** |
| **执行者（双手）** | Codex CLI | 根据 Prompt 编写、修改和重构代码 | 不得修改框架状态文件 |

### 自动化开发循环

```text
用户在 mission.md 中描述项目
         ↓
Agent 读取需求 → 编写 tech_spec.md
         ↓
Agent 构造 Prompt → 调用 Codex CLI（全自动）
         ↓
Codex 将代码写入 project_src/
         ↓
harness_service.py：安装依赖并启动服务
         ↓
harness_eval.py：HTTP 健康检查 + 日志分析 → eval_report.json
         ↓
Agent 读取报告 → 编写 iteration_N.md
         ↓
  [FAIL] → Agent 提取错误日志 → 构造修复 Prompt → 回到 Codex
  [PASS after N rounds] → 打包交付物 → mission_complete
```

### 工作区结构

初始化之后，你的项目工作区会长这样：

```text
my-project/
├── mission.md           ← 📜 你的需求说明（只读“宪法”）
├── playbook.md          ← 🗺️ Agent 执行手册
├── eval_criteria.md     ← 🔍 验证标准
├── heartbeat.md         ← 💓 跨会话状态（Agent 读写）
├── progress.md          ← 📊 执行历史记录
├── project_src/         ← 💻 Codex 编写的代码
├── reports/             ← 📝 Agent 的技术文档与迭代报告
│   ├── tech_spec.md
│   ├── iteration_1.md
│   └── iteration_2.md
├── logs/                ← 🗂️ 服务日志、评估报告、Codex Prompt
│   ├── service.log
│   ├── eval_report.json
│   └── codex_prompt_iter1.txt
├── deliverables/        ← 📦 最终打包输出
└── scripts/             ← ⚙️ 框架脚本（初始化时自动复制）
    ├── harness_boot.py
    ├── harness_heartbeat.py
    ├── harness_service.py
    ├── harness_eval.py
    ├── harness_orchestrator.py
    ├── harness_cleanup.py
    └── harness_setup_cron.py
```

---

## 📦 安装

### 前置条件

- 已在 `~/.openclaw/workspace/harness/` 中安装 [OpenHarness](https://github.com/thu-nmrc/OpenHarness) 核心 Harness
- 已安装 [Codex CLI](https://github.com/openai/codex)，并且可以通过 `codex` 在你的 `$PATH` 中调用
- Python 3.9 及以上

### 安装方式

把这个仓库克隆到 **同一个 workspace 目录** 中，与主 Harness 并列放置：

```bash
cd ~/.openclaw/workspace/harness/
git clone https://github.com/thu-nmrc/OpenHarness-For-Codex.git openharness-for-codex
```

确认 Codex CLI 可用：

```bash
which codex
codex --version
```

---

## 🚀 快速开始

### 第 1 步：初始化项目工作区

```bash
python3 ~/.openclaw/workspace/harness/openharness-for-codex/scripts/harness_boot.py ~/my-project --init
```

### 第 2 步：填写你的需求

打开 `~/my-project/mission.md`，描述你想构建的内容。示例：

```text
Develop a full-stack web app "AI Resource Pack Generator".
Frontend: React + Tailwind. Backend: FastAPI.
Feature: user inputs a topic, backend calls OpenAI API to generate a resource pack, 
packages it as a ZIP for download.
Target: 3 iteration rounds.
```

### 第 3 步：用一句话触发 Agent

在你的 Agent 中（例如 OpenClaw），直接说：

```text
Read the SKILL.md in openharness-for-codex, then execute the development task in ~/my-project.
Workspace path: ~/my-project
```

随后 Agent 会自动完成：

1. 运行 `harness_boot.py` 检查状态，并在需要时从断点恢复
2. 读取 `mission.md`，设计架构，编写 `tech_spec.md`
3. 构造 Codex Prompt，并调用 Codex CLI 生成代码
4. 运行 `harness_service.py` 安装依赖并启动服务
5. 运行 `harness_eval.py` 做外部验证（HTTP 探测 + 日志分析）
6. 编写迭代报告，构造修复 Prompt，并进入下一轮循环
7. 重复执行，直到在目标轮数内通过验证，然后打包交付

---

## 🔧 脚本说明

| 脚本 | 调用方 | 功能 |
|---|---|---|
| `harness_boot.py` | Agent | 初始化工作区 / 检查状态，并输出对 Agent 友好的下一步指引 |
| `harness_heartbeat.py` | Agent | 状态机控制：`start` / `done` / `fail` / `next_iteration` / `blocked` / `mission_complete` |
| `harness_service.py` | Agent | 自动识别项目类型、安装依赖、启动/停止服务、执行 HTTP 健康检查 |
| `harness_eval.py` | Agent | 外部验证：代码完整性 + HTTP 探测 + 日志分析 → `eval_report.json` |
| `harness_orchestrator.py` | Agent / CLI | 核心编排器：自动驱动完整的多轮开发循环 |
| `harness_cleanup.py` | Agent | 熵控制：压缩旧日志，防止上下文窗口被历史噪音撑爆 |
| `harness_setup_cron.py` | Agent | 读取 `cron_config.md`，输出可供 `schedule` 工具使用的参数 |

---

## 🛠️ 故障排查

**任务状态是 `blocked`**

1. 查看 `logs/service.log` 的最后 50 行，定位根因。
2. 手动修复 `project_src/` 中的关键问题，例如依赖版本冲突。
3. 重置 `heartbeat.md`：把 `Current Status` 设为 `idle`，把 `Consecutive Failures` 设为 `0`。
4. 重新触发 Agent。

**Codex 没有生成文件**

确认 Codex CLI 已在你的 PATH 中：`which codex`。  
如果你使用的是其他 Agent CLI，比如 `aider`，请修改 `harness_orchestrator.py` 中的 `run_codex()` 函数。

**服务能启动，但评估仍然失败**

运行 `python3 scripts/harness_service.py ~/my-project status` 检查服务状态，然后查看 `logs/service.log` 获取详细错误信息。

---

## 📄 许可证

本项目以 [Business Source License 1.1](https://github.com/thu-nmrc/OpenHarness/blob/main/LICENSE) 形式提供源码可见许可。

可免费用于学术、研究和非商业用途。商业使用需要单独授权，请联系 [syycy2021@gmail.com](mailto:syycy2021@gmail.com)。
