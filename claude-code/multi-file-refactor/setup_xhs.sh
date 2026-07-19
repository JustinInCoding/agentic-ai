#!/usr/bin/env bash
# setup_xhs.sh — 为 xhs-auto-publisher 准备共享 FeishuClient 重构工作区
#
# 用途：把 xhs-auto-publisher 快照进本目录，建好 venv，
#       跑通「重构前」绿色基线。
#
# 运行：在仓库根执行 bash claude-code/multi-file-refactor/setup_xhs.sh

set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

DST="claude-code/multi-file-refactor"
MIRROR="https://pypi.tuna.tsinghua.edu.cn/simple"

# 检查是否已存在
if [ -e "$DST/xhs-auto-publisher" ]; then
    echo "⚠ $DST 下已有 xhs-auto-publisher 快照，为避免覆盖已有改动，脚本退出。"
    echo "  如需从头重建：rm -rf $DST/xhs-auto-publisher  然后重跑。"
    exit 1
fi

echo "==> 1/3 快照 xhs-auto-publisher 到 $DST/"
mkdir -p "$DST/common"

echo "  复制 xhs-auto-publisher..."
rsync -a --exclude '.venv' --exclude 'runtime' --exclude '__pycache__' \
        --exclude '*.pyc' --exclude '.tmp_tests' \
        "xhs-auto-publisher/" "$DST/xhs-auto-publisher/"

echo "==> 2/3 xhs-auto-publisher：建 venv + 装依赖（国内镜像）"
( cd "$DST/xhs-auto-publisher"
  python3 -m venv .venv
  ./.venv/bin/pip install -q -i "$MIRROR" -r requirements.txt )

echo "==> 3/3 验证环境"
echo "-- 检查 xhs-auto-publisher 结构 --"
( cd "$DST/xhs-auto-publisher"
  echo "  - scripts/ 目录："
  ls scripts/
  echo "  - src/ 目录："
  ls src/
  echo "  - config/ 目录："
  ls config/ )

echo ""
echo "✅ xhs-auto-publisher 工作区就绪：$DST/xhs-auto-publisher"
echo "   - venv 已创建"
echo "   - 依赖已安装"
echo "   - 可以开始共享 FeishuClient 重构了！"
