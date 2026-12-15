# TASK-02：Phase-1.5 基线精准补强（异构降本 + BM25 文献检索 + Execution 有界自修复）

- **派发方**：Antigravity（架构与协调者）
- **执行方**：Codex / `6.3astra`（`reasoning_effort = medium`，代码实现者）
- **目标分支**：`feat/task-02-baseline-enhancements`（已从 `main` 切出；**本单严禁执行 `git commit`、`git merge` 或 `git push`，全部修改留在当前分支工作区供用户审计**）
- **遵循基线**：根目录 `AGENTS.md` 第 7 节（Fail-Fast、KISS/YAGNI、禁止过度防御性编程与擅自加戏）

---

## 1. 本次目标（Goal）

基于 `Life_000_baseline_v3` 首轮实跑暴露的 3 个基线工程短板，在不破坏现有契约、不引入额外第三方依赖的前提下，对 `src/da_auto/` 完成 3 项最小而扎实的基线补强，使后续 Phase-2 PRM 消融对比建立在“干净、无明显瘸腿”的基线上：

1. **异构模型配置与按模型精准计费（降本提速）**：
   - `Config` 新增两个带默认值的可选字段（100% 向后兼容已有 YAML）：
     - `max_exec_repairs: int = 2`（校验 `>= 0`；`0` 表示关闭局部修补，用于消融对照）；
     - `model_prices: dict[str, dict[str, float]] = field(default_factory=dict)`，形如 `{"deepseek-v4-pro": {"prompt": 0.66, "completion": 1.98}}`，校验每个条目均含非负数值字段 `prompt` 和 `completion`（`int` 自动转 `float`，非法直接抛 `ValueError`）。
   - **修复配置优先级（防 `.env` 静默覆盖实验 YAML）**：
     - `AGENT_API_KEY` 仍始终从环境变量读取；
     - `api_base`、`director_model`、`execution_model`、`memory_model` 在 YAML 中显式给出非空字符串时**以 YAML 为准**；仅当 YAML 中省略或为空（`None` / 空串）时回退读取对应的 `AGENT_*` 环境变量。
   - **角色路由与计费（`src/da_auto/llm.py`）**：
     - 角色映射：`execution -> cfg.execution_model`；`memory / compaction / literature -> cfg.memory_model`；其余（`director / hypothesis / round_report / reviewer / report`）`-> cfg.director_model`；
     - 每次调用计费优先查 `cfg.model_prices.get(model)` 的 `prompt` / `completion` 单价；未命中时回退 `cfg.prompt_usd_per_million` / `cfg.completion_usd_per_million`。
   - **配置文件更新**：
     - 新增 `configs/da_auto_deepseek_hybrid.yaml`（`director_model: deepseek-v4-pro`，`execution_model: deepseek-chat`，`memory_model: deepseek-chat`，`max_exec_repairs: 2`，带 `model_prices` 注释参考价）；
     - 在 `configs/da_auto_default.yaml` 与 `configs/da_auto_deepseek_v4_pro.yaml` 显式补入 `max_exec_repairs: 2`。

2. **升级本地文献检索工具（纯 Python Okapi BM25 + 富开局综述 + 内环主动触发引导）**：
   - **`src/da_auto/tools/literature.py`**（仅用 Python 标准库 `math`/`re`/`collections` + 现有 `pypdf`，**禁止新增依赖**）：
     - 保持 `self.fragments` 切块命名规则 `{rel_path}#{page}:{chunk}` 与跳空白块行为不变；
     - 在 `__init__` 中构建轻量 **Okapi BM25** 索引（`k1 = 1.5, b = 0.75`），分词同时兼容英文/数字与单字中文：`re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text.casefold())`；
     - `search(query: str, top_k: int = 5) -> str`：
       - 继续严格拦截 `target_study` 与 `..`（抛 `PermissionError`）；
       - 保留 `file.pdf#page` / `file.pdf#page:chunk` 精确引用检索；
       - 关键词查询按 BM25 得分降序返回前 `top_k` 个命中片段（格式 `[key] (bm25=...) <text>`），无命中返回 `"No local matches."`；
     - 新增 `catalog() -> str`：返回本地文献目录摘要（每份文档路径、非空页数与片段数，按文件名排序）；
     - 升级 `build_seed_report(llm) -> str`：
       - 对每份文档**必保留首个非空片段**（确保 `test_blank_first_page` 兼容），再通过 BM25 用方法类关键词（`"method model algorithm equation baseline metric evaluation experiment"`）在同一文档其余片段中补充至多 2 个高分片段（去重，拼接总额控制在 `<= 12,000` 字符）；
       - 将 `catalog()` 列表与选出片段一并喂给 `literature` 角色生成背景种子综述，并明确注明“正文完整方法、公式与基线细节需在轮内用 `<literature>` 检索”。
   - **`src/da_auto/loop.py` 提示词微调**：
     - 在 `PROTOCOL` 与 `round >= 1` 的提示中明确告知 Director：`Local background` 仅为简短摘录（并展示本地文献目录），在设计领域模型、物理/统计公式、关键特征或对照基线前，若种子摘要未给出细节，应主动调用 `<literature>关键词</literature>` 或 `<literature>paper.pdf#页码</literature>` 查证本地文献；
     - 不硬编码强制每次必须调文献（保持自然科研流程）。

3. **`Execution` 有界局部报错自修复（`executor.py` + `loop.py`）**：
   - **`src/da_auto/tools/executor.py`**：
     - 抽出 `execute_with_status(root: Path, cfg: Config, source: str, round_no: int, query_no: int, suffix: str = "") -> tuple[int | None, str]`；
     - 保留原 `execute(root, cfg, source, round_no, query_no) -> str` 签名不变（内部委托 `execute_with_status` 并返回文本），确保全部现有测试无缝通过；
     - 脚本命名 `code/r{round_no:02d}_q{query_no:02d}{suffix}.py`（首轮 `suffix=""`，第 `k` 次修补 `suffix=f"_fix{k}"`），保留每次失败与修补脚本以便审计；
     - **严守安全与超时红线**：`_preflight` 拒绝、`DA_AUTO_DENIED`（`PermissionError`）以及只读输入篡改（`RuntimeError`）必须立刻向上抛出，**绝不允许吞错或重试**；`TimeoutExpired` 返回 `returncode = None`。
   - **`src/da_auto/loop.py` `analyze()`**：
     - 首次运行 `rc, obs = execute_with_status(root, cfg, source, r, q)`；
     - 仅当 `rc is not None and rc != 0`（普通 Python 语法/运行时错误；**超时 `rc is None` 不重试**）且 `cfg.max_exec_repairs > 0` 时，最多执行 `cfg.max_exec_repairs` 次局部修补：
       - 将原始 `request`、`files`、出错脚本 `source` 和截断报错观察 `obs[-4000:]` 发送给 `execution` 模型，明确要求：**仅修复报错，保持原分析任务完整；严禁静默丢弃要求特征或伪造兜底/假数据以绕过报错；仅返回修复后的完整独立 Python 脚本，无 Markdown**；
       - 执行 `rc, obs = execute_with_status(root, cfg, source, r, q, suffix=f"_fix{attempt}")`，一旦 `rc == 0` 立即返回 `f"[Auto-repaired after {attempt} attempt(s)]\n{obs}"`；
       - 若全部修补用尽仍失败，返回 `f"[Execution failed after {1 + attempt} attempts]\n{obs}"`（完整保留最后一次 traceback）。

---

## 2. 明确不做什么（Out-of-Scope，严禁擅自加戏）

- **不做** Phase-2 的 `L0` 语义/数值硬门控、图表视觉核验或 `L1` 环境感知 PRM / Verifier；
- **不做** 在线学术 API（`allow_online_literature: true` 仍抛 `NotImplementedError`）；
- **不引入** 任何新的第三方包（`pyproject.toml` 保持不动，严禁引入 `rank_bm25`、`nltk`、`faiss` 等）；
- **不做** 交互式多文件 `Edit` 工具、持久 Bash 终端或重构 `checkpoint.py`/`memory.py`/`reviewer.py`；
- **不修改** `AGENTS.md`、`README.md`、`.gitignore`、`docs/tasks/TASK-01_*.md` 或 Obsidian Vault 中任何文件；
- **不执行** `git commit`、`git merge`、`git push`（保留工作区改动等待用户审计）。

---

## 3. 文件清单与变更范围（Files）

仅允许修改/新增以下文件：
- 修改：`configs/da_auto_default.yaml`
- 修改：`configs/da_auto_deepseek_v4_pro.yaml`
- 新增：`configs/da_auto_deepseek_hybrid.yaml`
- 修改：`src/da_auto/config.py`
- 修改：`src/da_auto/llm.py`
- 修改：`src/da_auto/tools/literature.py`
- 修改：`src/da_auto/tools/executor.py`
- 修改：`src/da_auto/loop.py`
- 修改：`tests/test_smoke_offline.py`

---

## 4. Fail-Fast 与代码质量要求

- 严格遵守 `AGENTS.md` 第 7.2 节：禁止宽泛 `try / except Exception` 静默吞错或构造假结果；
- `model_prices` / `max_exec_repairs` 参数非法直接抛 `ValueError`；
- 安全越权（`PermissionError`）和只读输入篡改（`RuntimeError`）直接中断抛出，绝不进入 `analyze()` 修补循环；
- 保持函数简洁直观、代码量克制，不引入多余抽象层。

---

## 5. 最小验收命令（交付须附真实命令与原始输出）

1. 运行完整离线测试集（须全部通过，包含原有 17 项及本单新增测试）：
   ```powershell
   pytest -q -p no:cacheprovider
   ```
2. 校验异构配置加载与计费（不发起真实 API 调用）：
   ```powershell
   python -c "from pathlib import Path; from da_auto.config import load_config; c = load_config(Path('configs/da_auto_deepseek_hybrid.yaml')); print(c.director_model, c.execution_model, c.memory_model, c.max_exec_repairs, c.model_prices)"
   ```
3. 校验真实本地 PDF（只读验证 `workspaces/Life_000_baseline_v3` 的 3 篇 `related_work/*.pdf` BM25 检索与 `catalog()`，不修改该目录任何文件）：
   ```powershell
   python -c "from pathlib import Path; from da_auto.tools.literature import Literature; lit = Literature(Path('workspaces/Life_000_baseline_v3')); print(lit.catalog()); print(lit.search('mussel underwater adhesion copolymer', top_k=3)[:600])"
   ```
4. 输出 `git status --short` 和 `git diff --stat`，确认未误改无关文件、未执行 commit/push。
