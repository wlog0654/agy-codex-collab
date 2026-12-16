#!/usr/bin/env bash
set -euo pipefail

# AGY-Codex 安装自检脚本
# 默认执行零额度本地自检；传入 --live 可额外执行一次最小只读 codex-ask 探测。

LIVE=false
if [[ "${1:-}" == "--live" ]]; then
  LIVE=true
fi

FAIL=0
pass() { echo "[PASS] $*"; }
warn() { echo "[WARN] $*"; }
fail() { echo "[FAIL] $*"; FAIL=1; }

INSTALLED_VER="unknown"
if [[ -f "$HOME/.local/share/agy-codex/VERSION" ]]; then
  INSTALLED_VER="$(tr -d '[:space:]' < "$HOME/.local/share/agy-codex/VERSION")"
  echo "=== 当前已安装协作范式版本: $INSTALLED_VER ==="
fi

echo "=== 1. 基础环境与 CLI 检查 ==="
if [[ "$INSTALLED_VER" == "v4.0" ]]; then
  REQ_CMDS=(python3 git agy codex codex-ask codex-review codex-job)
else
  REQ_CMDS=(python3 git agy codex codex-ask codex-worker codex-review codex-job)
fi

for cmd in "${REQ_CMDS[@]}"; do
  if command -v "$cmd" >/dev/null 2>&1; then
    pass "发现命令: $cmd ($(command -v "$cmd"))"
  else
    fail "缺少命令: $cmd"
  fi
done

if [[ "$INSTALLED_VER" == "v4.0" ]]; then
  if [[ ! -e "$HOME/.local/bin/codex-worker" ]] && [[ ! -e "$HOME/.codex/agy-worker.config.toml" ]]; then
    pass "v4.0 只读边界生效: codex-worker 与 agy-worker.config.toml 已移除"
  else
    warn "检测到残留的 codex-worker 或 agy-worker.config.toml（可重跑 install.sh --version v4 清理）"
  fi
fi

echo ""
echo "=== 2. 安装文件完整性检查 ==="
if [[ "$INSTALLED_VER" == "v4.0" ]]; then
  REQ_FILES=(
    "$HOME/.local/share/agy-codex/codex_bridge.py"
    "$HOME/.local/share/agy-codex/uninstall.sh"
    "$HOME/.codex/agy-ask.config.toml"
    "$HOME/.codex/agy-review.config.toml"
    "$HOME/.gemini/config/rules/codex-collab.md"
    "$HOME/.gemini/config/skills/codex-collab/SKILL.md"
    "$HOME/.gemini/config/skills/codex-collab/references/templates.md"
  )
else
  REQ_FILES=(
    "$HOME/.local/share/agy-codex/codex_bridge.py"
    "$HOME/.local/share/agy-codex/uninstall.sh"
    "$HOME/.codex/agy-ask.config.toml"
    "$HOME/.codex/agy-worker.config.toml"
    "$HOME/.codex/agy-review.config.toml"
    "$HOME/.gemini/config/rules/codex-collab.md"
    "$HOME/.gemini/config/skills/codex-collab/SKILL.md"
    "$HOME/.gemini/config/skills/codex-collab/references/templates.md"
  )
fi

for f in "${REQ_FILES[@]}"; do
  if [[ -f "$f" ]]; then
    pass "文件存在: $f"
  else
    fail "文件缺失: $f"
  fi
done

echo ""
echo "=== 3. 原生登录认证检查 ==="
if command -v codex >/dev/null 2>&1; then
  AUTH_STATUS="$(codex login status 2>&1 || true)"
  if echo "$AUTH_STATUS" | grep -qi "Logged in"; then
    pass "Codex 登录状态: $AUTH_STATUS"
  else
    warn "Codex 可能未登录: $AUTH_STATUS（请先运行 'codex login'）"
  fi
fi

echo ""
echo "=== 4. 零额度状态机与安全边界检查（failed / incomplete / invalid resume） ==="
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
git -C "$TMP_DIR" init -q
printf '#!/usr/bin/env bash\nexit 42\n' > "$TMP_DIR/mock_fail.sh"
printf '#!/usr/bin/env bash\nexit 0\n' > "$TMP_DIR/mock_empty.sh"
chmod +x "$TMP_DIR/mock_fail.sh" "$TMP_DIR/mock_empty.sh"

set +e
OUT_FAIL="$(AGY_CODEX_BIN="$TMP_DIR/mock_fail.sh" codex-ask "$TMP_DIR" --json-summary "self-check fail" 2>/dev/null)"
RC_FAIL=$?
OUT_INC="$(AGY_CODEX_BIN="$TMP_DIR/mock_empty.sh" codex-ask "$TMP_DIR" --json-summary "self-check incomplete" 2>/dev/null)"
RC_INC=$?
codex-ask --resume "nonexistent-id" "$TMP_DIR" "bad resume" >/dev/null 2>&1
RC_BAD_RES=$?
set -e

if [[ $RC_FAIL -eq 42 ]] && echo "$OUT_FAIL" | grep -q '"status": "failed"'; then
  pass "failed 状态识别正常 (exit=42)"
else
  fail "failed 状态识别异常 (exit=$RC_FAIL)"
fi

if [[ $RC_INC -eq 2 ]] && echo "$OUT_INC" | grep -q '"status": "incomplete"'; then
  pass "incomplete 状态识别正常 (exit=2)"
else
  fail "incomplete 状态识别异常 (exit=$RC_INC)"
fi

if [[ $RC_BAD_RES -eq 2 ]]; then
  pass "非法 --resume 会话拦截正常 (exit=2)"
else
  fail "非法 --resume 会话拦截异常 (exit=$RC_BAD_RES)"
fi

if [[ "$LIVE" == "true" ]]; then
  echo ""
  echo "=== 5. 最小真实只读探测（消耗极少量 Codex 额度） ==="
  echo "hello_agy_codex" > "$TMP_DIR/sample.txt"
  if codex-ask "$TMP_DIR" --effort low "只读查看 sample.txt 的内容并用一句话回复，不要修改任何文件。"; then
    pass "真实只读 codex-ask 调用成功"
  else
    fail "真实只读 codex-ask 调用失败"
  fi
fi

echo ""
if [[ $FAIL -eq 0 ]]; then
  echo "自检全部通过！现在可以直接在任意项目目录启动 'agy' 使用。"
else
  echo "自检存在失败项，请根据上方 [FAIL] 提示排查。"
  exit 1
fi
