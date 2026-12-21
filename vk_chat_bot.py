"""Read-only VK community chat companion for Blogger. Python 3.10+.

This service never receives Mini App or VK payment secrets and cannot grant
in-game purchases. It gates the sender's own reports and public ranking on VK Donut membership.
Run next to the game server.py (see CHAT_BOT.md).
"""
import argparse
from contextlib import closing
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
DONUT_URL = "https://vk.cc/d58SY1"
GAME = "https://vk.ru/app54946097"
DETAIL_COMMANDS = frozenset(("/аналитика", "/рекорд", "/совет", "/достижения"))
PRO_COMMANDS = frozenset(("/инфа", "/топ", "/рост", "/прогноз", "/сравнение")) | DETAIL_COMMANDS
GROWTH_KEYS = ("subs", "views", "likes")
DAY = 86400
HISTORY_TTL = 3 * DAY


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


def read_player(db_path, vk_id, now=None):
    """Project game growth in memory (exact game functions); never save state."""
    # Import the deployed game implementation, but not its execution entrypoint.
    import server
    if type(vk_id) is not int or vk_id <= 0:
        raise ValueError("Invalid VK ID")
    uid = "vk:" + str(vk_id)
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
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
    return p


def read_stats(db_path, vk_id, now=None):
    p = read_player(db_path, vk_id, now)
    if p is None or p == "blocked":
        return p
    return dict(name=safe_name(p["name"]), **{k: int(p[k]) for k in ("subs", "views", "likes", "cash")})


def safe_name(name):
    # Prevent extra lines, invisible controls and VK mention markup.
    name = "".join(c for c in name if unicodedata.category(c) not in ("Cc", "Cf", "Cs"))
    return " ".join(name.split()).replace("[", "［").replace("]", "］")[:80] or "Мой канал"


def fmt(n):
    return f"{n:,}".replace(",", " ")


def report(stats, *, owner=False):
    return ("📊 Статистика твоего канала\n\n"
            f"🎬 Название: {stats['name']}\n"
            f"👥 Подписчики: {fmt(stats['subs'])}\n"
            f"👁 Просмотры: {fmt(stats['views'])}\n"
            f"❤️ Лайки: {fmt(stats['likes'])}\n"
            f"💰 Деньги: {fmt(stats['cash'])} игровых ₽\n\n"
            + ("⭐ PRO — доступ владельца" if owner else "⭐ Доступ по подписке VK Donut"))



def read_ranking(db_path, vk_id):
    """Match the game's public all-time ranking, with no private balances."""
    if type(vk_id) is not int or vk_id <= 0:
        raise ValueError("Invalid VK ID")
    uid = "vk:" + str(vk_id)
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    eligible = "uid LIKE 'vk:%' AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=creators.uid)"
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        db.row_factory = sqlite3.Row
        if db.execute("SELECT 1 FROM admin_bans WHERE uid=?", (uid,)).fetchone():
            return "blocked"
        player = db.execute("SELECT subscribers FROM creators WHERE uid=?", (uid,)).fetchone()
        if player is None:
            return None
        rows = db.execute(f"SELECT uid,data,subscribers FROM creators WHERE {eligible} "
                          "ORDER BY subscribers DESC, uid ASC LIMIT 10").fetchall()
        rank = db.execute(f"SELECT COUNT(*) FROM creators WHERE {eligible} "
                          "AND (subscribers>? OR (subscribers=? AND uid<?))",
                          (player["subscribers"], player["subscribers"], uid)).fetchone()[0] + 1
        total = db.execute(f"SELECT COUNT(*) FROM creators WHERE {eligible}").fetchone()[0]
        return dict(place=rank, total=total, own_subs=int(player["subscribers"]), entries=[
            dict(name=safe_name(json.loads(r["data"])["name"]),
                 subs=int(r["subscribers"]), mine=r["uid"] == uid) for r in rows])


def ranking_report(ranking):
    lines = ["🏆 Топ блогеров по подписчикам", ""]
    for i, row in enumerate(ranking["entries"], 1):
        marker = ("🥇", "🥈", "🥉")[i-1] if i <= 3 else f"{i}."
        mine = " (ты)" if row["mine"] else ""
        lines.append(f"{marker} {row['name']}{mine} — {fmt(row['subs'])}")
    lines += ["", f"Твоё место: #{fmt(ranking['place'])} из {fmt(ranking['total'])}",
              "⭐ PRO-блогер"]
    return "\n".join(lines)


class GrowthHistory:
    """Short-lived, opt-in analytics samples in the bot's own StateDirectory.

    Never write to the game DB. Keep only the sender ID, time and three totals.
    At most one sample/hour, retained for three days.
    """
    def __init__(self, path):
        self.path = Path(path)

    def prune(self, now):
        if not self.path.exists():
            return
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("DELETE FROM samples WHERE ts < ?", (now - HISTORY_TTL,))

    def forget(self, uid):
        if self.path.exists():
            with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
                db.execute("PRAGMA secure_delete=ON")
                db.execute("DELETE FROM samples WHERE uid=?", (uid,))

    def sample(self, uid, stats, now):
        now = int(now)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS samples (
                uid INTEGER NOT NULL, hour INTEGER NOT NULL, ts INTEGER NOT NULL,
                subs INTEGER NOT NULL, views INTEGER NOT NULL, likes INTEGER NOT NULL,
                PRIMARY KEY(uid, hour))""")
            db.execute("DELETE FROM samples WHERE ts < ?", (now - HISTORY_TTL,))
            # Prefer a baseline near 24 hours ago; partial periods are labelled.
            prev = db.execute(
                "SELECT ts,subs,views,likes FROM samples WHERE uid=? AND ts < ? "
                "AND ts >= ? ORDER BY ABS(ts-?), ts DESC LIMIT 1",
                (uid, now, now - HISTORY_TTL, now - DAY)).fetchone()
            db.execute("INSERT OR IGNORE INTO samples VALUES (?,?,?,?,?,?)",
                       (uid, now // 3600, now, *(stats[k] for k in GROWTH_KEYS)))
        if prev is None:
            return None
        return now - prev[0], {k: stats[k] - prev[i+1] for i, k in enumerate(GROWTH_KEYS)}


def duration_label(seconds):
    if seconds < 60:
        return "менее минуты"
    hours, minutes = divmod(seconds // 60, 60)
    return (f"{hours} ч {minutes} мин" if hours else f"{minutes} мин")


def growth_report(stats, history):
    head = f"📈 Рост канала «{stats['name']}»"
    if history is None:
        return head + "\n\nПервый замер сохранён! Повтори /рост позже, чтобы увидеть изменения. Замеры хранятся до 3 дней."
    elapsed, growth = history
    lines = [head, "", f"За {duration_label(elapsed)} между замерами:"]
    for key, label in zip(GROWTH_KEYS, ("👥 Подписчики", "👁 Просмотры", "❤️ Лайки")):
        v = growth[key]
        lines.append(f"{label}: {'+' if v > 0 else ''}{fmt(v)}")
    return "\n".join(lines + ["", "⭐ PRO-блогер"])


def forecast_report(stats, history):
    head = f"🔮 Прогноз канала «{stats['name']}»"
    if history is None or history[0] < 3600:
        return head + "\n\nДля прогноза нужны два замера с интервалом не менее часа. Повтори /прогноз позже. Замеры хранятся до 3 дней."
    elapsed, growth = history
    lines = [head, "", "Оценка на следующие 24 часа:", ""]
    for key, label in zip(GROWTH_KEYS, ("👥 Подписчики", "👁 Просмотры", "❤️ Лайки")):
        current = stats[key]
        projected = max(0, current + round(growth[key] * DAY / elapsed))
        delta = projected - current
        lines.append(f"{label}: ≈ {fmt(projected)} ({'+' if delta > 0 else ''}{fmt(delta)})")
    return "\n".join(lines + ["", f"По темпу за {duration_label(elapsed)} между замерами.",
                              "Это ориентир, а не гарантированный результат."])



def percent(num, den):
    return f"{100 * num / den:.2f}".replace(".", ",") + "%" if den > 0 else "—"


def analytics_report(p, server):
    views, likes, comments, count = (int(p[k]) for k in ("views", "likes", "comments", "count"))
    lines = [f"📊 Аналитика канала «{safe_name(p['name'])}»", "",
             f"🎬 Всего публикаций: {fmt(count)}",
             f"👁 Просмотры: {fmt(views)}",
             f"❤️ Лайки: {fmt(likes)}",
             f"💬 Комментарии: {fmt(comments)}",
             f"👍 Лайков на 100 просмотров: {percent(likes, views)}",
             f"💬 Комментариев на 100 просмотров: {percent(comments, views)}",
             f"📈 Вовлечённость (реакции / просмотры): {percent(likes + comments, views)}",
             f"Среднее число просмотров на публикацию: {fmt(round(views / count)) if count > 0 else '—'}"]
    # Existing public analytics calculation; never reveal retention goals,
    # hidden quality/outcomes or future targets before the game exposes them.
    sources = {}
    covered_views = coverage = weighted_retention = retention_views = retention_posts = 0
    for v in p["posts"]:
        info = server.video_analytics(v)
        if not info or v["views"] <= 0:
            continue
        coverage += 1
        covered_views += v["views"]
        for key, value in info["sources"].items():
            sources[key] = sources.get(key, 0) + value
        retention = info.get("retention")
        if retention is not None:
            weighted_retention += retention * v["views"]
            retention_views += v["views"]
            retention_posts += 1
    if covered_views:
        lines += ["", f"Источники (публикаций: {fmt(coverage)}, просмотров: {fmt(covered_views)}):"]
        for k, label in (("recommendations", "Рекомендации"), ("search", "Поиск"),
                         ("followers", "Подписчики"), ("promotion", "Продвижение")):
            if k in sources:
                lines.append(f"• {label}: {percent(sources[k], covered_views)}")
    if retention_views:
        lines.append(f"⏱ Удержание: {weighted_retention / retention_views:.1f}% (публикаций с данными: {retention_posts}; взвешено по просмотрам)".replace(".", ","))
    if not covered_views:
        lines += ["", "По сохранённым публикациям пока нет данных об источниках просмотров."]
    if not retention_views:
        lines.append("Удержание: пока недостаточно данных.")
    return "\n".join(lines + ["", "⭐ PRO-блогер"])


def records_report(p):
    lines = [f"🏅 Рекорды канала «{safe_name(p['name'])}»", "",
             f"👥 Максимум подписчиков: {fmt(int(p['subs_peak']))}",
             f"⚔ Победы в батлах: {fmt(int(p.get('battle_wins', 0)))}"]
    posts = p["posts"]
    if not posts:
        lines += ["", "Пока нет сохранённых публикаций для сравнения."]
    else:
        lines += ["", f"Лучшие показатели сохранённых публикаций ({len(posts)}):"]
        for metric, label in (("views", "👁 Просмотры"), ("likes", "❤️ Лайки"), ("subs", "👥 Новые подписчики")):
            best = max(posts, key=lambda v: int(v[metric]))
            lines.append(f"{label}: {fmt(int(best[metric]))} — «{safe_name(best['title'])}»")
    return "\n".join(lines + ["", "⭐ PRO-блогер"])


def comparison_report(ranking):
    if not ranking["entries"]:
        raise ValueError("Empty ranking")
    leader = ranking["entries"][0]
    own = ranking["own_subs"]
    lead = leader["subs"]
    lines = ["🏆 Сравнение с лидером рейтинга", "",
             f"Твоё место: #{fmt(ranking['place'])} из {fmt(ranking['total'])}",
             f"Твои подписчики: {fmt(own)}",
             f"Лидер: {leader['name']} — {fmt(lead)} подписчиков"]
    if leader["mine"]:
        lines += ["", "🥇 Ты уже на первом месте!"]
    elif lead == own:
        lines += ["", "У вас одинаковое число подписчиков. Чтобы обойти текущего лидера, нужен как минимум один дополнительный подписчик, если его результат не изменится."]
    else:
        lines += ["", f"До результата лидера: {fmt(lead - own)} подписчиков",
                  f"Твой результат относительно лидера: {percent(own, lead)}"]
    return "\n".join(lines + ["", "Данные сохранённого рейтинга игры.", "⭐ PRO-блогер"])


def advice_report(p, server, now):
    current = server.GEAR[p["gear"]]
    short = server.lookup(server.FORMATS, "short")
    cost = server.energy_cost(p, short)
    lines = [f"💡 Советы каналу «{safe_name(p['name'])}»", "",
             f"🔋 Энергия: {p['energy']}/100", f"🎙 Оборудование: {current['name']}", ""]
    if p["energy"] < cost:
        lines.append("• Дождись восстановления энергии для следующего ролика.")
    else:
        trend_ids = server.trend(now)
        trends = [g["name"] for g in server.GENRES if g["id"] in trend_ids]
        lines.append(f"• Попробуй короткий ролик в одном из текущих трендов: {', '.join(trends)}.")
    next_index = p["gear"] + 1
    if next_index < len(server.GEAR):
        gear = server.GEAR[next_index]
        missing = max(0, gear["price"] - p["cash"])
        if missing:
            lines.append(f"• Накопи ещё {fmt(int(missing))} игровых ₽ на «{gear['name']}».")
        else:
            lines.append(f"• Тебе уже хватает игровых денег на «{gear['name']}» ({fmt(gear['price'])} ₽).")
    if not p["daily_claimed"]:
        remaining = max(0, 3 - p["daily_count"])
        lines.append(f"• До ежедневного задания осталось публикаций: {remaining}." if remaining
                     else "• Ежедневное задание выполнено — забери награду в игре.")
    peak = p["subs_peak"]
    goal = next((a for a in server.PLAQUES if peak < a["minimum"]), None)
    if goal:
        lines.append(f"• Следующая награда «{goal['name']}»: набери ещё {fmt(goal['minimum'] - p['subs'])} подписчиков.")
    return "\n".join(lines + ["", "Рекомендации не гарантируют рост.", "⭐ PRO-блогер"])


def achievements_report(p, server):
    peak = max(p["subs"], p["subs_peak"])
    plaques = server.PLAQUES
    earned = set(p.get("plaques_seen", []))
    unlocked = [a for a in plaques if a["id"] in earned or peak >= a["minimum"]]
    lines = [f"🏆 Достижения канала «{safe_name(p['name'])}»", "",
             f"Награды студии: {len(unlocked)}/{len(plaques)}"]
    for a in plaques:
        ready = a in unlocked
        lines.append(f"{'✅' if ready else '🔒'} {a['name']} — {fmt(a['minimum'])} подписчиков")
    claimed = set(p.get("milestones", []))
    milestones = server.MILESTONES
    ready = [(n, reward) for n, reward in milestones if n <= peak and n not in claimed]
    locked = next((n for n, _ in milestones if n > peak), None)
    lines += ["", f"🎁 Денежные награды получены: {sum(n in claimed for n, _ in milestones)}/{len(milestones)}"]
    if ready:
        lines.append(f"Доступно к получению в игре: {len(ready)} ({fmt(sum(r for _, r in ready))} игровых ₽).")
    if locked is not None:
        lines.append(f"Следующая закрытая награда: {fmt(locked)} подписчиков.")
    return "\n".join(lines + ["", "⭐ PRO-блогер"])


def read_detail_report(db_path, vk_id, command, now=None):
    import server
    now = time.time() if now is None else now
    p = read_player(db_path, vk_id, now)
    if p is None or p == "blocked":
        return p
    if command == "/аналитика":
        return analytics_report(p, server)
    if command == "/рекорд":
        return records_report(p)
    if command == "/совет":
        return advice_report(p, server, now)
    if command == "/достижения":
        return achievements_report(p, server)
    raise ValueError("Unknown detail command")


PRO_HELP = ("⭐ PRO-блогер — 99 ₽ в месяц\n\n"
            "📊 /инфа — статистика твоего канала.\n"
            "🏆 /топ — топ-10 и твоё место.\n"
            "📈 /рост — изменения между замерами.\n"
            "🔮 /прогноз — оценка роста на 24 часа.\n"
            "📊 /аналитика — эффективность и удержание.\n"
            "🏅 /рекорд — личные рекорды.\n"
            "⚔ /сравнение — сравнение с лидером.\n"
            "💡 /совет — подсказки для развития.\n"
            "🏆 /достижения — награды и прогресс.\n\n"
            "Ответы видны участникам чата. /рост и /прогноз "
            "сохраняют историю трёх счётчиков до 3 дней для расчётов.")


class Bot:
    def __init__(self, vk, db_path, state_file, owner_id):
        self.vk, self.db_path, self.state_file, self.owner_id = vk, db_path, Path(state_file), owner_id
        self.peer = None
        self.recent = {}
        self.history = GrowthHistory(self.state_file.with_name('growth.sqlite3'))
        self.next_prune = 0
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


    def reward_like(self, event):
        import sqlite3
        import json
        from contextlib import closing

        obj = event.get("object")
        if not isinstance(obj, dict):
            return

        if obj.get("object_type") != "post":
            return

        if obj.get("object_owner_id") != -int(self.vk.group_id):
            return

        user = obj.get("liker_id")
        post = obj.get("object_id")

        if type(user) is not int or user <= 0:
            return
        if type(post) is not int or post <= 0:
            return

        uid = "vk:" + str(user)

        try:
            with closing(sqlite3.connect(self.db_path, timeout=30)) as db:
                with db:
                    db.execute("BEGIN IMMEDIATE")

                    db.execute("""
                        CREATE TABLE IF NOT EXISTS community_like_rewards (
                            uid TEXT NOT NULL,
                            owner_id INTEGER NOT NULL,
                            post_id INTEGER NOT NULL,
                            amount INTEGER NOT NULL,
                            created_at INTEGER NOT NULL,
                            PRIMARY KEY(uid, owner_id, post_id)
                        )
                    """)

                    row = db.execute(
                        "SELECT data FROM creators WHERE uid=?",
                        (uid,)
                    ).fetchone()

                    if not row:
                        return

                    if db.execute(
                        "SELECT 1 FROM admin_bans WHERE uid=?",
                        (uid,)
                    ).fetchone():
                        return

                    cur = db.execute(
                        "INSERT OR IGNORE INTO community_like_rewards VALUES(?,?,?,?,?)",
                        (uid, -int(self.vk.group_id), post, 500, int(time.time()))
                    )

                    if cur.rowcount != 1:
                        return

                    player = json.loads(row[0])
                    player["cash"] += 500

                    db.execute(
                        "UPDATE creators SET data=? WHERE uid=?",
                        (json.dumps(player, ensure_ascii=False), uid)
                    )

            LOG.info("Community like reward: +500")

        except (sqlite3.Error, ValueError, TypeError, KeyError):
            LOG.exception("Community like reward failed")

    def event(self, event):
        if isinstance(event, dict) and event.get("type") == "like_add":
            if event.get("group_id") == self.vk.group_id:
                self.reward_like(event)
            return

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
        if peer != self.peer or command not in PRO_COMMANDS | {"/про"}:
            return
        now = time.monotonic()
        # At most one reply per user per 20 seconds; bounded memory.
        self.recent = {k: t for k, t in self.recent.items() if now - t < 20}
        if uid in self.recent:
            return
        self.recent[uid] = now
        link_button = None
        try:
            if command == "/про":
                reply = PRO_HELP
                link_button = ("⭐ Оформить PRO", DONUT_URL)
            # Complimentary access only for the configured, authenticated VK owner.
            # No VK Donut payment, membership or game account is modified.
            elif uid != self.owner_id and not self.vk.is_don(uid):
                reply = (f"🔒 Команда {command} доступна только PRO-блогерам.\n\n"
                         "⭐ PRO-подписка — 99 ₽ в месяц.\n"
                         "📊 Подробная статистика твоего канала прямо в чате.\n"
                         "Все возможности: /про")
                link_button = ("⭐ Оформить PRO", DONUT_URL)
            else:
                if command in ("/топ", "/сравнение"):
                    stats = read_ranking(self.db_path, uid)
                elif command in DETAIL_COMMANDS:
                    stats = read_detail_report(self.db_path, uid, command)
                else:
                    stats = read_stats(self.db_path, uid)
                if stats is None:
                    if command in ("/рост", "/прогноз"):
                        self.history.forget(uid)
                    reply = f"🎬 Твой игровой аккаунт ещё не найден. Открой игру: {GAME}"
                elif stats == "blocked":
                    reply = "Твой игровой аккаунт заблокирован. Обратись в поддержку сообщества."
                elif command == "/инфа":
                    reply = report(stats, owner=uid == self.owner_id)
                elif command == "/топ":
                    reply = ranking_report(stats)
                elif command == "/сравнение":
                    reply = comparison_report(stats)
                elif command in DETAIL_COMMANDS:
                    reply = stats
                else:
                    history = self.history.sample(uid, stats, time.time())
                    reply = (growth_report(stats, history) if command == "/рост"
                             else forecast_report(stats, history))
        except (VKError, sqlite3.Error, OSError, ValueError, KeyError, TypeError) as exc:
            LOG.warning("Unable to verify donor or load game stats (%s, %s)", command, type(exc).__name__)
            reply = "⚠️ Не удалось проверить подписку или получить статистику. Попробуй позже."
        if link_button is not None:
            self.vk.send(m, reply, link_button=link_button)
        else:
            self.vk.send(m, reply)

    def prune_history(self):
        now = time.time()
        if now >= self.next_prune:
            self.next_prune = now + 3600
            try:
                self.history.prune(now)
            except (OSError, sqlite3.Error):
                LOG.warning("Unable to prune bot analytics history")

    def run(self):
        state = None
        delay = 1
        while True:
            self.prune_history()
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
            read_ranking(db_path, owner_id)
            print("Game database and ranking: OK (read-only)")
        except (VKError, sqlite3.Error, OSError, ValueError, KeyError, TypeError):
            sys.exit("Setup check failed. Verify community token, Long Poll, Donut and game database.")
    else:
        LOG.info("Blogger chat bot starting (read-only game access)")
        bot.run()


if __name__ == "__main__":
    main()



