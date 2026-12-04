#!/data/data/com.termux/files/usr/bin/bash
# Termux 一鍵安裝：bash install_termux.sh
set -e
cd "$(dirname "$0")"

echo "== 更新套件並安裝 Python =="
pkg update -y
pkg install -y python

echo "== 安裝 Telethon =="
pip install --upgrade "telethon>=1.36,<2"

if [ ! -f config.ini ]; then
  cp config.example.ini config.ini
  echo
  echo "已建立 config.ini，請執行：nano config.ini 填好內容。"
fi

chmod +x run.sh
echo
echo "安裝完成。下一步："
echo "  1. nano config.ini        （填 api_id、api_hash）"
echo "  2. python claim_bot.py --dialogs   （登入，並查群組／機器人 ID）"
echo "  3. 把 ID 填回 config.ini"
echo "  4. python claim_bot.py --test      （先測試，不會真的按）"
echo "  5. ./run.sh                （正式執行，斷線會自動重開）"
