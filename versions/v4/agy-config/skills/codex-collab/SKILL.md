---
name: codex-collab
description: >-
  AGY-Codex v4.0 minimalist runbook. AGY handles all implementation; Codex is strictly read-only
  for planning (codex-ask) and coarse-grained milestone review (codex-review), NEVER invoked
  automatically. Activate when recording a PLAN/REVIEW item in .agy-codex/NOTES.md or when the
  user explicitly authorizes running codex-ask or codex-review.
  Do NOT activate for routine Q&A, coding, or small edits.
---

# AGY–Codex v4.0 操作手册（大道至简）

v4.0 只保留 AGY 与 Codex 之间最轻的只读联系：**Codex 不写代码、不自动调用，仅在用户允许时参与重要方案（`codex-ask`）和整阶段粗粒度审查（`codex-review`）**。模板见 [references/templates.md](./references/templates.md)。

## 1. 什么该提、什么别提（粗粒度红线）

- **提 `PLAN`（定方案）**：重大架构设计、科研技术路线、核心数据/接口契约、关键技术选型、难逆转取舍。
- **提 `REVIEW`（阶段审查）**：**仅在完整大任务 / 核心阶段全部实现并自测完毕后**，或完成高风险核心改动后提一次。
- **严禁提及与记录**：日常问答、单函数/局部实现、小 Bug 修复、文案/样式/格式调整、中间子步骤——直接正常往下做，不要频频提 Review 烦用户。

## 2. 极简记录：`.agy-codex/NOTES.md`

- 仅当触发上述 `PLAN` 或 `REVIEW` 节点时，记录到 `<project_root>/.agy-codex/NOTES.md`（每条 3~5 行，只写目标、范围/文件指针与待问要点，不贴代码和长日志）。
- 首次在 Git 仓库创建 `.agy-codex/` 时，幂等写入 `.git/info/exclude`（不改团队共享的 `.gitignore`）：
  ```bash
  (cd "<project_root>" && if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    EXCLUDE_FILE="$(git rev-parse --git-path info/exclude)"
    mkdir -p "$(dirname "$EXCLUDE_FILE")"
    grep -qxF '.agy-codex/' "$EXCLUDE_FILE" 2>/dev/null || printf '\n# AGY-Codex v4 local notes\n.agy-codex/\n' >> "$EXCLUDE_FILE"
  fi)
  ```
- 记录后在回复里用一句话顺带告知用户（如：“这项架构方案 / 本阶段整体实现已记到 `.agy-codex/NOTES.md`，需要让 Codex 看时告诉我一声”）。**用户没发话就正常继续推进，不要停住等确认。**

## 3. 用户明确允许后：调用 Codex（只读）

**铁律**：必须等用户在当前对话中明确允许后再执行；仅使用封装命令，禁止裸调 `codex exec`。

### 3.1 定方案：`codex-ask`（只读沙箱，支持 `--resume`）
```bash
codex-ask <项目目录> "背景、约束、关键文件路径与待决策问题（不传 Gemini 倾向草稿以防锚定）"
# 仅在双方意见有实质分歧且用户认可继续对齐时：
codex-ask --resume <session_id> <项目目录> --effort medium "聚焦分歧的精简追问"
```

### 3.2 整阶段审查：`codex-review`（全新只读会话，禁止 `--resume`）
```bash
codex-review <项目目录> --uncommitted "本阶段目标、硬约束与重点审查范围"
codex-review <项目目录> --base <branch_or_sha> "本阶段目标、硬约束与重点审查范围"
```

### 3.3 后台查看：`codex-job`
```bash
codex-job list | status <job_id> | wait <job_id> | output <job_id> | cancel <job_id>
```

## 4. 收到 Codex 意见后的闭环

1. 核实 Codex 提出的关键依据与代码位置，简明汇报给用户（一致点、分歧点与建议）。
2. 如需改代码，由 **AGY 自己完成修改与必要验证**（不派 Codex 改文件）。
3. 将 `.agy-codex/NOTES.md` 中对应条目从 `[PENDING]` 改为 `[DONE]` 并附一句结论日期即可。
4. 若命令返回 `failed` / `timeout` / `incomplete`（含审查缺少 `VERDICT`），如实汇报，保持 `[PENDING]`。
