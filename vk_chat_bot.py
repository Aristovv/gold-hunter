"""Read-only VK community chat companion for Blogger. Python 3.10+.

This service never receives Mini App or VK payment secrets and cannot grant
in-game purchases. It gates the sender's own report on VK Donut membership.
Run next to the game server.py (see CHAT_BOT.md).
"""
import argparse
import hashlib
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys
import time
import unicodedata
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

LOG = logging.getLogger("blogger-chat")
API_URL = "https://api.vk.com/method/"
API_V = "5.199"
CHAT_MIN = 2_000_000_000
DONUT_URL = "https://vk.ru/blogger_game?w=donut_payment-244387159&levelId=5063"
GAME = "https://vk.ru/app54946097"


class VKError(Exception):
    pass


def json_request(url, data=None, timeout=15):
    body = urlencode(data).encode() if data is not None else None
    req = Request(url, data=body, headers={"User-Agent": "BloggerChat/1.0"})
    try:
        with urlopen(req, timeout=timeout) as response:
            result = json.load(response)
    except (OSError, ValueError):
        # Never log a request URL, response body, access token or LP key.
        raise VKError("VK network/response error") from None
    if not isinstance(result, dict):
        raise VKError("Invalid VK response")
    return result


class VK:
    def __init__(self, token, group_id):
        self.token, self.group_id = token, group_id

    def call(self, method, **params):
        result = json_request(API_URL + method, {**params, "v": API_V, "access_token": self.token})
        if "error" in result:
            error = result["error"]
            code = error.get("error_code", "?") if isinstance(error, dict) else "?"
            raise VKError(f"{method}: VK error {code if isinstance(code, int) else '?'}")
        if "response" not in result:
            raise VKError(f"{method}: missing response")
        return result["response"]

    def is_don(self, uid):
        # VK's documented groups.getMembers filter=donut lists current donors.
        # Single paid subscription level in this community (99 RUB/month).
        # No stale cache or local VIP flag is accepted as proof of payment.
        offset = 0
        while True:
            result = self.call("groups.getMembers", group_id=self.group_id,
                               filter="donut", count=1000, offset=offset)
            if not isinstance(result, dict):
                raise VKError("Invalid donor list")
            items, count = result.get("items"), result.get("count")
            if (not isinstance(items, list) or type(count) is not int or count < 0
                    or len(items) > 1000 or offset + len(items) > count):
                raise VKError("Invalid donor pagination")
            ids = [x.get("id") if isinstance(x, dict) else x for x in items]
            if any(type(x) is not int or x <= 0 for x in ids):
                raise VKError("Invalid donor ID")
            if uid in ids:
                return True
            offset += len(items)
            if offset >= count:
                return False
            if not items:
                raise VKError("Incomplete donor list")
            time.sleep(.35)

    def send(self, message, text, *, link_button=None):
        # Stable random_id across re-delivery of the same VK event.
        peer, uid = message["peer_id"], message["from_id"]
        cmid = message.get("conversation_message_id") or message.get("id")
        key = f"{self.group_id}:{peer}:{uid}:{cmid}"
        random_id = int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], "big") % 2147483646 + 1
        params = dict(peer_id=peer, message=text, random_id=random_id, disable_mentions=1)
        if type(message.get("conversation_message_id")) is int and message["conversation_message_id"] > 0:
            params["forward"] = json.dumps({
                "peer_id": peer, "conversation_message_ids": [message["conversation_message_id"]], "is_reply": True
            })
        if link_button is not None:
            label, link = link_button
            params["keyboard"] = json.dumps({
                "inline": True,
                "buttons": [[{"action": {"type": "open_link", "label": label, "link": link}}]],
            }, ensure_ascii=False)
            try:
                return self.call("messages.send", **params)
            except VKError:
                # Preserve the payment link if this chat rejects inline keyboards.
                LOG.warning("Unable to send inline button; using text link")
                del params["keyboard"]
                params["message"] = text + "\n\nОформить подписку: " + link
        return self.call("messages.send", **params)

    def poll_server(self):
        result = self.call("groups.getLongPollServer", group_id=self.group_id)
        if not isinstance(result, dict):
            raise VKError("Invalid Long Poll setup")
        url = urlsplit(str(result.get("server", "")))
        host = url.hostname or ""
        if (url.scheme != "https" or url.username or url.password or url.port not in (None, 443)
                or not any(host == d or host.endswith("." + d) for d in ("vk.com", "vk.ru", "vk.me"))):
            raise VKError("Unexpected Long Poll host")
        if not result.get("key") or "ts" not in result:
            raise VKError("Missing Long Poll parameters")
        return result

    @staticmethod
    def poll(state):
        query = urlencode(dict(act="a_check", key=state["key"], ts=state["ts"], wait=25))
        return json_request(state["server"] + ("&" if "?" in state["server"] else "?") + query, timeout=35)


def read_stats(db_path, vk_id, now=None):
    """Project game growth in memory (exact game functions); never save state."""
    # Import the deployed game implementation, but not its execution entrypoint.
    import server
    if type(vk_id) is not int or vk_id <= 0:
        raise ValueError("Invalid VK ID")
    uid = "vk:" + str(vk_id)
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True, timeout=5) as db:
        db.execute("PRAGMA query_only=ON")
        db.row_factory = sqlite3.Row
        if server.banned(db, uid):
            return "blocked"
        row = db.execute("SELECT data FROM creators WHERE uid=?", (uid,)).fetchone()
        if row is None:
            return None
        p = json.loads(row["data"])
        server.refresh(p, time.time() if now is None else now)
        server.collect_debt(p)
    name = p["name"]
    # Don't allow a player-chosen name to insert extra lines or VK mention markup.
    name = "".join(c for c in name if unicodedata.category(c) not in ("Cc", "Cf", "Cs"))
    name = " ".join(name.split()).replace("[", "［").replace("]", "］")[:80] or "Мой канал"
    return dict(name=name, **{k: int(p[k]) for k in ("subs", "views", "likes", "cash")})


def report(stats):
    def fmt(n):
        return f"{n:,}".replace(",", " ")
    return ("📊 Статистика твоего канала\n\n"
            f"🎬 Название: {stats['name']}\n"
            f"👥 Подписчики: {fmt(stats['subs'])}\n"
            f"👁 Просмотры: {fmt(stats['views'])}\n"
            f"❤️ Лайки: {fmt(stats['likes'])}\n"
            f"💰 Деньги: {fmt(stats['cash'])} игровых ₽\n\n"
            "⭐ Доступ по подписке VK Donut")


class Bot:
    def __init__(self, vk, db_path, state_file, owner_id):
        self.vk, self.db_path, self.state_file, self.owner_id = vk, db_path, Path(state_file), owner_id
        self.peer = None
        self.recent = {}
        if self.state_file.exists():
            peer = int(self.state_file.read_text().strip())
            if peer <= CHAT_MIN:
                raise ValueError("Invalid bound chat")
            self.peer = peer

    def bind(self, peer):
        # Binding is one-time and available only to the owner's authenticated VK ID.
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        with self.state_file.open("x", encoding="ascii") as f:
            f.write(str(peer) + "\n")
        self.peer = peer
        LOG.info("Official chat bound")

    def event(self, event):
        if not isinstance(event, dict) or event.get("type") != "message_new" or event.get("group_id") != self.vk.group_id:
            return
        obj = event.get("object")
        m = obj.get("message") if isinstance(obj, dict) else None
        if not isinstance(m, dict):
            return
        uid, peer = m.get("from_id"), m.get("peer_id")
        if (type(uid) is not int or uid <= 0 or type(peer) is not int or peer <= CHAT_MIN
                or m.get("out") or not (m.get("id") or m.get("conversation_message_id"))):
            return
        date = m.get("date")
        if type(date) is not int or abs(time.time() - date) > 300:
            return
        if not isinstance(m.get("text"), str):
            return
        command = m["text"].strip().casefold()
        if command == "/привязать" and uid == self.owner_id and self.peer is None:
            self.bind(peer)
            self.vk.send(m, "✅ Официальный чат привязан. Команда /инфа готова к проверке.")
            return
        if peer != self.peer or command != "/инфа":
            return
        now = time.monotonic()
        # At most one reply per user per 20 seconds; bounded memory.
        self.recent = {k: t for k, t in self.recent.items() if now - t < 20}
        if uid in self.recent:
            return
        self.recent[uid] = now
        link_button = None
        try:
            if not self.vk.is_don(uid):
                reply = ("🔒 Команда /инфа доступна только PRO-блогерам.\n\n"
                         "⭐ PRO-подписка — 99 ₽ в месяц.\n"
                         "📊 Подробная статистика твоего канала прямо в чате.")
                link_button = ("⭐ Оформить PRO", DONUT_URL)
            else:
                stats = read_stats(self.db_path, uid)
                if stats is None:
                    reply = f"🎬 Твой игровой аккаунт ещё не найден. Открой игру: {GAME}"
                elif stats == "blocked":
                    reply = "Твой игровой аккаунт заблокирован. Обратись в поддержку сообщества."
                else:
                    reply = report(stats)
        except (VKError, sqlite3.Error, OSError, ValueError, KeyError, TypeError):
            LOG.warning("Unable to verify donor or load game stats")
            reply = "⚠️ Не удалось проверить подписку или получить статистику. Попробуй позже."
        if link_button is not None:
            self.vk.send(m, reply, link_button=link_button)
        else:
            self.vk.send(m, reply)

    def run(self):
        state = None
        delay = 1
        while True:
            try:
                if state is None:
                    state = self.vk.poll_server()
                result = self.vk.poll(state)
                if "failed" in result:
                    if result["failed"] == 1 and "ts" in result:
                        state["ts"] = result["ts"]
                    else:
                        state = None
                    time.sleep(1)
                    continue
                if "ts" not in result or not isinstance(result.get("updates"), list):
                    raise VKError("Invalid Long Poll update")
                state["ts"] = result["ts"]
                for event in result["updates"]:
                    try:
                        self.event(event)
                    except (VKError, OSError, ValueError):
                        LOG.warning("Unable to handle VK update")
                delay = 1
            except (VKError, OSError, ValueError):
                LOG.warning("Long Poll unavailable; reconnecting")
                state = None
                time.sleep(delay)
                delay = min(delay * 2, 60)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Read-only setup check, no messages sent")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    token = os.environ.get("BLOGGER_CHAT_TOKEN", "").strip()
    if not token:
        sys.exit("Set BLOGGER_CHAT_TOKEN in a private environment file.")
    group_id = int(os.environ["BLOGGER_CHAT_GROUP_ID"])
    owner_id = int(os.environ["BLOGGER_CHAT_OWNER_ID"])
    if group_id <= 0 or owner_id <= 0:
        sys.exit("Invalid community/owner ID.")
    db_path = Path(os.environ.get("BLOGGER_DB", "/var/lib/gospodstvo/blogger.db"))
    state_file = Path(os.environ.get("BLOGGER_CHAT_STATE", "/var/lib/blogger-chat/peer"))
    vk = VK(token, group_id)
    bot = Bot(vk, db_path, state_file, owner_id)
    if args.check:
        try:
            vk.poll_server()
            # This validates API response/access, not a real paid subscription.
            print("Long Poll: OK")
            print("VK Donut list: OK; owner listed =", vk.is_don(owner_id))
            read_stats(db_path, owner_id)
            print("Game database: OK (read-only)")
        except (VKError, sqlite3.Error, OSError, ValueError, KeyError, TypeError):
            sys.exit("Setup check failed. Verify community token, Long Poll, Donut and game database.")
    else:
        LOG.info("Blogger chat bot starting (read-only game access)")
        bot.run()


if __name__ == "__main__":
    main()
