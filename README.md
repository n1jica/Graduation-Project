# Graduation Project — 面向自主科研的知识发现工具调用研究

本科毕设代码仓库（配套笔记库位于本地 Obsidian Vault，双仓共同遵守根目录 [AGENTS.md](./AGENTS.md)）。

## 研究路线（两阶段）

- **Phase 1（当前基线复现）**：精简跨平台复刻 `DiscoveryAgent` 全自动模式 **`DA-Auto`**（嵌套双环 + 本地封闭/在线双模式文献工具 + Python 沙盒执行 + 双层长期记忆 + 双轨 Checkpoint），原生对接 **`ResearchClawBench`**（AAAI 2027）工作区契约，先在 `Life_000` / `Life_001` 上端到端跑通。
- **Phase 2（后续创新点）**：在 `DA-Auto` 检查点与 `4.6` 纯文本 Reviewer 处叠加 **`L0` 确定性硬门控 + `L1` 环境感知 PRM/Verifier（`DataPRM` 范式）+ 局部直接诊断反馈**，补齐 `ResearchClawBench` 裁判不审代码的盲区，提升数值接地率与 `RADS` 综合得分。

## 双 Agent 协作与仓库管理规范

本仓库由 **Antigravity（架构与协调者）** 与 **Codex / `6.3astra`（代码实现者）** 协同开发，严格执行以下仓库纪律：

1. **分支保护**：`main` 仅保留经 Antigravity 验收通过的稳定基线；所有代码开发须在独立功能分支（`feat/task-XX-<slug>`、`fix/<slug>`）上进行。
2. **任务单驱动**：每次编码严格以 [docs/tasks/](./docs/tasks/) 下的 `TASK-XX` 规格书为准，严守 `Out-of-Scope` 与 `AGENTS.md` 第 7.2 节 **Fail-Fast / KISS / YAGNI** 红线。
3. **数据与密钥隔离**：`.env`、`.venv/`、下载的 `benchmarks/`、运行产生的 `workspaces/` 与 `runs/` 一律由 `.gitignore` 忽略，**严禁提交密钥或大体积数据文件**。
4. **实验可审计**：每次基线/消融运行必须记录模型名、关键超参、随机种子、token 消耗与估算成本，并落盘结构化 Checkpoint。

## 当前任务单

- [TASK-01：Phase-1 `DA-Auto` 最小可运行基线（含本地 PDF 文献工具与离线冒烟测试）](./docs/tasks/TASK-01_phase1_da_auto_mvp.md)
