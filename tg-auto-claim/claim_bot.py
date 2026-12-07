#!/usr/bin/env python3
"""Telegram 自動登記 + 轉存到「儲存的訊息」。

用法：
    python claim_bot.py            # 正常執行（第一次會要你登入）
    python claim_bot.py --dialogs  # 列出你的群組／機器人和它們的 ID，方便填設定檔
    python claim_bot.py --test     # 只監聽、印出會按哪個按鈕，但不真的按

設定檔：同資料夾的 config.ini（從 config.example.ini 複製）。
"""

import argparse
import asyncio
import configparser
import logging
import os
import re
import sys
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

from telethon import TelegramClient, events, utils
from telethon.errors import (
    BotResponseTimeoutError,
    ChatForwardsRestrictedError,
    DataInvalidError,
    FloodWaitError,
    MessageIdInvalidError,
)
from telethon.tl import types as tl_types
from telethon.tl.functions.messages import GetBotCallbackAnswerRequest

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.ini")
LOG_PATH = os.path.join(HERE, "claim.log")

log = logging.getLogger("claim")


# ---------------------------------------------------------------- 設定 ----
def split_list(value):
    return [x.strip() for x in re.split(r"[,，\n]", value or "") if x.strip()]


def as_peer(value):
    """'-1001234' -> int；'@abc' 或 'abc' -> 'abc'。"""
    value = value.strip()
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    return value.lstrip("@")


def load_config():
    if not os.path.exists(CONFIG_PATH):
        sys.exit(
            "找不到 config.ini。請先執行：cp config.example.ini config.ini，"
            "再用 nano config.ini 填好內容。"
        )
    cp = configparser.ConfigParser()
    cp.read(CONFIG_PATH, encoding="utf-8")
    t = cp["telegram"]
    w = cp["watch"]
    b = cp["buttons"]
    s = cp["save"]
    try:
        api_id = int(t.get("api_id", "").strip())
    except ValueError:
        sys.exit("config.ini 的 api_id 要填數字（到 https://my.telegram.org 申請）。")
    api_hash = t.get("api_hash", "").strip()
    if not api_hash or api_hash.startswith("填"):
        sys.exit("config.ini 的 api_hash 還沒填。")
    return {
        "api_id": api_id,
        "api_hash": api_hash,
        "session": t.get("session_name", "my_account").strip() or "my_account",
        "groups": [as_peer(x) for x in split_list(w.get("groups", ""))],
        "senders": [as_peer(x) for x in split_list(w.get("senders", ""))],
        "trigger": split_list(w.get("trigger_keywords", "")),
        "include": split_list(b.get("include_keywords", "")),
        "exclude": split_list(b.get("exclude_keywords", "")),
        "delay_ms": max(0, b.getint("delay_ms", fallback=2600)),
        "delay_from": (b.get("delay_from", "message").strip().lower() or "message"),
        "poll_seconds": max(0.0, b.getfloat("poll_seconds", fallback=60)),
        "poll_interval": max(0.1, b.getfloat("poll_interval", fallback=0.4)),
        "watchdog_seconds": max(0.0, b.getfloat("watchdog_seconds", fallback=5)),
        "stall_seconds": max(10.0, b.getfloat("stall_seconds", fallback=60)),
        "dm_from": [as_peer(x) for x in split_list(s.get("forward_dm_from", ""))],
        "forward_enabled": s.getboolean("enabled", fallback=True),
    }


# -------------------------------------------------------------- 按鈕 ----
def iter_buttons(message):
    markup = message.reply_markup
    if not markup or not getattr(markup, "rows", None):
        return
    for row in markup.rows:
        for btn in row.buttons:
            yield btn


def start_payload(url):
    """t.me/SomeBot?start=XYZ -> ('SomeBot', 'XYZ')；不是 deep link 就回 None。"""
    try:
        u = urlparse(url)
    except ValueError:
        return None
    if u.scheme == "tg":
        q = parse_qs(u.query)
        if "domain" in q and "start" in q:
            return q["domain"][0], q["start"][0]
        return None
    if u.netloc.lower() not in ("t.me", "telegram.me", "www.t.me"):
        return None
    q = parse_qs(u.query)
    name = u.path.strip("/").split("/")[0]
    if name and "start" in q:
        return name, q["start"][0]
    return None


def button_kind(btn):
    """回傳 ('callback', data)、('url', url) 或 (其他類型名稱, None)。

    新版 Telethon（1.46+）的按鈕是 KeyboardInlineButton，種類放在 btn.type；
    舊版是 KeyboardButtonCallback / KeyboardButtonUrl。兩種都支援。
    """
    t = getattr(btn, "type", None)
    if t is not None and not isinstance(t, (str, int)):
        name = type(t).__name__
        if name == "InlineButtonTypeCallback":
            return "callback", t.data
        if name == "InlineButtonTypeUrl":
            return "url", t.url
        return name.replace("InlineButtonType", "").replace("ButtonType", ""), None
    name = type(btn).__name__
    if name == "KeyboardButtonCallback":
        return "callback", btn.data
    if name == "KeyboardButtonUrl":
        return "url", btn.url
    return name.replace("KeyboardButton", ""), None


def pick_button(message, cfg):
    """回傳 ('callback', (文字, data)) 或 ('start', (bot, payload))，找不到回 None。"""
    candidates = []
    for btn in iter_buttons(message):
        text = getattr(btn, "text", "") or ""
        if any(k in text for k in cfg["exclude"]):
            continue
        kind, value = button_kind(btn)
        if kind == "callback":
            candidates.append((text, ("callback", (text, value))))
        elif kind == "url":
            sp = start_payload(value)
            if sp:
                candidates.append((text, ("start", sp)))
    if not candidates:
        return None
    if cfg["include"]:
        for k in cfg["include"]:  # 關鍵字越前面越優先
            for text, action in candidates:
                if k in text:
                    return action
        return None
    return candidates[0][1]


def button_summary(message):
    out = []
    for btn in iter_buttons(message):
        kind = button_kind(btn)[0]
        out.append(f"[{kind}] {getattr(btn, 'text', '')}")
    return " | ".join(out) or "（沒有按鈕）"


def dispatch_id(text):
    m = re.search(r"群發編號\s*[:：]\s*([A-Za-z0-9]+)", text or "")
    return m.group(1) if m else "?"


# -------------------------------------------------------------- 主程式 ----
async def resolve_ids(client, peers, what):
    ids = set()
    for p in peers:
        try:
            ent = await client.get_entity(p)
        except Exception as e:  # noqa: BLE001
            sys.exit(f"找不到{what}「{p}」：{e}\n可以先用 --dialogs 查正確的 ID。")
        ids.add(utils.get_peer_id(ent))
        log.info("%s：%s（ID %s）", what, utils.get_display_name(ent) or p,
                 utils.get_peer_id(ent))
    return ids


async def list_dialogs(client):
    print(f"{'ID':>16}  類型    名稱")
    async for d in client.iter_dialogs():
        if d.is_user and not getattr(d.entity, "bot", False):
            continue  # 一般私人對話不列，避免太長
        kind = "機器人" if d.is_user else ("頻道" if d.is_channel and not d.is_group else "群組")
        uname = getattr(d.entity, "username", None)
        extra = f"  @{uname}" if uname else ""
        print(f"{d.id:>16}  {kind:<6}  {d.name}{extra}")


async def dialogs_main(cfg):
    client = TelegramClient(os.path.join(HERE, cfg["session"]),
                            cfg["api_id"], cfg["api_hash"])
    await client.start()
    try:
        await list_dialogs(client)
    finally:
        await client.disconnect()


async def run(cfg, test_mode):
    client = TelegramClient(os.path.join(HERE, cfg["session"]),
                            cfg["api_id"], cfg["api_hash"])
    await client.start()  # 第一次會問手機號碼和驗證碼
    me = await client.get_me()
    log.info("已登入：%s", utils.get_display_name(me))

    if not cfg["groups"]:
        sys.exit("config.ini 的 groups 還沒填。")
    group_ids = await resolve_ids(client, cfg["groups"], "群組")
    sender_ids = await resolve_ids(client, cfg["senders"], "發送者") if cfg["senders"] else set()
    dm_ids = await resolve_ids(client, cfg["dm_from"], "私訊來源") if cfg["dm_from"] else set()

    done = set()          # 已處理過的 (chat_id, msg_id)，避免重複按
    first_seen = {}       # (chat_id, msg_id) -> 第一次看到這則訊息的時間
    lock = asyncio.Lock()
    loop = asyncio.get_running_loop()

    async def process(msg, chat_id, get_input_chat, source=""):
        """回傳 True 表示已經處理（按了或確定不用再看）。"""
        text = msg.raw_text or ""
        key = (chat_id, msg.id)
        async with lock:
            if key not in first_seen:
                if len(first_seen) > 500:
                    first_seen.clear()
                first_seen[key] = loop.time()
            if key in done:
                return True
            action = pick_button(msg, cfg)
            if action is None:
                if not source:
                    log.info("偵測到群發 %s，但還沒有可按的按鈕：%s",
                             dispatch_id(text), button_summary(msg))
                return False
            done.add(key)
            btn_at = loop.time()

        kind, payload = action
        # 用 Telegram 伺服器的時間（只到秒）估計訊息送到手機時已經晚了多久
        ts = msg.edit_date or msg.date
        lag = (datetime.now(timezone.utc) - ts).total_seconds() if ts else float("nan")
        log.info("群發 %s：按鈕「%s」在訊息出現後 %.2f 秒出現%s（距伺服器時間約 %.1f 秒）",
                 dispatch_id(text), payload[0] if kind == "callback" else "連結",
                 btn_at - first_seen[key], source, lag)
        # delay_from = message：從訊息出現開始算；button：從按鈕出現開始算
        base = btn_at if cfg["delay_from"] == "button" else first_seen[key]
        wait = base + cfg["delay_ms"] / 1000 - loop.time()
        if wait > 0:
            await asyncio.sleep(wait)
        now = loop.time()
        timing = "訊息出現後 %.2f 秒、按鈕出現後 %.2f 秒" % (now - first_seen[key], now - btn_at)
        if test_mode:
            log.info("[測試] 群發 %s：會在%s按 %s", dispatch_id(text), timing,
                     payload[0] if kind == "callback" else f"/start {payload[1]}")
            return True
        log.info("群發 %s：%s，按下", dispatch_id(text), timing)
        try:
            if kind == "callback":
                t0 = loop.time()
                ans = await client(GetBotCallbackAnswerRequest(
                    peer=await get_input_chat(), msg_id=msg.id, data=payload[1]))
                log.info("群發 %s：已按「%s」（來回 %.2f 秒），回應：%s", dispatch_id(text),
                         payload[0], loop.time() - t0,
                         getattr(ans, "message", None) or "（無）")
            else:
                bot, start = payload
                await client.send_message(bot, f"/start {start}")
                log.info("群發 %s：已對 @%s 送出 /start %s", dispatch_id(text), bot, start)
        except BotResponseTimeoutError:
            # 機器人沒回應彈窗，不代表沒登記到
            log.info("群發 %s：已按「%s」（機器人沒有回應訊息）", dispatch_id(text),
                     payload[0])
        except (DataInvalidError, MessageIdInvalidError) as e:
            log.warning("群發 %s：按鈕已失效（%s）", dispatch_id(text), e)
        except FloodWaitError as e:
            log.warning("被 Telegram 限速，要等 %s 秒", e.seconds)
        except Exception as e:  # noqa: BLE001
            log.exception("群發 %s：按按鈕失敗：%s", dispatch_id(text), e)
        return True

    pending = {}          # 等待按鈕出現的群發：key -> 資料
    poller_task = [None]

    async def poller():
        """Telegram 不一定會推送「訊息被編輯」，所以主動去查按鈕出現了沒。
        所有等待中的群發合併成一個請求，避免請求太多被限速。"""
        try:
            while pending:
                await asyncio.sleep(cfg["poll_interval"])
                now = loop.time()
                by_chat = {}
                for key, p in list(pending.items()):
                    if key in done:
                        pending.pop(key, None)
                    elif now > p["until"]:
                        pending.pop(key, None)
                        log.info("群發 %s：%g 秒內都沒看到可按的按鈕",
                                 dispatch_id(p["text"]), cfg["poll_seconds"])
                    else:
                        by_chat.setdefault(key[0], []).append(key)
                for chat_id, keys in by_chat.items():
                    get_input_chat = pending[keys[0]]["get_input_chat"]
                    try:
                        ms = await client.get_messages(await get_input_chat(),
                                                       ids=[k[1] for k in keys])
                    except FloodWaitError as e:
                        log.warning("主動檢查被 Telegram 限速，等 %s 秒", e.seconds)
                        await asyncio.sleep(e.seconds + 1)
                        continue
                    except Exception as e:  # noqa: BLE001
                        log.warning("主動檢查失敗：%s", e)
                        continue
                    for k, m in zip(keys, ms):
                        p = pending.get(k)
                        if p is None:
                            continue
                        if m is None:
                            pending.pop(k, None)
                            log.info("群發 %s：訊息已被刪除", dispatch_id(p["text"]))
                        elif pick_button(m, cfg) is not None:
                            pending.pop(k, None)
                            asyncio.create_task(process(m, chat_id, p["get_input_chat"],
                                                        "（主動檢查發現）"))
        finally:
            poller_task[0] = None

    last_event_id = {}    # 群組 -> 收到推送的最新訊息 ID（看門狗用來判斷推送有沒有斷）

    def add_pending(key, text, get_input_chat):
        if cfg["poll_seconds"] > 0 and key not in pending:
            pending[key] = {"text": text, "get_input_chat": get_input_chat,
                            "until": loop.time() + cfg["poll_seconds"]}
            if poller_task[0] is None:
                poller_task[0] = asyncio.create_task(poller())

    async def handle_group(event):
        msg = event.message
        if msg.id > last_event_id.get(event.chat_id, 0):
            last_event_id[event.chat_id] = msg.id
        if sender_ids and msg.sender_id not in sender_ids:
            return
        text = msg.raw_text or ""
        if cfg["trigger"] and not any(k in text for k in cfg["trigger"]):
            if test_mode:  # 方便確認按鈕是不是放在別的訊息裡
                log.info("[測試] 機器人的其他訊息 %s：%s｜%s", msg.id,
                         text.replace("\n", " ")[:30], button_summary(msg))
            return
        if await process(msg, event.chat_id, event.get_input_chat):
            return
        add_pending((event.chat_id, msg.id), text, event.get_input_chat)

    async def handle_raw(update):
        # 任何新訊息（包含系統訊息）都算「有收到推送」
        if isinstance(update, (tl_types.UpdateNewChannelMessage, tl_types.UpdateNewMessage)):
            try:
                cid = utils.get_peer_id(update.message.peer_id)
            except Exception:  # noqa: BLE001
                return
            if cid in group_ids and update.message.id > last_event_id.get(cid, 0):
                last_event_id[cid] = update.message.id

    client.add_event_handler(handle_raw, events.Raw())
    client.add_event_handler(handle_group, events.NewMessage(chats=list(group_ids)))
    client.add_event_handler(handle_group, events.MessageEdited(chats=list(group_ids)))

    if cfg["forward_enabled"] and dm_ids:
        queue = asyncio.Queue()

        async def forward_one(event):
            mid = event.message.id
            for attempt in range(1, 6):
                try:
                    await client.forward_messages("me", event.message)
                    log.info("已轉存私訊 %s 到「儲存的訊息」", mid)
                    return
                except ChatForwardsRestrictedError:
                    # 對方開了禁止轉傳，不嘗試繞過，只留提醒
                    name = utils.get_display_name(await event.get_chat())
                    await client.send_message(
                        "me", f"⚠️ {name} 傳來受保護的內容（禁止轉傳），請到原對話查看。")
                    log.info("私訊 %s 受保護，無法轉傳，已留提醒", mid)
                    return
                except FloodWaitError as e:
                    log.warning("轉存私訊 %s 被限速，等 %s 秒再試", mid, e.seconds)
                    await asyncio.sleep(e.seconds + 1)
                except Exception as e:  # noqa: BLE001
                    log.warning("轉存私訊 %s 失敗（第 %s 次）：%s", mid, attempt, e)
                    await asyncio.sleep(2 * attempt)
            log.error("私訊 %s 轉存失敗，請到與機器人的對話手動查看", mid)

        async def forward_worker():
            while True:
                event = await queue.get()
                try:
                    await forward_one(event)
                finally:
                    queue.task_done()
                await asyncio.sleep(0.5)  # 一個一個慢慢轉，避免太密被拒絕

        async def handle_dm(event):
            if test_mode:
                log.info("[測試] 收到私訊 %s，會轉存", event.message.id)
                return
            await queue.put(event)

        asyncio.create_task(forward_worker())
        client.add_event_handler(
            handle_dm, events.NewMessage(chats=list(dm_ids), incoming=True))

    restart = [False]

    async def watchdog():
        """定期抓群組最新訊息：補抓 Telegram 沒推送的群發；推送斷掉就重新連線。"""
        peers = {gid: await client.get_input_entity(gid) for gid in group_ids}
        stale_since = {gid: None for gid in group_ids}
        for gid, peer in peers.items():  # 以開始時的最新訊息為起點
            ms = await client.get_messages(peer, limit=1)
            last_event_id[gid] = max(last_event_id.get(gid, 0), ms[0].id if ms else 0)
        while True:
            await asyncio.sleep(cfg["watchdog_seconds"])
            for gid, peer in peers.items():
                try:
                    ms = await client.get_messages(peer, limit=10)
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                    continue
                except Exception as e:  # noqa: BLE001
                    log.warning("看門狗檢查失敗：%s", e)
                    continue
                if not ms:
                    continue

                async def getter(peer=peer):
                    return peer
                now_utc = datetime.now(timezone.utc)
                for m in reversed(ms):
                    key = (gid, m.id)
                    if key in done or key in first_seen or key in pending:
                        continue
                    if sender_ids and m.sender_id not in sender_ids:
                        continue
                    text = m.raw_text or ""
                    if cfg["trigger"] and not any(k in text for k in cfg["trigger"]):
                        continue
                    if m.date and (now_utc - m.date).total_seconds() > 120:
                        continue
                    log.info("群發 %s：Telegram 沒推送，由看門狗補抓", dispatch_id(text))
                    if pick_button(m, cfg) is not None:
                        asyncio.create_task(process(m, gid, getter, "（看門狗補抓）"))
                    elif not await process(m, gid, getter, "（看門狗補抓）"):
                        add_pending(key, text, getter)

                # 只看一般訊息（系統訊息如「某某加入群組」不會觸發新訊息事件）
                newest = max((m.id for m in ms if isinstance(m, tl_types.Message)), default=0)
                if newest > last_event_id.get(gid, 0):
                    if stale_since[gid] is None:
                        stale_since[gid] = loop.time()
                    elif loop.time() - stale_since[gid] >= cfg["stall_seconds"]:
                        log.warning("群組超過 %g 秒有新訊息卻沒收到推送，重新連線",
                                    cfg["stall_seconds"])
                        restart[0] = True
                        await client.disconnect()
                        return
                else:
                    stale_since[gid] = None

    if cfg["watchdog_seconds"] > 0:
        asyncio.create_task(watchdog())

    log.info("開始監聽%s。按 Ctrl+C 結束。", "（測試模式，不會真的按）" if test_mode else "")
    await client.run_until_disconnected()
    return "restart" if restart[0] else None


def main():
    ap = argparse.ArgumentParser(description="Telegram 自動登記 + 轉存")
    ap.add_argument("--dialogs", action="store_true", help="列出群組／機器人 ID")
    ap.add_argument("--test", action="store_true", help="只看不按")
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s.%(msecs)03d %(message)s",
        datefmt="%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(),
                  logging.FileHandler(LOG_PATH, encoding="utf-8")],
    )
    logging.getLogger("telethon").setLevel(logging.WARNING)

    cfg = load_config()
    if args.dialogs:
        asyncio.run(dialogs_main(cfg))
        return
    try:
        if asyncio.run(run(cfg, args.test)) == "restart":
            sys.exit(75)  # run.sh 看到 75 會馬上重開
    except KeyboardInterrupt:
        sys.exit(130)  # 讓 run.sh 知道是使用者按 Ctrl+C，不要自動重開


if __name__ == "__main__":
    main()
