#!/usr/bin/env bash
set -euo pipefail

# AGY-Codex 多模型协作系统一键安装脚本（仅新增文件，不修改现有 Codex/AGY/Claude/CCSwitch 配置）

KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

SHARE_DIR="$HOME/.local/share/agy-codex"
BIN_DIR="$HOME/.local/bin"
CODEX_DIR="$HOME/.codex"
AGY_RULES_DIR="$HOME/.gemini/config/rules"
AGY_SKILL_DIR="$HOME/.gemini/config/skills/codex-collab"

echo "=== AGY-Codex 多模型协作系统安装 ==="
echo "源目录: $KIT_DIR"

# 1. 基础环境检查
for cmd in python3 git; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: 缺少必要依赖 '$cmd'，请先安装后重试。" >&2
    exit 1
  fi
done

python3 -c 'import sys; assert sys.version_info >= (3, 10), f"需要 Python >= 3.10，当前为 {sys.version}"'

for cli in agy codex; do
  if ! command -v "$cli" >/dev/null 2>&1; then
    echo "WARNING: 未在 PATH 中检测到 '$cli'，安装仍会继续，但使用前需安装并登录 $cli。"
  fi
done

# 2. 备份现有非敏感配置（不接触 auth.json 或任何凭据文件）
BACKUP_DIR="$SHARE_DIR/backup/pre-install-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR" "$BIN_DIR" "$CODEX_DIR" "$AGY_RULES_DIR" "$AGY_SKILL_DIR/references"

for pair in \
  "$CODEX_DIR/config.toml:codex-config.toml" \
  "$CODEX_DIR/AGENTS.md:codex-AGENTS.md" \
  "$HOME/.gemini/config/config.json:gemini-config.json"
do
  src="${pair%%:*}"
  dst="${pair##*:}"
  if [[ -f "$src" ]]; then
    cp -a "$src" "$BACKUP_DIR/$dst"
  fi
done
echo "已备份现有非敏感配置快照至: $BACKUP_DIR"

# 3. 安装核心桥接引擎与卸载脚本
cp "$KIT_DIR/scripts/codex_bridge.py" "$SHARE_DIR/codex_bridge.py"
cp "$KIT_DIR/uninstall.sh" "$SHARE_DIR/uninstall.sh"
chmod +x "$SHARE_DIR/codex_bridge.py" "$SHARE_DIR/uninstall.sh"

# 4. 安装全局命令入口
for name in codex-ask codex-worker codex-review codex-job; do
  cp "$KIT_DIR/scripts/$name" "$BIN_DIR/$name"
  chmod +x "$BIN_DIR/$name"
done

# 5. 安装 Codex 委派专用 Profile（不影响直接交互使用 codex）
for prof in agy-ask.config.toml agy-worker.config.toml agy-review.config.toml; do
  cp "$KIT_DIR/codex-profiles/$prof" "$CODEX_DIR/$prof"
done

# 6. 安装 AGY 第一层全局规则 + 第二层按需加载 Skill
cp "$KIT_DIR/agy-config/rules/codex-collab.md" "$AGY_RULES_DIR/codex-collab.md"
cp "$KIT_DIR/agy-config/skills/codex-collab/SKILL.md" "$AGY_SKILL_DIR/SKILL.md"
cp "$KIT_DIR/agy-config/skills/codex-collab/references/templates.md" "$AGY_SKILL_DIR/references/templates.md"

echo ""
echo "安装完成！"
echo "  - 全局命令: $BIN_DIR/codex-{ask,worker,review,job}"
echo "  - 核心引擎: $SHARE_DIR/codex_bridge.py"
echo "  - Codex 配置: $CODEX_DIR/agy-{ask,worker,review}.config.toml"
echo "  - AGY 规则: $AGY_RULES_DIR/codex-collab.md"
echo "  - AGY Skill: $AGY_SKILL_DIR/SKILL.md"
echo "  - 卸载脚本: $SHARE_DIR/uninstall.sh"

# 7. PATH 检查提示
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
