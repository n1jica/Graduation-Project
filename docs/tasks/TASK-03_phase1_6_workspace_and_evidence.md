# TASK-03：Phase-1.6 基线升级（确定性工作区感知、局部 Patch、产物来源与证据化报告）

- **派发方**：Antigravity（架构与协调者）
- **执行方**：Codex / `gpt-6.3-astra`（`model_reasoning_effort = high`，代码实现者）
- **目标分支**：`feat/task-03-workspace-evidence`（从 `main@32a4de8` 切出；**严禁直接修改或提交到 `main`，本单先留在功能分支供审查与实验验收**）
- **遵循基线**：根目录 `AGENTS.md` 第 7 节（Fail-Fast、KISS/YAGNI、禁止过度工程与任务过拟合）

---

## 1. 本次目标（Goal）

在不引入 Execution 内层多步 ReAct（避免长思考模型 `DeepSeek-V4-Pro` 输出 token 爆炸）、不提前实现 Phase-2 PRM、保持严格离线防泄题沙盒与既有 `reviewer.py` 挂钩点的前提下，补齐 `DA-Auto` 与通用科研工具壳（`ResearchHarness`）之间的纯文本基础工程差距，使基线具备强工作区感知、低成本局部修补、连续文献阅读与可追溯证据报告能力：

### 1.1 确定性工作区与 Schema 摘要（新增 `src/da_auto/tools/workspace.py`，~120–160 行）
- 实现以下通用、任务无关接口：
  - `inspect_table(path: Path, max_sample_rows: int = 2000) -> list[dict]`：支持 `.csv`、`.tsv`、`.xlsx`（多工作表）；其他格式返回基础文件信息（相对路径、扩展名、字节大小）。
    - 每张表/工作表提取：精确相对路径、原始 sheet 名、行列数、表头假设（`header_assumption=0`）、原始前 2–3 行 raw preview（帮助识别多层表头）、每列 `repr()` 精确列名、dtype、非空数/总行数、代表性样本值。
    - **混合/object 列抽样规则**：不能只取 `head(3)`；对 `object`/`string` 列优先同时展示少量正常样例与无法转为数值的非空字符串样例（如 `'/'`、`'N.D.'` 等脏标记），且**绝不在探测层擅自清洗、删除空列或猜测目标变量**。
    - 大表采用有界采样时必须显式标注 `profile=sampled; sampled_rows=...`，严禁将采样计数冒充全表统计。
  - `installed_packages() -> dict[str, str]`：通过标准库 `importlib.metadata.version` 查询一组通用科学计算分发包（`numpy, pandas, scipy, scikit-learn, statsmodels, matplotlib, seaborn, openpyxl, pyarrow, xgboost, lightgbm, shap, umap-learn, lifelines, torch, sympy, networkx`），仅列出实际已安装包与版本号，不执行 `pip` 或 `import`。
  - `workspace_digest(root: Path, request: str = "", *, attempts: list[dict] | None = None, max_chars: int = 8000, compact: bool = False) -> str`：
    - 仅允许通过 `checked_path` / `input_files` 读取 `data/` 与 `outputs/`（严禁 `root.rglob("*")` 泛扫，严禁触碰 `target_study/`、`_procedural_*`、`.mpl/`）；
    - `data/` 扫描结果可在进程内缓存；`outputs/` 仅纳入**最新写入者成功（`returncode == 0`）**的结果表（无 `attempts` 记录时按兼容模式注明来源未知）；
    - 相同列结构的多个数据文件（如多组模拟 replicate CSV）合并展示公共 schema 并列出各自文件名与行数，防止上下文膨胀；超出 `max_chars` 按“请求显式提及 → 关键词匹配 → 最近成功输出 → 其余精简目录”裁剪，并保留明确省略提示。

### 1.2 最小产物来源清单与报告证据组装（新增 `src/da_auto/artifacts.py`，~80–110 行）
- 每次脚本尝试（含成功、失败、超时）通过 `checkpoint.write()` 独立落盘至 `da_auto_trace/round_{r:02d}/attempts/{attempt_id}.json`，字段包含：
  `attempt_id, round, query, script, returncode, request, changed, stdout_figures`（从 `stdout` 解析可选 `FIGURE: images/xxx.png | caption` 行，仅作执行模型自述描述）。
- 提供辅助函数：
  - `load_attempts(root: Path) -> list[dict]`：供 `--resume` 完整恢复全轮产物来源；
  - `trusted_artifacts(root: Path, attempts: list[dict]) -> tuple[dict[str, dict], dict[str, dict]]`：按时间顺序跟踪同一路径的**最后一次实际写入者**；若最后写入者 `returncode != 0`（或文件已不存在），则**绝不纳入可信输出表或可信图片清单**（同时保留磁盘原文件不做破坏性删除，以便审计）；
  - `build_report_evidence(root: Path, attempts: list[dict], *, retrieved_lit: list[str] | None = None, max_chars: int = 16000) -> str`：
    - 汇总成功执行产出的关键 `outputs/*.csv`（小型表完整呈现，大型表给维度+表头+显式标注的前若干行，排除 `_procedural_*` 与 `.mpl/`）；
    - 汇总可信 `report/images/*.png` 的元数据：生成脚本名、对应 request、同次执行关联输出文件、PNG 文件头读取的宽高尺寸、可选自述图注；
    - 汇总轮内实际检索过的文献摘录（带来源 ID）。

### 1.3 单文件精确 `SEARCH / REPLACE` 局部修补（新增 `src/da_auto/tools/patch.py`，~40–55 行）
- 实现 `apply_patch(source: str, response: str) -> str`：
  - 支持标准协议块（最多 3 块）：
    ```text
    <<<<<<< SEARCH
    ...exact original lines...
    =======
    ...replacement lines...
    >>>>>>> REPLACE
    ```
  - 严格 Fail-Fast：每块 `SEARCH` 必须非空且在当前内存 `source` 中**恰好匹配 1 次**；零匹配、多匹配、超 3 块或协议不完整直接抛 `ValueError`（绝不做模糊猜测匹配）。
- 在 `loop.py` `analyze()` 中接入 `cfg.repair_mode`（`"patch"` 或 `"rewrite"`）：
  - `repair_mode == "patch"` 时，向 `execution_repair` 角色发送原始 request、相关 schema、当前无 guard 前缀的 `source`、报错 traceback 与 `SEARCH/REPLACE` 协议；
  - Patch 应用后得到完整新 `source`，依然完整经过原有 AST `_preflight` 与 `sys.addaudithook` 沙盒执行；
  - Patch 格式/匹配错误计入现有 `max_exec_repairs` 预算（不赠送额外免费完整重写），明确反馈错误原因；
  - `TimeoutExpired`（`rc is None`）、`PermissionError` 与只读篡改 `RuntimeError` 行为保持不变（绝不重试）。

### 1.4 连续页文献阅读与跨角色直传（修改 `src/da_auto/tools/literature.py` & `loop.py`）
- `Literature.__init__` 额外保留每篇文档的原始逐页文本 `self.pages: dict[str, list[str]]`（保留空白页真实物理页码）；
- 新增 `read_pages(self, name: str, start: int, end: int, *, max_chars: int = 12000) -> str`（仅允许访问本地 catalog 已收录文件名，超预算时明确标注 `[TRUNCATED: ...]`）；
- 扩展 `search(query, top_k=5)` 协议：
  - `paper.pdf#3:2` → 精确片段（保持兼容）；
  - `paper.pdf#3` → 返回第 3 页连续原文；
  - `paper.pdf#3-5` → 返回第 3–5 页连续原文；
  - 关键词 → 现有 BM25 检索。
- `loop.py` 将本轮最近检索到的文献摘录（预算 `<= 3000` 字符，保留来源 ID）透传给 `analyze()` 上下文，减少方法公式与单位在 Director 转述时的信息损耗。

### 1.5 分区结构化 Round Report、干净 Empirical Memory 与证据化 Final Report（修改 `memory.py`、`loop.py`、`executor.py`、`config.py`、`llm.py`、`checkpoint.py`）
- **Director & Execution 提示优化（`loop.py`）**：
  - 移除每条 query 都强制 `"Ensure analysis creates a PNG for the final report."` 的膨胀指令，改为“每步聚焦一项独立科研问题或可复用产物，纯探查/数据准备无需强制画图，优先复用已有成功 `outputs/` 表格，整项研究产出适合终稿的高质量 PNG 图表，关键定量结果存为紧凑 CSV”；
  - 向 Director 注入精简版工作区目录（`max_chars=2500, compact=True`），向 Execution 注入详细工作区 Schema 摘要（`max_chars=8000`）+ 已安装包清单。
- **结构化 Round Report 与分区 `Empirical Memory`（`memory.py` & `loop.py`）**：
  - Round Report 要求分节输出：`## Findings`、`## Supporting artifacts`、`## Limitations and null results`、`## Superseded results`、`## Failed or unresolved attempts`；
  - `update_memory(previous, report, llm)` 保留向后兼容签名，并区分活跃区与废噪区：保留成功结论、零结果/负结果及对应原始数字行原文，过滤明显属于 `## Superseded results` 与 `## Failed or unresolved attempts` 下的旧报错行号/已被替代数值（将其压缩为简短限制说明），不再把崩溃 traceback 行号永久焊死在活跃记忆里；严禁按 p 值显著性筛选结论。
- **证据化 `final_report()`（`loop.py`）**：
  - 保持向后兼容默认参数：`final_report(root, llm, instructions, memory, *, literature_seed="", evidence="", trusted_images=None)`；
  - 终稿一次性接收：原始任务、本地文献种子、检索过的文献摘录、活跃经验记忆、可信结果 CSV 表内容、可信 PNG 图元数据清单（仍仅 1 次 `report` LLM 调用）；当存在来源清单时，仅允许引用最后写入者成功的 PNG（兼容无来源记录的旧 workspace 测试）。
- **配置与可观测性指标（`config.py`、`llm.py`、`checkpoint.py`、`configs/`、`pyproject.toml`）**：
  - `Config` 新增可选兼容字段：`enable_workspace_context: bool = True`、`repair_mode: str = "rewrite"`（合法值仅 `{"rewrite", "patch"}`，非法抛 `ValueError`；旧配置缺省自动兼容）；
  - `llm.py` 路由修正：`role in {"execution", "execution_repair"}` 统一走 `cfg.execution_model` 并按 `model_prices` 准确计费，且在 `usage` 中分开统计首次执行与修复消耗；
  - `checkpoint.py` `summary()` 在 `run_summary.json` 中补录 `metrics` 字段（汇总 `execution_attempts`、`execution_first_pass_rate`、`repair_success_rate`、`failed_attempts_with_outputs`、`literature_queries`、`report_evidence_chars` 等，支持 `--resume` 累加）；
  - 新增 `configs/da_auto_task03_pro.yaml`（全 `deepseek-v4-pro`，`enable_workspace_context: true`, `repair_mode: patch`, `max_exec_repairs: 1`, `max_rounds: 2`, `max_queries_per_round: 8`）；
  - 在 `pyproject.toml` `dependencies` 中显式补入 `"pandas"` 与 `"openpyxl"`。

---

## 2. 明确不做什么（Out-of-Scope，严禁越界加戏）

- **不做** Execution 内层自主多步 ReAct、通用 Bash 或持久 Python 会话；
- **不做** Phase-2 的 L0 科学/语义硬门控、L1 环境感知 PRM / Verifier、`query_image` 视觉内容审图、自动统计前提纠错或自动判真伪；
- **不做** 任何 `Life_000` 特定字段/单位/数据规则硬编码（严禁读取 `_score.json`、`target_study` 或 `checklist.json`）；
- **不做** 在线文献检索、运行期 `pip install`、向量数据库、SQLite 或 OCR；
- **不修改** `reviewer.py` 行为、`AGENTS.md`、`README.md`、`.gitignore`、`docs/tasks/TASK-01*`、`docs/tasks/TASK-02*`；
- **不执行** `git commit`、`git merge`、`git push`（代码改动留在当前分支 `feat/task-03-workspace-evidence` 工作区供我方审查）。

---

## 3. 允许修改与新增的文件清单

- 修改：`pyproject.toml`
- 新增：`configs/da_auto_task03_pro.yaml`
- 新增：`src/da_auto/tools/workspace.py`
- 新增：`src/da_auto/tools/patch.py`
- 新增：`src/da_auto/artifacts.py`
- 修改：`src/da_auto/tools/executor.py`
- 修改：`src/da_auto/tools/literature.py`
- 修改：`src/da_auto/config.py`
- 修改：`src/da_auto/llm.py`
- 修改：`src/da_auto/memory.py`
- 修改：`src/da_auto/checkpoint.py`
- 修改：`src/da_auto/loop.py`
- 新增/修改测试：`tests/test_workspace.py`、`tests/test_patch.py`、`tests/test_artifacts.py`、`tests/test_smoke_offline.py`

---

## 4. 离线测试与最小验收命令（交付须附真实命令与原始输出）

所有新增单测必须使用**通用虚构微型数据**（禁止绑定 `Life_000`），且原有 24 项测试必须继续 100% 通过。新增测试至少覆盖：
1. `test_workspace.py`：多工作表 Excel、带换行/单位列名、混合数字与字符串列（脏值在表后半段也能抽到）、全空列、大表采样标注、重复结构 CSV 合并摘要、`installed_packages()` 格式、禁止越界读取 `target_study/`；
2. `test_patch.py`：单块与多块（≤3）精确替换、零匹配/多匹配/超 3 块/缺标记均抛 `ValueError`、Patch 后的完整脚本仍受沙盒 `PermissionError` 约束；
3. `test_artifacts.py`：失败执行写出的 CSV/PNG 被排除出可信清单、原本成功文件被后续失败执行覆盖后降级不可信、`--resume` 完整恢复来源、`build_report_evidence()` 含表内容与 PNG 尺寸元数据；
4. `test_smoke_offline.py`：补测文献连续页与跨页 `paper.pdf#1-2` 及截断标注、分区记忆剔除 superseded/failed 噪点同时保留零/负结果数字、`execution_repair` 路由至 `execution_model` 与计费、`run_summary.json` 新增 `metrics` 字段。

最小验收命令：
```powershell
pytest -q -p no:cacheprovider
python -m da_auto.cli --workspace workspaces/Life_001_baseline --config configs/da_auto_task03_pro.yaml --dry-run
git branch --show-current; git status --short; git diff --stat
```
