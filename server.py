"""Блогер: путь к славе — сервер VK Mini Apps, Python 3.10+."""
import base64
import hashlib
import hmac
import json
import os
import random
import re
import sqlite3
import time
import uuid
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("BLOGGER_DB", "/var/lib/gospodstvo/blogger.db"))
DEMO = os.environ.get("BLOGGER_DEMO") == "1"
APP_ID = os.environ.get("VK_APP_ID", "54946097")
SECRET = os.environ.get("VK_APP_SECRET", "")
GENRES = [
    dict(id="games", name="Игры", icon="🎮", color="#8954ed", titles=["Победа на последней секунде", "Проверяю странный игровой лайфхак", "Мой самый эпичный момент"]),
    dict(id="life", name="Лайфстайл", icon="☀️", color="#ed9854", titles=["Один день из моей жизни", "Вещи, которые изменили мой день", "Мой новый челлендж"]),
    dict(id="humor", name="Юмор", icon="😂", color="#e66e91", titles=["Когда всё пошло не по плану", "Узнаёшь себя?", "Самая неловкая история"]),
    dict(id="tech", name="Технологии", icon="⚡", color="#379dc5", titles=["Проверяю необычный гаджет", "Три полезных приложения", "Техника, которая удивляет"]),
    dict(id="sport", name="Спорт", icon="⚽", color="#39a77f", titles=["Повторяю легендарный финт", "Мой личный рекорд", "Тренировка за 30 секунд"]),
    dict(id="food", name="Еда", icon="🍜", color="#d85e51", titles=["Готовлю за пять минут", "Проверяю популярный рецепт", "Дегустация вслепую"]),
]
# Original video ideas: avoid recent repetitions in the same genre.
EXTRA_TITLES = {
    "games": ["Дошёл до финального босса","Сыграл без единой ошибки","Мой рекорд за одну попытку","Собираю идеальную команду","Тестирую новый режим","Самый странный игровой момент","Проверяю легендарную тактику","Играю с неожиданным ограничением","Топ секретов новичка"],
    "life": ["Утро без телефона","Моя уютная рабочая зона","Неделя нового режима","Как я планирую день","Маленькие радости большого города","Навожу порядок в студии","Пробую новое хобби","Влог из необычного места","Что изменилось за месяц"],
    "humor": ["Типичный понедельник","Тот самый друг в компании","Попробуй не засмеяться","Ожидание против реальности","Когда решил стать блогером","История, в которую никто не верит","Повторяю забавный тренд","Импровизация за минуту","Самая неожиданная развязка"],
    "tech": ["Сравниваю бюджетные гаджеты","Мой рабочий сетап","Умный дом за пять минут","Тест необычного микрофона","Гаджеты, о которых мало знают","Проверка скорости смартфона","Настраиваю свет для видео","Тест камеры в темноте","Полезный цифровой лайфхак"],
    "sport": ["Проверяю точность удара","Три упражнения на каждый день","Футбольный челлендж","Пробую новый вид спорта","Путь к личному рекорду","Тренируюсь вместе с командой","Повторяю красивый гол","День на спортивной площадке","Разбираю технику финта"],
    "food": ["Ужин из трёх ингредиентов","Пробую необычный десерт","Готовлю идеальный завтрак","Сравниваю два рецепта","Мой секрет вкусного соуса","Блюдо за десять минут","Домашнее кафе","Новый рецепт лапши","Дегустация уличной еды"],
}
for _g in GENRES:
    _g["titles"] += EXTRA_TITLES[_g["id"]]
FORMATS = [
    dict(id="short", name="Короткий ролик", energy=10, factor=1.0, duration=180),
    dict(id="video", name="Большое видео", energy=25, factor=3.1, duration=480),
    dict(id="live", name="Прямой эфир", energy=40, factor=5.8, duration=900),
]
GEAR = [
    dict(id="phone", name="Смартфон", icon="📱", price=0, factor=1.0, desc="Твой первый инструмент"),
    dict(id="mic", name="Микрофон", icon="🎙️", price=350, factor=1.35, desc="Чистый звук"),
    dict(id="light", name="Студийный свет", icon="💡", price=1800, factor=1.85, desc="Профессиональная картинка"),
    dict(id="camera", name="Камера 4K", icon="📷", price=8500, factor=2.7, desc="Высокое качество видео"),
    dict(id="setup", name="Монтажная студия", icon="🖥️", price=42000, factor=4.1, desc="Монтаж без ограничений"),
    dict(id="studio", name="Собственная студия", icon="🎬", price=180000, factor=6.5, desc="Контент нового уровня"),
    dict(id="team", name="Продакшн-команда", icon="🏆", price=950000, factor=10.0, desc="Масштаб большого канала"),
    dict(id="sound", name="Звукозаписывающая студия", icon="🎧", price=3200000, factor=15.0, desc="Звук студийного качества"),
    dict(id="broadcast", name="Вещательный комплекс", icon="📡", price=9900000, factor=23.0, desc="Профессиональное вещание"),
    dict(id="network", name="Сеть студий", icon="🖥️", price=28000000, factor=35.0, desc="Несколько команд и площадок"),
    dict(id="media", name="Медиацентр", icon="🏢", price=85000000, factor=52.0, desc="Собственная медиаимперия"),
    dict(id="global", name="Мировой продакшн", icon="🌐", price=240000000, factor=75.0, desc="Контент международного масштаба"),
]
STAGES = [(0,"Новичок"),(100,"Первые фанаты"),(500,"Растущий автор"),(1000,"Микроблогер"),(5000,"Популярный автор"),(10000,"Перспективный автор"),(50000,"Лидер трендов"),(100000,"Звезда интернета"),(500000,"Медиа-звезда"),(1000000,"Миллионник"),(5000000,"Топ-блогер"),(10000000,"Суперзвезда"),(50000000,"Мировая звезда"),(100000000,"Легенда")]
ADS = [
    dict(id="starter", name="Локальный бренд", followers=100, reward=300),
    dict(id="brand", name="Рекламная интеграция", followers=1000, reward=2200),
    dict(id="partner", name="Крупный партнёр", followers=10000, reward=14000),
    dict(id="premium", name="Амбассадор бренда", followers=100000, reward=100000),
    dict(id="global", name="Мировой бренд", followers=1000000, reward=750000),
]
COMMENTS = ["Жду следующий ролик!", "Это заслуживает больше просмотров", "Уже подписался!", "Вот это контент!", "Наконец-то нашёл интересный канал", "Продолжай в том же духе!", "Классный монтаж!", "Смотрю не в первый раз", "Хочу вторую часть", "Очень понравилась подача"]
GENRE_COMMENTS = {
    "games": ["Как ты это сделал?", "Попробую эту тактику!", "Пора побить этот рекорд!", "Жду следующий игровой челлендж", "Вот это финал!"],
    "life": ["Захотелось тоже попробовать", "Очень уютная атмосфера", "Сними ещё влог!", "Спасибо за идею", "У тебя классные планы"],
    "humor": ["Пересматриваю и смеюсь", "Это буквально моя жизнь", "Вот это развязка!", "Отправлю другу", "Мне нужна вторая часть"],
    "tech": ["Хорошо объяснил!", "А можно сравнение с другой моделью?", "Уже хочу проверить этот лайфхак", "Интересный обзор", "Спасибо за подробности"],
    "sport": ["Попробую на тренировке!", "Отличный финт", "Вот это техника!", "Давай ещё челлендж", "Новый личный рекорд скоро!"],
    "food": ["Выглядит аппетитно!", "Сохраняю рецепт", "А если добавить другой соус?", "Приготовлю на выходных", "Жду следующую дегустацию"],
}
MILESTONES = [(10,100),(100,400),(500,800),(1000,1500),(5000,4500),(10000,10000),(50000,32000),(100000,65000),(500000,200000),(1000000,400000),(5000000,1200000),(10000000,2500000),(50000000,8000000),(100000000,15000000)]
# Small fictional studio events. Each option has a fixed visible reward and energy cost.
EVENTS = [
 dict(id="interview",title="Приглашение на интервью",genre="life",desc="Редакция игрового журнала предлагает рассказать о твоём канале.",
      options=[dict(id="talk",title="Дать интервью",energy=8,cash=1,boost=0),dict(id="clip",title="Снять совместный клип",energy=12,cash=0,boost=2)]),
 dict(id="sponsor",title="Предложение от бренда",genre="tech",desc="Вымышленный партнёр предлагает подготовить рекламный материал.",
      options=[dict(id="ad",title="Записать интеграцию",energy=12,cash=2,boost=0),dict(id="review",title="Сделать творческий обзор",energy=6,cash=0,boost=1)]),
 dict(id="challenge",title="Творческий челлендж",genre="games",desc="Организаторы игровой площадки зовут тебя на челлендж.",
      options=[dict(id="entry",title="Принять участие",energy=10,cash=1,boost=1),dict(id="teaser",title="Записать тизер",energy=0,cash=0,boost=1)]),
 dict(id="collab",title="Гость в студии",genre="humor",desc="Вымышленный автор предлагает совместный выпуск. Это отдельное игровое событие.",
      options=[dict(id="full",title="Записать большой выпуск",energy=15,cash=1,boost=2),dict(id="short",title="Снять короткий ролик",energy=0,cash=0,boost=1)]),
 dict(id="festival",title="Фестиваль авторов",genre="sport",desc="Твою студию пригласили на игровую выставку блогеров.",
      options=[dict(id="stage",title="Выступить на сцене",energy=15,cash=2,boost=1),dict(id="meet",title="Познакомиться с авторами",energy=0,cash=0,boost=1)]),
 dict(id="feature",title="Подборка редакции",genre="food",desc="Редакция игровой ленты готовит подборку интересных каналов.",
      options=[dict(id="video",title="Подготовить специальный выпуск",energy=8,cash=1,boost=1),dict(id="bio",title="Обновить описание канала",energy=0,cash=1,boost=0)]),
]
PROMOTION = {"short": 100, "video": 250, "live": 500}
ENERGY_PERIOD = 20
MAX_POSTS = 60

def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE IF NOT EXISTS creators (uid TEXT PRIMARY KEY, data TEXT NOT NULL, subscribers INTEGER NOT NULL DEFAULT 0)")
        db.execute("CREATE INDEX IF NOT EXISTS creators_rank ON creators(subscribers DESC)")
        db.execute("""CREATE TABLE IF NOT EXISTS collabs (id TEXT PRIMARY KEY, sender TEXT NOT NULL, receiver TEXT NOT NULL, created INTEGER NOT NULL, status TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS collabs_receiver ON collabs(receiver, status)")
        db.execute("CREATE INDEX IF NOT EXISTS collabs_sender ON collabs(sender, created)")

def vk_identity(raw, now=None):
    if not SECRET or not isinstance(raw, str) or len(raw)>12000:
        return None
    try:
        pairs = parse_qsl(raw.lstrip("?"), keep_blank_values=True, max_num_fields=100)
        fields = dict(pairs)
        if len(pairs) != len(fields) or fields.get("vk_app_id") != APP_ID:
            return None
        msg = urlencode(sorted((k,v) for k,v in pairs if k.startswith("vk_")))
        expected = base64.urlsafe_b64encode(hmac.new(SECRET.encode(), msg.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        if not hmac.compare_digest(expected, fields.get("sign","")):
            return None
        uid = fields.get("vk_user_id","")
        if not re.fullmatch(r"[1-9][0-9]{0,18}", uid):
            return None
        if abs((time.time() if now is None else now)-int(fields["vk_ts"])) > 86400:
            return None
        return "vk:"+uid
    except (ValueError, KeyError, TypeError):
        return None

def identity(data):
    raw = data.get("launch","")
    if raw:
        return vk_identity(raw)
    token = data.get("demo","")
    if DEMO and isinstance(token,str) and re.fullmatch(r"[a-f0-9-]{36}",token):
        return "demo:"+token
    return None

# Display names/photos are supplied by VK Bridge on the authenticated client.
# They are not authentication credentials; the profile link always uses the signed VK ID.
def safe_avatar_url(raw):
    if not isinstance(raw,str) or not raw or len(raw)>2048 or any(c.isspace() or ord(c)<32 or c in '\\<>"' for c in raw):
        return ""
    try:
        parts=urlsplit(raw)
        host=(parts.hostname or "").lower()
        domains=("userapi.com","vkuserphoto.ru","vk.com","vk.ru","vk-cdn.net","vkcdn.ru")
        if parts.scheme=="https" and parts.username is None and parts.password is None and parts.port is None and any(host==d or host.endswith("."+d) for d in domains):
            return raw
    except ValueError:
        pass
    return ""

def vk_profile(uid, raw):
    if not re.fullmatch(r"vk:[1-9][0-9]{0,18}",uid) or not isinstance(raw,dict):
        return None
    if str(raw.get("id",""))!=uid[3:]:
        return None
    def clean_name(value):
        if not isinstance(value,str):return ""
        return " ".join("".join(c for c in value[:256] if unicodedata.category(c) not in ("Cc","Cf","Cs")).split())[:80]
    first,last=clean_name(raw.get("first_name")),clean_name(raw.get("last_name"))
    if not first or not last:return None
    avatar=safe_avatar_url(raw.get("photo_200")) or safe_avatar_url(raw.get("photo_100"))
    return dict(id=uid[3:],first_name=first,last_name=last,photo_200=avatar)

def sync_vk_profile(uid,p,raw):
    parsed=vk_profile(uid,raw)
    if parsed is not None:p["vk_profile"]=parsed

def new_player(uid, now):
    return dict(name="Мой канал", cash=500, subs=0, views=0, likes=0, comments=0, revenue=0, count=0,
                energy=100, energy_at=now, gear=0, posts=[], last_publish=0, daily_day=-1, daily_count=0,
                daily_claimed=False, ad_day=-1, ads=[], boost=0, joined=now, login_day=-1, login_streak=0, milestones=[])

def load_player(db, uid, now):
    row = db.execute("SELECT data FROM creators WHERE uid=?", (uid,)).fetchone()
    return json.loads(row["data"]) if row else new_player(uid,now)

def save_player(db, uid, p):
    db.execute("INSERT INTO creators(uid,data,subscribers) VALUES (?,?,?) ON CONFLICT(uid) DO UPDATE SET data=excluded.data,subscribers=excluded.subscribers",
               (uid,json.dumps(p,ensure_ascii=False,separators=(",",":")),p["subs"]))

def trend(now):
    rng = random.Random(int(now//86400)+54946097)
    return rng.sample([g["id"] for g in GENRES],2)

def refresh(p, now):
    day=int(now//86400)
    # Lazy migration: preserve every existing player's money and video totals.
    p.setdefault("login_day",-1)
    p.setdefault("login_streak",0)
    p.setdefault("milestones",[])
    p.setdefault("studio_boost",0)
    p.setdefault("studio_event",None)
    p.setdefault("event_count",-3)
    p.setdefault("event_day",-1)
    p.setdefault("last_event_kind","")
    p.setdefault("events_done",0)
    if p["daily_day"] != day:
        p.update(daily_day=day,daily_count=0,daily_claimed=False)
    if p["ad_day"] != day:
        p.update(ad_day=day,ads=[])
    if p["energy"] >= 100:
        p["energy_at"]=now
    else:
        gained=max(0,int((now-p["energy_at"])//ENERGY_PERIOD))
        p["energy"]=min(100,p["energy"]+gained)
        p["energy_at"]=now if p["energy"]==100 else p["energy_at"]+gained*ENERGY_PERIOD
    for v in p["posts"]:
        elapsed=max(0,now-v["at"])
        progress=min(1,elapsed/v["duration"])
        # Early views arrive immediately; the remainder trickles in while offline.
        if v.get("curve")==2:
            views=int(v["target"]*(0.20+0.80*progress**0.55))
        else:
            views=int(v["target"]*(0.15+0.85*progress**0.72))
        for key,new in [("views",views),("subs",int(views*v["conversion"])),("likes",int(views*0.075)),
                        ("comments",int(views*0.009)),("revenue",int(views*0.16))]:
            delta=max(0,new-v[key])
            v[key]+=delta
            p[key]+=delta
            if key=="revenue":p["cash"]+=delta
    if not p["studio_event"] and p["count"]>=2 and (p["count"]>=p["event_count"]+3 or day>p["event_day"]):
        candidates=[e for e in EVENTS if e["id"]!=p["last_event_kind"]]
        event=random.SystemRandom().choice(candidates)
        unit=120+min(1_000_000,p["subs"]//8)
        p["studio_event"]=dict(id=uuid.uuid4().hex[:12],kind=event["id"],unit=unit)
        p["event_count"]=p["count"]
        p["event_day"]=day
        p["last_event_kind"]=event["id"]

def lookup(items, key):
    return next((x for x in items if x["id"]==key),None)

class GameError(Exception): pass

def action(db,uid,p,data,now):
    cmd=data.get("action","state")
    day=int(now//86400)
    if cmd=="state": return ""
    if cmd=="publish":
        g=lookup(GENRES,data.get("genre"))
        f=lookup(FORMATS,data.get("format"))
        if not g or not f: raise GameError("Выбери жанр и формат.")
        if p["energy"]<f["energy"]: raise GameError("Недостаточно энергии.")
        if now-p["last_publish"]<5: raise GameError("Следующий ролик можно выпустить через несколько секунд.")
        if len(p["posts"])>=MAX_POSTS:
            if now-p["posts"][-1]["at"]<p["posts"][-1]["duration"]:
                raise GameError("Студия занята. Дождись завершения старых публикаций.")
            p["posts"].pop()
        rng=random.SystemRandom()
        virality=rng.choices([1,2.4,8],[88,10,2])[0]
        trending=g["id"] in trend(now)
        boost=p["boost"]>0 or p["studio_boost"]>0
        target=int(min(250_000_000,(320+p["subs"]*0.35)*GEAR[p["gear"]]["factor"]*f["factor"]*(1.75 if trending else 1)*(1.5 if boost else 1)*rng.uniform(.85,1.4)*virality*(1.5 if p["count"]==0 else 1)))
        recent=[v for v in p["posts"] if v["genre"]==g["id"]]
        recent_titles={v["title"] for v in recent[:9]}
        ideas=[t for t in g["titles"] if t not in recent_titles] or g["titles"]
        cover=(cover_variant(recent[0])+1)%3 if recent else rng.randrange(3)
        v=dict(id=uuid.uuid4().hex[:12],genre=g["id"],format=f["id"],title=rng.choice(ideas),cover=cover,at=now,duration=f["duration"],
               target=max(30,target),conversion=rng.uniform(.05,.085),views=0,subs=0,likes=0,comments=0,revenue=0,viral=virality>1,trending=trending,curve=2,promoted=False)
        p["posts"].insert(0,v)
        if p["energy"]==100:p["energy_at"]=now
        p["energy"]-=f["energy"]
        p["last_publish"]=now
        p["count"]+=1
        p["daily_count"]+=1
        if p["boost"]>0:p["boost"]-=1
        elif p["studio_boost"]>0:p["studio_boost"]-=1
        refresh(p,now)
        return "Ролик опубликован!" if virality==1 else "Ролик начинает залетать! 🔥"
    if cmd in ("event","skip_event"):
        current=p["studio_event"]
        if not current or data.get("item")!=current["id"]:
            raise GameError("Это событие уже завершено.")
        template=lookup(EVENTS,current["kind"])
        if not template:raise GameError("Событие недоступно.")
        if cmd=="skip_event":
            p["studio_event"]=None
            return "Предложение пропущено."
        option=lookup(template["options"],data.get("option"))
        if not option:raise GameError("Выбери вариант участия.")
        if p["energy"]<option["energy"]:raise GameError("Недостаточно энергии.")
        if p["energy"]==100 and option["energy"]:p["energy_at"]=now
        p["energy"]-=option["energy"]
        reward=current["unit"]*option["cash"]
        p["cash"]+=reward
        p["revenue"]+=reward
        p["studio_boost"]+=option["boost"]
        p["events_done"]+=1
        p["studio_event"]=None
        return "Событие завершено!"+(f" +{reward} ₽." if reward else "")+(f" Бонус охвата на {option['boost']} видео." if option["boost"] else "")
    if cmd=="login":
        if p["login_day"]==day: raise GameError("Сегодня бонус уже получен.")
        p["login_streak"]=min(7,p["login_streak"]+1) if p["login_day"]==day-1 else 1
        p["login_day"]=day
        reward=150+50*(p["login_streak"]-1)
        p["cash"]+=reward
        return f"Ежедневный подарок: +{reward} ₽"
    if cmd=="milestone":
        key=data.get("item")
        goal=next((x for x in MILESTONES if str(x[0])==key),None)
        if not goal or p["subs"]<goal[0] or goal[0] in p["milestones"]:
            raise GameError("Достижение ещё недоступно или уже получено.")
        p["milestones"].append(goal[0])
        p["cash"]+=goal[1]
        return f"Награда за {goal[0]} подписчиков: +{goal[1]} ₽"
    if cmd=="promote":
        v=next((v for v in p["posts"] if v["id"]==data.get("item")),None)
        if not v or v.get("promoted") or now-v["at"]>=v["duration"] or v["target"]*165>250_000_000*100:
            raise GameError("Продвижение этого видео уже недоступно.")
        price=PROMOTION[v["format"]]
        if p["cash"]<price:raise GameError("Не хватает игровых денег.")
        p["cash"]-=price
        v["target"]=min(250_000_000,v["target"]*165//100)
        v["promoted"]=True
        refresh(p,now)
        return "Видео продвинуто! Охват увеличен до ×1,65."
    if cmd=="buy":
        i=p["gear"]+1
        if i>=len(GEAR) or data.get("item")!=GEAR[i]["id"]:raise GameError("Сначала купи предыдущее улучшение.")
        if p["cash"]<GEAR[i]["price"]:raise GameError("Не хватает денег.")
        p["cash"]-=GEAR[i]["price"]
        p["gear"]=i
        return "Оборудование улучшено."
    if cmd=="daily":
        if p["daily_count"]<3 or p["daily_claimed"]:raise GameError("Задание ещё не выполнено или награда уже получена.")
        p["cash"]+=400
        p["daily_claimed"]=True
        return "Награда получена: 400 ₽"
    if cmd=="ad":
        ad=lookup(ADS,data.get("item"))
        if not ad or p["subs"]<ad["followers"] or ad["id"] in p["ads"]:raise GameError("Контракт недоступен.")
        p["ads"].append(ad["id"])
        p["cash"]+=ad["reward"]
        p["revenue"]+=ad["reward"]
        return "Рекламный контракт выполнен!"
    if cmd=="rename":
        name=data.get("name")
        if not isinstance(name,str) or not 2<=len(name.strip())<=24 or any(ord(c)<32 or ord(c)==127 for c in name):
            raise GameError("Название должно содержать от 2 до 24 символов.")
        p["name"]=name.strip()
        return "Название канала обновлено."
    if cmd=="invite":
        target=data.get("target")
        if not isinstance(target,str) or target==uid or target.split(":")[0]!=uid.split(":")[0]:
            raise GameError("Нельзя отправить такое приглашение.")
        row=db.execute("SELECT data FROM creators WHERE uid=?",(target,)).fetchone()
        if not row or p["subs"]<100 or row_subs(row)<100:raise GameError("Коллаборации открываются со 100 подписчиков у обоих.")
        if db.execute("SELECT 1 FROM collabs WHERE sender=? AND created>=?",(uid,day*86400)).fetchone():
            raise GameError("Можно отправить одно приглашение в сутки.")
        if db.execute("SELECT 1 FROM collabs WHERE status='pending' AND ((sender=? AND receiver=?) OR (sender=? AND receiver=?)) AND created>?",(uid,target,target,uid,now-86400)).fetchone():
            raise GameError("Приглашение уже существует.")
        db.execute("INSERT INTO collabs VALUES(?,?,?,?,?)",(uuid.uuid4().hex,uid,target,int(now),"pending"))
        return "Приглашение отправлено."
    if cmd in ("accept","decline"):
        r=db.execute("SELECT * FROM collabs WHERE id=? AND receiver=? AND status='pending' AND created>?",(str(data.get("item","")),uid,now-86400)).fetchone()
        if not r:raise GameError("Приглашение уже недоступно.")
        db.execute("UPDATE collabs SET status=? WHERE id=?",("accepted" if cmd=="accept" else "declined",r["id"]))
        if cmd=="accept":
            other=load_player(db,r["sender"],now)
            refresh(other,now)
            other["boost"]+=1
            p["boost"]+=1
            save_player(db,r["sender"],other)
            return "Коллаборация! Следующее видео получит ×1,5 просмотров."
        return "Приглашение отклонено."
    raise GameError("Неизвестное действие.")

def row_subs(row):
    return json.loads(row["data"])["subs"]

def cover_variant(v):
    if v.get("cover") in (0,1,2):return v["cover"]
    return int(hashlib.sha256(v["id"].encode()).hexdigest()[:8],16)%3

def video_comments(v):
    rng=random.Random(v["id"])
    specific=GENRE_COMMENTS.get(v["genre"],[])
    choices=list(dict.fromkeys(specific+COMMENTS))
    return rng.sample(choices,min(len(choices),v["comments"],5))

def public_event(p):
    current=p.get("studio_event")
    if not current:return None
    t=lookup(EVENTS,current["kind"])
    if not t:return None
    return dict(id=current["id"],title=t["title"],genre=t["genre"],desc=t["desc"],
                options=[dict(o,cash=o["cash"]*current["unit"]) for o in t["options"]])

def public_state(db,uid,p,now,message=""):
    # Demo accounts cannot enter the VK leaderboard.
    scope=uid.split(":")[0]+":%"
    rank_rows=db.execute("SELECT uid,data,subscribers FROM creators WHERE uid LIKE ? ORDER BY subscribers DESC, uid ASC LIMIT 50",(scope,)).fetchall()
    rank=[]
    for i,r in enumerate(rank_rows,1):
        q=json.loads(r["data"])
        rank.append(dict(id=r["uid"],name=q["name"],subs=r["subscribers"],mine=r["uid"]==uid,place=i,vk_profile=vk_profile(r["uid"],q.get("vk_profile"))))
    position=db.execute("SELECT COUNT(*) FROM creators WHERE uid LIKE ? AND (subscribers>? OR (subscribers=? AND uid<?))",(scope,p["subs"],p["subs"],uid)).fetchone()[0]+1
    incoming=[]
    for r in db.execute("SELECT c.id,u.data FROM collabs c JOIN creators u ON u.uid=c.sender WHERE c.receiver=? AND c.status='pending' AND c.created>? ORDER BY c.created DESC LIMIT 50",(uid,now-86400)):
        incoming.append(dict(id=r["id"],name=json.loads(r["data"])["name"]))
    safe=dict(p)
    safe["vk_profile"]=vk_profile(uid,p.get("vk_profile"))
    for key in ("studio_event","last_event_kind","event_day","event_count"):safe.pop(key,None)
    safe["posts"]=[dict({k:v for k,v in item.items() if k not in ("target","conversion")},cover=cover_variant(item),comment_preview=video_comments(item),can_promote=not item.get("promoted") and now-item["at"]<item["duration"] and item["target"]*165<=250_000_000*100) for item in p["posts"]]
    return dict(player=safe,genres=GENRES,formats=FORMATS,gear=GEAR,stages=STAGES,ads=ADS,
                trends=trend(now),ranking=rank,place=position,incoming=incoming,now=now,energy_period=ENERGY_PERIOD,
                day_end=(int(now//86400)+1)*86400,milestones=MILESTONES,promotion=PROMOTION,version=4,event=public_event(p),message=message,demo=uid.startswith("demo:"),comments=COMMENTS)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt,*args):
        # Do not log launch parameters or authentication data.
        if args and isinstance(args[0],str):args=(args[0].split("?")[0],*args[1:])
        super().log_message(fmt,*args)
    def reply(self,status,body,mime="application/json; charset=utf-8"):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path in ("/","/index.html"):
            self.reply(200,(ROOT/"index.html").read_bytes(),"text/html; charset=utf-8")
        elif path=="/health":
            self.reply(200,{"ok":True,"game":"blogger","version":4})
        else:self.reply(404,{"error":"Не найдено"})
    def do_POST(self):
        if urlsplit(self.path).path!="/api/blogger":
            self.reply(404,{"error":"Не найдено"});return
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=20000:raise ValueError()
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict):raise ValueError()
        except (ValueError,UnicodeDecodeError):
            self.reply(400,{"error":"Неверный запрос"});return
        uid=identity(data)
        if not uid:
            self.reply(401,{"error":"Открой игру через ВКонтакте. Если она уже открыта — перезапусти приложение."});return
        now=time.time()
        try:
            with connect() as db:
                db.execute("BEGIN IMMEDIATE")
                p=load_player(db,uid,now)
                refresh(p,now)
                sync_vk_profile(uid,p,data.get("vk_profile"))
                try:
                    msg=action(db,uid,p,data,now)
                except GameError as e:
                    # Roll back all changes on rejected actions, including side effects.
                    db.rollback()
                    self.reply(409,{"error":str(e)});return
                save_player(db,uid,p)
                result=public_state(db,uid,p,now,msg)
            self.reply(200,result)
        except (sqlite3.Error,OSError):
            self.reply(503,{"error":"Сервер временно занят. Попробуй ещё раз."})
if __name__=="__main__":
    if not DEMO and not SECRET:raise SystemExit("Set VK_APP_SECRET before starting the game.")
    init_db()
    ThreadingHTTPServer(("127.0.0.1",int(os.environ.get("BLOGGER_PORT",os.environ.get("GOSPODSTVO_PORT","18196")))),Handler).serve_forever()
