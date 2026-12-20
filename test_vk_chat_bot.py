import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

import server
from vk_chat_bot import (Bot, VK, VKError, read_stats, report, DONUT_URL,
                         read_ranking, ranking_report, GrowthHistory,
                         growth_report, forecast_report, DAY, HISTORY_TTL)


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

    def test_new_commands_are_gated_and_no_history_for_nondonor(self):
        for command in ("/топ", "/рост", "/прогноз"):
            self.bot.recent.clear()
            with patch("vk_chat_bot.read_stats") as read, patch("vk_chat_bot.read_ranking") as rank:
                self.bot.event(update(command))
                read.assert_not_called()
                rank.assert_not_called()
            self.assertIn(command, self.vk.sent[-1][1])
            self.assertEqual(self.vk.buttons[-1], ("⭐ Оформить PRO", DONUT_URL))
        self.assertFalse(self.bot.history.path.exists())

    def test_pro_help_public_no_database_or_membership(self):
        self.bot.event(update("/про"))
        self.assertEqual(self.vk.checked, [])
        self.assertIn("/прогноз", self.vk.sent[0][1])
        self.assertIn("3 дней", self.vk.sent[0][1])
        self.assertFalse(self.bot.history.path.exists())

    def test_new_commands_bound_chat_only(self):
        for command in ("/топ", "/рост", "/прогноз", "/про"):
            self.bot.event(update(command, peer=2000000002))
            self.bot.event(update(command + " 42"))
        self.assertFalse(self.vk.sent)

    def test_rank_matches_game_and_excludes_demo_banned_and_private_data(self):
        db = self.root / "game.db"
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE creators(uid TEXT PRIMARY KEY, data TEXT NOT NULL, subscribers INTEGER)")
            con.execute("CREATE TABLE admin_bans(uid TEXT PRIMARY KEY)")
            players = [("vk:5", 400), ("vk:2", 400), ("vk:7", 100), ("vk:8", 99999),
                       ("demo:1", 999999)] + [(f"vk:{i}", 200) for i in range(10, 25)]
            con.executemany("INSERT INTO creators VALUES (?,?,?)",
                            [(uid, json.dumps({"name": uid, "cash": 777777}), subs)
                             for uid, subs in players])
            con.execute("INSERT INTO admin_bans VALUES ('vk:8')")
        before = db.read_bytes()
        rank = read_ranking(db, 5)
        self.assertEqual(rank["place"], 2)
        self.assertEqual(len(rank["entries"]), 10)
        self.assertEqual(rank["total"], 18)
        self.assertTrue(rank["entries"][1]["mine"])
        self.assertEqual(read_ranking(db, 7)["place"], 18)
        self.assertEqual(read_ranking(db, 8), "blocked")
        self.assertIsNone(read_ranking(db, 9))
        out = ranking_report(rank)
        self.assertNotIn("777777", out)
        self.assertNotIn("demo", out)
        self.assertNotIn("vk:8", out)
        self.assertEqual(db.read_bytes(), before)

    def test_growth_history_real_changes_isolation_and_retention(self):
        h = GrowthHistory(self.root / "growth.sqlite3")
        t = 1728000
        stats = dict(name="A", subs=10, views=100, likes=3, cash=555)
        self.assertIsNone(h.sample(5, stats, t))
        changed = dict(stats, subs=15, views=140, likes=7)
        self.assertIsNone(h.sample(8, changed, t+DAY))
        elapsed, changes = h.sample(5, changed, t+DAY)
        self.assertEqual(elapsed, DAY)
        self.assertEqual(changes, {"subs": 5, "views": 40, "likes": 4})
        self.assertIn("+5", growth_report(changed, (elapsed, changes)))
        self.assertIn("≈ 20 (+5)", forecast_report(changed, (elapsed, changes)))
        self.assertIn("не гарантированный", forecast_report(changed, (elapsed, changes)))
        self.assertIn("не менее часа", forecast_report(changed, (10, changes)))
        with sqlite3.connect(h.path) as con:
            self.assertEqual(len(con.execute("SELECT * FROM samples").fetchall()), 3)
            self.assertNotIn("cash", [r[1] for r in con.execute("PRAGMA table_info(samples)")])
        h.sample(5, changed, t+DAY+10)
        with sqlite3.connect(h.path) as con:
            self.assertEqual(len(con.execute("SELECT * FROM samples").fetchall()), 3)
        h.forget(8)
        h.prune(t+HISTORY_TTL+DAY+1)
        with sqlite3.connect(h.path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 0)

    def test_donor_growth_and_forecast_use_same_sender_and_history(self):
        self.vk.donor = True
        stats = dict(name="A", subs=10, views=100, likes=3, cash=555)
        with patch("vk_chat_bot.read_stats", return_value=stats) as read:
            self.bot.event(update("/рост"))
            self.assertIn("Первый замер", self.vk.sent[-1][1])
            self.assertIsNone(self.vk.buttons[-1])
            self.bot.recent.clear()
            self.bot.event(update("/прогноз"))
            self.assertIn("не менее часа", self.vk.sent[-1][1])
            self.assertEqual(read.call_count, 2)
            for call in read.call_args_list:
                self.assertEqual(call.args, (self.root / "game.db", 5))
        self.bot.recent.clear()
        self.vk.donor = False
        with patch("vk_chat_bot.read_stats") as read:
            self.bot.event(update("/рост"))
            read.assert_not_called()
        self.assertIn("🔒", self.vk.sent[-1][1])

    def test_donor_rank_and_history_failure_do_not_break_info(self):
        self.vk.donor = True
        with patch("vk_chat_bot.read_ranking", return_value={"entries": [], "place": 1, "total": 1}) as rank:
            self.bot.event(update("/топ"))
            rank.assert_called_once_with(self.root / "game.db", 5)
            self.assertIn("#1", self.vk.sent[-1][1])
        stats = dict(name="A", subs=10, views=100, likes=3, cash=555)
        self.bot.recent.clear()
        with patch("vk_chat_bot.read_stats", return_value=stats), patch.object(
            self.bot.history, "sample", side_effect=sqlite3.OperationalError("history error")):
            self.bot.event(update("/рост"))
            self.assertIn("Попробуй позже", self.vk.sent[-1][1])
            self.bot.recent.clear()
            self.bot.event(update("/инфа"))
            self.assertIn("Статистика твоего канала", self.vk.sent[-1][1])

    def test_complimentary_owner_access_and_no_other_bypass(self):
        stats = dict(name="Канал владельца", subs=10, views=100, likes=3, cash=555)
        with patch("vk_chat_bot.read_stats", return_value=stats) as read:
            self.bot.event(update("/инфа", uid=7))
            read.assert_called_once_with(self.root / "game.db", 7)
            self.assertIn("доступ владельца", self.vk.sent[-1][1])
            self.assertFalse(self.vk.checked)
            self.bot.recent.clear()
            self.bot.event(update("/рост", uid=7))
            self.assertIn("Первый замер", self.vk.sent[-1][1])
            self.bot.recent.clear()
            self.bot.event(update("/прогноз", uid=7))
            self.assertIn("не менее часа", self.vk.sent[-1][1])
        self.bot.recent.clear()
        with patch("vk_chat_bot.read_ranking", return_value={"entries": [], "place": 1, "total": 1}) as rank:
            self.bot.event(update("/топ", uid=7))
            rank.assert_called_once_with(self.root / "game.db", 7)
        self.assertFalse(self.vk.checked)
        self.bot.recent.clear()
        with patch("vk_chat_bot.read_stats") as read:
            self.bot.event(update("/инфа", uid=8))
            read.assert_not_called()
        self.assertEqual(self.vk.checked, [8])
        self.assertIn("🔒", self.vk.sent[-1][1])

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


