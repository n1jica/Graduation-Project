# AGENTS.md — 毕设协作与动态构想中枢

> **定位**：笔记库（`c:\Users\xuzhe\Documents\Obsidian Vault`）与代码库（`D:\Graduation Project`）共同遵守的**单一事实源（SSOT）**，两处同步维护。用于防长上下文漂移、明确有效方向与废弃假设、规范双 Agent 协作。
> **最后更新**：2026-12-16｜**软上限**：**< 16 KB**（平台硬上限 24,000 bytes；超限将历史日志外移至 `00-毕设总览与MOC/`）。**禁止添加 YAML frontmatter。**

---

## 1. 项目画像与沟通约束

- **课题**：本科毕设《面向自主科研的知识发现工具调用研究》（作者：徐喆，非 CS/非生信本科生，**研究生方向：智慧医疗**｜导师：秦欣老师）
- **双仓分工**：笔记与文献库在 `c:\Users\xuzhe\Documents\Obsidian Vault`；**代码仓库在 `D:\Graduation Project`**（远端 `n1jica/Graduation-Project`，严格执行 `.gitignore`、功能分支开发与任务单交付）。
- **算力与环境**：**云算力按需租卡**（后续需要时适配单卡 `4B–8B LoRA` SFT，避开重型多卡在线 RL）；本地 Windows + PowerShell 5.1（**禁 `&&`**，改用分条调用或 `;`）。
- **沟通风格**：客观、坦诚、批判（直指论文瑕疵、混淆变量与方案风险）；严格区分**原文已核验事实**与**待验证假设**；CS/RL 术语先给**大白话 + 类比**再对公式；引用文件给可点击 `file:///` 链接（正斜杠，空格转 `%20`）。

---

## 2. 当前核心方向 vs. 已废弃/降级假设（防漂移硬规则）

> **最高优先级警告**：2026-12-11 导师定调后，方向有重大纠偏。**任何旧笔记或 12-08 前构想若与本节冲突，一律以本节（2026-12-11）为准。**

| 维度 | 状态 | 明确规定 | 日期 |
| :--- | :---: | :--- | :---: |
| **当前阶段目标** | **ACTIVE (P0)** | **敲定一种科研智能体流程作为基线，在 `D:\Graduation Project` 先实现端到端复现** | 12-11 |
| **阅读文献工具** | **MANDATORY** | **导师硬性定性：必须把“阅读文献”加入工具，绝不能纯做数据挖掘。**（推翻 12-03/12-08“暂缓文献”倾向；封闭数据基准评测仍须控防泄题） | 12-11 |
| **PRM / 过程奖励** | **PHASE-2 创新点** | **导师认定 PRM 作为后续叠加的创新点**，现阶段先跑通基线复现，不急于立刻从头训 PRM | 12-11 |
| **Kosmos 世界模型** | **NOT ADOPTED** | **不采用 Kosmos 式共享世界模型。** `Kosmos` 仅作范式背景、句子级溯源与三类陈述句评测参考（85.5%/82.1%/57.9%） | 12-07 |
| **只走 API 约束** | **LIFTED** | **放开冻结 API 限制**；后续允许云端单卡 `4B LoRA` SFT | 12-03 |
| **四问题齐发摊大饼** | **REJECTED** | 不四面出击，聚焦“**文献工具 + 数据分析工具的科研智能体基线 → 后续叠加 PRM 核验创新**”主线 | 12-11 |
| **纯精确 Oracle（VPR 式）** | **REJECTED (原样)** | 不照搬游戏全局 Oracle 与 `γ=0` 裸奔（20% 噪声即腰斩） | 12-07 |
| **全替换硬门控 / 整轮无脑重跑** | **REJECTED** | 后续加 Verifier 时不扔掉 L0 确定性硬检；不做无脑整轮重跑，改用**局部直接诊断反馈 + ≤1 次定向回退** | 12-07 |
| **夸口 4B 解决全方法学错** | **REJECTED** | **无实证支持**裸 4B PRM 能解决冷门高阶方法替换（如 `BiomniBench` `C.1`）；严守靶点边界 | 12-07 |

---

## 3. 两阶段技术路线与架构储备

### Phase 1（已完成至 Phase-1.6 `TASK-03`）：含文献工具的 `DA-Auto` 基线复现与 2×2 消融
- **框架演进（已全部合入 `main`，离线 `pytest` 48/48 通过，总生产代码 ~1,260 行）**：
  - `TASK-01`（Phase-1）：`DA-Auto` 精简复刻（PDF 检索/种子综述 + 离线 Python 沙盒 + 双层记忆 + Checkpoint + `--resume`）。
  - `TASK-02`（Phase-1.5）：Okapi BM25 检索 + 丰富种子/目录 + 有界整脚本修复 + 混合模型定价 + Windows `loky` 探针兼容。
  - `TASK-03`（Phase-1.6，对齐 `ResearchHarness` 纯文本通用底盘，0 题目特化，未动 `reviewer.py`）：① 确定性工作区 Schema 摘要（`data_only=True`、脏值抽样、同表头合并、已装包清单）；② 产物溯源清单（`attempts/*.json` 追踪最后写入者，过滤失败脏产物）；③ 单文件精确 `SEARCH/REPLACE` 补丁修复与独立记账；④ 连续读页 `#start-end` 与跨角色摘录透传；⑤ 5 分区轮次报告与去噪记忆；⑥ 16 KB 证据驱动终稿生成与过程指标 `metrics`。
- **`ResearchClawBench / Life_000` 2×2 实测对照（官方 `score.py` + 同裁判 `openai/gpt-5.1`，`temp=0.2, seed=42, max_rounds=2, max_queries=8`，金额按夜间费率折算）**：
  - Phase-1 `v4-pro`：**RADS `3.30`**（\$1.363 / 6,377 s / 首通 59.1% / 文献 0 次）；暴露混列绘图、静默丢 `'/'`、误判 `ML_ei&pred` 为空、爆炸中介值等 5 类基线缺陷。
  - Phase-1.5 `flash`：**RADS `2.80`**（\$0.738 / 5,005 s / 首通 40.0% / 11 次失败写脏文件 / 文献 2 次，因 `r00_q01` 丢 3 单体致 Item 1 崩至 5 分）。
  - **Phase-1.6 `TASK-03` `flash`**：**RADS `6.30`**（**+3.50 / 2.25×**；折算 **\$0.343 (-53.6%)** / 4,319 s / 首通 75.0% / 补丁修复 75% 仅 \$0.008 / 文献 2 次；Item 1 机理达 **`55`** 超越原论文 50 基准，精确去重 300 配方，超过 Table 8 官方 `ResearchHarness` 16 模型均值 `6.11`）。
  - **Phase-1.6 `TASK-03` `v4-pro`**：**RADS `8.00`**（**+4.70 / 2.42×**；**\$0.721 (-47.1%)** / 4,058 s / 实跑首通 87.5% / 补丁 100% 仅 \$0.009 / 0 脏产物 / 文献 4 次含 3 次连续读页；逼近 `Claude Code 8.20`，达 Table 8 榜首 `ResearchHarness+DS 10.15` 的 78.8%）。实测复现 `BiomniBench` 规律（Harness 升级 >> 单换强模型），同时残余 2 类靶点：① Round 0 跨表重复致 GBR CV `R²=0.915` 虚高；② 报告第 101 行截断占位符 `9.*`（真值 `9.4481`）。

### Phase 2（下一阶段创新点）：分级门限 + 环境感知 PRM 闭环验收
- 在关键出口（关键执行步 / 轮次收口 `reviewer.py` / 最终报告）叠加证据驱动三态闸门：
  - **L0 确定性硬门控（0 token, ~100% 准）**：全绿才放行；拦截 join 行数异常/空子群/全 NaN、扫描草稿样本量/指标/占位符（如 `9.*`）回溯可信 CSV/日志（防 `AstaBench` 16% 吹牛）、区分 `TOOL_ERROR` 与 `VALID_REFUTATION`；
  - **L1 环境感知 PRM（`DataPRM` 范式）**：沙盒探针 + `{1.0 放行, 0.5 带备注放行, 0.0 致命错}` + `BiomniBench` `C9` 负分防编造 + 实锤诊断 `c_t`；
  - **闭环验收与止损铁律**：**无沙盒实锤不打回**（纯文本 `0.0` 降级为 `0.5`）；上下文 **“压历史、保当前”**（`MAS-ProVe`）；局部重试 `K ≤ 2` + `≤1` 次定向回退（超限保留 `0.5`，仍为实锤 `0.0` 则经 `artifacts.py` 隔离摘除）；**严禁按 p 值显著性打回**；
  - **诚实错误边界**：L0 抓浅层工程与数值错 → L1 攻关静默泄漏/契约漏步/统计前提 → `C.1` 冷门高阶方法替换留作失败边界分析。

---

## 4. 导师原始反馈硬约束（秦欣老师）

- **2026-12-11 定调（最高优先级）**：① **必含阅读文献工具**（绝不能纯做数据挖掘）；② **PRM 定位为后续创新点**；③ **先定基线并端到端复现**。
- **2026-12-03 背景**：质疑期刊日期截断能否防预印本泄题；“纯 LLM 判对错”偏弱，需关注 PRM；`DiscoveryBench` 缺过程标签；要求先跑通基线并收敛范围。

---

## 5. 文献与开源核查进度（第二轮 15 篇已入 Zotero id=22）

- **第一轮（8 篇已毕）**：`LLM_Powered_Autonomous_Agents`、`ReAct`、`PaperQA2`、`Robin`、`Kosmos`、`Biomni`、`DiscoveryBench`、`AstaBench`。
- **第二轮 P0（4 篇精读 + 1 篇降级）**：
  - `[x]` **DataPRM** (`2604.24198v2`, KDD'26) → `02-自主科研系统/DataPRM.md`。`Env` 真执行 + `{1,0.5,0}` + `AutoManual` few-shot（`κ=0.83`）+ 并行沙盒（24.66s→3.30s）；瑕疵：`Multi` 单独近零收益、SAB 仅多 1 题、GRPO 广播粗。开源核查（`zjunlp/DataMind/dataprm/`）：放了 `Qwen3-4B` 两套权重、`7,498` 条 SFT JSON、`evaluate/` 与 `train.sh`；**未放** Sec. 4.2 标注与 RL 脚本。
  - `[x]` **VPR** (`2605.10325v3`) → `02-自主科研系统/VPR.md`。20% 噪声即腰斩；仅借特权教师与 `pass^3`。
  - `[x]` **MAS-ProVe** (`2602.03053v2`, ICML'26) → `02-自主科研系统/MAS-ProVe.md`。`Judge` 赢 24/36、`FARE-20B` 赢 11/18；**GAIA `Summary` 压当前步 5/6 垫底**；上下文切换 43.8% 变序；开环择优对 `0/3` 题仅 8.1%（7/86）救活。
  - `[x]` **BiomniBench** (bioRxiv'26-05) → `03-评测基准与数据集/BiomniBench.md`。100 题 6 维 Rubric（`C9` 负分 `0/-5/-10`）；Harness 差（+13.5）> 代差（+3.8）；`Method selection` 44–67% 垫底；`DeepSeek V3.2` 零 few-shot 塌缩（`κ=0.40`）。
  - `[-]` **ToolPRMBench** (`2601.12294`) 降级；`[ ]` **ScienceAgentBench** (`2410.05080`) 按需补读。
- **第三轮 · 基线与耦合基准**：
  - `[x]` **DiscoveryAgent** (`2611.21950`, MIT) → `02-自主科研系统/DiscoveryAgent.md`（**锁定 `DA-Auto`**）。嵌套双环（ReAct+XML/`<<STOP>>`）+ 双模式文献 + `Execution`（87.5–94.6%）+ `ACE` 经验/`Active+Passive` 程序记忆 + 双轨 Checkpoint；`StarEmbed` 86.23% 第一、`ProteinGym` 与 Coding loop 无显著差（`p≥0.21`）且 R6 偷下测试集；`4.6` Reviewer 仅纯文本无消融，案例暴露 `CD*` 伪同源、p-hacking 与天文 26.7% 重叠。
  - `[ ]` **BioDiscoveryAgent** (`2405.17631`) → 略读（无通用 Python 沙盒、锁死 CRISPR）。
  - `[x]` **ResearchClawBench** (`2606.07591`, **AAAI 2027**) → `03-评测基准与数据集/ResearchClawBench.md`（**锁定主基准**）。40 核心+17 扩展题，打包 `related_work/*.pdf` + `data/` + 隐藏 `target_study/` 与多模态 `RADS` Rubric（50=匹配论文，Claude Code 21.5）；纯 Python 无强制 Docker，`Life_000/001` CPU 可跑；`run_task.py` 有 Windows `$(cat)` 坑（改 `--workspace` 绕开），`score.py` 不审 `code/`（由 Phase-2 PRM 补齐）。

---

## 6. 动态构想与待决事项（Decision Register）

| ID | 待决问题 | 当前倾向 / 候选 | 状态 | 阻塞依赖 |
| :---: | :--- | :--- | :---: | :--- |
| **D0** | **基线科研智能体选型与复现（Phase-1 收口）** | **Phase-1.6 `TASK-03` 已合入 `main`**：`Life_000` 2×2 消融已对齐 `ResearchHarness` 水准（`Pro: 3.30→8.00`、`Flash: 2.80→6.30`，成本均近腰斩），可转入 Phase-2 或按需补测 `Life_001/003` | **`PHASE-1 DONE`** | 按需扩展跨题验证后切入 Phase-2 |
| **D1** | 文献工具具体形态 | **本地封闭文献工具已完备**：BM25 + 连续读页 `#start-end` + 跨角色摘录透传（`Life_000` Pro 触发 4 次、直接贡献 Item 2 `+18` 分）；在线学术 API 仍默认关闭防泄题 | **`V1.6 DONE · MANDATORY`** | 保持封闭评测防泄题；按需补在线 API |
| **D2** | Phase-2 PRM / Verifier 创新点 | 在关键出口叠加 **`L0` 硬门控 + `L1` 环境感知 PRM 三态闭环验收**，直击 `Life_000` 残余的跨表重复泄漏（`R²=0.915` 虚高）与报告截断符 `9.*` | **`NEXT · ACTIVE`** | 待定 L1 裁判路线（强模型 Few-shot vs `4B LoRA`） |
| **D3** | 评测基准搭配 | **主基准 `ResearchClawBench` + 官方 `openai/gpt-5.1` 裁判已跑通**（对齐原论文 Sec. 4.1 裁判型号）；已落盘 `Life_000` 4 组 `RADS` 分与 `Life_001` 本地数据 | **`LOCKED · RUNNING`** | 后续可扩 `Life_001` / `Life_003` 与 `BiomniBench-DA` 副测 |

---

## 7. 双 Agent 仓库协作协议（核心治理规则）

- **分工流**：`用户 (徐喆) ⇄ Antigravity（大脑/架构/任务单/验收/SSOT 唯一维护者）→ Codex / 6.3astra（代码实现者，仅在独立功能分支 feat/task-XX-* 按 docs/tasks/TASK-XX.md 编码，不强改 main 或无关文档）`。
- **面向 `6.3astra` 的反过度防御性硬约束（CRITICAL）**：
  1. **Fail-Fast 禁吞错**：禁滥用宽泛 `try / except Exception` 静默吞异常、返空值或伪造 fallback/mock，报错必须带原始 traceback 直接暴露。
  2. **KISS / YAGNI 禁加戏**：严格只做任务单要求的最小可运行功能，禁擅加多层抽象基类、DI 容器、复杂插件框架或冗余样板代码。
  3. **禁防御性拒改与说教**：科研原型阶段优先速度与可复现性，禁以“缺生产级鉴权/极端边界”为由拒改或输出大段免责声明；真有实验风险用 1–2 句提示并交付可运行代码。
  4. **传单与验收铁律**：任务单须写清①目标、②Out-of-Scope、③文件接口、④Fail-Fast、⑤最小验收命令；交付须附真实运行命令与原始输出，禁顺手重构无关文件。
- **通用底线**：笔记库 `0` 断链 `wikilinks`、表格列齐、LaTeX `$`/`$$` 闭合（正文美元金额转 `\$`，反引号内不加反斜杠）；精确数字须出自原文；实验须记录模型、超参、随机种子与 token/美元成本。

---

## 8. 仓库与工具速查

- **代码仓库**：`D:\Graduation Project`（Git `main` 保护主分支 + 功能分支 `feat/task-XX-*` 开发；`.gitignore` 屏蔽 `.env`/`.venv/`/`workspaces/`/`runs/`/`benchmarks/` 大数据；任务单存 `docs/tasks/`）
- **笔记仓库**：`c:\Users\xuzhe\Documents\Obsidian Vault`（`00-毕设总览与MOC/`｜`02-自主科研系统/`｜`03-评测基准与数据集/`｜`04-开源工具与工程/`｜`99-模板与术语表/`）
- **本地工具**：`Git 2.54.0`（`GCM 2.7.3`，未装 `gh` CLI）；`Python 3.13.3`（`D:\pythoninterpreter`，已装 `openai`/`pypdf`/`python-dotenv`/`Pillow`/`structai 0.1.24`/`shap 0.54.1`/`umap-learn 0.6.0`/`lifelines 0.30.3`/`da_auto 0.1.0`）；`Codex CLI 0.177.1`（`gpt-6.3-astra`）；`MiKTeX pdftotext`；OpenRouter `openai/gpt-5.1` 裁判；Zotero API `http://127.0.0.1:23119/connector/saveItems`（集合 `22`）。

---

## 9. 变更日志（Changelog，早期 `12-03`–`12-11` 见 `00-毕设总览与MOC/AGENTS变更历史归档.md`）

| 日期 | 变更摘要 | 触发原因 |
| :--- | :--- | :--- |
| `2026-12-12` | **锁定基线与主基准，启动协作复现**：完成 `DiscoveryAgent` 全文精读与 `ResearchClawBench`（AAAI 2027）核验；锁定 `D0/D1/D3`；切换代码协作者为 `6.3astra`，建好代码仓基建与 `TASK-01` | 精读与基准核验收口、进入 Phase-1 编码 |
| `2026-12-13` | **完成 Phase-1 基线落地与 `Life_000` 首轮实跑**：合入 `TASK-01`（`297301c`），用 `deepseek-v4-pro` 跑通 `Life_000_baseline_v3`（\$1.363 / 0 断链），锁定 5 类缺陷 | 首轮基线实验收官 |
| `2026-12-15` | **完成 `TASK-02`（Phase-1.5）、官方 `GPT-5.1` 裁判接入与第三轮汇报**：合入 BM25/局部修复/定价修复（`32a4de8`）；跑通 `Life_000_enhanced_flash`（\$0.738）；经 OpenRouter `openai/gpt-5.1` 出分（`3.30` / `2.80`）并产出双部分 HTML 进展报告 | 阶段评测与导师汇报 |
| `2026-12-16` | **完成 `TASK-03`（Phase-1.6）升级、2×2 消融验证并归并 `main`**：与 `gpt-6.3-astra high` 落地 6 大通用底盘（48/48 单测）；同裁判 `GPT-5.1` 实测 `Life_000` 跃升至 **`Pro 8.00`（-47.1% 成本）**、**`Flash 6.30`（-53.6% 成本）**，站稳 `ResearchHarness` 水准并明确 Phase-2 PRM 三态闭环验收标准 | Phase-1 基线全面收口、准备切入 Phase-2 |
