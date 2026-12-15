# AGY–Codex 多模型协作系统（v1.0 / v2.0 / v3.0）

> **For AI Agents**: [llms.txt](llms.txt)（精简机器索引与非交互命令） · [AGENTS.md](AGENTS.md)（Agent 安装、开发约束与自检规范）

一套轻量化、全局可用、零外部依赖的 **Antigravity CLI (AGY / Gemini) + Codex CLI (GPT)** 多模型原生协作方案，适合软件开发、AI 科研、计算机视觉、深度学习、机器人系统、算法实现与模型部署场景。

> **为什么同时保留 v1.0、v2.0 与 v3.0？**
> AGY 与 Codex 的最佳分工不仅取决于两端模型的真实能力边界，也取决于两侧的实际额度情况。本仓库同时维护三代协作范式，并共享同一套加固版底层桥接引擎，你可以按当前模型与额度情况随时一键切换。

---

## v1.0 vs v2.0 vs v3.0 范式对比与选型

| 维度 | **v1.0（主控–执行范式）** | **v2.0（双核合伙人范式 · 默认）** | **v3.0（AGY 单核深耕 + 异步审计范式）** |
| :--- | :--- | :--- | :--- |
| **适用场景 / 模型组合** | Gemini 主控 + 偏执行型/上代 Codex 模型（如 `gpt-6.2-sol`） | 两侧额度均充裕：Gemini 4 Neon + 强推理工程模型（默认 **`gpt-6.3-astra`**） | **Codex 额度紧缺、AGY 额度充足**：平时主用 AGY 推进，等 Codex 有额度时异步纠偏大方向 |
| **角色关系与调用策略** | Gemini 为唯一技术决策者，先定方案，Codex 按规格精准落地 | 单口对用户保留 AGY，GPT 升级为 **Staff Engineer** 共同决策、双签外部契约 | **默认 0 次 Codex 自动调用**；AGY 独立完成全流程，严禁未经用户明确指令自动调 Codex |
| **防方向走偏机制** | 双模型独立推理（模式 C） | 首轮独立防锚定 + `codex-ask --resume` 增量收敛 + 三级异议权 | 维护极轻量 **`.agy-audit/DECISIONS.md`**（自动写入 `.git/info/exclude` 防污染），只记大路线、被拒绝方案、外部契约与薄弱点 |
| **反幻觉与反乐观保障** | 主控复测与最多 2 轮审查 | 比例验证 + `A + D` 正交独立审查 + 进展驱动收敛 | 针对 Gemini 汇报偏乐观与代码幻觉：**写前必核真、禁止静默异常吞噬/伪实现、强制 `VERIFIED / NOT RUN / ASSUMED` 核验账本与薄弱点自曝、用 AGY 充足额度做独立红队自审** |
| **Codex 介入方式** | 实时按模式 B/C/D 调用 | 实时按正交模式 A/B/C/D 调用 | 额度恢复后**双路径按需消费**：① 直接开交互式 `codex` 一句话审计 `.agy-audit/DECISIONS.md`；② 明确授权 AGY 跑 `codex-review` / `codex-ask`（v3 专用异步审计 Profile） |
| **安装命令** | `bash install.sh --version v1` | `bash install.sh` 或 `bash install.sh --version v2` | `bash install.sh --version v3` |

---

## v3.0 异步审计抓手速览（`.agy-audit/DECISIONS.md`）

当 Codex 额度耗尽时，切换 `bash install.sh --version v3`：
- **平时 0 Codex 消耗**：AGY 独立推进开发，对高风险改动启用内部对抗式红队自审，并在汇报时强制先给出 `VERIFIED / NOT RUN / ASSUMED` 核验账本与最可能翻车的薄弱点。
- **轻量大方向抓手**：仅在架构/科研路线拍板、关键选型、外部契约变更或核心里程碑完工时更新 `<project>/.agy-audit/DECISIONS.md`（不贴代码片段，自动写入 `.git/info/exclude` 不污染仓库提交）。
- **额度恢复后两步纠偏**：
  1. **方式 A（交互式 `codex`）**：在项目目录打开 `codex`，直接让它读 `.agy-audit/DECISIONS.md` 中所有 `PENDING_CODEX_AUDIT` 条目并结合真实代码审大方向与反幻觉问题（也可只审顶部全局路线极省额度）；
  2. **方式 B（桥接按需审计）**：明确告诉 AGY 调用 `codex-review`（完整大方向 + 反幻觉审计）或 `codex-ask`（低额度大方向体检），审查后回写条目状态为 `AUDITED_PASS` / `AUDITED_ACTION_REQUIRED`。

---

## 核心特性（v1.0 / v2.0 / v3.0 共享底座）

- **各自走官方原生订阅**：AGY 用 Google 订阅，Codex 用 ChatGPT 订阅；桥接脚本主动剥离 `OPENAI_API_KEY` / `OPENAI_BASE_URL`，不走第三方代理、不误耗付费 API。
- **真实 OS 级沙箱隔离**：`codex-ask` / `codex-review` 强制 `read-only` 沙箱，`codex-worker` 强制 `workspace-write` 沙箱；不依赖口头提示词，也不改动用户直接使用的 `~/.codex/config.toml` 或 `~/.codex/AGENTS.md`。
- **加固版桥接引擎**（[scripts/codex_bridge.py](scripts/codex_bridge.py)）：
  - 安全的 `codex-ask --resume` 与 `codex-worker --resume`：严格 UUID 校验、同角色/同目录 OS 级核验、原子 `flock` 会话锁（含子进程继承防 Runner 意外退出失锁）、显式重传沙箱与 `developer_instructions`；
  - `codex-review` 永久禁止 `--resume`，严格校验代码块外独立 `VERDICT: PASS|BLOCK` 行；
  - 后台启动握手与统一子进程回收，清晰区分 `succeeded / failed / timeout / cancelled / incomplete`，记录真实 CLI token 与任务关联字段（`--task-id`、`--phase`、`round`）。

---

## 目录结构

```text
agy-codex-collab/
├── README.md                                     # 面向人类读者的说明文档
├── llms.txt                                      # 面向 AI Agent 的精简项目索引与非交互契约
├── AGENTS.md                                     # 面向 AI Agent 的安装、安全不变式与修改指南
├── LICENSE
├── install.sh                                    # 一键安装与版本切换 (--version v1|v2|v3)
├── uninstall.sh                                  # 一键卸载 (--purge-state 可清日志)
├── verify.sh                                     # 零额度自检脚本 (--live 可做最小真实探测)
├── scripts/                                      # 共享加固版桥接引擎与 4 个全局入口
│   ├── codex_bridge.py
│   ├── codex-ask
│   ├── codex-worker
│   ├── codex-review
│   └── codex-job
└── versions/
    ├── v1/                                       # v1.0 主控-执行范式完整规则/Skill/Profile
    │   ├── codex-profiles/
    │   └── agy-config/
    ├── v2/                                       # v2.0 双核合伙人范式完整规则/Skill/Profile
    │   ├── codex-profiles/
    │   └── agy-config/
    └── v3/                                       # v3.0 AGY 单核深耕 + 异步审计范式完整规则/Skill/Profile
        ├── codex-profiles/
        └── agy-config/
```

---

## 前置条件

1. Linux 环境（已在 Ubuntu 24.04 + Bash 验证），`python3 >= 3.11`（使用标准库 `tomllib`，零第三方依赖）、`git`。
2. 已安装并官方登录 **Antigravity CLI (`agy`)**。
3. 已安装并官方登录 **Codex CLI (`codex`)**（运行 `codex login status` 应显示 `Logged in using ChatGPT`）。

---

## 快速上手（3 步）

### 1. 克隆并安装

```bash
git clone https://github.com/wlog0654/agy-codex-collab.git
cd agy-codex-collab

# 安装 v2.0（默认，推荐搭配 gpt-6.3-astra）
bash install.sh

# 或安装 v3.0（Codex 额度不足时：默认 0 调用 + 反幻觉/反乐观 + .agy-audit/DECISIONS.md 异步审计抓手）
bash install.sh --version v3

# 或安装 v1.0（主控-执行范式，模型继承 ~/.codex/config.toml）
bash install.sh --version v1
```

如果终端提示 `$HOME/.local/bin` 不在 `PATH` 中，将 `export PATH="$HOME/.local/bin:$PATH"` 加入 `~/.bashrc`（或 `~/.zshrc`）并 `source`。

### 2. 运行自检

```bash
# 零额度本地自检
bash verify.sh

# 可选：额外执行一次最小真实只读探测
bash verify.sh --live
```

### 3. 正常使用

在任意项目目录直接启动 `agy` 提需求即可：
- AGY 自动加载全局常驻规则 `~/.gemini/config/rules/codex-collab.md`；
- 需要多模型协作时按需加载 `codex-collab` Skill（也可手动输入 `/codex-collab` 触发）。

---

## 全局命令速查

```bash
# 只读独立顾问 / 双边协商（默认 --effort high；续轮建议 --effort medium）
codex-ask <项目目录> [--task-id T1] "独立分析任务"
codex-ask --resume <session_id> <项目目录> --effort medium "聚焦分歧的增量协商"
codex-ask <项目目录> --bg "后台并行独立分析"

# 工作区可写工程执行者（默认 --effort medium）
codex-worker <工作目录或Worktree> [--task-id T1] "工程任务与验收标准"
codex-worker --resume <session_id> <工作目录> "追加修正 / 解除阻塞"

# 全新独立只读代码审查（默认 --effort high；永久禁止 --resume）
codex-review <项目目录> --uncommitted [--task-id T1] "原始需求、硬约束与验收标准"
codex-review <项目目录> --base main "审查范围与验收标准"
codex-review <项目目录> --commit <SHA> "审查范围与验收标准"

# 后台任务与日志管理
codex-job list [--limit 20]
codex-job status <job_id> [--json]
codex-job wait <job_id> [--timeout 300]
codex-job output <job_id> [--full | --tail 80 | --events | --stderr]
codex-job cancel <job_id>
codex-job clean --days 14
```

---

## 可选自定义与日志位置

v2.0 / v3.0 Profile 默认使用 `gpt-6.3-astra`，v1.0 Profile 默认继承 `~/.codex/config.toml`。各版本均可随时用 `-m <model>` 或环境变量覆盖：

```bash
export AGY_CODEX_MODEL="gpt-6.3-astra"
export AGY_CODEX_ASK_EFFORT="high"
export AGY_CODEX_WORKER_EFFORT="medium"
export AGY_CODEX_REVIEW_EFFORT="high"
```

任务日志与真实 CLI 用量统计保存在 `~/.local/state/agy-codex/`（`jobs/<job_id>/` 与 `usage.jsonl`）。

---

## 卸载与回滚

```bash
# 卸载全部脚本、Profile、规则与 Skill（保留历史日志）
bash ~/.local/share/agy-codex/uninstall.sh

# 彻底卸载并清除历史日志与用量记录
bash ~/.local/share/agy-codex/uninstall.sh --purge-state
```

本套件不会修改原有的 `~/.codex/config.toml`、`~/.codex/AGENTS.md`、`~/.codex/auth.json`、`~/.claude/` 或 CCSwitch 配置，卸载即完全还原。
