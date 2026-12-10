#!/usr/bin/env bash
set -euo pipefail

# AGY-Codex 多模型协作系统卸载脚本
# 仅移除本套件安装的文件，不修改 ~/.codex/config.toml、~/.codex/AGENTS.md、~/.codex/auth.json 或其他 CLI 配置。

PURGE_STATE=false
if [[ "${1:-}" == "--purge-state" ]]; then
  PURGE_STATE=true
fi

echo "正在移除 AGY-Codex 全局命令..."
rm -f \
  "$HOME/.local/bin/codex-ask" \
  "$HOME/.local/bin/codex-worker" \
  "$HOME/.local/bin/codex-review" \
  "$HOME/.local/bin/codex-job"

echo "正在移除 Codex 委派专用 Profile..."
rm -f \
  "$HOME/.codex/agy-ask.config.toml" \
  "$HOME/.codex/agy-worker.config.toml" \
  "$HOME/.codex/agy-review.config.toml"

echo "正在移除 AGY 全局规则与 Skill..."
rm -f "$HOME/.gemini/config/rules/codex-collab.md"
rm -rf "$HOME/.gemini/config/skills/codex-collab"

if [[ "$PURGE_STATE" == "true" ]]; then
  echo "正在清理任务日志与用量统计 ($HOME/.local/state/agy-codex)..."
  rm -rf "$HOME/.local/state/agy-codex"
else
  echo "已保留历史日志目录 $HOME/.local/state/agy-codex（如需一并删除请传 --purge-state）。"
fi

echo "正在移除核心引擎目录 ($HOME/.local/share/agy-codex)..."
rm -rf "$HOME/.local/share/agy-codex"

echo "卸载完成。原有 Codex / AGY / Claude / CCSwitch 配置未受影响。"
