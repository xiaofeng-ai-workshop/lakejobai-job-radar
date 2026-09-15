#!/usr/bin/env bash
set -e

echo "================================"
echo " 安装依赖"
echo "================================"

# 检查 Python
if ! command -v python3 &> /dev/null; then
    echo "没找到 python3，先装 Python 吧"
    exit 1
fi
echo "Python $(python3 --version)"

# 装 pip 依赖
echo ""
echo ">> pip install..."
pip3 install -e .

# 装 Playwright 浏览器
echo ""
echo ">> 装 Playwright 浏览器（Firefox）..."
python3 -m playwright install firefox 2>&1 | tail -5

echo ""
echo "================================"
echo " 搞定了，跑一下试试："
echo ""
echo "  启动 Web 控制台："
echo "    python3 -m web.main --port 8010"
echo ""
echo "  然后浏览器打开："
echo "    http://127.0.0.1:8010"
echo ""
echo "  首次使用请在 Web 控制台「设置」页"
echo "  点击「启动浏览器」并按提示扫码登录。"
echo "================================"
