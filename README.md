# AGY–Codex 多模型协作系统（v1 ~ v4）

> **For AI Agents**: [llms.txt](llms.txt) · [AGENTS.md](AGENTS.md)

轻量化、零外部依赖的 **Antigravity CLI (AGY / Gemini) + Codex CLI (GPT)** 原生协作套件：各自走官方订阅、真实 OS 级沙箱隔离、不改动现有 `~/.codex/config.toml` / `AGENTS.md` / `auth.json`。

## 版本选型（一键切换）

| 版本 | 定位 | Codex 参与范围 | 自动调用 | 安装命令 |
| :--- | :--- | :--- | :---: | :--- |
| **v4.0（默认）** | **大道至简** | 仅只读定方案（`codex-ask`）与粗粒度阶段 Review（`codex-review`），不写代码 | **否**（仅记 `.agy-codex/NOTES.md`，用户允许才调） | `bash install.sh` |
| **v3.0** | AGY 深耕 + 异步审计 | 默认 0 调用，强化反幻觉账本/红队自审 + `.agy-audit/DECISIONS.md` | **否** | `bash install.sh --version v3` |
| **v2.0** | 双核合伙人 | 共同决策 + 自主工程 + `A+D` 独立审查（适配 `gpt-6.3-astra`） | 是 | `bash install.sh --version v2` |
| **v1.0** | 主控–执行 | Gemini 定方案，Codex 实现 + Review（适配偏执行型/上代模型） | 是 | `bash install.sh --version v1` |

> **v4.0 日常体验**：AGY 独立完成全部编码与测试；只在重大方案或**完整大任务/阶段完工**时记录到 `.agy-codex/NOTES.md`（自动加入 `.git/info/exclude`）并口头提一句，你不发话就正常往下做，不细碎打扰。

## 快速上手

前置：Linux、`python3 >= 3.11`、`git`，且已官方登录 `agy` 与 `codex`（`codex login status` 显示 `Logged in using ChatGPT`）。

```bash
git clone https://github.com/wlog0654/agy-codex-collab.git
cd agy-codex-collab

bash install.sh        # 默认安装 v4.0；可用 --version v1|v2|v3|v4 随时切换
bash verify.sh         # 零额度自检（加 --live 可做一次最小真实只读探测）
```

安装完成后直接到任意项目目录运行 `agy` 即可（若 `$HOME/.local/bin` 不在 `PATH`，按安装提示加入 `~/.bashrc`）。

## 全局命令

```bash
# 只读定方案（支持 --resume 收敛分歧）
codex-ask <项目目录> "待定方案与约束"
codex-ask --resume <session_id> <项目目录> --effort medium "聚焦分歧追问"

# 全新只读整阶段审查（永久禁止 --resume）
codex-review <项目目录> --uncommitted "阶段目标、约束与关注点"
codex-review <项目目录> --base <branch_or_sha> "阶段目标、约束与关注点"

# 后台任务与日志（日志与真实用量位于 ~/.local/state/agy-codex/）
codex-job list | status <id> | wait <id> | output <id> | cancel <id> | clean --days 14
```

- 仅 `v1`~`v3` 额外安装 `codex-worker`（`workspace-write` 沙箱）；`v4` 物理不装。
- 可通过 `-m <model>` 或环境变量 `AGY_CODEX_MODEL` / `AGY_CODEX_{ASK,REVIEW,WORKER}_EFFORT` 覆盖默认模型与推理等级。

## 卸载

```bash
bash ~/.local/share/agy-codex/uninstall.sh                # 卸载（保留日志）
bash ~/.local/share/agy-codex/uninstall.sh --purge-state  # 彻底卸载并清日志
```
