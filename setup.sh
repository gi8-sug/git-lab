#!/usr/bin/env bash
# Git 練習:Windows 請雙擊 start.bat,Mac 請雙擊 start.command
set -uo pipefail
cd "$(dirname "$0")" || exit 1
fail() { echo "錯誤:$1"; exit 1; }
if ! git --version >/dev/null 2>&1; then
  if [ "$(uname)" = "Darwin" ]; then
    fail "找不到 git。請打開「終端機」輸入 xcode-select --install 安裝後,再雙擊 start.command。"
  else
    fail "找不到 git,請先安裝 Git for Windows(git-scm.com)。"
  fi
fi
ver=$(git --version | grep -o '[0-9][0-9]*\.[0-9][0-9]*' | head -1)
maj=${ver%.*}; min=${ver#*.}
if [ "$maj" -lt 2 ] || { [ "$maj" -eq 2 ] && [ "$min" -lt 23 ]; }; then
  fail "Git 版本太舊($ver),請更新到 2.23 以上。"
fi

if [ -f git-lab/.git/lab/level ]; then
  echo "偵測到已存在的 git-lab,繼續上次的進度。"
  echo "(想重來:刪掉 git-lab 和 server.git 兩個資料夾,再重新開始。)"
else
  tmp=$(mktemp -d)
  sed -n '/^__PAYLOAD__$/,$p' "$0" | tail -n +2 | base64 --decode | tar xzf - -C "$tmp" || fail "解開資料失敗,請重新下載。"
  bash "$tmp/build.sh" "$tmp" || fail "建立練習環境時發生錯誤,請把畫面截圖給老師。"
  rm -rf "$tmp"
fi

lv=$(cat git-lab/.git/lab/level)
f="git-lab/.git/lab/level$lv.dat"; [ "$lv" = 9 ] && f="git-lab/.git/lab/done.dat"
echo
echo "==================== Git 練習 ===================="
echo "練習資料夾是 git-lab。隨時輸入 git lg,就能看到分支圖。"
echo "--------------------------------------------------"
base64 --decode < "$f"
echo "=================================================="
echo
cd git-lab || exit 1
[ -n "${NO_SHELL:-}" ] && exit 0
if [ -n "${MSYSTEM:-}" ]; then
  export CHERE_INVOKING=1
  exec bash --login -i
else
  exec "${SHELL:-/bin/bash}" -l
fi
exit 0
__PAYLOAD__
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
Og000EADDTTQQAMNNPAX+APzSdQtAHgAAA==
