# Harness 工程在分析大文件日志上的应用

这个仓库是一个案例型工作区，用来展示如何把 Harness 风格的工程流程应用到“大文件日志分析并输出带证据的 PDF 报告”这个问题上。

它包含两层内容：

- `log-pdf-demo/`：一个已经落地的“大日志分析 + PDF 报告”实现项目。
- `OpenHarness-For-Codex/`：用于驱动 AI 规划、编码、验证和多轮迭代的 Harness 框架与模板。

这个仓库的组织方式更偏向“方便阅读、理解和复用整套流程”，而不只是提供一个单独可运行的脚本。

## 这个仓库展示了什么

- 如何用流式方式处理超大日志文件，而不是一次性把整个文件读入内存。
- 如何把流程拆成显式阶段：`scan -> render -> verify`。
- 如何保留中间产物，避免后续阶段失败时被迫重新扫描大日志。
- 如何让报告中的每一条结论都能回溯到具体证据行。
- 如何用 Harness 工作流把需求、实现、服务检查和迭代验证串起来。

## 仓库结构

```text
testLog/
├── README.md
├── README-cn.md
├── 阅读顺序.md
├── log-pdf-demo/
│   ├── mission.md
│   ├── eval_criteria.md
│   ├── playbook.md
│   ├── reports/
│   ├── scripts/
│   └── project_src/
└── OpenHarness-For-Codex/
    ├── README.md
    ├── README-cn.md
    ├── SKILL.md
    ├── references/
    ├── scripts/
    └── templates/
```

## 推荐阅读顺序

如果你想先理解业务实现本身：

1. `log-pdf-demo/mission.md`
2. `log-pdf-demo/eval_criteria.md`
3. `log-pdf-demo/reports/tech_spec.md`
4. `log-pdf-demo/project_src/README.md`
5. `log-pdf-demo/project_src/logpdf/cli.py`
6. `log-pdf-demo/project_src/logpdf/workflow.py`
7. `log-pdf-demo/project_src/logpdf/patterns.py`
8. `log-pdf-demo/project_src/logpdf/analyzer.py`
9. `log-pdf-demo/project_src/logpdf/pdf_report.py`
10. `log-pdf-demo/project_src/logpdf/verifier.py`
11. `log-pdf-demo/project_src/tests/test_pipeline.py`

如果你想在此基础上理解 Harness 层：

1. `OpenHarness-For-Codex/README.md`
2. `OpenHarness-For-Codex/references/architecture.md`
3. `OpenHarness-For-Codex/SKILL.md`
4. `OpenHarness-For-Codex/scripts/harness_boot.py`
5. `OpenHarness-For-Codex/scripts/harness_heartbeat.py`
6. `OpenHarness-For-Codex/scripts/harness_service.py`
7. `OpenHarness-For-Codex/scripts/harness_eval.py`
8. `OpenHarness-For-Codex/scripts/harness_orchestrator.py`

## 核心业务流程

`log-pdf-demo/project_src/` 里的业务项目遵循这样一条产物链：

```text
input log
  -> analysis.json
  -> report.pdf
  -> verification.json
```

更具体地说是：

```text
scan -> analysis.json -> render -> report.pdf -> verify -> verification.json
```

这个设计很重要，因为：

- 扫描超大日志是最重、最耗时的步骤；
- 渲染和验证应该可以在不重扫日志的前提下重复执行；
- 每一个阶段都应该留下可以独立检查的中间产物。

## 关键文件及其作用

### 业务项目层

- `log-pdf-demo/project_src/main.py`：很薄的 CLI 启动入口。
- `log-pdf-demo/project_src/logpdf/cli.py`：`scan`、`render`、`verify`、`analyze` 的命令调度器。
- `log-pdf-demo/project_src/logpdf/workflow.py`：通过 `workflow.json` 强制执行步骤顺序。
- `log-pdf-demo/project_src/logpdf/patterns.py`：解析规则、严重级别规则、时间戳解析和签名启发式逻辑。
- `log-pdf-demo/project_src/logpdf/analyzer.py`：核心流式扫描器，负责生成 `analysis.json`。
- `log-pdf-demo/project_src/logpdf/pdf_report.py`：PDF 渲染器。
- `log-pdf-demo/project_src/logpdf/verifier.py`：机器可读的产物验证器。
- `log-pdf-demo/project_src/tests/test_pipeline.py`：端到端回归测试。

### Harness 层

- `OpenHarness-For-Codex/scripts/harness_boot.py`：初始化和检查工作区状态。
- `OpenHarness-For-Codex/scripts/harness_heartbeat.py`：维护状态机和执行历史。
- `OpenHarness-For-Codex/scripts/harness_service.py`：安装依赖、启动服务、做健康检查。
- `OpenHarness-For-Codex/scripts/harness_eval.py`：执行结构化外部验证。
- `OpenHarness-For-Codex/scripts/harness_orchestrator.py`：编排多轮开发循环。
- `OpenHarness-For-Codex/scripts/harness_cleanup.py`：控制日志和历史记录的膨胀。

## 如何使用这个仓库

如果你只想运行日志分析项目：

- 从 `log-pdf-demo/project_src/README.md` 开始
- 然后直接按其中说明运行命令

如果你想研究这个项目是如何被 Harness 驱动出来的：

- 先读 `OpenHarness-For-Codex/README.md`
- 再对照 `log-pdf-demo/` 这个具体工作区来看

## 语言版本

- 英文仓库首页说明：`README.md`
- 中文仓库首页说明：`README-cn.md`
- 中文补充阅读笔记：`阅读顺序.md`

## 说明

- 这个仓库有意把“生成出的工作区”“框架层”“实现层”放在一起，方便从头到尾读完整个开发过程。
- 仓库首页的重点不是日志、缓存结果或打包产物，而是代码结构、工作流设计和分析链路本身。
