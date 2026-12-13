---
name: codex-collab
description: >-
  AGY-Codex multi-model collaboration runbook for invoking codex-ask (read-only advisor),
  codex-worker (workspace-write executor with session resume), codex-review (fresh independent
  code reviewer), and codex-job (background job control). Activate whenever delegating engineering
  work, running dual independent reasoning, managing parallel Git worktrees, or performing
  independent code review with Codex. Do NOT activate for routine Q&A, concept explanations, or
  small low-risk edits that Gemini handles directly.
---

# AGY–Codex 多模型协作手册

本 Skill 定义 AGY（主控）调度本机原生 Codex CLI（执行专家）的完整接口规范、工作流、权限隔离、后台管理、会话恢复、并行隔离与验收标准。提示词模板见 [templates.md](./references/templates.md)。

## 1. 全局命令接口（先查 `--help` 确认参数）

所有命令均封装本机原生 `codex exec`，强制剥离 `OPENAI_API_KEY` / `OPENAI_BASE_URL` 以使用 ChatGPT 官方订阅认证，并覆盖用户的交互式默认沙箱配置：

### 1.1 `codex-ask`（只读独立技术顾问）
- 沙箱：真实 OS 级 `read-only`（profile `agy-ask`），禁止修改任何文件；默认推理等级 `high`。
- 用法：
  ```bash
  codex-ask <项目目录> "任务描述"
  codex-ask <项目目录> --effort high --task-file /path/to/prompt.md
  codex-ask <项目目录> --bg "后台独立分析任务"
  ```

### 1.2 `codex-worker`（工作区可写工程执行者）
- 沙箱：真实 OS 级 `workspace-write`（profile `agy-worker`），仅限目标目录（及 `--add-dir`）；默认推理等级 `medium`。
- 新任务：
  ```bash
  codex-worker <工作目录或Worktree> "完整任务规格"
  codex-worker <工作目录> --effort high --model gpt-6.2-astra --task-file /path/to/spec.md
  ```
- 追加/修复任务（优先恢复原会话，保留工程上下文）：
  ```bash
  codex-worker --resume <session_id> <工作目录> "具体修改要求与验收点"
  ```
- 约束：禁止修改既定核心架构或无关文件；禁止提交/推送/部署/破坏性操作；非 Git 目录默认拒绝（确需执行显式加 `--skip-git-repo-check`）。

### 1.3 `codex-review`（全新独立代码审查者）
- 沙箱：真实 OS 级 `read-only`（profile `agy-review`），**永远开启全新会话**，不继承 Worker 过程与自我评价；默认推理等级 `high`。
- 用法：
  ```bash
  codex-review <项目目录> --uncommitted "原始需求、约束与验收标准"
  codex-review <项目目录> --base main "审查范围与验收标准"
  codex-review <项目目录> --commit <SHA> "审查范围与验收标准"
  ```
- 输出包含 `review_verdict: PASS | BLOCK`，问题严格分为两类：
  1. `[BLOCKING]` 阻塞交付的问题（有明确证据的功能错误、数据损坏、安全问题、契约破坏、关键性能不达标）——必须修复。
  2. `[NON-BLOCKING]` 非阻塞建议（风格、次要重构、低收益优化）——不阻塞验收。

### 1.4 `codex-job`（后台任务与日志管理）
- 每次调用均在 `~/.local/state/agy-codex/jobs/<job_id>/` 落盘 `meta.json`、`prompt.txt`、`events.jsonl`、`stderr.log`、`last_message.md`，并在 `~/.local/state/agy-codex/usage.jsonl` 记录真实 CLI 用量（无则记 `null`，绝不编造）。
- 常用命令：
  ```bash
  codex-job list [--limit 20]
  codex-job status <job_id> [--json]
  codex-job wait <job_id> [--timeout 300]
  codex-job output <job_id> [--full | --tail 80 | --events | --stderr]
  codex-job cancel <job_id>
  codex-job clean --days 14
  ```

## 2. 自适应决策树

| 任务特征 | 选定模式 | 动作要点 |
| :--- | :--- | :--- |
| 问答、概念解释、几十行低风险小改、快速排查 | **模式 A：直接处理** | Gemini 直接完成，不调用 Codex |
| 接口清晰的功能模块、算法/DL/CV/机器人实现、重构、调试、CUDA/TensorRT 优化 | **模式 B：主控与执行** | Gemini 定方案与验收标准 → `codex-worker` 实现并测试 → Gemini 查 diff 复测 → 有问题 `--resume` 修正 |
| 重大架构、科研技术路线、关键选型、难定位 Bug、高风险决策 | **模式 C：双模型独立推理** | 后台起 `codex-ask`（仅给原需求+客观背景+代码位置，不给 Gemini 草稿）同时 Gemini 独立出方案 A → 完成后以证据交叉验证整合 → 重大路线交用户拍板 |
| 重大变更、核心算法、关键接口、高风险修改 | **模式 D：独立审查** | Worker 完成 + Gemini 初检后 → 新会话 `codex-review` → Gemini 核实阻塞项 → `--resume` 原 Worker 修复 → 复测复审（最多 2 轮） |

## 3. 后台执行与异步协作

1. **优先使用 AGY 原生后台任务**：通过 `run_command(..., WaitMsBeforeAsync=500, NotificationTimeoutSeconds=300)` 启动 `codex-ask` / `codex-worker` / `codex-review`。期间 Gemini 可继续独立思考（模式 C）或处理其他无冲突工作，系统会在完成时自动唤醒，禁止循环轮询。
2. **需要跨会话恢复或主动取消时使用 `--bg`**：调用 `codex-* --bg ...` 获取 `job_id`，随后用 `codex-job status/wait/output/cancel` 管理。
3. **长日志隔离**：默认只看标准输出摘要与 `last_message.md`；仅在排错时读取 `codex-job output <job_id> --stderr` 或 `--events --tail 50`，不把整份原始 JSONL 塞进主控上下文。

## 4. 会话恢复、上下文与项目状态持久化

- 同一任务的连续修改/修 Bug/修 Review 阻塞项：**优先 `codex-worker --resume <session_id>`**，避免重复启动新 Worker 重复扫描仓库。
- 独立方案（`codex-ask`）与独立审查（`codex-review`）：**始终新建会话**，防止认知锚定。
- 复杂或多阶段项目：将已确认的技术方案、模块接口、验收标准、当前 `session_id` 与进度落盘到项目文档（如 `docs/design.md` 或 `.agents/state.md`，视项目规范而定），确保主控上下文压缩或重启后可恢复；简单任务不要额外创建文档。

## 5. 并行执行与 Git Worktree 隔离

- **可并行**：`codex-ask` 与主控独立思考并行；无文件冲突、无模块依赖的多个 `codex-worker` 并行。
- **必须串行**：存在共享文件修改或上下游接口依赖的任务。
- **多 Worker 隔离**：并行修改代码时必须使用独立 Git Worktree：
  ```bash
  git worktree add ../wt-task-a -b feat/task-a
  codex-worker ../wt-task-a "..."
  ```
  或使用 `codex-worker --worktree <repo> "..."`。单个 Worker 的简单任务不强制建 Worktree。
- **Git 安全红线**：合并前由主控检查 `git status` / `git diff` 并处理冲突；禁止覆盖用户未提交的修改；禁止 `git reset --hard`、强制推送或未经授权的 `git commit` / `git push`。

## 6. 额度与推理等级策略

| 场景 | 推荐 `--effort` | 说明 |
| :--- | :--- | :--- |
| 常规模块实现、单元测试、重构 | `medium`（Worker 默认） | 性价比最高，避免过度思考浪费额度 |
| 独立技术方案、复杂算法/CV/DL 实现、疑难 Bug、独立代码审查 | `high`（Ask/Review 默认） | 兼顾深度与效率 |
| 高风险核心架构、并发/内存安全、CUDA/TensorRT 底层调优、关键安全审查 | `xhigh`（按需显式指定） | 仅在确有必要时启用 |

- **粒度控制**：按相对完整的模块委派，不要把几十个细碎改动拆成几十次 `codex-worker` 调用。
- **避免重复扫描**：主控已定位的文件路径、符号和约束直接写入任务提示词，减少 Codex 无效全仓扫描；但独立推理（模式 C）只给客观代码位置与事实，不给主控结论。
- **模型选择**：默认继承 `~/.codex/config.toml`（当前为 `gpt-6.2-sol`）；重型复杂算法实现可按需加 `-m gpt-6.2-astra`。

## 7. 工程与科研验收清单

主控验收必须亲自核实，禁止只凭 Worker 口头回报宣布完成：
1. **通用工程**：实际 `git diff`、构建/编译结果、单元与集成测试输出、接口与配置一致性、实际运行结果、性能与资源占用、原始验收标准逐条核对。
2. **AI 科研 / CV / DL / 机器人**：与论文公式/算法及实验目标一致；输入输出张量 shape、坐标系与数据预处理无误；随机种子与实验配置可复现；训练/推理结果真实非 mock；精度、延迟、吞吐、显存/内存满足约束。
3. **防复发原则**：同一类问题重复出现时，按优先级治理：① 自动化测试/类型检查/断言/静态分析拦截 → ② 改进接口或目录结构使错误用法写不出来 → ③ 前两者不可行时才补最小文字规则。

## 8. 异常状态判定与恢复

调用结束时必须检查输出中的 `status` 字段，**绝不把部分输出误判为成功**：
- `succeeded`：退出码 0、收到 `turn.completed` 且有最终回复 → 进入主控验收。
- `failed`：非 0 退出码或 `turn.failed`/错误事件 → 查看 `stderr.log` / `events.jsonl` 定位根因（认证、参数、沙箱限制或任务报错）。
- `timeout`：超出 `--timeout` 被终止 → 判断任务粒度是否过大；拆分任务或适当调大 `--timeout`，必要时先查 `git diff` 确认工作区状态再决定是否 `--resume`。
- `cancelled`：被手动取消 → 检查工作区未完成改动并清理或决定下一步。
- `incomplete`：退出码 0 但缺少正常完成事件或无有效输出 → 视为未完成，禁止当成成功交付，先检查日志再重试或恢复。
