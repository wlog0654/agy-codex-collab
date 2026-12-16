# AGENTS.md

Instructions for AI coding agents reading, installing, or modifying `agy-codex-collab`.
For a compact index of capabilities, CLI flags, exit codes, and file paths, see `llms.txt`.

## 1. Repository Purpose & Structure
- This repository packages a native AGY (Gemini) ↔ Codex CLI (GPT) collaboration bridge with four coexisting collaboration paradigms:
  - `versions/v4/`: Minimalist paradigm (v4.0, default). AGY does all implementation; Codex is strictly read-only for planning (`codex-ask`) and coarse-grained milestone review (`codex-review`) ONLY after explicit user permission. Omits `codex-worker` and `agy-worker.config.toml`. Uses minimal `<project>/.agy-codex/NOTES.md` (auto-excluded via `.git/info/exclude`).
  - `versions/v3/`: AGY-Solo + Async Codex Audit paradigm (v3.0, scarce Codex quota; 0 automatic Codex calls, red-team self-audit, `.agy-audit/DECISIONS.md`).
  - `versions/v2/`: Dual-Core Partner paradigm (v2.0, `gpt-6.3-astra` Staff Engineer).
  - `versions/v1/`: Master-Worker paradigm (v1.0, older/execution-oriented Codex models).
  - `scripts/`: Shared stdlib-only Python engine (`codex_bridge.py`, Python >= 3.11) and thin wrappers (`codex-ask`, `codex-worker`, `codex-review`, `codex-job`). All versions share `scripts/`; `v4` intentionally does not install `codex-worker`.

## 2. Installing or Testing on Behalf of a User
- Non-interactive install:
  - `bash install.sh` (installs `v4.0` by default)
  - `bash install.sh --version v1` | `v2` | `v3` | `v4`
- Always verify after install with zero-quota check: `bash verify.sh` (only pass `--live` when verifying real Codex API connectivity).
- To test `install.sh` safely without modifying the user's real `$HOME`, run with an isolated temp `HOME`:
  ```bash
  TMP_HOME=$(mktemp -d)
  HOME="$TMP_HOME" PATH="$TMP_HOME/.local/bin:$PATH" bash install.sh --version v4
  ```

## 3. Hard Safety Invariants (Must Not Be Weakened)
1. **No sandbox bypass**: Never expose `--dangerously-bypass-approvals-and-sandbox` or `danger-full-access` in `codex_bridge.py` or profiles. `ask` and `review` MUST stay `read-only`; `worker` (v1~v3) MUST stay `workspace-write`; `v4` MUST NOT install `codex-worker` or `agy-worker.config.toml`.
2. **Native subscription auth**: Keep `STRIP_ENV_KEYS` in `codex_bridge.py` stripping API key / base URL env vars before spawning `codex`.
3. **Strict resume integrity**:
   - `codex-review` MUST NEVER allow `--resume`.
   - `codex-ask --resume` and `codex-worker --resume` MUST validate canonical UUID (`UUID_RE`), acquire session `flock` BEFORE reading history, enforce same role + OS-validated absolute `workdir`, inherit lock FD to child process, and explicitly re-pass sandbox + `approval_policy="never"` + `developer_instructions`.
4. **Strict review verdict**: `extract_review_verdict()` MUST read raw text (`newline=""`) and accept only standalone `VERDICT: PASS` or `VERDICT: BLOCK` lines outside fenced/indented code blocks.
5. **Non-invasive host configs**: `install.sh` and `uninstall.sh` MUST NOT modify `~/.codex/config.toml`, `~/.codex/AGENTS.md`, `~/.codex/auth.json`, `~/.claude/`, or CCSwitch configs.

## 4. Editing & Verification Rules for Contributors
- Keep `scripts/codex_bridge.py` zero-dependency (Python 3.11+ standard library only).
- Never commit hardcoded local user paths (e.g., `/home/<user>`), secrets, logs, or `__pycache__/` bytecode.
- Syntax checks without creating `__pycache__`:
  ```bash
  python3 -B -c "import ast, pathlib; ast.parse(pathlib.Path('scripts/codex_bridge.py').read_text(encoding='utf-8'))"
  for s in install.sh uninstall.sh verify.sh scripts/codex-*; do bash -n "$s"; done
  ```
- Validate all TOML profiles after edits:
  ```bash
  python3 -B -c "import tomllib, pathlib; [tomllib.loads(p.read_text(encoding='utf-8')) for p in pathlib.Path('versions').rglob('*.toml')]"
  ```
- Whenever changing CLI flags, exit codes, version layout, or install paths, update `README.md`, `llms.txt`, and `AGENTS.md` together.
