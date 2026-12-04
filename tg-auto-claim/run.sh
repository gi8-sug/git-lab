#!/data/data/com.termux/files/usr/bin/bash
# 正式執行：防止手機休眠，程式掛掉 10 秒後自動重開
cd "$(dirname "$0")"
command -v termux-wake-lock >/dev/null && termux-wake-lock
while true; do
  python claim_bot.py
  echo "程式結束，10 秒後重開（要完全停止請按 Ctrl+C 兩次）"
  sleep 10
done
