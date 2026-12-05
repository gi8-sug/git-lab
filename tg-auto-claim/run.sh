#!/data/data/com.termux/files/usr/bin/bash
# 正式執行：防止手機休眠，程式意外結束 10 秒後自動重開；按 Ctrl+C 就完全停止
cd "$(dirname "$0")"
command -v termux-wake-lock >/dev/null && termux-wake-lock
trap 'echo; echo "已停止。"; command -v termux-wake-unlock >/dev/null && termux-wake-unlock; exit 0' INT
while true; do
  python claim_bot.py
  code=$?
  if [ "$code" = 130 ]; then
    echo "已停止。"
    command -v termux-wake-unlock >/dev/null && termux-wake-unlock
    break
  fi
  if [ "$code" = 75 ]; then
    echo "重新連線中…"
    sleep 2
    continue
  fi
  echo "程式意外結束（代碼 $code），10 秒後重開"
  sleep 10
done
