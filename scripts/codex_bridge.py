#!/usr/bin/env python3
"""
AGY-Codex lightweight CLI bridge (v2.0).

Provides four global entrypoints backed by one standard-library Python engine:
  - codex-ask    : Read-only Staff Engineer co-architect (supports safe --resume)
  - codex-worker : Workspace-write autonomous engineering executor (supports --resume)
  - codex-review : Fresh-session read-only independent code reviewer (strict VERDICT)
  - codex-job    : Background job management (list/status/wait/output/cancel/clean)

Always uses native `codex exec` with ChatGPT official subscription auth
(stripping OPENAI_API_KEY / OPENAI_BASE_URL) and real OS-level Codex sandboxing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
import uuid
from pathlib import Path
from typing import Any

STATE_ROOT = Path(os.environ.get("AGY_CODEX_STATE_DIR", Path.home() / ".local/state/agy-codex"))
JOBS_DIR = STATE_ROOT / "jobs"
LOCKS_DIR = STATE_ROOT / "locks"
USAGE_LOG = STATE_ROOT / "usage.jsonl"
CODEX_HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))

VALID_EFFORTS = ("low", "medium", "high", "xhigh", "max")
DEFAULT_EFFORT = {
    "ask": "high",
    "worker": "medium",
    "review": "high",
}
DEFAULT_TIMEOUT = {
    "ask": 600,
    "worker": 1200,
    "review": 600,
}
ROLE_PROFILE = {
    "ask": "agy-ask",
    "worker": "agy-worker",
    "review": "agy-review",
}
ROLE_SANDBOX = {
    "ask": "read-only",
    "worker": "workspace-write",
    "review": "read-only",
}
STRIP_ENV_KEYS = (
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_ORG_ID",
    "OPENAI_PROJECT",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_BASE_URL",
)
DEFAULT_MAX_OUTPUT_CHARS = 12000


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="microseconds")


def ensure_state_dirs() -> None:
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    LOCKS_DIR.mkdir(parents=True, exist_ok=True)


def find_codex_bin() -> str:
    explicit = os.environ.get("AGY_CODEX_BIN")
    if explicit and Path(explicit).is_file():
        return explicit
    found = shutil.which("codex")
    if not found:
        sys.stderr.write("ERROR: `codex` binary not found in PATH.\n")
        sys.exit(127)
    return found


def is_git_repo(path: Path) -> bool:
    try:
        res = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
            check=False,
        )
        return res.returncode == 0 and res.stdout.strip() == "true"
    except Exception:
        return False


def make_job_id(role: str) -> str:
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    short = uuid.uuid4().hex[:6]
    return f"{ts}-{role}-{short}"


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_raw_text(path: Path) -> str:
    """Read text preserving exact line endings (never translating standalone CR to LF)."""
    with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        return f.read()


def pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stat_path = Path(f"/proc/{pid}/stat")
    if stat_path.exists():
        try:
            content = stat_path.read_text(encoding="utf-8", errors="ignore")
            rparen = content.rfind(")")
            if rparen != -1:
                state = content[rparen + 2 : rparen + 3]
                if state == "Z":
                    return False
        except Exception:
            pass
    return True


def load_profile_config(profile_name: str) -> dict[str, Any]:
    profile_path = CODEX_HOME / f"{profile_name}.config.toml"
    if not profile_path.is_file():
        raise FileNotFoundError(f"Codex profile file not found: {profile_path}")
    with profile_path.open("rb") as f:
        return tomllib.load(f)


UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def normalize_session_id(raw: str) -> str:
    """Validate and canonicalize a Codex session UUID (strict hyphenated 8-4-4-4-12 format)."""
    if not isinstance(raw, str):
        raise ValueError(f"invalid session_id '{raw}': expected a valid Codex session UUID.")
    val = raw.strip()
    if not val or val.startswith("-") or not UUID_RE.fullmatch(val):
        raise ValueError(f"invalid session_id '{raw}': expected a canonical UUID (xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx).")
    return val.lower()


def resolve_resume_history(role: str, resume_id: str, workdir: Path) -> tuple[str | None, int, str | None]:
    """
    Validate session ownership, role, and workdir against recorded bridge jobs.
    MUST be called while holding the session lock for `resume_id`.
    Returns (parent_job_id, next_round, inherited_task_id).
    """
    ensure_state_dirs()
    canonical_id = normalize_session_id(resume_id)
    matches: list[dict[str, Any]] = []
    for d in JOBS_DIR.iterdir():
        meta_path = d / "meta.json"
        if not d.is_dir() or not meta_path.is_file():
            continue
        try:
            m = read_json(meta_path)
        except Exception:
            continue
        sid = str(m.get("session_id") or "").strip().lower()
        rfrom = str(m.get("resume_from") or "").strip().lower()
        if sid == canonical_id or rfrom == canonical_id:
            matches.append(m)

    if not matches:
        if role == "ask":
            raise ValueError(
                f"codex-ask --resume refused: session_id '{canonical_id}' was not found in local AGY-Codex ask records."
            )
        return None, 2, None

    matches.sort(
        key=lambda m: (
            int(m.get("round") or 1),
            str(m.get("created_at") or ""),
            str(m.get("job_id") or ""),
        )
    )
    roles_seen = {m.get("role") for m in matches if m.get("role")}
    if roles_seen != {role}:
        raise ValueError(
            f"codex-{role} --resume refused: session_id '{canonical_id}' belongs to role(s) {sorted(roles_seen)}, not '{role}'."
        )

    resolved_target = str(workdir.resolve(strict=True))
    for m in matches:
        rec_wd = m.get("workdir")
        if not isinstance(rec_wd, str) or not rec_wd.strip():
            raise ValueError(
                f"codex-{role} --resume refused: recorded session '{canonical_id}' has missing or invalid workdir."
            )
        rec_path = Path(rec_wd)
        if not rec_path.is_absolute():
            raise ValueError(
                f"codex-{role} --resume refused: recorded workdir '{rec_wd}' is not an absolute path."
            )
        try:
            # Let the OS validate every path component (rejects file-as-dir like /path/file/..).
            st = os.stat(rec_wd)
            if not os.path.isdir(rec_wd) or (st.st_mode & 0o170000) != 0o040000:
                raise ValueError(
                    f"codex-{role} --resume refused: recorded workdir '{rec_wd}' is not a directory."
                )
            resolved_rec_path = rec_path.resolve(strict=True)
        except OSError:
            raise ValueError(
                f"codex-{role} --resume refused: recorded workdir '{rec_wd}' does not exist or is invalid."
            ) from None
        if str(resolved_rec_path) != resolved_target:
            raise ValueError(
                f"codex-{role} --resume refused: workdir '{resolved_target}' does not match original session workdir '{resolved_rec_path}'."
            )

    if role == "ask" and not any(m.get("status") == "succeeded" for m in matches):
        raise ValueError(
            f"codex-ask --resume refused: session_id '{canonical_id}' has no prior succeeded round."
        )

    latest = matches[-1]
    max_round = max(int(m.get("round") or 1) for m in matches)
    inherited_task_id = None
    for m in reversed(matches):
        if m.get("task_id"):
            inherited_task_id = str(m["task_id"])
            break
    return str(latest.get("job_id")), max_round + 1, inherited_task_id


def acquire_session_lock(session_id: str) -> int:
    """
    Acquire a non-blocking exclusive flock for `session_id` to prevent concurrent
    --resume calls against the same Codex session.
    """
    ensure_state_dirs()
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", session_id)
    lock_path = LOCKS_DIR / f"session-{safe_name}.lock"
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise RuntimeError(
            f"session_id '{session_id}' already has an active concurrent run; wait for it to finish before resuming."
        )
    os.ftruncate(fd, 0)
    os.write(fd, f"pid={os.getpid()} acquired_at={now_iso()}\n".encode("utf-8"))
    return fd


def read_task_text(task_arg: str | None, task_file: str | None) -> str:
    if task_file:
        p = Path(task_file).expanduser()
        if not p.is_file():
            sys.stderr.write(f"ERROR: task file not found: {p}\n")
            sys.exit(2)
        text = p.read_text(encoding="utf-8")
    elif task_arg == "-" or (task_arg is None and not sys.stdin.isatty()):
        text = sys.stdin.read()
    elif task_arg is not None:
        text = task_arg
    else:
        sys.stderr.write("ERROR: task prompt is required (positional arg, --task-file, or stdin '-').\n")
        sys.exit(2)

    text = text.strip()
    if not text:
        sys.stderr.write("ERROR: task prompt is empty.\n")
        sys.exit(2)
    return text


def build_prompt(role: str, raw_task: str, args: argparse.Namespace) -> str:
    if role == "review":
        scope_notes: list[str] = []
        if getattr(args, "uncommitted", False):
            scope_notes.append(
                "- 审查 Git 未提交变更：请只读运行 `git status -sb`、`git diff`、`git diff --cached`，并检查未跟踪文件。"
            )
        if getattr(args, "base", None):
            scope_notes.append(
                f"- 审查分支差异：请只读运行 `git diff {args.base}...HEAD` 及相关文件上下文。"
            )
        if getattr(args, "commit", None):
            scope_notes.append(
                f"- 审查指定提交：请只读运行 `git show {args.commit}` 及相关文件上下文。"
            )
        if scope_notes:
            header = "## 指定审查范围 (Git)\n" + "\n".join(scope_notes) + "\n\n## 原始需求、约束与验收标准\n"
            return header + raw_task
    return raw_task


def parse_events_jsonl(events_path: Path) -> dict[str, Any]:
    session_id: str | None = None
    turn_completed = False
    turn_failed = False
    error_messages: list[str] = []
    usage_totals: dict[str, int] = {}
    has_usage = False
    last_agent_message: str | None = None
    command_count = 0

    if not events_path.is_file():
        return {
            "session_id": None,
            "turn_completed": False,
            "turn_failed": False,
            "errors": [],
            "usage": None,
            "last_agent_message": None,
            "command_count": 0,
        }

    with events_path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue

            ev_type = ev.get("type", "")
            if ev_type == "thread.started" and ev.get("thread_id"):
                session_id = str(ev["thread_id"])
            elif ev_type == "turn.completed":
                turn_completed = True
                usage = ev.get("usage")
                if isinstance(usage, dict):
                    has_usage = True
                    for k, v in usage.items():
                        if isinstance(v, (int, float)):
                            usage_totals[k] = usage_totals.get(k, 0) + int(v)
            elif ev_type == "turn.failed":
                turn_failed = True
                err = ev.get("error")
                if isinstance(err, dict):
                    error_messages.append(str(err.get("message") or err))
                elif err:
                    error_messages.append(str(err))
            elif ev_type == "error":
                msg = ev.get("message") or ev.get("error") or str(ev)
                error_messages.append(str(msg))
            elif ev_type == "item.completed":
                item = ev.get("item")
                if isinstance(item, dict):
                    if item.get("type") == "agent_message" and isinstance(item.get("text"), str):
                        last_agent_message = item["text"]
                    elif item.get("type") == "command_execution":
                        command_count += 1

    return {
        "session_id": session_id,
        "turn_completed": turn_completed,
        "turn_failed": turn_failed,
        "errors": error_messages,
        "usage": usage_totals if has_usage else None,
        "last_agent_message": last_agent_message,
        "command_count": command_count,
    }


def split_ascii_lines(text: str) -> list[str]:
    """Split strictly on LF / CRLF (never treat Unicode line separators as newlines)."""
    return text.replace("\r\n", "\n").split("\n")


def strip_fenced_code_blocks(text: str) -> str:
    """
    Remove CommonMark-style fenced code blocks (tracking both fence char and length,
    requiring valid closing fence with optional trailing spaces) so examples inside
    fenced blocks are never parsed as verdicts.
    """
    out_lines: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for line in split_ascii_lines(text):
        if fence_char is None:
            m_open = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
            if m_open:
                marker = m_open.group(1)
                info = m_open.group(2)
                if marker[0] == "`" and "`" in info:
                    out_lines.append(line)
                    continue
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            out_lines.append(line)
        else:
            m_close = re.match(r"^ {0,3}(`{3,}|~{3,})[ \t]*$", line)
            if m_close and m_close.group(1)[0] == fence_char and len(m_close.group(1)) >= fence_len:
                fence_char = None
                fence_len = 0
            continue
    return "\n".join(out_lines)


def extract_review_verdict(text: str) -> tuple[str | None, str | None]:
    """
    Strictly parse standalone verdict lines (`VERDICT: PASS` or `VERDICT: BLOCK`)
    from raw text outside fenced code blocks and indented code blocks (rejects 4+
    leading spaces, tabs, cross-line whitespace, Unicode line breaks, or lowercase).
    Returns (verdict, error_reason).
    """
    cleaned = strip_fenced_code_blocks(text)
    matches: list[str] = []
    for line in split_ascii_lines(cleaned):
        m = re.match(r"^ {0,3}VERDICT:[ \t]+(PASS|BLOCK)[ \t]*$", line)
        if m:
            matches.append(m.group(1))
    if not matches:
        return None, "review output missing standalone `VERDICT: PASS` or `VERDICT: BLOCK` line"
    unique = set(matches)
    if len(unique) > 1:
        return "CONFLICT", f"review output contains conflicting standalone VERDICT lines: {sorted(unique)}"
    return matches[-1], None


def sanitized_env() -> dict[str, str]:
    env = dict(os.environ)
    for k in STRIP_ENV_KEYS:
        env.pop(k, None)
    return env


def build_codex_command(
    codex_bin: str,
    role: str,
    workdir: Path,
    last_msg_path: Path,
    model: str | None,
    effort: str,
    resume_id: str | None,
    add_dirs: list[str],
    use_worktree: bool,
    skip_git_repo_check: bool,
) -> tuple[list[str], Path, str | None]:
    sandbox = ROLE_SANDBOX[role]
    profile = ROLE_PROFILE[role]
    profile_cfg = load_profile_config(profile)
    effective_model = model or profile_cfg.get("model")

    if resume_id:
        # `codex exec resume` does not accept -p/-s/-C; enforce sandbox, approval,
        # model, and profile developer_instructions explicitly via -c / -m.
        dev_instr = profile_cfg.get("developer_instructions")
        if not isinstance(dev_instr, str) or not dev_instr.strip():
            raise ValueError(f"Profile '{profile}' is missing non-empty developer_instructions.")

        cmd = [
            codex_bin,
            "exec",
            "resume",
            "--all",
            "--strict-config",
            "--json",
            "-o",
            str(last_msg_path),
            "-c",
            f'sandbox_mode="{sandbox}"',
            "-c",
            'approval_policy="never"',
            "-c",
            f'model_reasoning_effort="{effort}"',
            "-c",
            f"developer_instructions={json.dumps(dev_instr, ensure_ascii=False)}",
        ]
        if effective_model:
            cmd.extend(["-m", str(effective_model)])
        if use_worktree:
            cmd.append("--worktree")
        if skip_git_repo_check:
            cmd.append("--skip-git-repo-check")
        cmd.extend([resume_id, "-"])
        return cmd, workdir, str(effective_model) if effective_model else None

    cmd = [
        codex_bin,
        "exec",
        "-p",
        profile,
        "--strict-config",
        "-s",
        sandbox,
        "-c",
        f'sandbox_mode="{sandbox}"',
        "-c",
        'approval_policy="never"',
        "-c",
        f'model_reasoning_effort="{effort}"',
        "-C",
        str(workdir),
        "--json",
        "-o",
        str(last_msg_path),
    ]
    if model:
        cmd.extend(["-m", model])
    for d in add_dirs:
        cmd.extend(["--add-dir", str(Path(d).expanduser().resolve())])
    if use_worktree:
        cmd.append("--worktree")
    if skip_git_repo_check:
        cmd.append("--skip-git-repo-check")
    cmd.append("-")
    return cmd, workdir, str(effective_model) if effective_model else None


def append_usage_record(meta: dict[str, Any]) -> None:
    try:
        record = {
            "timestamp": meta.get("ended_at") or now_iso(),
            "job_id": meta.get("job_id"),
            "task_id": meta.get("task_id"),
            "parent_job_id": meta.get("parent_job_id"),
            "role": meta.get("role"),
            "phase": meta.get("phase"),
            "round": meta.get("round"),
            "status": meta.get("status"),
            "requested_model": meta.get("requested_model"),
            "model": meta.get("effective_model") or meta.get("model") or "config_default",
            "effort": meta.get("effort"),
            "duration_s": meta.get("duration_s"),
            "prompt_chars": meta.get("prompt_chars"),
            "result_chars": meta.get("result_chars"),
            "command_count": meta.get("command_count"),
            "session_id": meta.get("session_id"),
            "usage": meta.get("usage"),
        }
        with USAGE_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass


def terminate_process_group(pgid: int, grace_s: float = 3.0) -> None:
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except PermissionError:
        return
    deadline = time.monotonic() + grace_s
    while time.monotonic() < deadline:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.15)
    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def ensure_child_reaped(proc: subprocess.Popen[bytes] | None) -> int | None:
    """Ensure direct child process group is terminated and reaped before releasing locks or finalizing state."""
    if proc is None:
        return None
    if proc.poll() is not None:
        return proc.returncode
    terminate_process_group(proc.pid, grace_s=2.0)
    while proc.poll() is None:
        try:
            return proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except PermissionError:
                pass
            try:
                proc.kill()
            except ProcessLookupError:
                pass
    return proc.returncode


def run_job_sync(job_dir: Path, lock_fd: int | None = None, ready_fd: int | None = None) -> int:
    meta_path = job_dir / "meta.json"
    prompt_path = job_dir / "prompt.txt"
    events_path = job_dir / "events.jsonl"
    stderr_path = job_dir / "stderr.log"
    last_msg_path = job_dir / "last_message.md"
    cancel_marker = job_dir / ".cancelled"

    def notify_ready(byte_val: bytes) -> None:
        nonlocal ready_fd
        if ready_fd is not None:
            try:
                os.write(ready_fd, byte_val)
            except OSError:
                pass
            try:
                os.close(ready_fd)
            except OSError:
                pass
            ready_fd = None

    meta = read_json(meta_path)
    prompt_text = prompt_path.read_text(encoding="utf-8")
    codex_bin = meta["codex_bin"]
    role = meta["role"]
    workdir = Path(meta["workdir"])
    timeout_s = int(meta.get("timeout_s") or 0)

    try:
        cmd, run_cwd, effective_model = build_codex_command(
            codex_bin=codex_bin,
            role=role,
            workdir=workdir,
            last_msg_path=last_msg_path,
            model=meta.get("model"),
            effort=meta["effort"],
            resume_id=meta.get("resume_from"),
            add_dirs=meta.get("add_dirs") or [],
            use_worktree=bool(meta.get("use_worktree")),
            skip_git_repo_check=bool(meta.get("skip_git_repo_check")),
        )
    except Exception as exc:
        meta["status"] = "failed"
        meta["exit_code"] = 2
        meta["ended_at"] = now_iso()
        meta["errors"] = [f"command build failed: {exc}"]
        atomic_write_json(meta_path, meta)
        append_usage_record(meta)
        notify_ready(b"E")
        if lock_fd is not None:
            try:
                os.close(lock_fd)
            except OSError:
                pass
        return 2

    started_mono = time.monotonic()
    meta["status"] = "running"
    meta["effective_model"] = effective_model
    meta["runner_pid"] = os.getpid()
    meta["started_at"] = now_iso()
    atomic_write_json(meta_path, meta)

    proc: subprocess.Popen[bytes] | None = None
    cancelled = False
    timed_out = False

    def handle_signal(signum: int, _frame: Any) -> None:
        nonlocal cancelled
        cancelled = True
        cancel_marker.write_text(f"signal={signum}\n", encoding="utf-8")
        if proc and proc.poll() is None:
            terminate_process_group(proc.pid, grace_s=2.0)

    prev_sigterm = signal.signal(signal.SIGTERM, handle_signal)
    prev_sigint = signal.signal(signal.SIGINT, handle_signal)

    try:
        child_pass_fds: tuple[int, ...] = ()
        if lock_fd is not None:
            # Inherit lock_fd into Codex child so even if runner dies via SIGKILL,
            # the kernel retains the session flock until Codex itself exits.
            os.set_inheritable(lock_fd, True)
            child_pass_fds = (lock_fd,)

        with events_path.open("wb") as out_f, stderr_path.open("wb") as err_f:
            proc = subprocess.Popen(
                cmd,
                cwd=str(run_cwd),
                stdin=subprocess.PIPE,
                stdout=out_f,
                stderr=err_f,
                env=sanitized_env(),
                start_new_session=True,
                close_fds=True,
                pass_fds=child_pass_fds,
            )
            meta["child_pid"] = proc.pid
            meta["child_pgid"] = proc.pid
            atomic_write_json(meta_path, meta)
            # Only signal ready AFTER child process actually spawned & child_pid persisted.
            notify_ready(b"R")

            assert proc.stdin is not None
            try:
                proc.stdin.write(prompt_text.encode("utf-8"))
                proc.stdin.close()
            except BrokenPipeError:
                pass

            while True:
                rc = proc.poll()
                if rc is not None:
                    break
                if cancel_marker.exists():
                    cancelled = True
                    terminate_process_group(proc.pid, grace_s=2.0)
                    break
                if timeout_s > 0 and (time.monotonic() - started_mono) >= timeout_s:
                    timed_out = True
                    terminate_process_group(proc.pid, grace_s=2.0)
                    break
                time.sleep(0.2)

            rc = ensure_child_reaped(proc)
            if rc is None:
                rc = -1
    except Exception as exc:
        rc = -1
        with stderr_path.open("a", encoding="utf-8") as err_f:
            err_f.write(f"\n[codex_bridge error] {exc}\n")
        ensure_child_reaped(proc)
    finally:
        notify_ready(b"E")
        ensure_child_reaped(proc)
        signal.signal(signal.SIGTERM, prev_sigterm)
        signal.signal(signal.SIGINT, prev_sigint)
        if lock_fd is not None:
            try:
                os.close(lock_fd)
            except OSError:
                pass

    duration_s = round(time.monotonic() - started_mono, 2)
    parsed = parse_events_jsonl(events_path)

    raw_last_msg = ""
    if last_msg_path.is_file():
        raw_last_msg = read_raw_text(last_msg_path)
    if not raw_last_msg.strip() and parsed["last_agent_message"]:
        raw_last_msg = parsed["last_agent_message"]
        with last_msg_path.open("w", encoding="utf-8", newline="") as lf:
            lf.write(raw_last_msg if raw_last_msg.endswith("\n") else raw_last_msg + "\n")
    has_last_msg = bool(raw_last_msg.strip())

    session_id = parsed["session_id"] or meta.get("resume_from")
    errors = list(parsed["errors"])

    if cancelled or cancel_marker.exists():
        status = "cancelled"
        exit_code = 130
    elif timed_out:
        status = "timeout"
        exit_code = 124
    elif rc != 0 or parsed["turn_failed"] or errors:
        status = "failed"
        exit_code = rc if rc != 0 else 1
    elif parsed["turn_completed"] and has_last_msg:
        status = "succeeded"
        exit_code = 0
    else:
        status = "incomplete"
        exit_code = 2

    if role == "review" and status == "succeeded":
        verdict, verdict_err = extract_review_verdict(raw_last_msg)
        meta["review_verdict"] = verdict
        if verdict_err:
            status = "incomplete"
            exit_code = 2
            errors.append(verdict_err)

    meta["status"] = status
    meta["exit_code"] = exit_code
    meta["raw_exit_code"] = rc
    meta["ended_at"] = now_iso()
    meta["duration_s"] = duration_s
    meta["session_id"] = session_id
    meta["usage"] = parsed["usage"]
    meta["command_count"] = parsed["command_count"]
    meta["result_chars"] = len(raw_last_msg.strip())
    meta["errors"] = errors
    atomic_write_json(meta_path, meta)
    append_usage_record(meta)
    return exit_code


def refresh_job_meta(job_dir: Path) -> dict[str, Any]:
    meta_path = job_dir / "meta.json"
    if not meta_path.is_file():
        sys.stderr.write(f"ERROR: job not found: {job_dir.name}\n")
        sys.exit(2)
    meta = read_json(meta_path)
    if meta.get("status") in ("running", "starting"):
        launcher_alive = meta.get("status") == "starting" and pid_alive(meta.get("launcher_pid"))
        runner_alive = pid_alive(meta.get("runner_pid"))
        child_alive = pid_alive(meta.get("child_pid"))
        if not launcher_alive and not runner_alive and not child_alive:
            # Re-read meta.json AFTER confirming active processes exited to prevent
            # clobbering a terminal state written right before exit.
            fresh = read_json(meta_path)
            if fresh.get("status") not in ("running", "starting"):
                return fresh
            fresh_launcher_alive = fresh.get("status") == "starting" and pid_alive(fresh.get("launcher_pid"))
            if fresh_launcher_alive or pid_alive(fresh.get("runner_pid")) or pid_alive(fresh.get("child_pid")):
                return fresh
            parsed = parse_events_jsonl(job_dir / "events.jsonl")
            fresh["session_id"] = parsed["session_id"] or fresh.get("resume_from")
            fresh["usage"] = parsed["usage"]
            fresh["errors"] = parsed["errors"] or ["runner process exited before finalizing job state"]
            if (job_dir / ".cancelled").exists():
                fresh["status"] = "cancelled"
                fresh["exit_code"] = 130
            else:
                fresh["status"] = "incomplete"
                fresh["exit_code"] = 2
            fresh["ended_at"] = now_iso()
            atomic_write_json(meta_path, fresh)
            return fresh
    return meta


def format_summary_output(job_dir: Path, meta: dict[str, Any], max_chars: int, json_summary: bool) -> None:
    if json_summary:
        out = dict(meta)
        last_msg_path = job_dir / "last_message.md"
        out["last_message_file"] = str(last_msg_path)
        out["events_file"] = str(job_dir / "events.jsonl")
        out["stderr_file"] = str(job_dir / "stderr.log")
        if last_msg_path.is_file():
            text = read_raw_text(last_msg_path).strip()
            out["last_message"] = text[:max_chars] if max_chars > 0 else text
            out["last_message_truncated"] = max_chars > 0 and len(text) > max_chars
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return

    lines = [
        f"job_id: {meta.get('job_id')}",
        f"role: {meta.get('role')}",
        f"status: {meta.get('status')}",
        f"session_id: {meta.get('session_id') or 'N/A'}",
        f"round: {meta.get('round') or 1}",
        f"workdir: {meta.get('workdir')}",
        f"sandbox: {meta.get('sandbox')}",
        f"model: {meta.get('effective_model') or meta.get('model') or '(codex config default)'}",
        f"effort: {meta.get('effort')}",
    ]
    if meta.get("task_id"):
        lines.append(f"task_id: {meta['task_id']}")
    if meta.get("parent_job_id"):
        lines.append(f"parent_job_id: {meta['parent_job_id']}")
    if meta.get("duration_s") is not None:
        lines.append(f"duration_s: {meta['duration_s']}")
    if meta.get("review_verdict"):
        lines.append(f"review_verdict: {meta['review_verdict']}")
    if meta.get("usage"):
        u = meta["usage"]
        lines.append("usage: " + ", ".join(f"{k}={v}" for k, v in u.items()))
    lines.append(f"log_dir: {job_dir}")

    if meta.get("errors"):
        lines.append("errors: " + " | ".join(str(e) for e in meta["errors"][:3]))

    print("\n".join(lines))

    if meta.get("status") == "running":
        return

    last_msg_path = job_dir / "last_message.md"
    if last_msg_path.is_file():
        text = read_raw_text(last_msg_path).strip()
        if text:
            print("\n--- RESULT ---")
            if max_chars > 0 and len(text) > max_chars:
                print(text[:max_chars])
                print(
                    f"\n[... truncated {len(text) - max_chars} chars; full output: {last_msg_path} ...]"
                )
            else:
                print(text)
    if meta.get("status") in ("failed", "timeout", "incomplete"):
        stderr_path = job_dir / "stderr.log"
        if stderr_path.is_file():
            err_tail = stderr_path.read_text(encoding="utf-8", errors="replace").strip()[-1500:]
            if err_tail:
                print("\n--- STDERR (tail) ---")
                print(err_tail)


def handle_invoke(role: str, argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog=f"codex-{role}",
        description=f"AGY-Codex delegated {role} interface (native Codex CLI, {ROLE_SANDBOX[role]} sandbox).",
    )
    parser.add_argument("workdir", help="Target project directory (or Git worktree)")
    parser.add_argument(
        "task",
        nargs="?",
        default=None,
        help="Task description (or '-' to read from stdin; omit if using --task-file)",
    )
    parser.add_argument("--task-file", help="Read task prompt from file")
    parser.add_argument("-m", "--model", default=os.environ.get("AGY_CODEX_MODEL") or None, help="Override Codex model")
    parser.add_argument(
        "--effort",
        choices=VALID_EFFORTS,
        default=os.environ.get(f"AGY_CODEX_{role.upper()}_EFFORT") or DEFAULT_EFFORT[role],
        help=f"Reasoning effort (default: {DEFAULT_EFFORT[role]})",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT[role],
        help=f"Timeout in seconds, 0 disables (default: {DEFAULT_TIMEOUT[role]})",
    )
    parser.add_argument("--task-id", default=None, help="Optional correlation task ID across ask/worker/review")
    parser.add_argument("--phase", default=None, help="Optional phase label (e.g. design, impl, review)")
    parser.add_argument("--bg", action="store_true", help="Run detached in background and return job_id immediately")
    parser.add_argument("--skip-git-repo-check", action="store_true", help="Allow running outside a Git repository")
    parser.add_argument("--json-summary", action="store_true", help="Print structured JSON summary")
    parser.add_argument(
        "--max-chars",
        type=int,
        default=DEFAULT_MAX_OUTPUT_CHARS,
        help=f"Max response chars printed to stdout (0=unlimited, default: {DEFAULT_MAX_OUTPUT_CHARS})",
    )

    if role in ("ask", "worker"):
        parser.add_argument(
            "--resume",
            dest="resume_id",
            default=None,
            help=f"Resume an existing Codex {role} session ID (validated against local records)",
        )
    if role == "worker":
        parser.add_argument("--add-dir", action="append", default=[], help="Additional writable directory (repeatable)")
        parser.add_argument("--worktree", action="store_true", help="Run in a new Codex-managed Git worktree")
    elif role == "review":
        parser.add_argument("--uncommitted", action="store_true", help="Instruct reviewer to inspect uncommitted git changes")
        parser.add_argument("--base", default=None, help="Instruct reviewer to inspect git diff against base ref")
        parser.add_argument("--commit", default=None, help="Instruct reviewer to inspect a specific git commit")

    args = parser.parse_args(argv)

    workdir = Path(args.workdir).expanduser().resolve()
    if not workdir.is_dir():
        sys.stderr.write(f"ERROR: workdir does not exist or is not a directory: {workdir}\n")
        return 2

    in_git = is_git_repo(workdir)
    skip_git = bool(args.skip_git_repo_check)
    if not in_git and role == "ask":
        skip_git = True
    elif not in_git and not skip_git:
        sys.stderr.write(
            f"ERROR: {workdir} is not inside a Git repository. Pass --skip-git-repo-check if intentional.\n"
        )
        return 2

    resume_id = getattr(args, "resume_id", None)
    if resume_id is not None and getattr(args, "add_dir", []):
        sys.stderr.write(
            "ERROR: `codex-worker --resume` does not support `--add-dir` (native `codex exec resume` has no `--add-dir` option).\n"
        )
        return 2

    parent_job_id: str | None = None
    round_num = 1
    task_id = args.task_id
    lock_fd: int | None = None

    try:
        # Validate profile exists early before creating job state
        profile_cfg = load_profile_config(ROLE_PROFILE[role])
    except Exception as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return 2

    if resume_id is not None:
        try:
            resume_id = normalize_session_id(resume_id)
            # Acquire session lock BEFORE inspecting history to eliminate round/parent races.
            lock_fd = acquire_session_lock(resume_id)
            parent_job_id, round_num, inherited_task_id = resolve_resume_history(role, resume_id, workdir)
            if not task_id and inherited_task_id:
                task_id = inherited_task_id
        except Exception as exc:
            if lock_fd is not None:
                try:
                    os.close(lock_fd)
                except OSError:
                    pass
            sys.stderr.write(f"ERROR: {exc}\n")
            return 2

    try:
        raw_task = read_task_text(args.task, args.task_file)
    except SystemExit:
        if lock_fd is not None:
            try:
                os.close(lock_fd)
            except OSError:
                pass
        raise
    prompt = build_prompt(role, raw_task, args)
    codex_bin = find_codex_bin()
    effective_model = args.model or profile_cfg.get("model")

    ensure_state_dirs()
    job_id = make_job_id(role)
    job_dir = JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=False)
    (job_dir / "prompt.txt").write_text(prompt, encoding="utf-8")

    meta: dict[str, Any] = {
        "job_id": job_id,
        "task_id": task_id,
        "parent_job_id": parent_job_id,
        "role": role,
        "phase": args.phase or role,
        "round": round_num,
        "status": "starting",
        "workdir": str(workdir),
        "sandbox": ROLE_SANDBOX[role],
        "profile": ROLE_PROFILE[role],
        "requested_model": args.model,
        "model": args.model,
        "effective_model": str(effective_model) if effective_model else None,
        "effort": args.effort,
        "timeout_s": args.timeout,
        "resume_from": resume_id,
        "add_dirs": getattr(args, "add_dir", []),
        "use_worktree": bool(getattr(args, "worktree", False)),
        "skip_git_repo_check": skip_git,
        "codex_bin": codex_bin,
        "auth_mode": "chatgpt_native_env_sanitized",
        "prompt_chars": len(prompt),
        "result_chars": None,
        "command_count": 0,
        "created_at": now_iso(),
        "started_at": None,
        "ended_at": None,
        "duration_s": None,
        "launcher_pid": os.getpid(),
        "runner_pid": None,
        "child_pid": None,
        "child_pgid": None,
        "session_id": resume_id,
        "exit_code": None,
        "usage": None,
        "errors": [],
    }
    atomic_write_json(job_dir / "meta.json", meta)

    if args.bg:
        runner_log = job_dir / "runner.log"
        ready_r, ready_w = os.pipe()
        os.set_inheritable(ready_w, True)
        runner_cmd = [
            sys.executable,
            str(Path(__file__).resolve()),
            "_run",
            str(job_dir),
            "--ready-fd",
            str(ready_w),
        ]
        pass_fds_list: list[int] = [ready_w]
        if lock_fd is not None:
            os.set_inheritable(lock_fd, True)
            runner_cmd.extend(["--lock-fd", str(lock_fd)])
            pass_fds_list.append(lock_fd)
        runner: subprocess.Popen[bytes] | None = None
        try:
            with runner_log.open("wb") as rl:
                runner = subprocess.Popen(
                    runner_cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=rl,
                    stderr=rl,
                    start_new_session=True,
                    close_fds=True,
                    pass_fds=tuple(pass_fds_list),
                )
        except Exception as exc:
            os.close(ready_r)
            meta["status"] = "failed"
            meta["exit_code"] = 2
            meta["ended_at"] = now_iso()
            meta["errors"] = [f"failed to launch background runner: {exc}"]
            atomic_write_json(job_dir / "meta.json", meta)
            append_usage_record(meta)
            format_summary_output(job_dir, meta, max_chars=args.max_chars, json_summary=args.json_summary)
            return 2
        finally:
            os.close(ready_w)
            if lock_fd is not None:
                os.close(lock_fd)
        # Wait for runner handshake (1 byte): b"R"=running, b"E"=startup failed, b""=EOF crash.
        try:
            ready_byte = os.read(ready_r, 1)
        finally:
            os.close(ready_r)
        if ready_byte != b"R":
            if runner is not None:
                try:
                    runner.wait(timeout=5)
                except Exception:
                    pass
            latest_meta = refresh_job_meta(job_dir)
            if latest_meta.get("status") == "starting":
                latest_meta["status"] = "failed"
                latest_meta["exit_code"] = 2
                latest_meta["ended_at"] = now_iso()
                latest_meta["errors"] = latest_meta.get("errors") or ["background runner exited during startup handshake"]
                atomic_write_json(job_dir / "meta.json", latest_meta)
            format_summary_output(job_dir, latest_meta, max_chars=args.max_chars, json_summary=args.json_summary)
            return int(latest_meta.get("exit_code") or 2)
        latest_meta = refresh_job_meta(job_dir)
        format_summary_output(job_dir, latest_meta, max_chars=args.max_chars, json_summary=args.json_summary)
        return 0

    exit_code = run_job_sync(job_dir, lock_fd=lock_fd)
    final_meta = read_json(job_dir / "meta.json")
    format_summary_output(job_dir, final_meta, max_chars=args.max_chars, json_summary=args.json_summary)
    return exit_code


def handle_job(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="codex-job", description="Manage background AGY-Codex jobs.")
    sub = parser.add_subparsers(dest="action", required=True)

    p_list = sub.add_parser("list", help="List recent jobs")
    p_list.add_argument("--limit", type=int, default=20, help="Number of jobs to display")
    p_list.add_argument("--json", action="store_true", dest="as_json")

    p_status = sub.add_parser("status", help="Show job status and metadata")
    p_status.add_argument("job_id")
    p_status.add_argument("--json", action="store_true", dest="as_json")

    p_wait = sub.add_parser("wait", help="Wait for a job to finish and print result")
    p_wait.add_argument("job_id")
    p_wait.add_argument("--timeout", type=int, default=0, help="Wait timeout in seconds (0=forever)")
    p_wait.add_argument("--json-summary", action="store_true")
    p_wait.add_argument("--max-chars", type=int, default=DEFAULT_MAX_OUTPUT_CHARS)

    p_out = sub.add_parser("output", help="Read job output or logs")
    p_out.add_argument("job_id")
    p_out.add_argument("--full", action="store_true", help="Print full last_message.md without truncation")
    p_out.add_argument("--tail", type=int, default=0, help="Print last N lines")
    p_out.add_argument("--events", action="store_true", help="Read raw events.jsonl")
    p_out.add_argument("--stderr", action="store_true", help="Read stderr.log")

    p_cancel = sub.add_parser("cancel", help="Cancel a running job")
    p_cancel.add_argument("job_id")

    p_clean = sub.add_parser("clean", help="Remove completed jobs older than N days")
    p_clean.add_argument("--days", type=int, default=14)

    args = parser.parse_args(argv)
    ensure_state_dirs()

    if args.action == "list":
        dirs = sorted([d for d in JOBS_DIR.iterdir() if d.is_dir()], key=lambda p: p.name, reverse=True)
        items = []
        for d in dirs[: args.limit]:
            if (d / "meta.json").is_file():
                items.append(refresh_job_meta(d))
        if args.as_json:
            print(json.dumps(items, ensure_ascii=False, indent=2))
            return 0
        if not items:
            print("(no jobs)")
            return 0
        print(f"{'JOB_ID':<32} {'ROLE':<7} {'R':<3} {'STATUS':<11} {'DUR(s)':<8} {'SESSION_ID':<38} WORKDIR")
        for m in items:
            dur = "-" if m.get("duration_s") is None else str(m["duration_s"])
            sid = m.get("session_id") or "-"
            rnd = str(m.get("round") or 1)
            print(f"{m['job_id']:<32} {m['role']:<7} {rnd:<3} {m['status']:<11} {dur:<8} {sid:<38} {m['workdir']}")
        return 0

    if args.action == "clean":
        cutoff = time.time() - args.days * 86400
        removed = 0
        for d in JOBS_DIR.iterdir():
            if not d.is_dir() or not (d / "meta.json").is_file():
                continue
            m = refresh_job_meta(d)
            if m.get("status") == "running":
                continue
            if d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
                removed += 1
        print(f"Removed {removed} job directories older than {args.days} days.")
        return 0

    job_dir = JOBS_DIR / args.job_id
    if not job_dir.is_dir():
        sys.stderr.write(f"ERROR: job_id not found: {args.job_id}\n")
        return 2

    if args.action == "status":
        meta = refresh_job_meta(job_dir)
        format_summary_output(job_dir, meta, max_chars=0 if args.as_json else 500, json_summary=args.as_json)
        return 0

    if args.action == "wait":
        start = time.monotonic()
        while True:
            meta = refresh_job_meta(job_dir)
            if meta.get("status") not in ("running", "starting"):
                break
            if args.timeout > 0 and (time.monotonic() - start) >= args.timeout:
                sys.stderr.write(f"WAIT_TIMEOUT: job {args.job_id} is still running.\n")
                format_summary_output(job_dir, meta, max_chars=args.max_chars, json_summary=args.json_summary)
                return 124
            time.sleep(0.5)
        format_summary_output(job_dir, meta, max_chars=args.max_chars, json_summary=args.json_summary)
        return int(meta.get("exit_code") if meta.get("exit_code") is not None else 1)

    if args.action == "output":
        if args.events:
            target = job_dir / "events.jsonl"
        elif args.stderr:
            target = job_dir / "stderr.log"
        else:
            target = job_dir / "last_message.md"
        if not target.is_file():
            sys.stderr.write(f"No file yet: {target}\n")
            return 1
        text = read_raw_text(target)
        if args.tail > 0:
            lines = text.splitlines()
            print("\n".join(lines[-args.tail :]))
        elif args.full or len(text) <= DEFAULT_MAX_OUTPUT_CHARS:
            print(text, end="" if text.endswith("\n") else "\n")
        else:
            print(text[:DEFAULT_MAX_OUTPUT_CHARS])
            print(f"\n[... truncated; pass --full or read {target} ...]")
        return 0

    if args.action == "cancel":
        meta = refresh_job_meta(job_dir)
        if meta.get("status") not in ("running", "starting"):
            print(f"job {args.job_id} already in terminal state: {meta.get('status')}")
            return 0
        (job_dir / ".cancelled").write_text(f"cancelled_at={now_iso()}\n", encoding="utf-8")
        child_pgid = meta.get("child_pgid") or meta.get("child_pid")
        runner_pid = meta.get("runner_pid")
        if child_pgid:
            terminate_process_group(int(child_pgid), grace_s=2.0)
        if runner_pid and pid_alive(int(runner_pid)):
            try:
                os.kill(int(runner_pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
        for _ in range(20):
            meta = refresh_job_meta(job_dir)
            if meta.get("status") not in ("running", "starting"):
                break
            time.sleep(0.2)
        # Never overwrite meta.json while runner/child is still alive; only refresh after confirming exit.
        meta = refresh_job_meta(job_dir)
        print(f"job_id: {args.job_id}\nstatus: {meta.get('status')}")
        return 0 if meta.get("status") not in ("running", "starting") else 1

    return 2


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        sys.stderr.write("Usage: codex_bridge.py <ask|worker|review|job> [args...]\n")
        return 2
    cmd, rest = args[0], args[1:]
    if cmd in ("ask", "worker", "review"):
        return handle_invoke(cmd, rest)
    if cmd == "job":
        return handle_job(rest)
    if cmd == "_run":
        p = argparse.ArgumentParser(prog="codex_bridge.py _run")
        p.add_argument("job_dir")
        p.add_argument("--lock-fd", type=int, default=None)
        p.add_argument("--ready-fd", type=int, default=None)
        ns = p.parse_args(rest)
        return run_job_sync(Path(ns.job_dir), lock_fd=ns.lock_fd, ready_fd=ns.ready_fd)
    sys.stderr.write(f"Unknown command: {cmd}\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
