---
name: codex-collab
description: >-
  AGY-Codex v3.0 runbook for AGY-solo development (0 automatic Codex calls) with anti-hallucination
  verification, skeptical AGY self-audit, lightweight .agy-audit/DECISIONS.md tracking for future
  Codex review, and user-authorized on-demand Codex audit (both interactive codex and bridged
  codex-review / codex-ask). Activate when initializing or updating .agy-audit/DECISIONS.md,
  running a skeptical red-team self-audit on high-risk milestones, or when the user explicitly
  instructs running/closing a Codex audit after Codex quota returns.
  Do NOT activate for routine Q&A, concept explanations, or trivial low-risk edits.
---

# AGY–Codex v3.0 操作手册（AGY 单核深耕 + 异步 Codex 审查抓手）

本 Skill 面向 **Codex 额度不足、AGY 额度充足** 的阶段：
1. 默认 **0 次 Codex 自动调用**，全部工程与科研开发由 AGY 独立推进；
2. 利用 AGY 充足额度强化**写前核真、对抗式红队自审、反乐观核验账本**，对冲 Gemini 汇报偏乐观与写代码幻觉重的问题；
3. 在项目内维护极轻量的 `.agy-audit/DECISIONS.md`（自动写入 `.git/info/exclude` 防污染），保留大方向与风险抓手；
4. 等 Codex 额度恢复后，支持**交互式 `codex` 一句话审计**和**桥接命令按需审计**两条路径完成闭环。

配套模板见 [references/templates.md](./references/templates.md)。

---

## 1. 审查抓手维护：`.agy-audit/DECISIONS.md`

### 1.1 位置与防污染初始化（不改动 `.gitignore`）
每个项目只维护一份抓手文件：`<project_root>/.agy-audit/DECISIONS.md`。
- 放在项目根目录的 `.agy-audit/` 下，是为了让未来无论打开交互式 `codex` 还是运行 `read-only` 沙箱的 `codex-review` / `codex-ask`，都能**直接读取**该文件而无需额外目录权限。
- 首次在 Git 仓库内创建 `.agy-audit/` 时，**必须**执行以下幂等命令将其加入本地 `.git/info/exclude`（兼容普通仓库与 Git Worktree，绝不修改团队共享的 `.gitignore`）：
  ```bash
  (cd "<project_root>" && if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    EXCLUDE_FILE="$(git rev-parse --git-path info/exclude)"
    mkdir -p "$(dirname "$EXCLUDE_FILE")"
    grep -qxF '.agy-audit/' "$EXCLUDE_FILE" 2>/dev/null || printf '\n# AGY-Codex v3 async audit handle\n.agy-audit/\n' >> "$EXCLUDE_FILE"
  fi)
  ```
- 若用户明确希望把审计记录随仓库提交共享，经用户同意后再移出 `info/exclude`；默认保持本地不污染 `git status`。

### 1.2 什么时候记 vs 什么时候不记
- **必须记录（高信号里程碑）**：
  - 确定或调整架构设计、科研技术路线、核心算法/模型方案；
  - 关键库/框架选型或新增重要外部依赖；
  - 新增或变更跨模块外部接口契约、数据格式、配置 Schema、张量维度约定；
  - 完成一个重要功能里程碑、核心重构或疑难 Bug 根因修复；
  - 做出有明显妥协的工程折中，或存在关键未验证假设。
- **禁止记录（防噪音膨胀）**：
  - 日常问答、概念解释、调研闲聊；
  - 注释修改、文案润色、格式调整、单行显然正确的 typo 修复。

### 1.3 轻量化写作规范（给 Codex 留抓手，不写流水账）
Codex 审查时能直接看仓库代码和 `git diff` / `git log`，因此 `.agy-audit/DECISIONS.md` 必须短小精悍：
1. **顶部《当前大路线快照（Current Macro Route）》**：随时原地覆盖更新，控制在 **30 行以内**，包含当前核心技术路线、不可破坏的外部契约/不变式、当前最大已知风险。让 Codex 30 秒掌握全局，避免只见树木不见森林。
2. **里程碑决策条目（`D-001`, `D-002`, ...）**：单条控制在 **15~25 行**，严禁贴大段代码、长日志或完整 diff；只写：
   - `Status`：`PENDING_CODEX_AUDIT` | `AUDITED_PASS` | `AUDITED_ACTION_REQUIRED` | `SUPERSEDED`
   - `Anchor`：日期 + Git 锚点（`base=<sha>` / `HEAD=<sha>` / `uncommitted`）+ 关键模块/文件路径指针
   - `Macro Decision & Why`：选了什么大方向及核心理由
   - `Rejected Alternatives`：排除了哪些替代方案及为什么（最能暴露大方向偏差）
   - `Key Contracts / Invariants`：核心接口/数据结构/边界约束
   - `Verification Ledger`：`VERIFIED` / `NOT RUN` / `ASSUMED or MOCKED`
   - `Weakest Links & Questions for Codex`：最脆弱的 1~3 个假设或最怕走偏的地方，直接向 Codex 抛问题
3. **条目控制**：当已审结（`AUDITED_PASS` / `SUPERSEDED`）条目超过 15 条时，可将旧条目折叠归档到 `.agy-audit/ARCHIVE.md`，保持主文件精炼。

---

## 2. AGY 反幻觉与红队自审流程（花 AGY 额度换质量）

由于 Codex 不实时介入，AGY 必须按风险分级把反幻觉与反乐观落地为固定动作：

### 2.1 写前核真清单（实现前）
1. **内部符号核真**：改代码前先读被调函数、类定义、配置与调用方，禁止靠上下文印象写参数名或导入路径。
2. **外部依赖核真**：用到第三方库 API、CLI 选项、框架版本行为、PyTorch/CUDA/ROS 等接口前，先在当前环境用最小命令核实（如 `--help`、`python3 -c "import inspect, ...; print(inspect.signature(...))"` 或 grep 仓内已有用法）；无法实测的环境（例如目标机器独有硬件）显式标为 `ASSUMED`。
3. **禁止假实现**：严禁用 `except Exception: pass`、硬编码默认值、弱化测试断言或空壳 `TODO` 制造“跑通”假象。

### 2.2 比例验证与 AGY 红队自审（实现后）
- **低风险显然正确**（可逆、无外部耦合的小改）：核查 `git diff` 即可，不写冗余一次性测试。
- **常规功能模块**：运行已有测试或 1 次核心路径真实执行，记录真实命令与结果。
- **高风险 / 核心路线 / 外部耦合 / 科研核心**（架构改动、数据管线、并发/状态机、安全/权限、算法公式与张量维度、硬件/模型部署）：
  1. 必须执行真实命令验证（编译/单测/类型检查/最小真实样本跑通）；
  2. **启动一次批判性红队自审**（模板见 [templates.md](./references/templates.md#3-agy-内部红队自审提示词高风险里程碑使用)）：
     - 若当前 AGY 环境支持独立只读 subagent（如 `research`），**优先派发一个全新只读 subagent**，只给它需求目标、`git diff` 与关键文件路径，要求它以“专门挑刺的怀疑论者”身份核查：**幻觉 API/参数、未触达分支、mock 假绿、静默异常吞噬、契约不一致、过度乐观声明**；
     - 若不支持 subagent，则在当前会话中切换为对抗视角，逐条按红队检查表基于 `git diff` 与真实命令输出自检，不允许用“我刚才写的时候确认过”代替重新核对。

### 2.3 反乐观汇报格式（交付给用户）
非极简改动交付时，必须包含精简的**风险与核验账本**（放在结论之后、细节之前）：
- **已完成与改动摘要**：客观陈述做了什么（禁用“完美/彻底/生产就绪”等无证据夸大词）。
- **核验账本**：
  - `VERIFIED`: `<实际命令>` → `<真实退出码与关键输出>`
  - `NOT RUN`: `<未跑项及原因>`
  - `ASSUMED / MOCKED`: `<依赖假设或 mock 项>`
- **薄弱点与风险（最可能翻车处）**：明确列出 1~2 个最没底的假设、边界条件或技术债。
- **审计抓手状态**：说明是否已更新 `.agy-audit/DECISIONS.md`（如新增 `D-003 [PENDING_CODEX_AUDIT]`）。

---

## 3. Codex 额度恢复后的双路径审计与闭环

**前置铁律**：仅当用户明确要求调用 Codex 时，AGY 才可执行路径 B；平时只维护抓手文件，0 Codex 调用。

### 路径 A：用户直接开交互式 `codex`（零脚本门槛）
用户随时可在项目目录下直接运行 `codex`，复制以下任意一句发给 Codex：
- **全面大方向 + 反幻觉审计（额度够用时）**：
  > 请阅读 `.agy-audit/DECISIONS.md` 中所有 `PENDING_CODEX_AUDIT` 条目，并结合仓库真实代码与 git 历史进行独立审计：1) 质疑大路线、架构选择与隐含前提是否走偏；2) 专查 Gemini 典型问题（幻觉 API/参数、静默异常吞噬、mock 假绿、未实际覆盖却宣称已验证、与外部契约漂移）；3) 只报有代码证据的真问题，按 [BLOCKING] / [NON-BLOCKING] 给出结论。
- **极省额度版：只审大方向（额度很紧时）**：
  > 请仅阅读 `.agy-audit/DECISIONS.md` 顶部的全局路线与 `PENDING_CODEX_AUDIT` 条目，抽查最关键的 2~3 个入口文件，重点判断大方向、核心抽象与外部契约有没有走偏或踩坑；不需要逐行审细节。

用户拿到 Codex 的审查意见后，直接贴给 AGY，由 AGY 修复问题并更新 `.agy-audit/DECISIONS.md` 状态。

### 路径 B：用户明确口令后，由 AGY 通过桥接命令按需触发
v3 保留全部沙箱桥接命令（`codex-review`、`codex-ask`、`codex-worker`、`codex-job`），并在 `~/.codex/agy-{review,ask}.config.toml` 中预置了 v3 专用异步审计指令：
- **大方向 + 代码真实性完整审计（推荐，全新只读会话，强制 `VERDICT: PASS|BLOCK`）**：
  ```bash
  codex-review <项目目录> [--base <上次审结SHA> | --uncommitted] --task-file <提示词文件>
  ```
- **极省额度：只审大路线与决策前提（只读顾问，默认不强求逐行审 diff）**：
  ```bash
  codex-ask <项目目录> --effort medium --task-file <提示词文件>
  ```
- 提示词模板见 [references/templates.md](./references/templates.md#5-桥接命令按需审计模板仅用户明确指令后使用)。
- 若桥接命令返回 `failed`/`timeout`/`incomplete`（例如缺少独立 `VERDICT` 行或额度再次耗尽），**绝不当成通过**，保持条目为 `PENDING_CODEX_AUDIT` 并如实汇报 `stderr.log` / `last_message.md`。

### 3.3 审计后状态闭环（回写 `.agy-audit/DECISIONS.md`）
无论通过路径 A 还是路径 B 拿到 Codex 审查结论后，AGY 必须回写对应条目：
- 无阻塞项（`VERDICT: PASS`）→ 状态改为 `AUDITED_PASS`，补一行 `Codex Audit Note: <日期> PASS — <一句话要点或采纳的非阻塞建议>`；
- 有阻塞项或方向纠偏（`VERDICT: BLOCK` / 重大异议）→ 状态改为 `AUDITED_ACTION_REQUIRED`，记录阻塞点与修复计划；修复并重新验证后，记录新锚点并按需等待下一轮确认。
