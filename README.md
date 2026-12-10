# AGY–Codex 多模型协作套件

一套轻量化、全局可用、零外部依赖的 **Antigravity CLI (AGY / Gemini) + Codex CLI (GPT)** 多模型原生协作方案。

适合日常软件开发、AI 科研、计算机视觉、深度学习、机器人系统、算法实现与模型部署场景。

---

## 为什么用这套方案

- **各自走官方原生订阅**：AGY 用 Google 订阅，Codex 用 ChatGPT 订阅，不经过第三方转发/代理，不额外调用付费 API，额度利用率更高。
- **主控与执行分工明确**：
  - **AGY（Gemini）**：唯一主交互入口与技术负责人（需求澄清、科研/架构设计、接口定义、任务调度、diff/测试验收、结果整合）。
  - **Codex（GPT）**：独立技术顾问、复杂工程/算法/CUDA 实现专家与独立代码审查者。
- **真实 OS 级沙箱隔离**：`codex-ask` / `codex-review` 强制 `read-only` 沙箱，`codex-worker` 强制 `workspace-write` 沙箱；不依赖口头提示词，也不影响你平时直接交互使用 `codex`。
- **零侵入、易维护**：仅新增文件，不修改现有的 `~/.codex/config.toml`、`~/.codex/AGENTS.md`、`~/.claude/` 或 CCSwitch 配置，支持一键卸载。

---

## 目录结构

```text
agy-codex-collab/
├── README.md                                     # 本说明文档
├── install.sh                                    # 一键安装脚本
├── uninstall.sh                                  # 一键卸载脚本
├── verify.sh                                     # 安装自检脚本（支持 --live 实测）
├── scripts/
│   ├── codex_bridge.py                           # 核心桥接引擎（纯 Python 标准库）
│   ├── codex-ask                                 # 只读独立顾问入口
│   ├── codex-worker                              # 工作区可写执行入口（支持 --resume）
│   ├── codex-review                              # 全新独立只读审查入口
│   └── codex-job                                 # 后台任务状态/输出/取消管理
├── codex-profiles/                               # 委派专用 Codex Profile（不影响直接用 codex）
│   ├── agy-ask.config.toml
│   ├── agy-worker.config.toml
│   └── agy-review.config.toml
└── agy-config/
    ├── rules/codex-collab.md                     # AGY 第一层：常驻精简全局规则
    └── skills/codex-collab/                      # AGY 第二层：按需加载详细协作 Skill
        ├── SKILL.md
        └── references/templates.md
```

---

## 前置条件

1. Linux 环境（已在 Ubuntu 24.04 + Bash 验证），`python3 >= 3.10`、`git`。
2. 已安装并官方登录 **Antigravity CLI (`agy`)**。
3. 已安装并官方登录 **Codex CLI (`codex`)**（运行 `codex login status` 应显示 `Logged in using ChatGPT`）。

---

## 快速上手（3 步）

### 第 1 步：一键安装

```bash
cd agy-codex-collab
bash install.sh
```

如果终端提示 `$HOME/.local/bin` 不在 `PATH` 中，按提示将 `export PATH="$HOME/.local/bin:$PATH"` 加入 `~/.bashrc`（或 `~/.zshrc`）并 `source`。

### 第 2 步：运行自检

```bash
# 零额度本地自检（检查命令、文件、登录态与异常状态机）
bash verify.sh

# 可选：额外执行一次最小真实只读探测（验证完整端到端连通性）
bash verify.sh --live
```

### 第 3 步：正常使用

以后直接到你的项目目录启动 `agy` 提需求即可，不需要手动敲 `codex-*` 命令：
- AGY 会自动加载全局常驻规则 `~/.gemini/config/rules/codex-collab.md`；
- 遇到需要多模型协作的任务时，自动按需加载 `codex-collab` Skill（也可以在 AGY 中输入 `/codex-collab` 手动触发）。

---

## 四种自适应协作模式

系统默认不会机械地对所有问题都调多模型：

| 模式 | 适用场景 | 执行方式 |
| :--- | :--- | :--- |
| **模式 A：直接处理** | 普通问答、概念解释、简单分析、几十行低风险小改 | Gemini 直接完成，不启动 Codex |
| **模式 B：主控与执行** | 复杂工程模块、算法/DL/CV/机器人实现、重构、Bug 调试、CUDA/TensorRT 优化 | Gemini 定方案与验收标准 → `codex-worker` 实现并跑测试 → Gemini 查 diff 复测 → 有问题 `--resume` 修正 |
| **模式 C：双模型独立推理** | 重大架构、科研技术路线、关键选型、疑难 Bug、高风险决策 | Gemini 独立出方案 A，同时后台调 `codex-ask` 独立出方案 B（**不传 Gemini 草稿**）→ 交叉验证整合 |
| **模式 D：独立审查** | 重大变更、核心算法、关键接口、高风险修改 | Worker 完成后另起全新 `codex-review` 只读会话审查 → 仅针对有证据的阻塞项恢复原 Worker 修复（最多 2 轮） |

---

## 全局命令速查（也可手动调用）

```bash
# 只读独立顾问（默认 --effort high）
codex-ask <项目目录> "独立分析任务"
codex-ask <项目目录> --bg "后台独立分析任务"

# 工程执行者（默认 --effort medium，工作区可写）
codex-worker <工作目录或Worktree> "完整模块任务与验收标准"
codex-worker --resume <session_id> <工作目录> "追加修改 / 修复审查阻塞项"

# 独立代码审查（默认 --effort high，全新只读会话）
codex-review <项目目录> --uncommitted "原始需求、约束与验收标准"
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

## 可选自定义配置

脚本默认继承 `~/.codex/config.toml` 中你设置的默认模型（无需修改代码即可随 Codex 升级平滑切换模型）。如需覆盖默认模型或推理等级，可在 shell 环境中设置：

```bash
export AGY_CODEX_MODEL="gpt-6.2-sol"        # 覆盖默认模型（重型算法可按需用 -m gpt-6.2-astra）
export AGY_CODEX_ASK_EFFORT="high"          # codex-ask 默认推理等级
export AGY_CODEX_WORKER_EFFORT="medium"     # codex-worker 默认推理等级
export AGY_CODEX_REVIEW_EFFORT="high"       # codex-review 默认推理等级
```

所有运行日志与真实 CLI 用量统计保存在 `~/.local/state/agy-codex/`（`jobs/<job_id>/` 与 `usage.jsonl`）。

---

## 卸载与回滚

```bash
# 卸载全部脚本、Profile、规则与 Skill（保留历史日志）
bash ~/.local/share/agy-codex/uninstall.sh

# 彻底卸载并清除历史日志与用量记录
bash ~/.local/share/agy-codex/uninstall.sh --purge-state
```

本套件安装过程不会修改原有的 `~/.codex/config.toml`、`~/.codex/AGENTS.md`、`~/.codex/auth.json`、`~/.claude/` 或 CCSwitch 配置，卸载即完全还原。
