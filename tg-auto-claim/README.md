# Telegram 自動登記 + 轉存（Termux 版）

在 Android 手機上用 Termux 執行。程式做兩件事：

1. 指定的機器人在群組發出「【代轉群發】」時，自動按登記按鈕（不會按「通報違規」「提出陳情」這類按鈕）。
2. 機器人私訊你的內容，自動轉傳到你的「儲存的訊息」。

這支程式是用**你自己的帳號**登入（不是另外開機器人），所有資料只存在你的手機上。

---

## 一、安裝 Termux

1. 從 **F-Droid** 或 **GitHub** 安裝 Termux，**不要用 Play 商店版**（太舊，套件裝不起來）。
   - https://f-droid.org/packages/com.termux/
   - https://github.com/termux/termux-app/releases （選 `arm64-v8a` 的 apk）
2. **關掉 Termux 的電池最佳化**（最重要，不然螢幕一關程式就被砍）：
   設定 → 應用程式 → Termux → 電池 → 選「不限制」／「不最佳化」。
   小米、OPPO、vivo、三星等手機還要另外允許「自動啟動」和「背景執行」，並在多工畫面把 Termux 鎖住。

## 二、申請 API 金鑰

1. 用瀏覽器打開 https://my.telegram.org ，輸入手機號碼（加國碼，例如 `+886912345678`），驗證碼會傳到你的 Telegram。
2. 點 **API development tools**，隨便填 App title 和 Short name（例如 `myclaim`），Platform 選 Android，送出。
3. 記下 **api_id**（數字）和 **api_hash**（一串英數字）。**不要給任何人。**

## 三、下載並安裝程式

打開 Termux，一行一行輸入：

```bash
pkg install -y git
git clone -b claude/auto-claim-message-telegram-33ikom https://github.com/gi8-sug/git-lab.git
cd git-lab/tg-auto-claim
bash install_termux.sh
```

過程中有問題（`Y/n`）就按 Enter。

## 四、填設定檔

```bash
nano config.ini
```

先填 `api_id` 和 `api_hash`，按 `Ctrl+O` → Enter 存檔，`Ctrl+X` 離開。
（Termux 的 Ctrl 鍵在螢幕上方那排額外按鍵裡。）

## 五、登入並查 ID

```bash
python claim_bot.py --dialogs
```

第一次會問：

1. 手機號碼：輸入 `+886...`
2. 驗證碼：Telegram 會傳給你
3. 如果有設兩步驟驗證，會再問密碼

成功後會列出你的群組和機器人，例如：

```
              ID  類型    名稱
  -1001234567890  群組    難哄🏩
       987654321  機器人  證車機器人  @TAIWANCAREXCHANGECORPORATION_BOT
```

再打開 `nano config.ini`，把群組 ID 填進 `groups`（證車機器人的帳號已經預先填好）：

```ini
[watch]
groups = -1001234567890
senders = @TAIWANCAREXCHANGECORPORATION_BOT

[save]
forward_dm_from = @TAIWANCAREXCHANGECORPORATION_BOT
```

**記得先私訊證車機器人輸入 `/start`**，不然它不能私訊你。

## 六、先測試

```bash
python claim_bot.py --test
```

測試模式只會顯示「會按哪個按鈕」，不會真的按。等群組出現一次群發，確認畫面印出的是登記按鈕，而不是通報按鈕。

如果顯示「還沒有可按的按鈕」，把畫面上列出的按鈕文字填進 `config.ini` 的 `include_keywords`。

按 `Ctrl+C` 結束測試。

## 七、正式執行

```bash
./run.sh
```

- 會自動開啟「喚醒鎖」（通知列會出現 Termux 的常駐通知），讓手機休眠時程式也繼續跑。
- 程式出錯或斷網會在 10 秒後自動重開。
- 紀錄存在 `claim.log`，可以用 `tail -n 50 claim.log` 查看。
- 要停止：按 `Ctrl+C` 兩次，再到通知列按 Termux 通知的「Release wakelock」。

之後每次重開手機，打開 Termux 輸入：

```bash
cd git-lab/tg-auto-claim && ./run.sh
```

## 更新程式

```bash
cd ~/git-lab && git pull
```

---

## 注意事項

- **`config.ini` 和 `my_account.session` 等於你的帳號鑰匙**。別人拿到就能登入你的 Telegram，不要傳給任何人。
  想撤銷：Telegram → 設定 → 裝置 → 結束這個工作階段。
- **可能被封**：群組的 2.2 秒限制本來就是擋自動化。管理員如果發現有人每次都超快按下，可能把你踢出或列入禁止名單；Telegram 也可能限制頻繁自動操作的帳號。`config.ini` 的 `delay_ms` 是機器人發出訊息後等多久才按（預設 2600 = 2.6 秒）。
- **受保護內容轉不出去**：如果機器人設了禁止轉傳，程式不會繞過，只會在「儲存的訊息」留一則提醒，請到原對話自己看。
- **違規內容要自己看、自己通報**：群規寫明領到違規內容沒通報會一起被禁言。程式只負責登記和轉存，不會幫你檢查內容。
- 手機省電機制還是可能偶爾砍掉程式，這是 Termux 方案最不穩定的地方。如果常常停掉，可以考慮改用 VPS。
