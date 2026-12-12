# TASK-01：Phase-1 `DA-Auto` 最小可运行基线（适配 ResearchClawBench 工作区）

- **派发方**：Antigravity（架构与协调者）
- **执行方**：Codex / `6.3astra`（代码实现者）
- **目标分支**：`feat/task-01-da-auto-mvp`（从当前 `main` 切出；**严禁直接提交到 `main`**）
- **遵循基线**：根目录 `AGENTS.md` 第 7.2 节（Fail-Fast、KISS/YAGNI、禁止过度防御性编程与擅自加戏）

---

## 1. 本次目标（Goal）

在 `D:\Graduation Project` 实现 `DiscoveryAgent` 全自动模式 **`DA-Auto`** 的精简跨平台（Windows + Linux）最小可运行基线 `src/da_auto/`，满足以下端到端能力：
1. **原生兼容 `ResearchClawBench` 工作区输入/输出契约**（绕开 `run_task.py` 的 POSIX `$(cat ...)` 坑）：
   - 通过 `python -m da_auto.cli --workspace <DIR> --config configs/da_auto_default.yaml` 启动；
   - 只读消费 `<WORKSPACE>/INSTRUCTIONS.md`、`<WORKSPACE>/data/`、`<WORKSPACE>/related_work/`；
   - 在 `<WORKSPACE>` 内产出：`code/`（可复现分析脚本）、`outputs/`（中间结果与程序记忆）、`report/images/*.png`（PNG 图表）、`report/report.md`（学术报告，使用相对路径 `images/<name>.png` 引用图表）及 `da_auto_trace/`（双格式结构化 Checkpoint + 成本统计 `run_summary.json`）。
2. **完整落地 `DiscoveryAgent 4.1–4.8` 五大核心骨架的精简版**：
   - **外环（Outer Loop）**：支持 `enable_exploratory_round`（可选第 0 轮无假设数据摸底）+ 后续 `DA-Auto` 自动假设生成（`HypothesisGenerator`）+ 轮间清空 Director 对话上下文、仅重注入压缩后的 `Empirical Memory`；
   - **内环（Inner Loop · `DirectorAgent`）**：ReAct 思考 + **单 XML 标签 `<agent>query</agent>`** 调度工具 + 独立双预算（`max_rounds`、`max_queries_per_round`）+ **`<<STOP>>` 早停** + 内环超长上下文压缩（Compaction）；
   - **本地封闭文献阅读工具（`literature` 工具代理）**：针对 `<WORKSPACE>/related_work/` 内的 `.pdf` / `.md` / `.txt` 文件（纯 Python `pypdf` 本地解析，**物理断网不访问外网、严禁读取 `target_study/`**），支持：① 开局文献背景种子报告生成（`build_seed_report()`）；② 轮内关键词检索与按页/片段精读；
   - **受控 Python 沙盒执行工具（`execution` 工具代理）**：每次被 Director 调用按冷启动独立会话思路执行，限制 `cwd = <WORKSPACE>`、写前/执行前校验禁止写入或删除 `data/` 与 `related_work/`、禁止越界路径（`..` 或指向 `<WORKSPACE>` 之外的路径，特别拦截 `target_study`），实际运行 Python 脚本（带超时控制），返回精简自然语言摘要（含执行状态、关键输出、新增文件/PNG 图列表），并维护极简 **`Procedural Memory`**（`outputs/_procedural_active.md` 短导览 + `outputs/_procedural_passive.md` 详尽可检索记录）；
   - **双层长期记忆与双轨 Checkpoint**：
     - `Empirical Memory`：极简 `ACE` 三步防丢数字更新（合并 → 标记必留关键数值/结论 → 仅做低风险精简并核验数字未丢），轮末落盘；
     - `Checkpoint`：每个 Query 落盘 `da_auto_trace/round_XX/query_YY.json` + `.md`，每轮落盘 `round_XX/round_report.md`、`round_XX/memory_after.md`，并在 `da_auto_trace/run_summary.json` 汇总模型名、超参、seed、各角色 prompt/completion tokens、估算美元成本与耗时；
     - 保留 **`4.6` 纯文本轮中 Reviewer** 可配置开关（`enable_text_reviewer: bool`，默认 `false`，打开时按 `review_every_n_queries` 将当轮累积报告送 LLM 审稿并反馈给 Director，为 Phase-2 消融预留标准对照插槽）。
3. **离线端到端冒烟验证**：提供 `tests/test_smoke_offline.py`，在不依赖真实 API Key 的情况下，用微型合成工作区（含真实 CSV、真实 1 页微型 PDF、Stub LLM 客户端）真实执行 Python 绘图脚本并完整走通 `DA-Auto` 双环、`related_work` PDF 检索、Checkpoint 落盘与 `report/report.md` + `report/images/*.png` 验收。

---

## 2. 明确不做什么（Out-of-Scope，严禁擅自加戏）

- **不做** Phase-2 的 `L0` 确定性硬门控与 `L1` 环境感知 PRM / Verifier（本单仅做 Phase-1 `DA-Auto` 基线）；
- **不做** 在线联网学术检索（Semantic Scholar / PubMed / arXiv 留到 `TASK-02`；本单仅在配置里保留 `allow_online_literature: false` 硬开关并在为 `true` 时直接抛出 `NotImplementedError`）；
- **不做** Web UI、Flask 服务、`DA-Steer` 人工交互前端或 `ResearchClawBench` 打分器重实现；
- **不做** `Claude Agent SDK`、`Perplexity`、Docker 容器化或 `MINERU` 外部 PDF 服务；
- **不做** 过度抽象设计：禁止引入多层抽象基类工厂、依赖注入容器、ORM、复杂插件注册中心、异步事件总线或与本单无关的重构；
- **不修改** `AGENTS.md`、`README.md`、`.gitignore` 或 Obsidian Vault 中任何文件。

---

## 3. 文件清单与接口约定（Files & Interface Contract）

仅创建以下必要文件（保持简洁直观、模块边界清晰）：

```text
D:\Graduation Project\
├── pyproject.toml                     # 包名 da_auto，依赖仅限 openai, pypdf, pyyaml, python-dotenv, pytest
├── configs/
│   └── da_auto_default.yaml           # 集中配置模型、预算、温度、seed、Reviewer 开关、防泄题开关
├── src/da_auto/
│   ├── __init__.py
│   ├── config.py                      # dataclass 配置加载（YAML + .env），缺必填项直接抛 ValueError
│   ├── llm.py                         # 极简 OpenAI-compatible 客户端 + Token/Cost 统计器（支持注入 Stub 测试）
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── literature.py              # 本地封闭 related_work/ PDF/MD/TXT 抽取、关键词片段检索与种子综述
│   │   └── executor.py                # Python 沙盒代码执行器（路径护栏 + subprocess 超时 + Procedural Memory 更新）
│   ├── memory.py                      # Empirical Memory（ACE 三步防丢数字合并）
│   ├── checkpoint.py                  # 双格式（JSON + MD）Query/Round Checkpoint + run_summary.json
│   ├── reviewer.py                    # 可选 4.6 纯文本轮中 Reviewer（支持开关关闭零开销）
│   ├── loop.py                        # DA-Auto 外环 + DirectorAgent 内环（ReAct + XML + <<STOP>> + Compaction + 终局写报告）
│   └── cli.py                         # CLI 入口：python -m da_auto.cli --workspace <DIR> [--config ...] [--dry-run]
└── tests/
    └── test_smoke_offline.py          # 离线端到端冒烟测试 + 路径护栏越界拦截单元测试 + XML 解析单测
```

### 关键接口约定
1. **CLI 接口**：
   - `python -m da_auto.cli --workspace <PATH> --config configs/da_auto_default.yaml`
   - `--dry-run`：仅校验 `<WORKSPACE>` 结构（检查 `INSTRUCTIONS.md`、`data/`、`related_work/`）、统计本地数据与 PDF 数量、校验配置文件合法性并打印计划，**不发起任何 LLM 请求**，用于零成本验收配置与工作区。
2. **XML 工具调用协议（`DiscoveryAgent 4.2` 精确对齐）**：
   - Director 输出包含推理文本 + 单个工具调用标签：`<literature>...</literature>` 或 `<execution>...</execution>`，或结束标记 `<<STOP>>`；
   - 解析器需严格提取**第一个合法标签**；若输出既无合法标签又无 `<<STOP>>`，允许最多 **1 次**显式格式纠偏提示重试，仍失败则立即抛 `ValueError`（Fail-Fast）。
3. **沙盒与防泄题硬边界**：
   - 严禁写入/修改/删除 `<WORKSPACE>/data/`、`<WORKSPACE>/related_work/` 或 `<WORKSPACE>` 以外路径；
   - 严禁读取任何路径中包含 `target_study` 的文件；
   - `executor.py` 在执行 LLM 生成的 Python 代码前，将脚本写入 `<WORKSPACE>/code/r{round:02d}_q{query:02d}.py`，通过 `subprocess.run([sys.executable, script_path], cwd=workspace, timeout=cfg.execution_timeout_sec, ...)` 运行，并校验执行前后 `data/`、`related_work/` 未被篡改（文件列表与 mtime/size 校验，若被篡改直接抛 `RuntimeError`）。
4. **终局报告契约（对齐 `ResearchClawBench score.py`）**：
   - 所有轮次结束后，基于最终 `Empirical Memory`、已生成脚本与 `report/images/*.png` 列表生成 `<WORKSPACE>/report/report.md`，必须包含 `Method` / `Results` / `Discussion` 并以 `![...](images/<filename>.png)` 引用真实存在的 PNG 图片（不得凭空编造不存在的图片文件名）。

---

## 4. Fail-Fast 与反过度防御硬红线（面向 `6.3astra`）

1. **严禁滥用 `try / except Exception` 静默吞错**：
   - 配置缺失、API 鉴权失败、文件损坏、连续两次 XML 解析失败、防泄题护栏被触发，**必须直接抛出带原始 traceback 的异常**，严禁返回空字符串或伪造成功结果；
   - 唯一需要捕获并返回给智能体的运行时错误是**被测分析脚本自身的 Python 报错或超时**（如 `SyntaxError`、`KeyError`、`TimeoutExpired`），须将原始 `returncode + stderr` 如实回传给 Director/Execution 供其调试，不得隐藏错误细节。
2. **严禁伪造测试或跳过真实执行**：
   - `tests/test_smoke_offline.py` 必须**真实解析一个用 Python/pypdf 生成的合法单页 PDF**、**真实用子进程执行 Python 脚本并产出可读 PNG 图片（用 `Pillow` 或 PNG 文件头校验非空）**、**真实校验 `report/report.md` 与 `da_auto_trace/` JSON/MD 文件齐全**。
3. **Git 仓库纪律**：
   - 开发开始前先从 `main` 切出分支：`git checkout -b feat/task-01-da-auto-mvp`；
   - 按逻辑拆分为 2–4 个清晰原子 commit（如 `feat: scaffold da_auto config and llm client` → `feat: add closed local literature and sandboxed python executor` → `feat: implement da_auto nested loop, memory and checkpointing` → `test: add offline end-to-end smoke tests`）；
   - 提交前执行 `git status` 确认无 `.env`、临时文件或大产物混入。

---

## 5. 最小验收命令与交付清单（Acceptance Criteria）

`6.3astra` 交付时必须提供以下 PowerShell 命令的**真实执行原始输出**（禁止编造）：

```powershell
git branch --show-current
git status --short
python -m pip install -e .
pytest -v
```

另附一次针对微型临时工作区的 CLI `--dry-run` 真实输出，以及简明改动清单（修改/新增了哪些文件、遗留风险不超过 3 句）。通过 Antigravity 审查验收后，再合并回 `main` 并进入真实 `ResearchClawBench Life_000` 联调。
