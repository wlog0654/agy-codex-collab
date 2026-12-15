# AGY–Codex v3.0 抓手记录、红队自审与按需审计模板

本文件提供 v3.0 所需的全部标准模板：
1. `.agy-audit/DECISIONS.md` 初始化骨架
2. 单条里程碑决策抓手模板（`D-xxx`）
3. AGY 内部红队自审提示词（高风险里程碑使用）
4. 交互式 `codex` 一句话审计提示词（用户手动开 `codex` 时复制使用）
5. 桥接命令按需审计模板（仅用户明确授权时由 AGY 使用）

---

## 1. `.agy-audit/DECISIONS.md` 初始化骨架

首次在项目创建 `<project_root>/.agy-audit/DECISIONS.md` 时使用（记得同步把 `.agy-audit/` 写入 `.git/info/exclude`）：

```markdown
# Async Codex Audit Log (AGY-Codex v3.0)

> **给 Codex 的审计指南**：
> 1. 本文件仅记录 AGY（Gemini）单核推进期间的大方向、核心决策、已验证/未验证账本与薄弱点，**不替代真实代码**。
> 2. 审计时请优先查看所有 `Status: PENDING_CODEX_AUDIT` 条目，并对照真实代码与 `git diff` / `git log` 核实，**不要轻信任何乐观表述**。
> 3. 重点关注两件事：① 大路线/架构/假设是否走偏；② Gemini 典型隐患（幻觉 API/参数、静默异常吞噬、mock 假绿、契约漂移、未覆盖边界）。

## Current Macro Route（当前大路线快照，保持 ≤ 30 行）
- **Last Updated**: YYYY-MM-DD (HEAD: `<sha or uncommitted>`)
- **Project Goal**: <一句话说明当前项目/阶段核心目标>
- **Chosen Route**: <当前采用的核心架构 / 算法 / 技术栈路线>
- **Core Contracts & Invariants**:
  - <外部接口 / 数据格式 / 关键不变式 1>
  - <外部接口 / 数据格式 / 关键不变式 2>
- **Top Open Risks / Unverified Assumptions**:
  - <当前最可能让大方向翻车的风险或未验证前提>

---

## Decision & Milestone Entries
```

---

## 2. 单条里程碑决策抓手模板（控制在 15~25 行，不贴代码）

```markdown
### D-001: <简短标题：拍板了什么大方向或完成了什么核心里程碑>
- **Status**: `PENDING_CODEX_AUDIT`
- **Anchor**: YYYY-MM-DD | Git: `base=<sha>` -> `HEAD=<sha>` (或 `uncommitted`) | Key Files: `<path1>`, `<path2>`
- **Macro Decision & Why**: <选了什么路线/设计，为什么这么选（1~3 句）>
- **Rejected Alternatives**: <放弃了方案 B/C 及具体原因；方便 Codex 判断是否排除了更优解>
- **Key Contracts / Invariants**: <新增或修改的公共接口、Schema、张量维度、兼容性或性能约束；无则写“无外部契约变更”>
- **Verification Ledger**:
  - `VERIFIED`: `<真实运行命令>` → `<真实退出码与关键结果>`
  - `NOT RUN`: `<未运行的测试/场景及原因>`
  - `ASSUMED / MOCKED`: `<未端到端实测的假设、mock 或目标环境依赖>`
- **Weakest Links & Questions for Codex**:
  1. <最担心的方向性隐患或薄弱假设，以及什么前提不成立会导致返工>
  2. <希望 Codex 重点质疑的具体问题或高风险模块指针>
- **Codex Audit Note**: _(待 Codex 审查后填写)_
```

---

## 3. AGY 内部红队自审提示词（高风险里程碑使用）

当 AGY 完成高风险改动且环境支持只读 subagent（如 `research`）时，用下述模板派发独立只读复核；不支持 subagent 时按同清单逐项核查：

```markdown
你现在扮演一名严格、持怀疑态度的红队代码审计员（只读，不修改任何文件）。
不要相信原作者（Gemini）的“已完成”宣称，直接基于 `git diff`、真实源文件与已执行命令结果挑错。

## 目标与硬约束
- 原始需求：<简述>
- 关键文件/变更范围：<路径列表>

## 请专门追查以下 6 类 Gemini 高发问题
1. **幻觉 API / 参数 / 路径**：是否存在凭记忆编造的方法名、CLI 参数、配置键、导入路径或错误签名？
2. **伪实现与异常吞噬**：是否存在静默 `except: pass`、硬编码兜底返回值、空壳 `TODO` 冒充完成、或被削弱的测试断言？
3. **契约与数据结构漂移**：实际代码与调用方、配置 Schema、张量维度或外部接口是否一致？
4. **验证真伪**：宣称“已验证”的路径是否真的被命令执行过，还是只测了 mock/死分支？
5. **边界与状态缺陷**：真实使用场景下可触发的空值、并发、资源泄漏、路径/编码或数值精度问题。
6. **大方向隐患**：当前实现是否引入了不必要复杂度，或建立在未经验证的脆弱前提上？

## 输出要求（简洁、证据驱动）
- 每条发现给出 `[HIGH/MEDIUM]`、`file:line`、触发条件与实证；
- 列出“仍未验证但风险最高”的项；
- 禁止说客套话；若确实未发现实质问题，简短说明核查过的范围即可。
```

---

## 4. 交互式 `codex` 一句话审计提示词（用户手动复制）

### 4.1 标准全面审计（查大方向 + 反幻觉/反乐观）
```text
请先阅读 .agy-audit/DECISIONS.md（重点看顶部 Current Macro Route 和所有 PENDING_CODEX_AUDIT 条目），再结合仓库真实代码和 git 历史做独立审计：
1. 评估当前大路线、架构选择与被排除的备选方案，指出任何走偏、过度设计或脆弱前提；
2. 专门排查 Gemini 写代码与汇报的典型问题：幻觉 API/参数、静默异常吞噬、mock 假绿、宣称 VERIFIED 但实际未覆盖的代码路径、契约不一致；
3. 只报告有代码证据的真实问题，按 [BLOCKING] 与 [NON-BLOCKING] 分类，给出 file:line、影响和具体修改建议。
```

### 4.2 极省额度版：只审大方向（Codex 额度很少时）
```text
我现在 Codex 额度紧张，请你先只做高杠杆的大方向体检：阅读 .agy-audit/DECISIONS.md 顶部的全局路线和 PENDING_CODEX_AUDIT 条目，只抽查最关键的 2~3 个入口/契约文件，告诉我：1) 整体技术路线有没有明显走偏或架构债；2) 哪 1~2 个假设最容易翻车；3) 哪些模块最值得以后重点深审。不需要逐行审实现细节。
```

---

## 5. 桥接命令按需审计模板（仅用户明确指令后使用）

传参优先使用 `--task-file` 或 heredoc + `-`，避免 Shell 转义。

### 5.1 `codex-review`（完整异步审计：大方向 + 代码真实性）
```markdown
## 异步审计范围
- 抓手文件：`.agy-audit/DECISIONS.md`
- 待审条目：<如 D-001, D-002（全部 PENDING_CODEX_AUDIT）>
- 建议对照范围：<配合 --base <sha> 或 --uncommitted，以及关键入口文件指针>

## 审计重点
1. **大方向纠偏**：结合 `Current Macro Route`、被拒绝方案和真实代码结构，判断当前路线、抽象边界和外部契约是否存在方向性错误。
2. **反幻觉与真实性核查**：对照条目中的 `Verification Ledger` 与真实代码，专查幻觉 API/参数、静默异常吞噬、伪实现、mock 假绿、契约漂移及未覆盖的关键缺陷。
3. **回应条目中向 Codex 提出的具体问题**（`Weakest Links & Questions for Codex`）。

## 输出要求
按“大方向评估 / 问题清单（[BLOCKING] 与 [NON-BLOCKING]，含 file:line、触发条件、影响与解除条件）/ 对抓手问题的直接回答”汇报；最后独立一行（勿放在代码块内）输出 `VERDICT: PASS` 或 `VERDICT: BLOCK`。
```

### 5.2 `codex-ask`（低额度大方向体检，不逐行审 diff）
```markdown
## 低额度大方向审计任务
请只读查看 `.agy-audit/DECISIONS.md`（顶部全局路线 + 所有 `PENDING_CODEX_AUDIT` 条目），并仅抽查最关键的 2~4 个核心契约/入口文件（控制读取量，不做全仓扫描）。

## 请简洁回答（目标 ≤ 1,200 字）
1. **路线判定**：当前大方向是否合理（`ON_TRACK` / `NEEDS_ADJUSTMENT` / `WRONG_DIRECTION`）及核心依据；
2. **最危险的 1~3 个隐含前提或架构债**（标注 `BLOCK` / `RESERVATION` / `ADVISORY`）；
3. **被拒绝的备选方案里是否有更优解**；
4. **后续最值得投入时间深审或优先补实测的模块**。
```
