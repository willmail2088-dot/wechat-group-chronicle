#!/usr/bin/env bash
# 一键：data/chat.csv + data/weekly_focus.json → output/chronicle/月志-*.html
#
# 用法：
#   ./scripts/run.sh                       # 全部月份
#   ./scripts/run.sh 2026-11               # 只打日志给单月（合订本仍全量重出）
#   ./scripts/run.sh 2025-07 2026-11       # 区间
#   ./scripts/run.sh --config my.json      # 指定配置
#   PYTHON=/opt/homebrew/bin/python3 ./scripts/run.sh
#
# 参数原样透传给两个脚本：它们各自会用 pop_config_arg 把 --config 摘掉，
# 不会把配置路径误当成月份。
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${PYTHON:-python3}"

echo "==================== 1/2  分析（五层剖面） ===================="
"${PY}" "${HERE}/profile_month.py" "$@"
if [ $? -ne 0 ]; then
  echo "[FAIL] 分析失败，后面的渲染不会跑"
  exit 3
fi

echo
echo "==================== 2/2  渲染（月志 + 合订本） ===================="
"${PY}" "${HERE}/build_chronicle.py" "$@"
if [ $? -ne 0 ]; then
  echo "[FAIL] 渲染失败"
  exit 3
fi

echo
echo "完成。打开合订本："
echo "  open output/chronicle/月志-合订.html"
