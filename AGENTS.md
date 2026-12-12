# AGENTS.md — 毕设协作与动态构想中枢

> **定位**：笔记库（`c:\Users\xuzhe\Documents\Obsidian Vault`）与代码库（`D:\Graduation Project`）共同遵守的**单一事实源（SSOT）**，两处同步维护。用于防长上下文漂移、明确有效方向与废弃假设、规范双 Agent 协作。
> **最后更新**：2026-12-12｜**软上限**：**< 16 KB**（平台硬上限 24,000 bytes；超限将历史日志外移至 `00-毕设总览与MOC/`）。**禁止添加 YAML frontmatter。**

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

### Phase 1（当前核心）：含文献工具的科研智能体基线选型与复现
- **核心任务**：从已有调研系统（如 `PaperQA2` + `ReAct/CodeAct`、`Robin` 精简闭环、`Biomni` 工具调用循环、`AstaBench` 双轨科研基线等）中**敲定一个清晰、可复现的科研智能体流程作为基线**，先在 `D:\Graduation Project` 跑通**文献阅读工具 + 数据分析代码执行工具**协同闭环。
- **工程原则**：先求最小可运行复现（端到端跑通、日志与产物可审计、成本可记录），不在未跑通基线前过度设计目录结构或提前堆砌复杂模块。

### Phase 2（后续叠加创新点）：分级门限 + 环境感知 PRM 直接诊断反馈闭环
- 在跑通的基线上叠加关键出口核验（保留 12-07/12-08 调研共识）：
  - **L0 确定性硬门控（0 token, ~100% 准）**：拦截 join 行数异常/空子群/全 NaN、扫描草稿样本量/效应值/p 值回溯沙盒日志（防 `AstaBench` 16% 报告吹牛）、区分 `TOOL_ERROR` 与 `VALID_REFUTATION`；
  - **L1 环境感知 Verifier（`DataPRM` 范式）**：沙盒探测代码 + `{1.0, 0.5, 0.0}` 宽容接地错 + `BiomniBench` `C9` 负分防编造 + 实锤诊断 `c_t`；
  - **直接反馈闭环铁律**：无沙盒实锤不打回；上下文遵守 `MAS-ProVe` 原则 **“压历史、保当前”**（禁摘要当前待检代码/数值）；局部重试 `K ≤ 2` + `≤1` 次对照原题定向回退；**严禁按 p 值显著性打回**；
  - **诚实错误边界**：L0 抓浅层工程错 → L1 攻关中层契约漏步/偷懒（`C.2/C.3`）与可探测统计前提（正态性/样本量/病人级聚合防伪重复）→ `C.1` 冷门高阶方法替换留作失败边界分析。

---

## 4. 导师原始反馈硬约束（秦欣老师）

### 2026-12-11 最新定调（最高优先级）
1. **必须加入阅读文献工具**：不能纯做数据挖掘，系统必须包含文献阅读/检索工具调用能力。
2. **PRM 作为后续创新点**：认可 PRM 方向，但定位为基线跑通之后叠加的创新模块。
3. **当前阶段先定基线并复现**：先敲定一种科研智能体流程作为基线，动手尝试复现跑通。

### 2026-12-03 历史反馈（参考背景）
- 质疑纯靠期刊发表日截断查全网文献能否防预印本泄题；肯定中间过程核验但指出“纯 LLM 判对错”偏弱，需关注 PRM/过程监督；指出 `DiscoveryBench` 缺中间过程标签；要求先跑通对标系统并收敛范围。

---

## 5. 文献与开源核查进度（第二轮 15 篇已入 Zotero id=22）

- **第一轮已完成（8 篇）**：`LLM_Powered_Autonomous_Agents_阅读笔记`、`ReAct`、`PaperQA2`、`Robin`、`Kosmos`、`Biomni`、`DiscoveryBench`、`AstaBench`。
- **第二轮 P0 已完成（4 篇精读 + 1 篇筛查降级）**：
  - `[x]` **DataPRM** (`2604.24198v2`, KDD'26 录用) → `02-自主科研系统/DataPRM.md`。`Env` 真执行 + `{1,0.5,0}` + `AutoManual` few-shot（`κ=0.83`）+ 并行沙盒（24.66s→3.30s）；瑕疵：`Multi` 单独几乎零收益、SAB 仅多对 1 题、GRPO 均值广播粗。**12-08 开源实测核查（`zjunlp/DataMind/dataprm/`）**：已放 `Qwen3-4B-Instruct-2507` 两套 4B 权重、`7,498` 条 SFT JSON（`4,367+3,131`）、`evaluate/` 并行沙盒/prompt 与 `ms-swift/train.sh`；**未放** Sec. 4.2 标注流水线代码与 RL 脚本。
  - `[x]` **VPR** (`2605.10325v3`) → `02-自主科研系统/VPR.md`。20% 噪声即腰斩；仅参考训练期特权教师裁判与 `pass^3`。
  - `[x]` **MAS-ProVe** (`2602.03053v2`, ICML'26) → `02-自主科研系统/MAS-ProVe.md`。`Judge` 赢 24/36、`FARE-20B` 赢 11/18；**GAIA `Summary` 压掉当前步 5/6 垫底**；上下文切换 43.8% 排名变化；开环择优对 `0/3` 题仅 8.1%（7/86）全救活。
  - `[x]` **BiomniBench** (bioRxiv'26-05) → `03-评测基准与数据集/BiomniBench.md`。100 题生医 6 维 A/B/C Rubric（`C9` 负分 `0/-5/-10`）；Harness 差（+13.5）> 代差（+3.8）；`Method selection` 44–67% 垫底；`DeepSeek V3.2` 零 few-shot 塌缩（`κ=0.40`）。
  - `[-]` **ToolPRMBench** (`2601.12294`) → 筛查降级（JSON API 错位，仅借采样思路）。
  - `[ ]` **ScienceAgentBench** (`2410.05080`) / P1 重点按基线复现需要补读。
- **第三轮 · 基线选型与耦合评测（12-11 初筛入库）**：
  - `[x]` **DiscoveryAgent** (`2611.21950`, Stanford Zou 组, MIT) → `02-自主科研系统/DiscoveryAgent.md`（**精读完成 · 锁定 `DA-Auto` 精简复刻范式**）。嵌套双环（`Director` ReAct+XML/`<<STOP>>`）+ 双模式文献（含本地封闭模式）+ `Execution`（占调用 87.5–94.6%）+ `ACE` 三代理经验记忆/`Active+Passive` 程序记忆 + 双轨 Checkpoint；`DA-Auto` 在 `StarEmbed` 86.23% 第一、`ProteinGym` 第 3 但与 `Coding agent loop` 无显著差（`p≥0.21`）且 Round 6 偷下测试集；轮中 `4.6` Reviewer 仅纯文本、无消融，真实案例暴露 `CD*` 伪同源、漏注释深度、p-hacking、强行因果与天文 26.7% 重叠。
  - `[ ]` **BioDiscoveryAgent** (`2405.17631`, Stanford Leskovec 组, MIT) → `02-自主科研系统/BioDiscoveryAgent.md`（初筛 **★★☆☆☆ 略读参考**）。虽完整开源，但主循环**无通用 Python 分析沙盒**、锁死在 CRISPR 选基因且有旧代码 bitrot。
  - `[x]` **ResearchClawBench** (`2606.07591`, InternScience, **AAAI 2027**) → `03-评测基准与数据集/ResearchClawBench.md`（**源码核验完成 · 锁定为主评测基准**）。40 核心题+17 扩展题/10 学科，单题打包 `related_work/*.pdf`（3–4 篇）+ `data/` + 隐藏 `target_study/` 与多模态 `RADS` Rubric（50=匹配论文，Claude Code 21.5）；纯 Python+Flask 轻量无强制 Docker，`Life_000`/`Life_001` 纯 CPU 秒跑；实测 `run_task.py` 存在 Windows `$(cat)` 坑（改 `--workspace` 绕开），`score.py` 不审代码目录（正好由 Phase-2 PRM 补齐接地率）。

---

## 6. 动态构想与待决事项（Decision Register）

| ID | 待决问题 | 当前倾向 / 候选 | 状态 | 阻塞依赖 |
| :---: | :--- | :--- | :---: | :--- |
| **D0** | **基线科研智能体选型与复现（当前最优先）** | **锁定：`DiscoveryAgent` 全自动 `DA-Auto` 精简复刻版**（剥离 Claude SDK/Perplexity，保留嵌套双环 + 双模式文献 + Python 沙盒 + 双层记忆 + 双轨 Checkpoint + 可开关 `4.6` Reviewer；原生适配 `ResearchClawBench` `--workspace` 契约） | **`LOCKED · P0`** | `TASK-01` 交由 `6.3astra` 在功能分支实现并验收 |
| **D1** | 文献工具具体形态 | **锁定双模式文献工具**：① 本地封闭 `related_work/` PDF 解析+检索+开局背景综述（`pypdf` 纯本地零泄题，`TASK-01` 首发）；② 免费学术 API（Semantic Scholar/PubMed/arXiv，硬开关默认关，`TASK-02` 补齐） | **`LOCKED · MANDATORY`** | 随 `TASK-01` 落地本地模式 |
| **D2** | Phase-2 PRM / Verifier 创新点 | 在 `DA-Auto` 检查点与 `4.6` 纯文本 Reviewer 处叠加 **`L0` 硬检 + `L1` 环境感知 Verifier（`DataPRM` 范式）+ 直接诊断反馈**，补齐 `score.py` 不审代码的盲区，缩小 `DA-Auto` 与 `DA-Steer` 差距 | `PHASE-2` | 待 `D0` 基线跑通 |
| **D3** | 评测基准搭配 | **锁定主基准：`ResearchClawBench`**（首批 CPU 冒烟/联调选 **`Life_000` + `Life_001`**，贴合智慧医疗）；**次要 OOD 副测**：`BiomniBench-DA` 轻量子集 / `DiscoveryBench` 按需补跑 | **`LOCKED · PRIMARY`** | 随 `TASK-01` 跑通后接入评测 |

---

## 7. 双 Agent 仓库协作协议（核心治理规则）

本项目的架构设计与代码落地由**两个 Agent 协同管理**（管理 `D:\Graduation Project` 与 `Obsidian Vault`）：

### 7.1 角色分工与指令流
```text
用户 (徐喆) ⇄ Antigravity（直接助手 / 大脑 / 架构与协调者）
                      │  沟通敲定规格、转译任务单、验收把关
                      ▼
               Codex / 6.3astra（代码实现者，负责 D:\Graduation Project 具体编码）
```

1. **Antigravity（直接助手与大脑）**：
   - 直接与用户讨论并敲定整体框架、基线选型、模块边界与实验设计；
   - 负责将用户的想法和指令**转译为清晰、直接、无歧义的工程任务单**（落盘至 `docs/tasks/TASK-XX.md`），与 `6.3astra` 沟通后交由其编码实现；
   - 负责代码方向审查、分支验收合并，并作为**唯一协调者**维护更新两处 `AGENTS.md` 及 Obsidian 总表/MOC。
2. **Codex / `6.3astra`（代码实现者）**：
   - 严格依据 Antigravity 转递且沟通确认后的任务单，在 `D:\Graduation Project` **独立功能分支（`feat/task-XX-...`）**上实现与调试具体代码；
   - 不擅自偏离已敲定的框架路线、不直接强改 `main` 或重写未被指派的模块/文档。

### 7.2 面向 Codex / `6.3astra` 的反过度防御性编程与仓库治理硬约束（CRITICAL）
> **核心要求：务必避免 `6.3astra` 出现过强的防御性倾向（Over-defensiveness），同时严守仓库卫生。**

1. **Fail-Fast，严禁滥用防御性吞错**：
   - 禁止在科研实验代码里到处包宽泛 `try / except Exception` 静默吞掉异常、返回空值或擅自伪造 fallback / mock 数据；
   - 报错就让它干净直接地暴露出来（带原始 traceback），避免静默失败污染实验结果。
2. **KISS / YAGNI，禁止过度工程与擅自加戏**：
   - 严格只实现任务单要求的最小可运行功能；
   - 禁止未经要求自行引入多层抽象基类、依赖注入容器、复杂工厂/插件框架、过度参数校验或“为未来预留”的冗余样板代码。
3. **禁止防御性拒改、推诿与说教**：
   - 本项目处于科研原型与基线复现阶段，优先速度、可读性与可复现性；
   - 不要以“缺少生产级鉴权/高并发安全/极端边界未覆盖”为由拒绝实现、拖延修改或输出大段免责声明；若发现真正影响实验正确性的风险，用 1–2 句客观提示即可，并直接按约定交付可运行代码。
4. **传单与验收铁律**：
   - Antigravity 给 Codex 下发任务单时，必须写清：**① 本次目标、② 明确不做什么（Out-of-Scope，从源头压住加戏）、③ 文件与接口约定、④ Fail-Fast 要求、⑤ 最小验收命令**；
   - Codex 交付必须附真实运行命令与原始输出（严禁编造通过结果），不得顺手重构无关文件。

### 7.3 通用交付底线
- 笔记库 Markdown 保持 `0` 断链 `wikilinks`、表格列数一致、LaTeX `$`/`$$` 闭合（正文美元金额转 `\$`，反引号内不加反斜杠）；精确数字须出自已读原文；代码实验须记录模型名、关键超参、随机种子与 token/美元成本。

---

## 8. 仓库与工具速查

- **代码仓库**：`D:\Graduation Project`（Git `main` 保护主分支 + 功能分支 `feat/task-XX-*` 开发；`.gitignore` 屏蔽 `.env`/`.venv/`/`workspaces/`/`runs/`/`benchmarks/` 大数据；任务单存 `docs/tasks/`）
- **笔记仓库**：`c:\Users\xuzhe\Documents\Obsidian Vault`（`00-毕设总览与MOC/`｜`02-自主科研系统/`｜`03-评测基准与数据集/`｜`04-开源工具与工程/`｜`99-模板与术语表/`）
- **本地工具**：`Git 2.54.0`（`user.name=xuzhe8630`，`GCM 2.7.3`，未装 `gh` CLI）；未装 `PyMuPDF/pypdf`（读 PDF 用原生 `read_file`）；已装 `Pillow`；Zotero API `http://127.0.0.1:23119/connector/saveItems`（集合 `22`）。

---

## 9. 变更日志（Changelog，早期 `12-03`–`12-08` 见 `00-毕设总览与MOC/AGENTS变更历史归档.md`）

| 日期 | 变更摘要 | 触发原因 |
| :--- | :--- | :--- |
| `2026-12-11` | **重大方向更新与第三轮初筛**：导师定性必含阅读文献工具、PRM 定位为 Phase-2 创新点、当前聚焦基线复现；确立双 Agent 协作规则并建仓 `D:\Graduation Project`（远端 `n1jica/Graduation-Project`）；完成 `DiscoveryAgent`（★★★★★）与 `BioDiscoveryAgent`（★★☆☆☆）源码初筛 | 导师新定调、建仓及基线初筛 |
| `2026-12-12` | **锁定基线与主基准，启动协作复现**：完成 `DiscoveryAgent` 全文精读与 `ResearchClawBench`（AAAI 2027）源码/样题核验；正式锁定 **`D0 = DA-Auto 精简复刻`**、**`D1 = 本地 PDF+在线双模式文献工具`**、**`D3 = ResearchClawBench`（首选 `Life_000/001`）**；切换代码协作者为 **`6.3astra`**，建立代码仓 `.gitignore`/`.env.example`/`README.md` 与首张工程任务单 `TASK-01`，归档早期日志控体积 | 精读与基准核验收口、正式进入 Phase-1 协作编码 |
