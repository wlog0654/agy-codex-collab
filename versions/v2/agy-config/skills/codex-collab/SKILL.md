---
name: codex-collab
description: >-
  AGY-Codex v2.0 dual-core collaboration runbook for invoking codex-ask (read-only Staff Engineer
  co-architect with safe --resume), codex-worker (autonomous workspace-write engineer with --resume),
  codex-review (fresh risk-driven independent reviewer), and codex-job (background job control).
  Activate whenever delegating engineering milestones, running bilateral co-design, managing parallel
  Git worktrees, or performing independent code review (including reviewing Gemini's own high-risk edits).
  Do NOT activate for routine Q&A, concept explanations, or low-risk local edits handled directly by Gemini.
---

# AGY–Codex v2.0 多模型协作手册

本 Skill 定义 AGY（Gemini，主交互与交付负责人）与本机原生 Codex CLI（默认 `gpt-6.3-astra`，Staff Engineer 与共同决策者）的协作接口、双边协商、授权分级、控额纪律与验收流程。提示词模板见 [templates.md](./references/templates.md)。

## 1. 全局命令接口（先查 `--help` 确认参数）

所有命令封装本机原生 `codex exec`，强制剥离 `OPENAI_API_KEY` / `OPENAI_BASE_URL` 走 ChatGPT 官方订阅认证，并显式覆盖交互式默认沙箱：

### 1.1 `codex-ask`（只读 Staff Engineer 共同决策顾问）
- 沙箱：真实 OS 级 `read-only`（profile `agy-ask`，默认 `gpt-6.3-astra`、`--effort high`）。
- 支持安全 `--resume <session_id>` 用于分歧收敛协商：桥接脚本自动校验会话归属 `ask`、同工作目录、原子会话锁防并发，并显式重传 `read-only` 沙箱与 `developer_instructions`（不设死板轮次硬封死）。
- 用法：
  ```bash
  codex-ask <项目目录> [--task-id T1] "首轮独立分析任务"
  codex-ask --resume <session_id> <项目目录> --effort medium "聚焦分歧的增量协商"
  codex-ask <项目目录> --bg "后台并行独立分析"
  ```

### 1.2 `codex-worker`（工作区可写自主工程专家）
- 沙箱：真实 OS 级 `workspace-write`（profile `agy-worker`，默认 `gpt-6.3-astra`、`--effort medium`）。
- 用法：
  ```bash
  codex-worker <工作目录或Worktree> [--task-id T1] "三层约束规格（硬约束/设计建议/自主空间）"
  codex-worker --resume <session_id> <工作目录> "追加修正 / 解除 BLOCK"
  ```
- 约束：禁止擅自 `git commit`/`push`/部署或破坏性命令；非 Git 目录默认拒绝（确需执行显式加 `--skip-git-repo-check`）。

### 1.3 `codex-review`（全新独立风险审查者）
- 沙箱：真实 OS 级 `read-only`（profile `agy-review`，默认 `gpt-6.3-astra`、`--effort high`），**永久禁止 `--resume`**。
- **同时覆盖 Worker 改动与 Gemini 自己写的关键改动（`A + D`）**。
- 严格校验独立结论行 `VERDICT: PASS` 或 `VERDICT: BLOCK`（忽略代码块内的示例）；缺失或冲突会判定为 `incomplete`（退出码 2），绝不误放行。
- 用法：
  ```bash
  codex-review <项目目录> --uncommitted [--task-id T1] "原始需求、硬约束与验收标准"
  codex-review <项目目录> --base main "审查范围与验收标准"
  codex-review <项目目录> --commit <SHA> "审查范围与验收标准"
  ```

### 1.4 `codex-job`（后台任务与成本可观测）
- 日志落盘于 `~/.local/state/agy-codex/jobs/<job_id>/`，真实 CLI 用量与关联字段（`task_id`、`parent_job_id`、`round`、`prompt_chars`、`result_chars`、`command_count`、`usage`）记录在 `~/.local/state/agy-codex/usage.jsonl`。
- 用法：`codex-job list | status <id> | wait <id> | output <id> [--full|--tail N|--events|--stderr] | cancel <id> | clean --days 14`。

## 2. 正交模式组合（执行 × 决策 × 验收）

`A/B` 是执行方式，`C` 是决策阶段，`D` 是验收阶段，按风险与收益自由组合：

| 任务特征 | 推荐组合 | 核心动作 |
| :--- | :--- | :--- |
| 问答、解释、文案、低风险小改 | **A** | Gemini 直接完成，0 Codex 调用 |
| Gemini 自己完成的关键接口/高风险小改 | **A + D** | Gemini 实现并初测 → 全新 `codex-review` 独立把关 |
| 契约清晰的功能模块、算法/DL/CV/机器人实现、重构、调试 | **B**（或 **B + D**） | Gemini 给出目标、硬约束、设计建议与验收 → `codex-worker` 自主设计与测试 → Gemini 查 diff 复测 |
| 重大架构、科研路线、关键选型、疑难 Bug | **C**（后续按需接 **B + D**） | 首轮独立防锚定 → 实质分歧时 `codex-ask --resume` 增量收敛 → 重大取舍交用户拍板 |

**外部接口契约双签**：新增或实质性变更跨职责外部契约时，Gemini 主导易用性与目标对齐，GPT 主导不变式、边界条件与工程可靠性，双方共同确认；既有契约内的常规实现沿用各自自主权。

## 3. 模式 C 双边协商与三级异议权

1. **首轮独立（防锚定）**：后台启动 `codex-ask`（仅给用户原话、已核实事实、客观约束与代码位置，不给 Gemini 草稿），同时 Gemini 独立形成方案 A。双方均给出精简决策记录，**必须包含“什么证据会改变我的判断”**。
2. **增量收敛（仅实质分歧触发）**：
   - 首轮方向一致且关键事实核实无误 → 直接收口，省掉续轮。
   - 存在显著路线分歧、事实冲突、未解 `BLOCK` 或新整合方案 → 用 `codex-ask --resume <session_id> --effort medium` 发送精简差异（目标 ≤ 1,500 字）收敛。
3. **双向对称三级异议权**：
   - **`BLOCK`**：可复现错误、契约冲突、数据损坏/安全风险、违反硬约束（须附证据、触发条件与解除条件）→ 暂停受影响部分；对方给出硬反证可解除。
   - **`RESERVATION`**：会改变结论的关键不确定性 → 给出最低成本验证法，核实后再定。
   - **`ADVISORY`**：风格、次要重构等非阻塞建议 → 负责方自主取舍，不开启额外往返。

## 4. 模式 B 三层授权与 Worker 防膨胀硬习惯

向 `codex-worker` 委派时将规格明确分为三层（见 [templates.md](./references/templates.md)）：
1. **硬约束**（公共接口、数据格式、兼容性、性能/显存下限、允许修改范围）→ 必须严格遵守。
2. **设计建议**（推荐算法、类结构、实现路径）→ Worker 可基于代码证据优化，汇报中说明理由。
3. **自主设计空间**（内部数据结构、局部模块化、错误处理、测试组织）→ Worker 自主决定并验证。

**控额头号杠杆（Worker 防膨胀）**：
- **单里程碑粒度**：单次委派只承担一个可独立验收的里程碑，避免超大任务导致超时与上下文滚雪球；若发现需跨越既定架构边界，先交付已完成部分并提出扩展建议。
- **工具输出限量**：先定位符号、路径与关键行再局部读取；构建与测试优先保留摘要与首个有效错误；禁止无目的全仓扫描、重复读未变大文件或把整段原始日志灌入上下文。
- **Gemini 不重复劳动**：模式 B 下 Gemini 不预先写完整内部实现草稿，只定义清晰的目标、硬约束、关键路径指针与验收命令。

## 5. 进展驱动的动态收敛与控额纪律

**核心原则：脚本守边界，主控管收敛，任务进展决定轮次。**
- **取消死板轮次封死**：Ask/Worker/Review 均不按固定数字机械截断。只要新一轮带来了新代码/实验证据、缩小了分歧或消除了具体阻塞，即可继续推进。
- **无增量立即止损反思**：一旦出现**重复论点无新证据、同一类失败反复发生、或连续往返未缩小分歧**，禁止机械继续加轮——立即暂停检查任务拆分是否过大、前提是否缺失或需要补做最小实验，必要时整理证据并列双方观点交用户拍板。
- **成本可见**：同一复杂任务建议透传 `--task-id <short_id>` 关联 Ask/Worker/Review 记录，便于回顾单任务累计耗时与 token 消耗。
- **推理等级**：Ask 默认 `high`、Ask 续轮收敛用 `medium`、Worker 默认 `medium`、Review 默认 `high`；`xhigh` 仅专项显式启用，默认禁止自动选 `max`。

## 6. 后台执行、Worktree 与工程/科研验收

- **后台执行**：优先使用 AGY 原生异步 `run_command`（`WaitMsBeforeAsync=500`，自动唤醒，禁止轮询）；跨会话或需取消时用 `--bg` + `codex-job`。
- **并发与 Worktree**：多 Worker 并行修改代码必须使用独立 Git Worktree（`git worktree add` 或 `--worktree`），单 Worker 简单任务不强制；有文件冲突或上下游依赖必须串行；禁止覆盖用户未提交改动、禁止 `git reset --hard` 或未经授权的 `git commit`/`push`。
- **比例验证与反过度防御（按风险分级）**：
  - *低风险显然正确*（可逆、无外部环境耦合、对强模型显而易见的逻辑）：核查 `git diff` 即可，禁止额外写一次性冒烟脚本、冗余读回校验或拉起 `codex-review`。
  - *常规功能模块*：跑已有测试或 1 次核心路径实测即可收口，不堆砌极端边界防御。
  - *核心基建 / 高风险 / 外部耦合 / 科研核心*（并发锁、权限安全、不可逆数据、CUDA/显存、机器人硬件、真实数据管线、论文实验指标）：严格实测并按需 `codex-review`；审查仅对**实际使用场景下现实可触发且后果严重**的问题判 `BLOCK`，禁止为刻意构造的极端输入或微秒级理论假设阻塞交付。
- **主控验收**：对需验证项亲自核查 `git diff`、构建与测试输出、接口一致性、运行结果与性能/显存指标；科研任务额外核对论文公式一致性、张量维度、随机种子复现性与真实指标。同类错误重复出现时按优先级治理：① 测试/类型检查/静态分析拦截 → ② 改进接口结构 → ③ 最小文字规则。
- **异常判定**：绝不把 `failed`/`timeout`/`cancelled`/`incomplete`（含审查缺失/冲突 `VERDICT`）当成成功；先看 `last_message.md` 与 `stderr.log` 再决定恢复、拆任务或上报。
