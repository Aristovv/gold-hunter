import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

import server
from vk_chat_bot import Bot, VK, VKError, read_stats, report, DONUT_URL


class FakeVK:
    group_id = 123
    def __init__(self):
        self.sent = []
        self.buttons = []
        self.checked = []
        self.donor = False

    def is_don(self, uid):
        self.checked.append(uid)
        if isinstance(self.donor, Exception):
            raise self.donor
        return self.donor

    def send(self, message, text, *, link_button=None):
        self.sent.append((message["peer_id"], text))
        self.buttons.append(link_button)


def update(text="/инфа", uid=5, peer=2000000001, group=123):
    return {"type": "message_new", "group_id": group, "object": {"message": {
        "text": text, "from_id": uid, "peer_id": peer, "date": int(time.time()),
        "conversation_message_id": 8, "out": 0}}}


class TestBot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.vk = FakeVK()
        self.bot = Bot(self.vk, self.root / "game.db", self.root / "peer", 7)
        self.bot.event(update("/привязать", uid=7))
        self.vk.sent.clear()
        self.vk.buttons.clear()

    def test_owner_binding(self):
        self.assertEqual(self.bot.peer, 2000000001)
        self.bot.event(update("/привязать", uid=7, peer=2000000002))
        self.assertEqual(self.bot.peer, 2000000001)
        self.assertEqual(Bot(self.vk, "", self.root / "peer", 7).peer, 2000000001)
        b = Bot(self.vk, "", self.root / "other", 7)
        b.event(update("/привязать", uid=8))
        self.assertIsNone(b.peer)

    def test_wrong_chat_and_extra_arguments(self):
        for event in (update(peer=2000000010), update(peer=5), update("/инфа 7"),
                      update(uid=-123), update(group=999)):
            self.bot.event(event)
        self.assertFalse(self.vk.checked)
        self.assertFalse(self.vk.sent)

    def test_nondonor_no_read_and_cooldown(self):
        with patch("vk_chat_bot.read_stats") as read:
            self.bot.event(update())
            self.bot.event(update())
            read.assert_not_called()
        self.assertEqual(self.vk.checked, [5])
        self.assertIn("99 ₽", self.vk.sent[0][1])
        self.assertNotIn("https://", self.vk.sent[0][1])
        self.assertEqual(self.vk.buttons, [("⭐ Оформить PRO", DONUT_URL)])
        self.assertEqual(len(self.vk.sent), 1)

    def test_donor_can_read_only_own_stats(self):
        self.vk.donor = True
        stats = dict(name="Мой канал", subs=1234, views=5000, likes=321, cash=456)
        with patch("vk_chat_bot.read_stats", return_value=stats) as read:
            self.bot.event(update())
            read.assert_called_once_with(self.root / "game.db", 5)
            self.bot.recent.clear()
            self.vk.donor = False
            self.bot.event(update())
            read.assert_called_once()
        s = self.vk.sent[0][1]
        for x in ("Мой канал", "1 234", "5 000", "321", "456"):
            self.assertIn(x, s)
        self.assertIn("🔒", self.vk.sent[1][1])
        self.assertIsNone(self.vk.buttons[0])

    def test_inline_link_and_fallback(self):
        vk = VK("test", 123)
        message = update()["object"]["message"]
        with patch.object(vk, "call", return_value=1) as api:
            vk.send(message, "PRO", link_button=("⭐ Оформить PRO", DONUT_URL))
            params = api.call_args.kwargs
            keyboard = json.loads(params["keyboard"])
            self.assertTrue(keyboard["inline"])
            self.assertEqual(keyboard["buttons"][0][0]["action"], {
                "type": "open_link", "label": "⭐ Оформить PRO", "link": DONUT_URL})
            self.assertEqual(params["message"], "PRO")
        with patch.object(vk, "call", side_effect=[VKError("keyboard rejected"), 1]) as api:
            vk.send(message, "PRO", link_button=("⭐ Оформить PRO", DONUT_URL))
            first, second = [c.kwargs for c in api.call_args_list]
            self.assertNotIn("keyboard", second)
            self.assertIn(DONUT_URL, second["message"])
            self.assertEqual(first["random_id"], second["random_id"])

    def test_api_failure_no_data(self):
        self.vk.donor = VKError("unavailable")
        with patch("vk_chat_bot.read_stats") as read:
            self.bot.event(update())
            read.assert_not_called()
        self.assertIn("Попробуй позже", self.vk.sent[0][1])

    def test_current_stats_and_no_db_write(self):
        db = self.root / "game.db"
        now = time.time()
        p = server.new_player("vk:5", now - 60)
        p.update(name="Канал [id7|test]\n⭐", subs=1024, views=3000, likes=98, cash=1200)
        raw = json.dumps(p, ensure_ascii=False)
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE creators(uid TEXT PRIMARY KEY, data TEXT NOT NULL)")
            con.execute("CREATE TABLE admin_bans(uid TEXT PRIMARY KEY)")
            con.execute("INSERT INTO creators VALUES (?, ?)", ("vk:5", raw))
            con.execute("INSERT INTO admin_bans VALUES ('vk:8')")
        before = db.read_bytes()
        stats = read_stats(db, 5, now)
        self.assertEqual(stats["subs"], 1024)
        self.assertEqual(stats["cash"], 1200)
        self.assertNotIn("[id7", report(stats))
        self.assertIsNone(read_stats(db, 6, now))
        self.assertEqual(read_stats(db, 8, now), "blocked")
        self.assertEqual(db.read_bytes(), before)

    def test_membership_pagination_and_failure(self):
        vk = VK("test", 123)
        with patch.object(vk, "call", side_effect=[
            {"count": 1001, "items": list(range(1, 1001))},
            {"count": 1001, "items": [5555]},
        ]) as api, patch("vk_chat_bot.time.sleep"):
            self.assertTrue(vk.is_don(5555))
            self.assertEqual(api.call_args.kwargs["offset"], 1000)
            self.assertEqual(api.call_args.kwargs["filter"], "donut")
        with patch.object(vk, "call", return_value={"count": 0, "items": []}):
            self.assertFalse(vk.is_don(5))
        with patch.object(vk, "call", return_value={"count": 1, "items": []}):
            with self.assertRaises(VKError):
                vk.is_don(5)


if __name__ == "__main__":
    unittest.main()
