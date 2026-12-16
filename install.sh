#!/usr/bin/env bash
set -euo pipefail

# AGY-Codex 多模型协作系统一键安装脚本（支持 v1.0 / v2.0 / v3.0 / v4.0 共存及一键切换）
# 仅新增/更新本套件管理的文件，不修改现有 ~/.codex/config.toml、~/.codex/AGENTS.md、~/.codex/auth.json 或其他 CLI 配置。

KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

VERSION_INPUT="v4"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --version|-v)
      if [[ $# -lt 2 ]]; then
        echo "ERROR: $1 需要参数 (v1、v2、v3 或 v4)" >&2
        exit 2
      fi
      VERSION_INPUT="$2"
      shift 2
      ;;
    --version=*)
      VERSION_INPUT="${1#*=}"
      shift
      ;;
    -h|--help)
      cat <<'USAGE'
Usage: bash install.sh [--version v1|v2|v3|v4]

Options:
  -v, --version <v1|v2|v3|v4>  选择协作范式版本（默认: v4）
                               - v1 / v1.0 : 主控-执行范式（Gemini 主控定方案，Codex 专注工程实现）
                               - v2 / v2.0 : 双核合伙人范式（Gemini 主交互 + GPT-6.3-Astra 共同决策、双签契约、A+D 审查）
                               - v3 / v3.0 : AGY 单核深耕 + 异步审计范式（默认 0 调用，强化红队自审与 .agy-audit/DECISIONS.md）
                               - v4 / v4.0 : 大道至简范式（默认；AGY 全权实现，Codex 仅只读定方案与粗粒度阶段 Review，永不自动调用，仅记录 .agy-codex/NOTES.md 等用户放行）
  -h, --help                   显示此帮助
USAGE
      exit 0
      ;;
    *)
      echo "ERROR: 未知参数 '$1'（运行 'bash install.sh --help' 查看用法）" >&2
      exit 2
      ;;
  esac
done

case "$VERSION_INPUT" in
  v1|v1.0|1|1.0)
    VER_DIR="v1"
    VER_LABEL="v1.0"
    ;;
  v2|v2.0|2|2.0)
    VER_DIR="v2"
    VER_LABEL="v2.0"
    ;;
  v3|v3.0|3|3.0)
    VER_DIR="v3"
    VER_LABEL="v3.0"
    ;;
  v4|v4.0|4|4.0)
    VER_DIR="v4"
    VER_LABEL="v4.0"
    ;;
  *)
    echo "ERROR: 不支持的版本 '$VERSION_INPUT'，仅支持 v1、v2、v3 或 v4。" >&2
    exit 2
    ;;
esac

VER_ROOT="$KIT_DIR/versions/$VER_DIR"
if [[ ! -d "$VER_ROOT" ]]; then
  echo "ERROR: 版本目录不存在: $VER_ROOT" >&2
  exit 1
fi

SHARE_DIR="$HOME/.local/share/agy-codex"
BIN_DIR="$HOME/.local/bin"
CODEX_DIR="$HOME/.codex"
AGY_RULES_DIR="$HOME/.gemini/config/rules"
AGY_SKILL_DIR="$HOME/.gemini/config/skills/codex-collab"

echo "=== AGY-Codex 多模型协作系统安装 ($VER_LABEL) ==="
echo "源目录: $KIT_DIR"

# 1. 基础环境检查
for cmd in python3 git; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: 缺少必要依赖 '$cmd'，请先安装后重试。" >&2
    exit 1
  fi
done

python3 -c 'import sys; assert sys.version_info >= (3, 11), f"需要 Python >= 3.11 (内置 tomllib)，当前为 {sys.version}"'

for cli in agy codex; do
  if ! command -v "$cli" >/dev/null 2>&1; then
    echo "WARNING: 未在 PATH 中检测到 '$cli'，安装仍会继续，但使用前需安装并登录 $cli。"
  fi
done

# 2. 备份现有非敏感配置（不接触 auth.json 或任何凭据文件）
BACKUP_DIR="$SHARE_DIR/backup/pre-install-$VER_LABEL-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR" "$BIN_DIR" "$CODEX_DIR" "$AGY_RULES_DIR" "$AGY_SKILL_DIR/references"

for pair in \
  "$CODEX_DIR/config.toml:codex-config.toml" \
  "$CODEX_DIR/AGENTS.md:codex-AGENTS.md" \
  "$CODEX_DIR/agy-worker.config.toml:prev-agy-worker.config.toml" \
  "$HOME/.gemini/config/config.json:gemini-config.json" \
  "$AGY_RULES_DIR/codex-collab.md:prev-codex-collab-rule.md"
do
  src="${pair%%:*}"
  dst="${pair##*:}"
  if [[ -f "$src" ]]; then
    cp -a "$src" "$BACKUP_DIR/$dst"
  fi
done
echo "已备份现有非敏感配置快照至: $BACKUP_DIR"

# 3. 安装统一加固版核心桥接引擎与卸载脚本
cp "$KIT_DIR/scripts/codex_bridge.py" "$SHARE_DIR/codex_bridge.py"
cp "$KIT_DIR/uninstall.sh" "$SHARE_DIR/uninstall.sh"
printf '%s\n' "$VER_LABEL" > "$SHARE_DIR/VERSION"
chmod +x "$SHARE_DIR/codex_bridge.py" "$SHARE_DIR/uninstall.sh"

# 4. 按版本安装全局命令入口与 Codex 委派 Profile（不影响直接交互使用 codex）
if [[ "$VER_DIR" == "v4" ]]; then
  for name in codex-ask codex-review codex-job; do
    cp "$KIT_DIR/scripts/$name" "$BIN_DIR/$name"
    chmod +x "$BIN_DIR/$name"
  done
  rm -f "$BIN_DIR/codex-worker" "$CODEX_DIR/agy-worker.config.toml"
  for prof in agy-ask.config.toml agy-review.config.toml; do
    cp "$VER_ROOT/codex-profiles/$prof" "$CODEX_DIR/$prof"
  done
else
  for name in codex-ask codex-worker codex-review codex-job; do
    cp "$KIT_DIR/scripts/$name" "$BIN_DIR/$name"
    chmod +x "$BIN_DIR/$name"
  done
  for prof in agy-ask.config.toml agy-worker.config.toml agy-review.config.toml; do
    cp "$VER_ROOT/codex-profiles/$prof" "$CODEX_DIR/$prof"
  done
fi

# 5. 安装对应版本的 AGY 第一层全局规则 + 第二层按需加载 Skill
cp "$VER_ROOT/agy-config/rules/codex-collab.md" "$AGY_RULES_DIR/codex-collab.md"
cp "$VER_ROOT/agy-config/skills/codex-collab/SKILL.md" "$AGY_SKILL_DIR/SKILL.md"
cp "$VER_ROOT/agy-config/skills/codex-collab/references/templates.md" "$AGY_SKILL_DIR/references/templates.md"

echo ""
echo "安装完成！当前激活协作范式：$VER_LABEL"
if [[ "$VER_DIR" == "v4" ]]; then
  echo "  - 全局命令: $BIN_DIR/codex-{ask,review,job}（v4.0 纯只读模式，不安装 codex-worker）"
  echo "  - Codex 配置: $CODEX_DIR/agy-{ask,review}.config.toml"
else
  echo "  - 全局命令: $BIN_DIR/codex-{ask,worker,review,job}"
  echo "  - Codex 配置: $CODEX_DIR/agy-{ask,worker,review}.config.toml"
fi
echo "  - 核心引擎: $SHARE_DIR/codex_bridge.py (统一加固版)"
echo "  - AGY 规则: $AGY_RULES_DIR/codex-collab.md"
echo "  - AGY Skill: $AGY_SKILL_DIR/SKILL.md"
echo "  - 卸载脚本: $SHARE_DIR/uninstall.sh"
echo "  - 版本切换: 随时运行 'bash $KIT_DIR/install.sh --version v1|v2|v3|v4' 切换"

# 6. PATH 检查提示
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    echo ""
    echo "注意: '$BIN_DIR' 当前不在 PATH 中，请将以下一行加入 ~/.bashrc 或 ~/.zshrc 后重新打开终端："
    echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
    ;;
esac

echo ""
echo "下一步：运行 'bash $KIT_DIR/verify.sh' 进行自检（加 --live 可额外执行一次最小真实只读探测）。"
