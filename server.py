"""Блогер: путь к славе — сервер VK Mini Apps, Python 3.10+."""
import base64
import hashlib
import hmac
import json
import math
import os
import random
import re
import sqlite3
import time
import uuid
import unicodedata
import threading
from collections import OrderedDict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit
from legal_documents import get_document, document_html
import yookassa_checkout
from yookassa_pricing import quote as yookassa_quote

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("BLOGGER_DB", "/var/lib/gospodstvo/blogger.db"))
DEMO = os.environ.get("BLOGGER_DEMO") == "1"
APP_ID = os.environ.get("VK_APP_ID", "54946097")
SECRET = os.environ.get("VK_APP_SECRET", "")
GENRES = [
    dict(id="games", name="Игры", icon="🎮", color="#8954ed", titles=["Победа на последней секунде", "Проверяю странный игровой лайфхак", "Мой самый эпичный момент"]),
    dict(id="life", name="Лайфстайл", icon="☀️", color="#ef8d9f", titles=["Один день из моей жизни", "Вещи, которые изменили мой день", "Мой новый челлендж"]),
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
    dict(id="short", name="Короткий ролик", energy=10, factor=1.0, duration=2700),
    dict(id="video", name="Большое видео", energy=25, factor=1.85, duration=7200),
    dict(id="live", name="Прямой эфир", energy=40, factor=2.4, duration=10800),
]
GEAR = [
    dict(id="phone", name="Смартфон", icon="📱", price=0, factor=1.0, desc="Твой первый инструмент"),
    dict(id="mic", name="Микрофон", icon="🎙️", price=350, factor=1.12, desc="Чистый звук"),
    dict(id="light", name="Студийный свет", icon="💡", price=1200, factor=1.25, desc="Профессиональная картинка"),
    dict(id="camera", name="Камера 4K", icon="📷", price=3500, factor=1.45, desc="Высокое качество видео"),
    dict(id="setup", name="Монтажная студия", icon="🖥️", price=10000, factor=1.7, desc="Монтаж без ограничений"),
    dict(id="studio", name="Собственная студия", icon="🎬", price=30000, factor=2.0, desc="Контент нового уровня"),
    dict(id="team", name="Продакшн-команда", icon="🏆", price=80000, factor=2.4, desc="Масштаб большого канала"),
    dict(id="sound", name="Звукозаписывающая студия", icon="🎧", price=200000, factor=2.85, desc="Звук студийного качества"),
    dict(id="broadcast", name="Вещательный комплекс", icon="📡", price=550000, factor=3.4, desc="Профессиональное вещание"),
    dict(id="network", name="Сеть студий", icon="🖥️", price=1400000, factor=4.0, desc="Несколько команд и площадок"),
    dict(id="media", name="Медиацентр", icon="🏢", price=3500000, factor=4.7, desc="Собственная медиаимперия"),
    dict(id="global", name="Мировой продакшн", icon="🌐", price=9000000, factor=5.5, desc="Контент международного масштаба"),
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
# Collectible studio plaques are cosmetic, so they cannot duplicate cash milestone rewards.
PLAQUES = [
    dict(id="first100",name="Первая сотня",minimum=100,finish="silver"),
    dict(id="first500",name="Первые 500",minimum=500,finish="silver"),
    dict(id="silver",name="Серебряная кнопка",minimum=1000,finish="silver"),
    dict(id="silver_star",name="Серебряная звезда",minimum=10000,finish="silver"),
    dict(id="platinum",name="Платиновая кнопка",minimum=100000,finish="platinum"),
    dict(id="platinum_star",name="Платиновая звезда",minimum=1000000,finish="platinum"),
    dict(id="diamond",name="Бриллиантовая кнопка",minimum=10000000,finish="diamond"),
]
VIEW_ALERTS=(100,500,1000,5000,10000,50000,100000,1000000,10000000,100000000)
COVER_COUNT=5
COMMENT_NAMES=("Пиксель","Лунный зритель","Сова","Мята","Кадр","Спарк","Север","Лис","Облако","Тихий эфир","Ритм","Ветер","Синий кот","Комета","Рефлекс","Капля","Ракета","Скай","Снег","Джем","Неон","Огонёк","Эхо","Волна","Блик","Фокус","Космос","Панда")
COMMENT_EXTRA=["Неплохо, но вступление можно сделать короче.","Звук немного тихий.","Хотелось бы больше подробностей.","Случайно попалось в рекомендациях.","Смотрю с телефона, всё понятно.","В следующий раз попробуй другой ракурс.","Интересная идея, продолжай!","Понравился этот формат.","Можно больше таких видео?","Увидел в ленте впервые.","Концовка получилась здорово.","Кажется, монтаж стал лучше.","Не сразу понял начало, но досмотрел.","Буду ждать новый выпуск.","Тема интересная, есть над чем поработать."]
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
PROMOTION = {"short": 60, "video": 120, "live": 180}
ENERGY_PERIOD = 60
PUBLISH_COOLDOWN = 45
TREND_FACTOR = 1.2
BOOST_FACTOR = 1.25
PROMOTE_FACTOR = 1.3
MAX_VIEWS = 250_000_000
MAX_POSTS = 60

SPECIALTY_LEVELS=(0,3,10,25,60,120)
TEAM=[
    dict(id="editor",name="Монтажёр",icon="setup",price=700,followers=100,desc="На 5% больше охват, реже слабые публикации"),
    dict(id="writer",name="Сценарист",icon="studio",price=1800,followers=300,desc="До +12% к конверсии просмотров в подписку, в пределах 1,8%"),
    dict(id="manager",name="Менеджер по рекламе",icon="team",price=3500,followers=1000,desc="+15% к награде новых персональных контрактов"),
    dict(id="producer",name="Продюсер",icon="broadcast",price=9500,followers=5000,desc="Примерно на 10% меньше энергии на съёмку"),
]
STUDIO_THEMES=[
    dict(id="midnight",name="Полночь",gear=0,color="#47e0d1"),
    dict(id="neon",name="Неоновая",gear=2,color="#40d9b8"),
    dict(id="warm",name="Тёплый свет",gear=4,color="#ff8b89"),
    dict(id="loft",name="Лофт",gear=6,color="#d984a9"),
    dict(id="panorama",name="Панорама",gear=9,color="#71b8f5"),
]
STUDIO_ROOMS=[
    (0,"Домашняя комната"),(3,"Первая съёмочная"),(5,"Профессиональная студия"),(8,"Медиацентр"),(11,"Глобальная студия")
]
BRAND_NAMES={
    "games":"Пиксель", "life":"Уют", "humor":"Улыбка", "tech":"Импульс", "sport":"Старт", "food":"Вкус"
}
# Prizes grow with the size of the channel. The weekly league is locked for the whole week.
LEAGUES=[
    dict(id="rookie",name="Стартовая",minimum=0,prizes=[500,300,150],battle=500,color="#a5c1d5"),
    dict(id="bronze",name="Бронзовая",minimum=100,prizes=[1500,900,450],battle=500,color="#f59fb2"),
    dict(id="silver",name="Серебряная",minimum=1000,prizes=[5000,3000,1500],battle=1500,color="#94ccff"),
    dict(id="gold",name="Золотая",minimum=10000,prizes=[18000,10800,5400],battle=4500,color="#72e2d5"),
    dict(id="platinum",name="Платиновая",minimum=100000,prizes=[65000,39000,19500],battle=15000,color="#95efc7"),
    dict(id="diamond",name="Алмазная",minimum=1000000,prizes=[250000,150000,75000],battle=50000,color="#a7c7ff"),
    dict(id="legend",name="Легендарная",minimum=10000000,prizes=[1000000,600000,300000],battle=150000,color="#e0a4eb"),
]
def league_for(subscribers):
    return next(l for l in reversed(LEAGUES) if subscribers>=l["minimum"])

def league_by_id(lid):
    return next((l for l in LEAGUES if l["id"]==lid),None)

def league_snapshot(p):
    return league_by_id(p.get("week_league")) or league_for(p["subs"])

def goal_terms(subscribers,league):
    return min(200_000_000,120+subscribers*18//10),max(100,league["prizes"][0]//5)

def daily_reward(subscribers):
    return 400+min(150_000,max(0,subscribers)//25)

def battle_prizes(subscribers):
    win=league_for(subscribers)["battle"]
    return win,win*2//5,win//5

QUALITY_DELTA={"weak":-2,"normal":0,"good":2,"viral":4}
# All trajectories are monotone and reach the same precomputed organic target.
# Existing publications without a trajectory keep the original curve.
GROWTH_CURVES={
    "steady":((0,0),(.10,.18),(.35,.47),(.65,.78),(1,1)),
    "slow":((0,0),(.10,.07),(.30,.21),(.64,.57),(1,1)),
    "burst":((0,0),(.10,.25),(.30,.63),(.65,.88),(1,1)),
    "late":((0,0),(.10,.07),(.35,.19),(.52,.32),(.72,.79),(1,1)),
    "wave":((0,0),(.10,.17),(.28,.28),(.48,.65),(.70,.73),(1,1)),
}
FAN_COMMENTS=["Я снова здесь!","Уже жду новый выпуск, как всегда.","Смотрю твой канал давно.","Радуюсь каждому новому видео.","Снова в числе первых!","Уже привык смотреть твои выпуски.","Не пропускаю ни одного ролика.","Ты заметно вырос с первых видео!"]
CRITIC_COMMENTS=["В этот раз не зашло.","Раньше было интереснее.","Вступление слишком затянуто.","Не хватило объяснений.","Слишком быстро переключаются кадры.","Ждал немного другого.","Можно было сделать короче.","Этот выпуск не мой формат.","Звук хотелось бы почище.","Идея хорошая, но подача спорная.","Финал получился предсказуемым.","Не хватило оригинальности."]
NEUTRAL_COMMENTS=["Увидел в рекомендациях.","Интересно, что будет в следующем выпуске.","А будет продолжение?","Сколько времени заняла съёмка?","Смотрю впервые.","Сохранил на потом.","Попалось случайно в ленте.","Какой формат будешь снимать дальше?"]
VIRAL_COMMENTS=["Пришёл из рекомендаций!","Уже отправил друзьям.","Все обсуждают этот ролик!","Не ожидал, что так затянет.","Пересмотрел ещё раз.","Этот выпуск хочется переслать!"]
def choose_trajectory(quality,fmt,rng):
    if quality=="viral":return rng.choice(("late","late","wave","burst"))
    if quality=="weak":return rng.choice(("slow","burst","slow"))
    if fmt=="live":return rng.choice(("burst","steady","wave"))
    return rng.choice(("steady","slow","burst","wave"))

def audience_momentum(v,now):
    if post_finished(v,now):return "finished"
    x=max(0,(now-v.get("growth_at",v["at"]))/max(1,v["duration"]))
    if x<.10:return "testing"
    pattern=v.get("growth_pattern","steady")
    if pattern=="late" and .52<=x<.72 or pattern=="wave" and .28<=x<.48:return "rising"
    if pattern=="burst" and x>=.65 or x>=.82:return "slowing"
    return "growing"

def fan_roster(uid):
    return random.Random("blogger-fans:"+uid).sample(COMMENT_NAMES,3)


def specialty(p,gid):
    count=max(0,p.get("genre_xp",{}).get(gid,0))
    i=max(i for i,n in enumerate(SPECIALTY_LEVELS) if count>=n)
    next_level=SPECIALTY_LEVELS[i+1] if i+1<len(SPECIALTY_LEVELS) else None
    return dict(id=gid,count=count,level=i+1,bonus=3*i,next=next_level,previous=SPECIALTY_LEVELS[i])

def hired(p,role):
    return role in p.get("team",[])

def energy_cost(p,f):
    return max(1,math.ceil(f["energy"]*.9)) if hired(p,"producer") else f["energy"]

# V10: small, bounded creative bonuses; all cosmetics are purely visual.
IDEAS=[dict(id="classic",name="Своя идея",desc="Без бонуса"),dict(id="challenge",name="Челлендж",desc="+4% коротким роликам"),dict(id="guide",name="Полезный совет",desc="+4% видео и эфирам")]
STYLES=[dict(id="natural",name="Живой",desc="Без бонуса"),dict(id="dynamic",name="Динамичный",desc="+3% коротким роликам"),dict(id="story",name="История",desc="+3% большим видео и эфирам")]
SERIES=[dict(id=g["id"],name=n,genre=g["id"]) for g,n in zip(GENRES,["Игровой марафон","Дневник автора","Смешные истории","Тест по делу","Путь к рекорду","Готовим вместе"])]
DECOR=[
 dict(id="hood_mint",slot="hood",name="Мятная толстовка",color="#54c8ae",price=250,followers=0),
 dict(id="hood_blue",slot="hood",name="Синяя толстовка",color="#568edb",price=850,followers=100),
 dict(id="hood_rose",slot="hood",name="Коралл",color="#d8819e",price=2000,followers=500),
 dict(id="chair_blue",slot="chair",name="Кресло «Океан»",color="#416f91",price=800,followers=100),
 dict(id="chair_purple",slot="chair",name="Кресло «Космос»",color="#735d9f",price=3000,followers=1000),
 dict(id="light_ice",slot="light",name="Ледяное сияние",color="#83cfff",price=600,followers=100),
 dict(id="light_pink",slot="light",name="Розовый неон",color="#f495ba",price=1700,followers=500),
 dict(id="wall_wave",slot="wall",name="Постер «Волна»",color="#59cecf",price=400,followers=0),
 dict(id="wall_moon",slot="wall",name="Постер «Луна»",color="#b7a5ed",price=1500,followers=500),
]+[dict(id="season_"+g["id"],slot="wall",name="Сезон: "+g["name"],color=g["color"],price=None,followers=0) for g in GENRES]
# V13: administration and VK payments. Never trust a browser purchase result.
def vk_ids(value):
    return frozenset("vk:"+v for v in re.split(r"[,\s]+",value) if re.fullmatch(r"[1-9][0-9]{0,18}",v))

ADMIN_IDS=vk_ids(os.environ.get("BLOGGER_ADMIN_IDS",""))
ADMIN_KEY=os.environ.get("BLOGGER_ADMIN_KEY","")
# Explicit operator opt-in: VK-only mode relies on verified launch signatures.
ADMIN_AUTH=os.environ.get("BLOGGER_ADMIN_AUTH","key")
PAYMENT_SECRET=os.environ.get("VK_PAYMENT_SECRET",SECRET)
PAYMENT_MODE="off"  # Legacy VK purchases disabled; existing receipts remain refundable.
PAYMENT_TEST_IDS=vk_ids(os.environ.get("BLOGGER_PAYMENT_TEST_IDS",""))|ADMIN_IDS

DONATE_CATALOG=[
    dict(id="vip_week",name="VIP на 7 дней",desc="VIP-значок на 7 дней. Действует с момента покупки.",price=49,decor=[],vip=False,cash=0,vip_days=7,vip_repeat=True,color="#9b78e9"),
    dict(id="vip_month",name="VIP на 30 дней",desc="VIP-значок на 30 дней. Сроки покупок складываются.",price=149,decor=[],vip=False,cash=0,vip_days=30,vip_repeat=True,color="#9b78e9"),
    dict(id="income_pack_50",name="Доход ×2 на 50 роликов",desc="Удваивает RPM следующих публикаций, без бонуса просмотров.",price=249,decor=[],vip=False,cash=0,income_units=50,color="#65d3ce"),
    dict(id="income_pack_15",name="Доход ×2 на 15 роликов",desc="Удваивает RPM следующих публикаций, без бонуса просмотров.",price=99,decor=[],vip=False,cash=0,income_units=15,color="#65d3ce"),
    dict(id="income_pack_5",name="Доход ×2 на 5 роликов",desc="Удваивает RPM следующих публикаций, без бонуса просмотров.",price=39,decor=[],vip=False,cash=0,income_units=5,color="#65d3ce"),
    dict(id="energy_pack_3",name="Запас энергии ×3",desc="Три восстановления энергии до 100. Используются позже.",price=29,decor=[],vip=False,cash=0,energy_units=3,color="#65d3ce"),
    dict(id="energy_pack_10",name="Запас энергии ×10",desc="Десять восстановлений энергии до 100.",price=79,decor=[],vip=False,cash=0,energy_units=10,color="#65d3ce"),
    dict(id="bundle_start",name="Старт блогера",desc="10 000 ₽, эксклюзивная толстовка. Разовая покупка.",price=59,decor=["bundle_start_hood"],vip=False,cash=10000,vip_days=0,bundle=True,color="#4cb9ae"),
    dict(id="bundle_star",name="Звезда интернета",desc="50 000 ₽, эксклюзивная толстовка, VIP на 7 дней. Разовая покупка.",price=249,decor=["bundle_star_hood"],vip=False,cash=50000,vip_days=7,bundle=True,color="#9472dc"),
    dict(id="bundle_magnate",name="Медиамагнат",desc="250 000 ₽, эксклюзивная толстовка, VIP на 30 дней. Разовая покупка.",price=899,decor=["bundle_magnate_hood"],vip=False,cash=250000,vip_days=30,bundle=True,color="#e68c58"),
    dict(id="cyber_studio",name="Киберстудия",desc="Четыре эксклюзивных предмета оформления.",price=119,decor=["cyber_hood","cyber_chair","cyber_light","cyber_wall"],vip=False,cash=0,color="#e253ef",collection="creator"),
    dict(id="ocean_studio",name="Глубина океана",desc="Четыре эксклюзивных предмета оформления.",price=89,decor=["ocean_hood","ocean_chair","ocean_light","ocean_wall"],vip=False,cash=0,color="#40e3dd",collection="creator"),
    dict(id="cash_150000",name="150 000 ₽",desc="150 000 ₽ на баланс канала.",price=449,decor=[],vip=False,cash=150000,color="#65d3ce"),
    dict(id="cash_500000",name="500 000 ₽",desc="500 000 ₽ на баланс канала.",price=1299,decor=[],vip=False,cash=500000,color="#65d3ce"),
    dict(id="cash_1000000",name="1 000 000 ₽",desc="1 000 000 ₽ на баланс канала.",price=2299,decor=[],vip=False,cash=1000000,color="#65d3ce"),
    dict(id="vip_forever",name="VIP навсегда",desc="Значок VIP в профиле и рейтинге, эксклюзивная толстовка.",price=499,decor=["vip_hood"],vip=True,cash=0,color="#9b78e9"),
    dict(id="neon_studio",name="Неоновая студия",desc="Эксклюзивное кресло и постер — только оформление.",price=39,decor=["vip_chair","vip_wall"],vip=False,cash=0,color="#56c4cb"),
    dict(id="ice_studio",name="Северное сияние",desc="Мятная подсветка и холодный неоновый постер.",price=29,decor=["vip_light","vip_aurora"],vip=False,cash=0,color="#84e0bc"),
    dict(id="cash_5000",name="5 000 ₽",desc="5 000 игровых рублей на баланс.",price=29,decor=[],vip=False,cash=5000,color="#60c5a5"),
    dict(id="cash_20000",name="20 000 ₽",desc="20 000 игровых рублей на баланс.",price=89,decor=[],vip=False,cash=20000,color="#60c5a5"),
    # V20: keep SKUs and rewards stable. New quotes use current prices; existing orders use their stored receipt price. Bonus amounts are included in cash.
    dict(id="cash_30000",name="30 000 ₽",desc="25 000 игровых рублей + 5 000 бонусом.",price=119,decor=[],vip=False,cash=30000,bonus_cash=5000,color="#65d3ce"),
    dict(id="cash_50000",name="50 000 ₽",desc="40 000 игровых рублей + 10 000 бонусом.",price=179,decor=[],vip=False,cash=50000,bonus_cash=10000,color="#82ddd2"),
    dict(id="creator_studio",name="Creator Studio",desc="Фирменная толстовка, кресло, подсветка и постер.",price=99,decor=["creator_hood","creator_chair","creator_light","creator_wall"],vip=False,cash=0,color="#65ded2",collection="creator"),
    dict(id="winter_studio",name="Зимняя сказка",desc="Праздничная одежда, кресло, подсветка и морозный постер.",price=79,decor=["winter_hood","winter_chair","winter_light","winter_wall"],vip=False,cash=0,color="#b8dfff",collection="winter"),
]
# V21: paid cosmetics have independent immutable SKU and reward IDs.
PROFILE_ITEMS=[
    dict(id="frame_fire",slot="frame",name="Пламя",desc="Анимированные языки огня",price=49),
    dict(id="frame_ice",slot="frame",name="Ледяная",desc="Мерцающие ледяные кристаллы",price=59),
    dict(id="frame_neon",slot="frame",name="Неоновая",desc="Пульсирующий бирюзовый неон",price=69),
    dict(id="frame_galaxy",slot="frame",name="Галактика",desc="Звёзды в глубоком космосе",price=89),
    dict(id="frame_rainbow",slot="frame",name="Радужная",desc="Плавная смена цветов",price=99),
    dict(id="nick_teal",slot="nick",name="Бирюзовый неон",desc="Жирный шрифт и сияние",price=29),
    dict(id="nick_pink",slot="nick",name="Розовый неон",desc="Курсив и мягкое сияние",price=29),
    dict(id="nick_cosmic",slot="nick",name="Космический стиль",desc="Моноширинный шрифт",price=49),
    dict(id="nick_rainbow",slot="nick",name="Радужный ник",desc="Анимированный градиент",price=79),
    dict(id="frame_snow",slot="frame",name="Первый снег",desc="Награда бесплатного пропуска",price=None),
    dict(id="frame_aurora",slot="frame",name="Полярная звезда",desc="Анимированная рамка уровня 30",price=None),
    dict(id="frame_ice_crown",slot="frame",name="Ледяная корона",desc="Награда премиального пропуска",price=None),
    dict(id="nick_frost",slot="nick",name="Морозный текст",desc="Светло-голубой шрифт с засечками",price=None),
    dict(id="nick_aurora",slot="nick",name="Полярное сияние",desc="Анимированный северный градиент",price=None),
    dict(id="title_winter_author",slot="title",name="Зимний автор",desc="Награда бесплатного пропуска",price=None),
    dict(id="title_winter_legend",slot="title",name="Легенда зимы",desc="Награда премиального пропуска",price=None),
]
for slot,names in (("frame",["Король блогеров","Ледяная звезда","Огненный талант","Фиолетовая звезда","Новогодний финалист"]),("nick",["Золотой ник","Серебряный ник","Медный ник","Фиолетовый ник"]),("title",["Легенда первого сезона","Звезда сезона","Элита блогеров"])):
    PROFILE_ITEMS.extend(dict(id=slot+"_contest_"+str(i),slot=slot,name=name,desc="Эксклюзивная награда конкурса",price=None) for i,name in enumerate(names))
PROFILE_ITEMS.extend([
    dict(id="nick_cyber",slot="nick",name="Киберпанк",desc="Цифровой неон",price=49),
    dict(id="nick_emperor",slot="nick",name="Император",desc="Золотой блеск",price=79),
    dict(id="nick_phantom",slot="nick",name="Фантом",desc="Мистическое мерцание",price=59),
    dict(id="nick_toxin",slot="nick",name="Токсин",desc="Кислотное свечение",price=49),
    dict(id="nick_retro",slot="nick",name="Ретро",desc="Ретро моноширинный стиль",price=39),
    dict(id="nick_blood",slot="nick",name="Кровавая луна",desc="Красная аура",price=89),
    dict(id="frame_dragon",slot="frame",name="Дракон",desc="Огненные гребни",price=129),
    dict(id="frame_void",slot="frame",name="Чёрная дыра",desc="Космическое кольцо",price=149),
    dict(id="frame_circuit",slot="frame",name="Кибернетика",desc="Электронные дорожки",price=89),
    dict(id="frame_angel",slot="frame",name="Падший ангел",desc="Тёмные крылья",price=119),
    dict(id="frame_storm",slot="frame",name="Гроза",desc="Электрические разряды",price=99),
    dict(id="frame_sakura",slot="frame",name="Сакура",desc="Цветущие ветви",price=79),
])
PROFILE_ITEMS.extend([
    dict(id="title_media_star",slot="title",name="Звезда интернета",desc="Эксклюзивный титул профиля",price=39),
    dict(id="title_media_boss",slot="title",name="Медиамагнат",desc="Эксклюзивный титул профиля",price=99),
    dict(id="title_viral",slot="title",name="Король хайпа",desc="Эксклюзивный титул профиля",price=69),
    dict(id="title_creator_elite",slot="title",name="Элита контента",desc="Эксклюзивный титул профиля",price=79),
])
PASS_SKU="pass_winter_2027"
DONATE_CATALOG.extend([dict(id=i["id"],name=i["name"],desc=i["desc"],price=i["price"],
    decor=[],vip=False,cash=0,color="#78d8e6",profile_slot=i["slot"]) for i in PROFILE_ITEMS if i["price"] is not None])
DONATE_CATALOG.append(dict(id=PASS_SKU,name="Зимний пропуск",desc="Премиальная дорожка из 30 уровней",price=149,
    decor=[],vip=False,cash=0,color="#a4e7ed",season_pass=True))
DECOR.extend([
    dict(id="bundle_start_hood",slot="hood",name="Толстовка «Старт блогера»",color="#4cb9ae",price=None,followers=0),
    dict(id="bundle_star_hood",slot="hood",name="Толстовка «Звезда интернета»",color="#9472dc",price=None,followers=0),
    dict(id="bundle_magnate_hood",slot="hood",name="Толстовка «Медиамагнат»",color="#e68c58",price=None,followers=0),
    dict(id="cyber_hood",slot="hood",name="Толстовка «Киберстудия»",color="#7639bd",price=None,followers=0),
    dict(id="cyber_chair",slot="chair",name="Кресло «Киберстудия»",color="#323c78",price=None,followers=0),
    dict(id="cyber_light",slot="light",name="Подсветка «Киберстудия»",color="#e253ef",price=None,followers=0),
    dict(id="cyber_wall",slot="wall",name="Постер «Киберстудия»",color="#6e5bea",price=None,followers=0),
    dict(id="ocean_hood",slot="hood",name="Толстовка «Глубина океана»",color="#176d94",price=None,followers=0),
    dict(id="ocean_chair",slot="chair",name="Кресло «Глубина океана»",color="#245a70",price=None,followers=0),
    dict(id="ocean_light",slot="light",name="Подсветка «Глубина океана»",color="#40e3dd",price=None,followers=0),
    dict(id="ocean_wall",slot="wall",name="Постер «Глубина океана»",color="#258eaf",price=None,followers=0),
    dict(id="pass_winter_wall",slot="wall",name="Постер «Полярная ночь»",color="#99dce9",price=None,followers=0),
    dict(id="pass_winter_hood",slot="hood",name="Толстовка «Полярный свет»",color="#5596bd",price=None,followers=0),
    dict(id="vip_hood",slot="hood",name="VIP: лаванда",color="#a28ae8",price=None,followers=0),
    dict(id="vip_chair",slot="chair",name="Неоновое кресло",color="#34a5b2",price=None,followers=0),
    dict(id="vip_wall",slot="wall",name="Неоновый постер",color="#72e4de",price=None,followers=0),
    dict(id="vip_light",slot="light",name="Северное сияние",color="#85f0be",price=None,followers=0),
    dict(id="vip_aurora",slot="wall",name="Постер «Аврора»",color="#a9e3f0",price=None,followers=0),
    dict(id="creator_hood",slot="hood",name="Толстовка «Creator»",color="#1b8c93",price=None,followers=0),
    dict(id="creator_chair",slot="chair",name="Кресло «Creator»",color="#367d85",price=None,followers=0),
    dict(id="creator_light",slot="light",name="Бирюзовый неон",color="#79f0db",price=None,followers=0),
    dict(id="creator_wall",slot="wall",name="Постер «Хайп»",color="#63dfd0",price=None,followers=0),
    dict(id="winter_hood",slot="hood",name="Толстовка «Снежинка»",color="#729dce",price=None,followers=0),
    dict(id="winter_chair",slot="chair",name="Кресло «Мороз»",color="#7198b9",price=None,followers=0),
    dict(id="winter_light",slot="light",name="Полярное сияние",color="#c5eaff",price=None,followers=0),
    dict(id="winter_wall",slot="wall",name="Постер «Снежная ночь»",color="#bed7f7",price=None,followers=0),
])

def admin_available(uid):
    return isinstance(uid,str) and uid.startswith("vk:") and uid in ADMIN_IDS and bool(SECRET) and (ADMIN_AUTH=="vk" or (ADMIN_AUTH=="key" and len(ADMIN_KEY)>=20))

def admin_authorized(uid,key):
    # Only call with identity(data), never a client-supplied profile ID.
    if not admin_available(uid):return False
    if ADMIN_AUTH=="vk":return True
    if not isinstance(key,str) or len(key)>512:return False
    try:return hmac.compare_digest(key.encode(),ADMIN_KEY.encode())
    except UnicodeEncodeError:return False

def banned(db,uid):
    return db.execute("SELECT 1 FROM admin_bans WHERE uid=?",(uid,)).fetchone() is not None

def payment_mode(uid):
    if not PAYMENT_SECRET or not uid.startswith("vk:"):return "off"
    if PAYMENT_MODE=="live":return "live"
    if PAYMENT_MODE=="test" and uid in PAYMENT_TEST_IDS:return "test"
    return "off"

def purchase_owned(p,item):
    return not item.get("gift_target") and not item.get("vip_repeat") and not item.get("energy_units") and not item.get("income_units") and (not item["cash"] or item.get("bundle")) and item["id"] in p.get("donation_owned",[])

def collect_debt(p):
    debt=p.get("donation_debt",0)
    if debt>0:
        amount=min(max(0,p["cash"]),debt)
        p["cash"]-=amount
        p["donation_debt"]=debt-amount

PAID_GIFT_PRODUCTS={"5000":(5000,0,0,29),"20000":(20000,0,0,89),"50000":(50000,0,0,179),"vip7":(0,7,0,49),"vip30":(0,30,0,149),"energy3":(0,0,3,29),"energy10":(0,0,10,79)}

def paid_gift_item(db,uid,sku):
    m=re.fullmatch(r"gift_(5000|20000|50000|vip7|vip30|energy3|energy10)_([1-9][0-9]{0,18})",sku)
    if not m:return None
    target="vk:"+m[2]
    if target==uid or banned(db,target):return None
    a,b=sorted((uid,target))
    if not db.execute("SELECT 1 FROM social_friends WHERE a=? AND b=? AND status='accepted'",(a,b)).fetchone():return None
    if not db.execute("SELECT 1 FROM creators WHERE uid=?",(target,)).fetchone():return None
    kind=m[1]
    cash,days,energy,price=PAID_GIFT_PRODUCTS[kind]
    name=f"{cash} рублей" if cash else f"VIP {days} дней" if days else f"Энергия ×{energy}"
    return dict(id=sku,name="Подарок: "+name,price=price,cash=cash,decor=[],vip=False,gift_target=target,vip_days=days,energy_units=energy)

# Weekly weekend events, from the first scheduled dates in UTC+3 (Moscow).
BLACK_FRIDAY_START, BLACK_FRIDAY_END, JUDGMENT_START, JUDGMENT_END = (1798146000, 1798232400, 1798318800, 1798405200)
WEEKEND_DAY=86400
WEEKEND_WEEK=7*WEEKEND_DAY

def weekend_active(now,first):
    return now>=first and (now-first)%WEEKEND_WEEK<WEEKEND_DAY

def weekend_window(now,first):
    """Current window, if active; otherwise the next occurrence."""
    if now<first:return first,first+WEEKEND_DAY
    start=first+int((now-first)//WEEKEND_WEEK)*WEEKEND_WEEK
    if now>=start+WEEKEND_DAY:start+=WEEKEND_WEEK
    return start,start+WEEKEND_DAY

def black_friday(now):
    return weekend_active(now,BLACK_FRIDAY_START)

def judgment_day(now):
    return weekend_active(now,JUDGMENT_START)

def weekend_events_init(db):
    db.execute("CREATE TABLE IF NOT EXISTS weekend_referral_bonus(invited TEXT PRIMARY KEY, inviter TEXT NOT NULL, created INTEGER NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS weekend_sale_quotes(mode TEXT NOT NULL,uid TEXT NOT NULL,sku TEXT NOT NULL,price INTEGER NOT NULL,quoted INTEGER NOT NULL,PRIMARY KEY(mode,uid,sku,price))")

def weekend_events_public(now):
    events=[]
    for event_id,first in (("black_friday",BLACK_FRIDAY_START),("judgment",JUDGMENT_START)):
        start,end=weekend_window(now,first)
        events.append(dict(id=event_id,start=start,end=end))
    return dict(active=next((x["id"] for x in events if x["start"]<=now<x["end"]),None),events=events)

def weekend_discount(item):
    return 50 if item.get("price") else 0

def weekend_price(item,now):
    price=item["price"]
    if not price:return price
    return max(1,price//2) if black_friday(now) else price

def weekend_product(item,now):
    return dict(item,price=weekend_price(item,now),original_price=item["price"],discount=weekend_discount(item) if black_friday(now) else 0)

def judgment_bonus_elapsed(t):
    """Cumulative seconds in Judgment Day windows (no bonuses before launch)."""
    elapsed=max(0,t-JUDGMENT_START)
    weeks,offset=divmod(elapsed,WEEKEND_WEEK)
    return weeks*WEEKEND_DAY+min(offset,WEEKEND_DAY)

def weekend_energy_elapsed(start,end):
    if end<=start:return 0
    return end-start+judgment_bonus_elapsed(end)-judgment_bonus_elapsed(start)

def weekend_energy_advance(start,units):
    """Invert weighted energy time even when offline across several weekends."""
    if units<=0:return start
    if start<JUDGMENT_START:
        span=min(units,JUDGMENT_START-start)
        start+=span;units-=span
        if not units:return start
    elapsed=start-JUDGMENT_START
    weeks,offset=divmod(elapsed,WEEKEND_WEEK)
    weighted=weeks*(WEEKEND_WEEK+WEEKEND_DAY)+offset+min(offset,WEEKEND_DAY)+units
    weeks,offset=divmod(weighted,WEEKEND_WEEK+WEEKEND_DAY)
    return JUDGMENT_START+weeks*WEEKEND_WEEK+(offset/2 if offset<=2*WEEKEND_DAY else offset-WEEKEND_DAY)

def public_donation(db,uid,p,now=None):
    now=time.time() if now is None else now
    rows=db.execute("SELECT sku,price,state,mode,updated FROM donation_orders WHERE receiver=? ORDER BY id DESC LIMIT 10",(uid,))
    return dict(mode=payment_mode(uid),catalog=[dict(i,price=weekend_price(i,now),original_price=i["price"],discount=weekend_discount(i) if black_friday(now) else 0,rub_quote=yookassa_quote(i,black_friday(now)),owned=purchase_owned(p,i),available=not i.get("season_pass") or winter_active(now)) for i in DONATE_CATALOG],
                gift_quotes={k:yookassa_quote(dict(id=k,price=v[3]),black_friday(now)) for k,v in PAID_GIFT_PRODUCTS.items()},
                debt=p.get("donation_debt",0),orders=[dict(r) for r in rows])

def payment_error(code,message,critical=True):
    return {"error":{"error_code":code,"error_msg":message,"critical":critical}}

def payment_ok(order,app_order):
    return {"response":{"order_id":int(order),"app_order_id":app_order}}

def payment_callback(db,fields,now):
    if not PAYMENT_SECRET:return payment_error(10,"Invalid signature")
    sig=fields.get("sig","")
    raw="".join(k+"="+v for k,v in sorted(fields.items()) if k!="sig")+PAYMENT_SECRET
    expected=hashlib.md5(raw.encode("utf-8")).hexdigest()
    if not re.fullmatch(r"[a-f0-9]{32}",sig) or not hmac.compare_digest(expected,sig):return payment_error(10,"Invalid signature")
    if fields.get("app_id")!=APP_ID:return payment_error(11,"Invalid application")
    event=fields.get("notification_type","")
    mode="test" if event.endswith("_test") else "live"
    event=event.removesuffix("_test")
    user=fields.get("user_id","");receiver=fields.get("receiver_id",user)
    if not re.fullmatch(r"[1-9][0-9]{0,18}",user) or receiver!=user:return payment_error(11,"Invalid user")
    uid="vk:"+user;sku=fields.get("item","")
    item=lookup(DONATE_CATALOG,sku) or paid_gift_item(db,uid,sku)
    if event=="get_item":
        if payment_mode(uid)!=mode:return payment_error(21,"Payments disabled")
        if not item:return payment_error(20,"Item not found")
        if not db.execute("SELECT 1 FROM creators WHERE uid=?",(uid,)).fetchone() or banned(db,uid):return payment_error(22,"User unavailable")
        p=load_player(db,uid,now)
        if purchase_owned(p,item):return payment_error(21,"Already owned")
        if item.get("season_pass") and not winter_active(now):return payment_error(21,"Season ended")
        price=weekend_price(item,now)
        if price!=item["price"]:
            db.execute("INSERT OR REPLACE INTO weekend_sale_quotes VALUES(?,?,?,?,?)",(mode,uid,sku,price,int(now)))
        return {"response":{"title":item["name"][:48],"price":price,"item_id":sku,"expiration":0}}
    if event!="order_status_change":return payment_error(11,"Unknown notification")
    order=fields.get("order_id","");status=fields.get("status","")
    if not re.fullmatch(r"[1-9][0-9]{0,18}",order) or status not in ("chargeable","refunded"):return payment_error(11,"Invalid order")
    receipt=db.execute("SELECT * FROM donation_orders WHERE mode=? AND order_id=?",(mode,order)).fetchone()
    if receipt:
        if receipt["receiver"]!=uid or receipt["sku"]!=sku or ("item_price" in fields and fields["item_price"]!=str(receipt["price"])):
            return payment_error(11,"Order mismatch")
        if status=="chargeable":
            if receipt["state"]!="paid":return payment_error(11,"Order refunded")
            return payment_ok(order,receipt["id"])
        if receipt["state"]=="refunded":return payment_ok(order,receipt["id"])
        if not db.execute("SELECT 1 FROM creators WHERE uid=?",(uid,)).fetchone():return payment_error(2,"User unavailable",False)
        if mode=="live" and not db.execute("SELECT 1 FROM admin_reset_revoked_orders WHERE order_id=?",(receipt["id"],)).fetchone():
            p=load_player(db,uid,now);career_init(p);refresh(p,now)
            reward=json.loads(receipt["reward"])
            if reward.get("gift_target"):
                target=reward["gift_target"]
                if db.execute("SELECT 1 FROM creators WHERE uid=?",(target,)).fetchone():
                    other=load_player(db,target,now);career_init(other);refresh(other,now)
                    other["donation_debt"]=other.get("donation_debt",0)+reward["cash"];collect_debt(other)
                    other["paid_energy_units"]=other.get("paid_energy_units",0)-reward.get("energy_units",0)
                    other.get("paid_vip_terms",{}).pop("gift:"+str(receipt["id"]),None)
                    save_player(db,target,other)
            if reward["cash"] and not reward.get("gift_target"):
                p["donation_debt"]=p.get("donation_debt",0)+reward["cash"];collect_debt(p)
            if reward.get("income_units"):p["paid_income_units"]=p.get("paid_income_units",0)-reward["income_units"]
            if reward.get("energy_units") and not reward.get("gift_target"):
                p["paid_energy_units"]=p.get("paid_energy_units",0)-reward["energy_units"]
            if reward.get("vip_repeat"):
                p.get("paid_vip_terms",{}).pop("order:"+str(receipt["id"]),None)
            if not reward.get("gift_target") and not reward.get("vip_repeat") and (not reward["cash"] or reward.get("bundle")) and not reward.get("energy_units") and not reward.get("income_units"):
                p.get("paid_vip_terms",{}).pop(receipt["sku"],None)
                p["donation_owned"]=[x for x in p.get("donation_owned",[]) if x!=receipt["sku"]]
                if reward["vip"]:p["vip"]=False
                if receipt["sku"]==PASS_SKU:refund_season_pass(p)
                clean_appearance(p)
                for key in reward["decor"]:
                    p["decor_owned"]=[x for x in p["decor_owned"] if x!=key]
                    p["decor_equipped"]={k:v for k,v in p["decor_equipped"].items() if v!=key}
            save_player(db,uid,p)
        db.execute("UPDATE donation_orders SET state='refunded',updated=? WHERE id=?",(int(now),receipt["id"]))
        return payment_ok(order,receipt["id"])
    if status=="refunded":return payment_error(11,"Unknown order")
    if payment_mode(uid)!=mode:return payment_error(21,"Payments disabled")
    if not item:return payment_error(20,"Item not found")
    if item.get("season_pass") and not winter_active(now):return payment_error(21,"Season ended")
    raw_price=fields.get("item_price")
    if raw_price!=str(item["price"]):
        if not isinstance(raw_price,str) or not re.fullmatch(r"[1-9][0-9]{0,8}",raw_price):return payment_error(11,"Incorrect price or item")
        quoted=db.execute("SELECT quoted FROM weekend_sale_quotes WHERE mode=? AND uid=? AND sku=? AND price=?",(mode,uid,sku,int(raw_price))).fetchone()
        if not quoted or quoted[0]>now or not black_friday(quoted[0]):return payment_error(11,"Incorrect price or item")
        item=dict(item,price=int(raw_price))
    if fields.get("item_id",sku)!=sku:return payment_error(11,"Incorrect price or item")
    if not db.execute("SELECT 1 FROM creators WHERE uid=?",(uid,)).fetchone() or banned(db,uid):return payment_error(22,"User unavailable")
    p=load_player(db,uid,now);career_init(p);refresh(p,now)
    if purchase_owned(p,item):return payment_error(21,"Already owned")
    reward=dict(cash=item["cash"],decor=item["decor"],vip=item["vip"],bundle=bool(item.get("bundle")),vip_days=item.get("vip_days",0),energy_units=item.get("energy_units",0),income_units=item.get("income_units",0),vip_repeat=bool(item.get("vip_repeat")),gift_target=item.get("gift_target"))
    cursor=db.execute("INSERT INTO donation_orders(mode,order_id,receiver,sku,price,state,created,updated,reward) VALUES(?,?,?,?,?,'paid',?,?,?)",
                      (mode,order,uid,sku,item["price"],int(now),int(now),json.dumps(reward)))
    if mode=="live":
        if item.get("gift_target"):
            target=item["gift_target"];other=load_player(db,target,now);career_init(other);refresh(other,now)
            other["cash"]+=item["cash"];collect_debt(other)
            other["paid_energy_units"]=other.get("paid_energy_units",0)+item.get("energy_units",0)
            if item.get("vip_days"):other.setdefault("paid_vip_terms",{})["gift:"+str(cursor.lastrowid)]=now+86400*item["vip_days"]
            add_notice(other,"social","Платный подарок",p["name"]+" отправил: "+item["name"],now)
            save_player(db,target,other)
        elif item["cash"]:p["cash"]+=item["cash"];collect_debt(p)
        if item.get("income_units"):p["paid_income_units"]=p.get("paid_income_units",0)+item["income_units"]
        if item.get("energy_units") and not item.get("gift_target"):p["paid_energy_units"]=p.get("paid_energy_units",0)+item["energy_units"]
        if item.get("vip_repeat"):
            terms=p.setdefault("paid_vip_terms",{})
            terms["order:"+str(cursor.lastrowid)]=now+86400*item["vip_days"]
        if not item.get("gift_target") and not item.get("vip_repeat") and (not item["cash"] or item.get("bundle")) and not item.get("energy_units") and not item.get("income_units"):
            if item.get("vip_days"):p.setdefault("paid_vip_terms",{})[sku]=now+86400*item["vip_days"]
            p["donation_owned"].append(sku)
            for key in item["decor"]:
                if key not in p["decor_owned"]:p["decor_owned"].append(key)
            if item["vip"]:p["vip"]=True
        save_player(db,uid,p)
    return payment_ok(order,cursor.lastrowid)

# V14: one server-side ledger for promotions, broadcast gifts and announcements.
# Campaign creation and every claim run in the existing BEGIN IMMEDIATE transaction.
CAMPAIGN_COMMANDS=("admin_campaign_create","admin_campaign_stop")
CAMPAIGN_LIMIT=10
PROMO_ATTEMPTS=8
PROMO_WINDOW=600

def campaign_code(value):
    if not isinstance(value,str):return None
    code=value.strip().upper()
    return code if re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{3,23}",code,re.ASCII) else None

def campaign_text(value,minimum,maximum):
    if not isinstance(value,str):raise GameError("Неверный текст.")
    value=value.strip()
    if not minimum<=len(value)<=maximum or any(unicodedata.category(c) in ("Cc","Cf","Cs") and c not in "\n\t" for c in value):
        raise GameError(f"Длина текста: от {minimum} до {maximum} символов.")
    return value

def campaign_int(value,minimum,maximum,label):
    if type(value) is not int or not minimum<=value<=maximum:
        raise GameError(f"{label}: от {minimum} до {maximum}.")
    return value

def active_campaign(row,now):
    return bool(row["active"] and row["expires"]>now and (not row["max_claims"] or row["claims"]<row["max_claims"]))

def scaled_campaign_cash(row,subs):
    # Same subscriber-dependent supplement as the daily quest. No subscribers,
    # likes or views are issued by promotions.
    return row["cash"]+(min(150_000,max(0,subs)//25) if row["cash"] and row["scaled"] else 0)

def eligible_gift(row,p):
    return row["audience"]=="all" or p.get("joined",float("inf"))<=row["created"]

def admin_campaign_action(db,uid,data,now):
    cmd=data["action"]
    rid=data.get("request_id","")
    if not isinstance(rid,str) or not re.fullmatch(r"[a-f0-9-]{36}",rid):raise GameError("Неверный номер операции.")
    if cmd=="admin_campaign_create":
        kind=data.get("kind")
        if kind not in ("promo","gift","news"):raise GameError("Выбери тип акции.")
        code=campaign_code(data.get("code")) if kind=="promo" else None
        if kind=="promo" and not code:raise GameError("Промокод: 4–24 латинские буквы, цифры, дефис или подчёркивание.")
        title=campaign_text(data.get("title"),2,60)
        body=campaign_text(data.get("body",""),1 if kind=="news" else 0,500)
        hours=campaign_int(data.get("hours"),1,720,"Срок действия (часы)")
        cash=campaign_int(data.get("cash",0),0,1_000_000,"Игровые рубли") if kind!="news" else 0
        energy=campaign_int(data.get("energy",0),0,100,"Энергия") if kind!="news" else 0
        scaled=data.get("scaled",True) if kind!="news" else False
        if type(scaled) is not bool:raise GameError("Неверный тип награды.")
        max_claims=campaign_int(data.get("max_claims",0),0,1_000_000,"Лимит активаций") if kind!="news" else 0
        audience=data.get("audience","existing") if kind=="gift" else "all"
        if audience not in ("all","existing"):raise GameError("Неверная аудитория.")
        if kind!="news" and not (cash or energy):raise GameError("Добавь хотя бы одну награду.")
        details=[cmd,kind,code,title,body,hours,cash,energy,scaled,max_claims,audience]
    else:
        cid=campaign_int(data.get("campaign_id"),1,2**53-1,"Номер акции")
        details=[cmd,cid]
    fingerprint=json.dumps(details,ensure_ascii=False,separators=(",",":"))
    previous=db.execute("SELECT fingerprint FROM admin_log WHERE operator=? AND request_id=?",(uid,rid)).fetchone()
    if previous:
        if previous["fingerprint"]!=fingerprint:raise GameError("Номер операции уже использован.")
        return
    if cmd=="admin_campaign_create":
        if code and db.execute("SELECT 1 FROM campaigns WHERE code=?",(code,)).fetchone():
            raise GameError("Этот промокод уже использовался. Придумай новый.")
        count=db.execute("SELECT COUNT(*) FROM campaigns WHERE kind=? AND active=1 AND expires>? AND (max_claims=0 OR claims<max_claims)",(kind,now)).fetchone()[0]
        if count>=CAMPAIGN_LIMIT:raise GameError("Не больше 10 действующих акций каждого типа. Заверши старые.")
        row=db.execute("""INSERT INTO campaigns(kind,code,title,body,cash,energy,scaled,max_claims,audience,created,expires,active,claims)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?,1,0)""",
                       (kind,code,title,body,cash,energy,int(scaled),max_claims,audience,now,now+hours*3600))
        cid=row.lastrowid
        label={"promo":"Промокод","gift":"Подарок","news":"Объявление"}[kind]
        reason=title+(f" · {code}" if code else "")
        detail=label+": создано"
    else:
        row=db.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone()
        if not row:raise GameError("Акция не найдена.")
        if not row["active"]:raise GameError("Акция уже остановлена.")
        db.execute("UPDATE campaigns SET active=0 WHERE id=?",(cid,))
        reason=row["title"];detail="Акция остановлена"
    db.execute("INSERT INTO admin_log(operator,target,action,reason,created,request_id,fingerprint) VALUES(?,?,?,?,?,?,?)",
               (uid,"campaign:"+str(cid),detail,reason,int(now),rid,fingerprint))

def admin_campaigns(db,now):
    rows=db.execute("""SELECT * FROM campaigns ORDER BY
        CASE WHEN active=1 AND expires>? AND (max_claims=0 OR claims<max_claims) THEN 0 ELSE 1 END,id DESC LIMIT 60""",(now,))
    return [dict(r,available=active_campaign(r,now)) for r in rows]

def public_campaigns(db,uid,p,now):
    if not uid.startswith("vk:"):return dict(enabled=False,news=[],gifts=[],history=[])
    news=[dict(id=r["id"],title=r["title"],body=r["body"],expires=r["expires"])
          for r in db.execute("SELECT * FROM campaigns WHERE kind='news' AND active=1 AND expires>? ORDER BY id DESC LIMIT 10",(now,))]
    gifts=[]
    for r in db.execute("""SELECT c.* FROM campaigns c WHERE c.kind='gift' AND c.active=1 AND c.expires>?
            AND (c.max_claims=0 OR c.claims<c.max_claims)
            AND NOT EXISTS(SELECT 1 FROM campaign_claims q WHERE q.campaign_id=c.id AND q.uid=?)
            ORDER BY c.id DESC LIMIT 10""",(now,uid)):
        if eligible_gift(r,p):
            gifts.append(dict(id=r["id"],title=r["title"],body=r["body"],cash=scaled_campaign_cash(r,p["subs"]),energy=r["energy"],expires=r["expires"]))
    history=[dict(r) for r in db.execute("""SELECT c.kind,c.title,q.cash,q.energy,q.debt_paid,q.created
        FROM campaign_claims q JOIN campaigns c ON c.id=q.campaign_id WHERE q.uid=? ORDER BY q.created DESC,q.campaign_id DESC LIMIT 15""",(uid,))]
    return dict(enabled=True,news=news,gifts=gifts,history=history)

def grant_campaign(db,uid,p,row,now):
    if not active_campaign(row,now):raise GameError("Акция завершена или лимит исчерпан.")
    if db.execute("SELECT 1 FROM campaign_claims WHERE campaign_id=? AND uid=?",(row["id"],uid)).fetchone():
        raise GameError("Награда уже получена.")
    if row["kind"]=="gift" and not eligible_gift(row,p):raise GameError("Подарок недоступен для этого аккаунта.")
    cash=scaled_campaign_cash(row,p["subs"])
    energy=min(row["energy"],100-p["energy"])
    if not (cash or energy):raise GameError("Энергия уже полная. Получи награду позже.")
    debt=p.get("donation_debt",0)
    p["cash"]+=cash;collect_debt(p)
    debt_paid=debt-p.get("donation_debt",0)
    p["energy"]+=energy
    if p["energy"]==100:p["energy_at"]=now
    db.execute("INSERT INTO campaign_claims(campaign_id,uid,cash,energy,debt_paid,created) VALUES(?,?,?,?,?,?)",(row["id"],uid,cash,energy,debt_paid,int(now)))
    db.execute("UPDATE campaigns SET claims=claims+1 WHERE id=?",(row["id"],))
    parts=[]
    if cash:parts.append(f"+{cash:,} ₽".replace(","," "))
    if energy:parts.append(f"+{energy} энергии")
    reward=" · ".join(parts)
    if debt_paid:reward+=f" (на погашение возврата: {debt_paid:,} ₽)".replace(","," ")
    add_notice(p,"award",row["title"],reward,now)
    return "Награда получена: "+reward

def campaign_action(db,uid,p,data,now):
    if not uid.startswith("vk:"):raise GameError("Акции доступны только игрокам ВКонтакте.")
    if data["action"]=="gift_claim":
        cid=campaign_int(data.get("campaign_id"),1,2**53-1,"Номер подарка")
        row=db.execute("SELECT * FROM campaigns WHERE id=? AND kind='gift'",(cid,)).fetchone()
        if not row:raise GameError("Подарок не найден.")
        return grant_campaign(db,uid,p,row,now)
    # Durable rate limit even on invalid codes: return a message, so the existing
    # transaction commits the attempt counter. No player grant on invalid codes.
    attempt=db.execute("SELECT started,attempts FROM promo_attempts WHERE uid=?",(uid,)).fetchone()
    start=attempt["started"] if attempt and now-attempt["started"]<PROMO_WINDOW else now
    count=attempt["attempts"] if attempt and start==attempt["started"] else 0
    if count>=PROMO_ATTEMPTS:return "Слишком много попыток. Попробуй через несколько минут."
    db.execute("""INSERT INTO promo_attempts(uid,started,attempts) VALUES(?,?,?)
                ON CONFLICT(uid) DO UPDATE SET started=excluded.started,attempts=excluded.attempts""",(uid,start,count+1))
    ensure_winter_promo(db,now)
    code=campaign_code(data.get("code"))
    row=db.execute("SELECT * FROM campaigns WHERE kind='promo' AND code=?",(code,)).fetchone() if code else None
    if not row or not active_campaign(row,now):return "Промокод недействителен или акция завершена."
    try:return grant_campaign(db,uid,p,row,now)
    except GameError as err:return str(err)


# Release support: bounded private tickets, visible only to the sender and admins.
SUPPORT_CATEGORIES={"technical":"Ошибка игры","payment":"Покупки","report":"Жалоба на игрока","data":"Вопрос о данных","other":"Другое"}

def public_https_url(value):
    if not isinstance(value,str) or not value or len(value)>2048 or any(c.isspace() or ord(c)<32 or c in '\\<>"' for c in value):return ""
    try:
        p=urlsplit(value)
        if p.scheme=="https" and p.hostname and p.username is None and p.password is None and p.port in (None,443):return value
    except ValueError:pass
    return ""

SUPPORT_URL=public_https_url(os.environ.get("BLOGGER_SUPPORT_URL",""))
PRIVACY_URL=public_https_url(os.environ.get("BLOGGER_PRIVACY_URL",""))
RULES_URL=public_https_url(os.environ.get("BLOGGER_RULES_URL",""))

def public_support(db,uid):
    real=uid.startswith("vk:")
    rows=db.execute("""SELECT id,category,body,target,status,reply,created,answered FROM support_tickets
        WHERE uid=? ORDER BY id DESC LIMIT 10""",(uid,)) if real else []
    return dict(enabled=real,tickets=[dict(r) for r in rows],contact=SUPPORT_URL,privacy=PRIVACY_URL,rules=RULES_URL)

def support_submit(db,uid,data,now):
    if not uid.startswith("vk:"):raise GameError("Обращения доступны в игре ВКонтакте.")
    category=data.get("category");rid=data.get("request_id")
    if not isinstance(category,str) or category not in SUPPORT_CATEGORIES:raise GameError("Выбери тему обращения.")
    if not isinstance(rid,str) or not re.fullmatch(r"[a-f0-9-]{36}",rid):raise GameError("Неверный номер обращения.")
    body=campaign_text(data.get("body"),5,500)
    target=data.get("target","") if category=="report" else ""
    if not isinstance(target,str) or (target and (not re.fullmatch(r"vk:[1-9][0-9]{0,18}",target) or target==uid or not db.execute("SELECT 1 FROM creators WHERE uid=?",(target,)).fetchone())):raise GameError("Игрок не найден.")
    previous=db.execute("SELECT category,body,target FROM support_tickets WHERE uid=? AND request_id=?",(uid,rid)).fetchone()
    if previous:
        if (previous["category"],previous["body"],previous["target"])!=(category,body,target):raise GameError("Номер обращения уже использован.")
        return "Обращение отправлено."
    if db.execute("SELECT COUNT(*) FROM support_tickets WHERE uid=? AND created>?",(uid,now-86400)).fetchone()[0]>=3:
        raise GameError("Не больше 3 обращений за 24 часа.")
    if db.execute("SELECT COUNT(*) FROM support_tickets WHERE uid=? AND status='open'",(uid,)).fetchone()[0]>=5:
        raise GameError("Дождись ответа на предыдущие обращения.")
    db.execute("""INSERT INTO support_tickets(uid,request_id,category,body,target,status,reply,created)
        VALUES(?,?,?,?,?,'open','',?)""",(uid,rid,category,body,target,int(now)))
    return "Обращение отправлено."

def admin_support_reply(db,uid,data,now):
    ticket=campaign_int(data.get("ticket_id"),1,2**53-1,"Номер обращения")
    body=campaign_text(data.get("reply"),2,600)
    rid=data.get("request_id","")
    if not isinstance(rid,str) or not re.fullmatch(r"[a-f0-9-]{36}",rid):raise GameError("Неверный номер операции.")
    fingerprint=json.dumps(["admin_support_reply",ticket,body],ensure_ascii=False,separators=(",",":"))
    previous=db.execute("SELECT fingerprint FROM admin_log WHERE operator=? AND request_id=?",(uid,rid)).fetchone()
    if previous:
        if previous["fingerprint"]!=fingerprint:raise GameError("Номер операции уже использован.")
        return
    row=db.execute("SELECT uid,status FROM support_tickets WHERE id=?",(ticket,)).fetchone()
    if not row or row["status"]!="open":raise GameError("Обращение уже закрыто или не найдено.")
    db.execute("UPDATE support_tickets SET status='answered',reply=?,answered=?,operator=? WHERE id=?",(body,int(now),uid,ticket))
    db.execute("INSERT INTO admin_log(operator,target,action,reason,created,request_id,fingerprint) VALUES(?,?,?,?,?,?,?)",
               (uid,row["uid"],"Ответ поддержки","Обращение #"+str(ticket),int(now),rid,fingerprint))

def admin_support(db):
    return dict(open=db.execute("SELECT COUNT(*) FROM support_tickets WHERE status='open'").fetchone()[0],
                tickets=[dict(r) for r in db.execute("""SELECT id,uid,category,body,target,status,reply,created,answered
                FROM support_tickets ORDER BY CASE WHEN status='open' THEN 0 ELSE 1 END,id DESC LIMIT 50""")])


# V18: full career reset. All changes and the snapshots commit together.
# Receipts, promo claims, support, bans and existing refund debt are not gameplay.
RESET_TABLES=("season_scores","weekly_goals","tournament_results","winter_progress","winter_days","winter_results")
def admin_reset(db,operator,data,now):
    scope=data.get("scope");target=data.get("target","");reason=data.get("reason","")
    rid=data.get("request_id","");expected=data.get("expected_count")
    if scope not in ("one","all"):raise GameError("Выбери область сброса.")
    if not isinstance(target,str) or (scope=="one" and not re.fullmatch(r"vk:[1-9][0-9]{0,18}",target)) or (scope=="all" and target):
        raise GameError("Неверный игрок.")
    if not isinstance(reason,str) or not 3<=len(reason.strip())<=200:raise GameError("Укажи причину (3–200 символов).")
    if not isinstance(rid,str) or not re.fullmatch(r"[a-f0-9-]{36}",rid):raise GameError("Неверный номер операции.")
    if type(expected) is not int or expected<1 or (scope=="one" and expected!=1):raise GameError("Неверное количество игроков.")
    phrase="СБРОСИТЬ ВСЕХ" if scope=="all" else "СБРОСИТЬ "+target
    if data.get("confirmation")!=phrase:raise GameError("Введи точную фразу подтверждения.")
    fingerprint=json.dumps(["admin_reset",scope,target,reason.strip(),expected],ensure_ascii=False,separators=(",",":"))
    previous=db.execute("SELECT fingerprint FROM admin_log WHERE operator=? AND request_id=?",(operator,rid)).fetchone()
    if previous:
        if previous["fingerprint"]!=fingerprint:raise GameError("Номер операции уже использован.")
        return "Сброс уже выполнен."
    targets=[r[0] for r in db.execute("SELECT uid FROM creators WHERE uid LIKE 'vk:%' ORDER BY uid")] if scope=="all" else [r[0] for r in db.execute("SELECT uid FROM creators WHERE uid=?",(target,))]
    if len(targets)!=expected:raise GameError("Количество игроков изменилось. Обнови список и подтверди заново.")
    # Back up before touching any shared competition row, even when both players reset.
    for player in targets:
        snapshot={"creator":dict(db.execute("SELECT * FROM creators WHERE uid=?",(player,)).fetchone())}
        for table in RESET_TABLES:
            snapshot[table]=[dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE uid=?",(player,))]
        for table in ("battles","collabs"):
            snapshot[table]=[dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE sender=? OR receiver=?",(player,player))]
        snapshot["battle_claims"]=[dict(r) for r in db.execute("SELECT * FROM battle_claims WHERE uid=?",(player,))]
        snapshot["battle_entries"]=[dict(r) for r in db.execute("SELECT * FROM battle_entries WHERE uid=?",(player,))]
        snapshot["paid_orders"]=[r[0] for r in db.execute("SELECT id FROM donation_orders WHERE receiver=? AND mode='live' AND state='paid'",(player,))]
        db.execute("INSERT INTO admin_reset_backups(operator,request_id,uid,created,snapshot) VALUES(?,?,?,?,?)",
                   (operator,rid,player,int(now),json.dumps(snapshot,ensure_ascii=False,separators=(",",":"))))
    for player in targets:
        old=load_player(db,player,now)
        fresh=new_player(player,now)
        if "vk_profile" in old:fresh["vk_profile"]=old["vk_profile"]
        fresh["joined"]=old.get("joined",now)
        fresh["reset_at"]=now
        career_init(fresh)
        # A previous real refund remains a financial record, not a game perk.
        fresh["donation_debt"]=max(0,old.get("donation_debt",0))
        collect_debt(fresh)
        for table in RESET_TABLES:
            db.execute(f"DELETE FROM {table} WHERE uid=?",(player,))
        # Never let an old completed battle restore a reset player's reward.
        # The opponent's completed results and unclaimed rewards remain available.
        db.execute("""INSERT OR IGNORE INTO battle_claims(battle_id,uid,reward)
            SELECT id,?,0 FROM battles WHERE (sender=? OR receiver=?) AND status='active' AND ends<=?""",(player,player,player,now))
        db.execute("UPDATE battles SET status='cancelled' WHERE (sender=? OR receiver=?) AND (status='pending' OR (status='active' AND ends>?))",(player,player,now))
        db.execute("UPDATE collabs SET status='declined' WHERE (sender=? OR receiver=?) AND status='pending'",(player,player))
        # Receipts remain immutable and idempotent. A later refund of revoked
        # rewards must not debit the new career or revoke a new purchase.
        db.execute("""INSERT OR IGNORE INTO admin_reset_revoked_orders(order_id)
            SELECT id FROM donation_orders WHERE receiver=? AND mode='live' AND state='paid'""",(player,))
        save_player(db,player,fresh)
    db.execute("INSERT INTO admin_log(operator,target,action,reason,created,request_id,fingerprint) VALUES(?,?,?,?,?,?,?)",
               (operator,target if scope=="one" else "Все игроки","Полный сброс: "+str(len(targets)),reason.strip(),int(now),rid,fingerprint))
    return "Полный сброс: "+str(len(targets))+" игрок(ов)."

def admin_donation_grant(db,operator,data,now):
    """Grant current in-game catalog rewards without creating a VK payment."""
    target=data.get("target","");sku=data.get("sku","")
    reason=data.get("reason","");rid=data.get("request_id","")
    if not isinstance(target,str) or not re.fullmatch(r"vk:[1-9][0-9]{0,18}",target):raise GameError("Неверный VK ID.")
    if not isinstance(reason,str) or not 3<=len(reason.strip())<=200:raise GameError("Укажи причину (3–200 символов).")
    if not isinstance(rid,str) or not re.fullmatch(r"[a-f0-9-]{36}",rid):raise GameError("Неверный номер операции.")
    if not isinstance(sku,str):raise GameError("Выбери товар из каталога.")
    fingerprint=json.dumps(["admin_donation_grant",target,sku,reason.strip()],ensure_ascii=False,separators=(",",":"))
    previous=db.execute("SELECT fingerprint FROM admin_log WHERE operator=? AND request_id=?",(operator,rid)).fetchone()
    if previous:
        if previous["fingerprint"]!=fingerprint:raise GameError("Номер операции уже использован.")
        return "Выдача уже выполнена."
    if not db.execute("SELECT 1 FROM creators WHERE uid=?",(target,)).fetchone():raise GameError("Игрок не найден.")
    if sku in ("all_items","all_catalog"):
        items=[i for i in DONATE_CATALOG if (sku=="all_catalog" or not i["cash"]) and (not i.get("season_pass") or winter_active(now))]
    else:
        item=lookup(DONATE_CATALOG,sku)
        if not item:raise GameError("Товар не найден.")
        if item.get("season_pass") and not winter_active(now):raise GameError("Сезон завершён.")
        items=[item]
    p=load_player(db,target,now);career_init(p);refresh(p,now)
    # Permanent entitlements already owned (including real purchases) are untouched.
    items=[i for i in items if not purchase_owned(p,i)]
    if not items:raise GameError("Все выбранные предметы уже выданы.")
    cash=sum(i["cash"] for i in items)
    if p["cash"]+cash>10**12:raise GameError("Баланс превысит допустимый предел.")
    for i in items:
        if i.get("income_units"):continue
        if i.get("energy_units"):
            p["paid_energy_units"]=p.get("paid_energy_units",0)+i["energy_units"]
            continue
        if i["cash"] and not i.get("bundle"):continue
        if i.get("vip_days"):p.setdefault("paid_vip_terms",{})[i["id"]]=now+86400*i["vip_days"]
        p["donation_owned"].append(i["id"])
        for key in i["decor"]:
            if key not in p["decor_owned"]:p["decor_owned"].append(key)
        if i["vip"]:p["vip"]=True
    if cash:p["cash"]+=cash;collect_debt(p)
    save_player(db,target,p)
    granted=", ".join(i["id"] for i in items)
    db.execute("INSERT INTO admin_log(operator,target,action,reason,created,request_id,fingerprint) VALUES(?,?,?,?,?,?,?)",
               (operator,target,"Выдача доната: "+granted,reason.strip(),int(now),rid,fingerprint))
    message="Выдано предметов/наборов: "+str(sum(not i["cash"] for i in items))
    if cash:message+="; игровые рубли: "+str(cash)+" (до погашения долга, если он есть)."
    return message

def admin_action(db,uid,data,now):
    cmd=data.get("action")
    if cmd not in ("admin_dashboard","admin_adjust","admin_ban","admin_unban","admin_support_reply","admin_reset","admin_donation_grant")+CAMPAIGN_COMMANDS:
        raise GameError("Неизвестная команда.")
    reset_message=""
    if cmd=="admin_reset":
        reset_message=admin_reset(db,uid,data,now)
    elif cmd=="admin_donation_grant":
        reset_message=admin_donation_grant(db,uid,data,now)
    elif cmd=="admin_support_reply":
        admin_support_reply(db,uid,data,now)
    elif cmd in CAMPAIGN_COMMANDS:
        admin_campaign_action(db,uid,data,now)
    elif cmd!="admin_dashboard":
        target=data.get("target","");reason=data.get("reason","");rid=data.get("request_id","")
        if not isinstance(target,str) or not re.fullmatch(r"vk:[1-9][0-9]{0,18}",target):raise GameError("Неверный VK ID.")
        if not isinstance(reason,str) or not 3<=len(reason.strip())<=200:raise GameError("Укажи причину (3–200 символов).")
        if not isinstance(rid,str) or not re.fullmatch(r"[a-f0-9-]{36}",rid):raise GameError("Неверный номер операции.")
        fingerprint=json.dumps([cmd,target,reason,data.get("field"),data.get("delta")],ensure_ascii=False,separators=(",",":"))
        previous=db.execute("SELECT fingerprint FROM admin_log WHERE operator=? AND request_id=?",(uid,rid)).fetchone()
        if previous and previous["fingerprint"]!=fingerprint:raise GameError("Номер операции уже использован.")
        if not previous:
            if not db.execute("SELECT 1 FROM creators WHERE uid=?",(target,)).fetchone():raise GameError("Игрок не найден.")
            p=load_player(db,target,now);career_init(p);refresh(p,now)
            detail=cmd
            if cmd=="admin_adjust":
                field=data.get("field");delta=data.get("delta")
                if field not in ("cash","subs","energy") or type(delta) is not int or delta==0 or abs(delta)>1000000:raise GameError("Неверное изменение.")
                result=p[field]+delta
                if not 0<=result<=(100 if field=="energy" else 10**12):raise GameError("Значение вне допустимого диапазона.")
                p[field]=result
                if field=="subs":p["subs_peak"]=max(p["subs_peak"],result)
                if field=="cash":collect_debt(p)
                detail=field+" "+str(delta)
                save_player(db,target,p)
            elif cmd=="admin_ban":
                if target in ADMIN_IDS:raise GameError("Нельзя заблокировать администратора.")
                db.execute("INSERT OR REPLACE INTO admin_bans(uid,reason,created) VALUES(?,?,?)",(target,reason.strip(),int(now)))
            else:db.execute("DELETE FROM admin_bans WHERE uid=?",(target,))
            db.execute("INSERT INTO admin_log(operator,target,action,reason,created,request_id,fingerprint) VALUES(?,?,?,?,?,?,?)",(uid,target,detail,reason.strip(),int(now),rid,fingerprint))
    query=data.get("query","");page=data.get("page",0)
    if not isinstance(query,str):query=""
    query=query.strip()[:100]
    if type(page) is not int:page=0
    page=max(0,min(100000,page))
    # Search by signed VK ID, channel or display name; Python casefold handles Cyrillic too.
    users=[];total=0
    for r in db.execute("SELECT c.uid,c.data,b.uid AS banned FROM creators c LEFT JOIN admin_bans b ON c.uid=b.uid WHERE c.uid LIKE 'vk:%' ORDER BY c.subscribers DESC,c.uid"):
        q=json.loads(r["data"]);info=vk_profile(r["uid"],q.get("vk_profile")) or {}
        hay=" ".join([r["uid"],q["name"],info.get("first_name",""),info.get("last_name","")]).casefold()
        if query.casefold() not in hay:continue
        if page*20<=total<(page+1)*20:
            users.append(dict(id=r["uid"],name=q["name"],profile=info,cash=q["cash"],subs=q["subs"],energy=q["energy"],videos=q["count"],vip=contest_vip(q),banned=bool(r["banned"]),donation_owned=q.get("donation_owned",[])))
        total+=1
    counts=db.execute("SELECT COUNT(*),COALESCE(SUM(price),0) FROM donation_orders WHERE mode='live' AND state='paid'").fetchone()
    return dict(users=users,total=total,page=page,query=query,campaigns=admin_campaigns(db,now),support=admin_support(db),players=db.execute("SELECT COUNT(*) FROM creators WHERE uid LIKE 'vk:%'").fetchone()[0],
                blocked=db.execute("SELECT COUNT(*) FROM admin_bans").fetchone()[0],orders=counts[0],votes=counts[1],mode=PAYMENT_MODE,
                audit=[dict(r) for r in db.execute("SELECT operator,target,action,reason,created FROM admin_log ORDER BY id DESC LIMIT 20")],
                purchases=[dict(r) for r in db.execute("SELECT receiver,sku,price,state,mode,updated FROM donation_orders ORDER BY id DESC LIMIT 20")],
                donation_catalog=[dict(id=i["id"],name=i["name"],cash=i["cash"],profile_slot=i.get("profile_slot"),season_pass=bool(i.get("season_pass")),available=not i.get("season_pass") or winter_active(now)) for i in DONATE_CATALOG],
                reset_available=True,message=reset_message or ("Сохранено" if cmd!="admin_dashboard" else ""))

SEASON_PERIOD=14*86400
SEASON_GOALS=(8,22,40)
def season_id(now):return int(now//SEASON_PERIOD)
def season_genre(sid):return GENRES[sid%len(GENRES)]["id"]
def season_reward(league,stage):return max(50,league["prizes"][0]*(stage+1)//10)
def season_score(db,uid,p,g,now):
    sid=season_id(now);day=int(now//86400)
    db.execute("INSERT OR IGNORE INTO season_scores(uid,season,league,day,day_count,points,claimed) VALUES(?,?,?,?,0,0,0)",(uid,sid,league_for(p["subs"])["id"],day))
    row=db.execute("SELECT * FROM season_scores WHERE uid=? AND season=?",(uid,sid)).fetchone()
    count=row["day_count"] if row["day"]==day else 0
    if count<5:
        db.execute("UPDATE season_scores SET day=?,day_count=?,points=points+? WHERE uid=? AND season=?",(day,count+1,2 if g==season_genre(sid) else 1,uid,sid))
def season_claim(db,uid,p,data,now):
    key=data.get("item")
    if not isinstance(key,str) or not re.fullmatch(r"[0-9]{1,9}:[0-2]",key):raise GameError("Награда недоступна.")
    sid,stage=map(int,key.split(":"))
    row=db.execute("SELECT * FROM season_scores WHERE uid=? AND season=?",(uid,sid)).fetchone()
    if sid>season_id(now) or not row or row["points"]<SEASON_GOALS[stage] or row["claimed"]&(1<<stage):raise GameError("Награда недоступна или уже получена.")
    reward=season_reward(league_by_id(row["league"]),stage)
    db.execute("UPDATE season_scores SET claimed=claimed|? WHERE uid=? AND season=?",(1<<stage,uid,sid))
    p["cash"]+=reward;p["revenue"]+=reward
    if stage==2:
        item="season_"+season_genre(sid)
        if item not in p["decor_owned"]:p["decor_owned"].append(item)
    return f"Награда сезона: +{reward} ₽."
def public_season(db,uid,p,now):
    sid=season_id(now);day=int(now//86400)
    row=db.execute("SELECT * FROM season_scores WHERE uid=? AND season=?",(uid,sid)).fetchone()
    league=league_by_id(row["league"]) if row else league_for(p["subs"])
    scope=uid.split(":")[0]+":%"
    leaders=[]
    for i,r in enumerate(db.execute("SELECT s.uid,s.points,c.data FROM season_scores s JOIN creators c ON c.uid=s.uid WHERE s.season=? AND s.league=? AND s.uid LIKE ? AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=s.uid) AND s.points>0 ORDER BY s.points DESC,s.uid LIMIT 20",(sid,league["id"],scope)),1):
        q=json.loads(r["data"])
        leaders.append(dict(id=r["uid"],name=q["name"],points=r["points"],views=r["points"],mine=r["uid"]==uid,place=i,vip=contest_vip(q),appearance=public_appearance(q),vk_profile=vk_profile(r["uid"],q.get("vk_profile"))))
    points=row["points"] if row else 0
    claimed=row["claimed"] if row else 0
    goals=[dict(item=f"{sid}:{i}",target=t,reward=season_reward(league,i),claimed=bool(claimed&(1<<i)),exclusive=i==2) for i,t in enumerate(SEASON_GOALS)]
    pending=[]
    for r in db.execute("SELECT * FROM season_scores WHERE uid=? AND season<? AND (claimed&7)!=7 ORDER BY season DESC",(uid,sid)):
        for i,t in enumerate(SEASON_GOALS):
            if r["points"]>=t and not r["claimed"]&(1<<i):
                pending.append(dict(item=f"{r['season']}:{i}",target=t,reward=season_reward(league_by_id(r["league"]),i),genre=season_genre(r["season"]),exclusive=i==2))
    place=db.execute("SELECT COUNT(*) FROM season_scores WHERE season=? AND league=? AND uid LIKE ? AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=season_scores.uid) AND (points>? OR (points=? AND uid<?))",(sid,league["id"],scope,points,points,uid)).fetchone()[0]+1 if points else None
    return dict(id=sid,genre=season_genre(sid),ends=(sid+1)*SEASON_PERIOD,league=league["name"],points=points,day_count=row["day_count"] if row and row["day"]==day else 0,goals=goals,pending=pending,leaders=leaders,place=place)
# V12 metrics are simulated from the publication's original context. They are
# descriptive only: neither cover, title, source split nor retention changes reach.
TITLE_MAX=64
SOURCE_KEYS=("recommendations","search","followers")
def validate_video_title(value):
    if not isinstance(value,str) or len(value)>256:
        raise GameError("Название видео: от 2 до 64 символов.")
    # Reject invisible control/bidi characters; allow normal emoji joiners/variation marks.
    if any(unicodedata.category(c) in ("Cc","Cs") or (unicodedata.category(c)=="Cf" and c!="\u200d") for c in value):
        raise GameError("Название содержит недопустимые символы.")
    normalized=" ".join(unicodedata.normalize("NFC",value).split())
    if not 2<=len(normalized)<=TITLE_MAX or not any(c.isalnum() or unicodedata.category(c)=="So" for c in normalized):
        raise GameError("Название видео: от 2 до 64 символов.")
    return normalized

def initial_analytics(p,g,f,quality,rng):
    subscribers=max(0,p["subs"])
    discovery=(50+1.7*math.sqrt(subscribers))*GEAR[p["gear"]]["factor"]*f["factor"]
    returned=subscribers*.12*f["factor"]**.45
    # Subscriber feeds contribute more for established channels; viral distribution
    # discovers a wider audience. New channels never get fictional subscriber-source views.
    follow=round(100*returned/max(1,discovery+returned))
    if quality=="viral":follow=round(follow*.45)
    follow=min(80,max(0,follow))
    search_share=.22 if g["id"] in ("tech","food") else .12
    if f["id"]=="live":search_share*=.40
    if quality=="viral":search_share*=.60
    search=round((100-follow)*search_share)
    mix=dict(recommendations=100-follow-search,search=search,followers=follow)
    bounds={"short":(25,88),"video":(20,72),"live":(10,55)}[f["id"]]
    percentile={"weak":(.0,.30),"normal":(.26,.64),"good":(.58,.90),"viral":(.69,1.0)}[quality]
    retention=round(bounds[0]+(bounds[1]-bounds[0])*rng.uniform(*percentile))
    return mix,retention

def video_analytics(v):
    mix=v.get("source_mix")
    if not mix:return None  # Do not backfill imaginary statistics into existing videos.
    views=max(0,int(v["views"]))
    # The additional reach from the existing paid boost is a separate source.
    # This never changes the organic scores used for battle/brand snapshots.
    extra=v.get("promotion_extra",0)
    paid=0
    if extra and v.get("promoted"):
        base=v.get("growth_base",0)
        paid=min(extra,max(0,views-base)*extra//max(1,v["target"]-base))
    organic=views-paid
    cycles,left=divmod(organic,100)
    sources={k:cycles*mix[k] for k in SOURCE_KEYS}
    # Each complete cycle distributes exactly the fixed ratios. The coprime
    # stride distributes the remainder evenly and is prefix-monotone.
    offset=int(hashlib.sha256((v["id"]+":sources").encode()).hexdigest()[:8],16)%100
    a=mix["recommendations"];b=a+mix["search"]
    for i in range(left):
        bucket=(offset+37*i)%100
        k="recommendations" if bucket<a else "search" if bucket<b else "followers"
        sources[k]+=1
    if extra:sources["promotion"]=paid
    retention=v.get("retention_goal") if views>=15 else None
    return dict(sources=sources,retention=retention,minimum_views=15)

def career_init(p):
    p.setdefault("unsubs",0)
    # Previously earned rewards also establish a minimum historical career peak.
    achieved=max([a["minimum"] for a in PLAQUES if a["id"] in p.get("plaques_seen",[])]+p.get("milestones",[])+[0])
    p["subs_peak"]=max(p.get("subs_peak",0),p["subs"],achieved)
    p.setdefault("series",{})
    p.setdefault("donation_owned",[])
    p.setdefault("donation_debt",0)
    p.setdefault("appearance",{})
    p.setdefault("pass_free_claimed",[])
    p.setdefault("pass_premium_claimed",[])
    p.setdefault("vip",False)
    p.setdefault("decor_owned",[])
    p.setdefault("decor_equipped",{})
    if "genre_xp" not in p:
        p["genre_xp"]={g["id"]:sum(v.get("genre")==g["id"] for v in p["posts"]) for g in GENRES}
    p.setdefault("reputation",50)
    p.setdefault("team",[])
    p.setdefault("studio_theme","midnight")
    p.setdefault("brand_day",-1)
    p.setdefault("brand_contract",None)
    p.setdefault("brands_done",0)
    p.setdefault("tournament_medals",{"1":0,"2":0,"3":0})
    p.setdefault("notices",[])
    # Existing subscribers already qualify for plaques; do not generate old alerts on migration.
    p.setdefault("plaques_seen",[a["id"] for a in PLAQUES if p["subs_peak"]>=a["minimum"]])

def add_notice(p,kind,title,body,now,post=None):
    item=dict(id=uuid.uuid4().hex[:12],kind=kind,title=title,body=body,at=int(now),read=False)
    if post:item["post"]=post
    p["notices"].insert(0,item)
    del p["notices"][30:]

def check_video_notices(p,v,now):
    # Initialize old posts at their previously credited view count before refresh.
    seen=v.get("notice_views",v["views"])
    views=v["views"]
    threshold=max(40,min(500,math.ceil(v["target"]*.2)))
    viral=bool(v.get("viral") and views>=threshold and not v.get("notice_viral",False))
    crossed=[x for x in VIEW_ALERTS if seen<x<=views]
    if viral:
        add_notice(p,"viral","Ролик залетел!",v["title"]+" · "+str(views)+" просмотров",now,v["id"])
        v["notice_viral"]=True
    elif crossed:
        add_notice(p,"views","Новый охват: "+str(crossed[-1]),v["title"],now,v["id"])
    v["notice_views"]=max(seen,views)

def check_plaques(p,now):
    seen=p["plaques_seen"]
    for a in PLAQUES:
        if p["subs_peak"]>=a["minimum"] and a["id"] not in seen:
            seen.append(a["id"])
            add_notice(p,"award","Новая награда: "+a["name"],str(a["minimum"])+" подписчиков · награда уже в студии",now)


def finish_reputation(p,v,now):
    if v.get("quality") not in QUALITY_DELTA or v.get("reputation_done") or not post_finished(v,now):return
    old=p["reputation"]
    p["reputation"]=max(0,min(100,old+QUALITY_DELTA[v["quality"]]))
    v["reputation_change"]=p["reputation"]-old
    v["reputation_done"]=True
    if v.get("audience_v11"):
        # A weak new video may lose a few existing subscribers, once at completion.
        # No retroactive churn, no losses for small channels, no negative balance.
        lost=min(p["subs"],max(0,v.get("unsub_planned",0))) if v["quality"]=="weak" else 0
        v["unsubs"]=lost
        p["subs"]-=lost
        p["unsubs"]+=lost

def brand_progress(c,now):
    entries=c.get("entries",[])
    views=sum(post_views_at(v,min(now,c["ends"])) for v in entries) if c.get("ends") is not None else 0
    return len(entries),views

def refresh_brand(p,now):
    c=p["brand_contract"]
    day=int(now//86400)
    if c and c["status"]=="offered" and now>=c["accept_until"]:c["status"]="expired"
    if c and c["status"]=="active":
        count,views=brand_progress(c,now)
        if count>=c["required_count"] and views>=c["required_views"]:
            c["status"]="complete"
        elif now>=c["ends"]:c["status"]="expired"
    if p["subs"]<100 or p["brand_day"]>=day or (c and c["status"] in ("offered","active","complete")):return
    # Fictional brands only. Offer terms are fixed when issued and never client-controlled.
    g=random.SystemRandom().choice(GENRES)
    n=2 if p["subs"]>=1000 else 1
    views=min(5_000_000,max(35,round(25+p["subs"]*(.09 if n==2 else .06))))
    reward=min(300_000,300+p["subs"]//5)
    if hired(p,"manager"):reward=reward*115//100
    p["brand_contract"]=dict(id=uuid.uuid4().hex[:12],genre=g["id"],name=BRAND_NAMES[g["id"]],
                              status="offered",accept_until=now+86400,ends=None,
                              required_count=n,required_views=views,max_entries=n+2,reward=reward,entries=[])
    c=p["brand_contract"]
    c["packages"]=[dict(id="standard",name="Стандарт",required_count=n,required_views=views,reward=reward,hours=24),
                   dict(id="quick",name="Блиц",required_count=1,required_views=max(25,views//2),reward=reward*65//100,hours=12)]
    if p["subs"]>=1000:
        c["packages"].append(dict(id="series",name="Серия интеграций",required_count=3,required_views=min(10_000_000,views*2),reward=min(600_000,reward*17//10),hours=48))
    p["brand_day"]=day

def register_brand_entry(p,v,now):
    c=p["brand_contract"]
    if not c or c["status"]!="active" or now>=c["ends"] or v["genre"]!=c["genre"] or len(c["entries"])>=c["max_entries"]:return
    # Immutable snapshot: paid promotion and history truncation do not change contract reach.
    c["entries"].append({k:v[k] for k in ("id","at","growth_at","duration","growth_base","initial_share","target")})
    c["entries"][-1]["growth_pattern"]=v.get("growth_pattern","steady")

def public_brand(p,now):
    c=p.get("brand_contract")
    if not c:return None
    count,views=brand_progress(c,now)
    return dict({k:v for k,v in c.items() if k!="entries"},count=count,views=views)

def brand_action(p,data,now):
    c=p["brand_contract"]
    cmd=data["action"]
    if not c or data.get("item")!=c["id"]:raise GameError("Предложение уже недоступно.")
    if cmd=="brand_accept" and c["status"]=="offered" and now<c["accept_until"]:
        package=data.get("package")
        if package is not None:
            choice=lookup(c.get("packages",[]),package)
            if not choice:raise GameError("Выбери доступный пакет.")
            c.update(required_count=choice["required_count"],required_views=choice["required_views"],reward=choice["reward"],max_entries=choice["required_count"]+2,package=choice["id"],ends=now+choice["hours"]*3600,status="active")
        else:c.update(status="active",ends=now+86400)
        return "Контракт принят. Начни с ролика нужного жанра."
    if cmd=="brand_decline" and c["status"] in ("offered","active"):
        c["status"]="declined"
        return "Контракт отклонён."
    if cmd=="brand_claim" and c["status"]=="complete":
        c["status"]="claimed"
        p["cash"]+=c["reward"]
        p["revenue"]+=c["reward"]
        p["brands_done"]+=1
        return f"Контракт выполнен! +{c['reward']} ₽."
    raise GameError("Действие недоступно или награда уже получена.")


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn

CONTEST_END=1799614800
CONTEST_PRIZES=[100000,50000,25000,15000,15000,5000,5000,5000,5000,5000]
CONTEST_VIP=[30,21,14,7,7,3,3,3,3,3]
def contest_init(db):
    db.execute("CREATE TABLE IF NOT EXISTS contest_meta(id INTEGER PRIMARY KEY, started INTEGER NOT NULL, done INTEGER NOT NULL DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS contest_scores(uid TEXT PRIMARY KEY, views INTEGER NOT NULL DEFAULT 0, subs INTEGER NOT NULL DEFAULT 0, pubs INTEGER NOT NULL DEFAULT 0, days INTEGER NOT NULL DEFAULT 0, last_day INTEGER NOT NULL DEFAULT -1, refs INTEGER NOT NULL DEFAULT 0, active_refs INTEGER NOT NULL DEFAULT 0, score INTEGER NOT NULL DEFAULT 0, place INTEGER NOT NULL DEFAULT 0)")
    db.execute("INSERT OR IGNORE INTO contest_meta(id,started) VALUES(1,?)",(int(time.time()),))
    if "reached" not in {r["name"] for r in db.execute("PRAGMA table_info(contest_scores)")}:
        db.execute("ALTER TABLE contest_scores ADD COLUMN reached REAL NOT NULL DEFAULT 0")
    if "event_bonus" not in {r["name"] for r in db.execute("PRAGMA table_info(contest_scores)")}:
        db.execute("ALTER TABLE contest_scores ADD COLUMN event_bonus INTEGER NOT NULL DEFAULT 0")
def contest_vip(p):
    return bool(p.get("vip") or p.get("contest_vip_until",0)>time.time() or any(t>time.time() for t in p.get("paid_vip_terms",{}).values()))
def contest_refs(db,uid,now):
    if not uid.startswith("vk:"):return
    started=db.execute("SELECT started FROM contest_meta WHERE id=1").fetchone()[0]
    cols=db.execute("PRAGMA table_info(referral_rewards)").fetchall()
    if len(cols)<4:return
    stamp='"'+cols[3]["name"].replace('"','""')+'"'
    refs=db.execute("SELECT COUNT(*) FROM referral_rewards WHERE uid=? AND reward_key LIKE 'join:vk:%' AND "+stamp+">=? AND "+stamp+"<?",(uid,started,CONTEST_END)).fetchone()[0]
    active=db.execute("SELECT COUNT(*) FROM referral_rewards WHERE uid=? AND reward_key LIKE 'friend:vk:%:100' AND "+stamp+">=? AND "+stamp+"<?",(uid,started,CONTEST_END)).fetchone()[0]
    db.execute("INSERT OR IGNORE INTO contest_scores(uid) VALUES(?)",(uid,))
    db.execute("UPDATE contest_scores SET refs=?,active_refs=? WHERE uid=?",(refs,active,uid))
    expr="(views/1000)*20+(subs/100)*50+pubs*10+days*25+refs*100+active_refs*200+event_bonus"
    db.execute("UPDATE contest_scores SET reached=CASE WHEN score<>"+expr+" THEN ? ELSE reached END,score="+expr+" WHERE uid=?",(now,uid))
def contest_tick(db,uid,p,before,now):
    if not uid.startswith("vk:") or now>=CONTEST_END:return
    db.execute("INSERT OR IGNORE INTO contest_scores(uid) VALUES(?)",(uid,))
    day=int((now+10800)//86400)
    delta=[max(0,int(p.get(k,0))-int(before.get(k,0))) for k in ("views","subs","count")]
    bonus=0
    if judgment_day(now):
        old=db.execute("SELECT views,subs,pubs,days,last_day FROM contest_scores WHERE uid=?",(uid,)).fetchone()
        bonus=((old["views"]+delta[0])//1000-old["views"]//1000)*20+((old["subs"]+delta[1])//100-old["subs"]//100)*50+delta[2]*10+(old["last_day"]!=day)*25
    db.execute("UPDATE contest_scores SET views=views+?,subs=subs+?,pubs=pubs+?,days=days+(last_day<>?),last_day=?,event_bonus=event_bonus+? WHERE uid=?",(*delta,day,day,bonus,uid))
    contest_refs(db,uid,now)
    row=db.execute("SELECT inviter FROM referral_links WHERE invited=?",(uid,)).fetchone()
    if row:contest_refs(db,row[0],now)
def contest_rows(db):
    return db.execute("SELECT s.*,c.data FROM contest_scores s JOIN creators c ON c.uid=s.uid WHERE s.score>0 AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=s.uid) ORDER BY s.score DESC,s.reached ASC,s.uid LIMIT 100").fetchall()
def contest_finalize(db,now):
    if now<CONTEST_END or db.execute("SELECT done FROM contest_meta WHERE id=1").fetchone()[0]:return
    for i,r in enumerate(contest_rows(db)[:10],1):
        p=load_player(db,r["uid"],now)
        p["cash"]+=CONTEST_PRIZES[i-1]
        p["contest_vip_until"]=max(now,p.get("contest_vip_until",0))+86400*CONTEST_VIP[i-1]
        g=i-1 if i<=3 else (3 if i<=5 else 4)
        items=["frame_contest_"+str(g)]
        if g<4:items.append("nick_contest_"+str(g))
        if g<3:items.append("title_contest_"+str(g))
        p["contest_owned"]=sorted(set(p.get("contest_owned",[])+items))
        save_player(db,r["uid"],p)
        db.execute("UPDATE contest_scores SET place=? WHERE uid=?",(i,r["uid"]))
    db.execute("UPDATE contest_meta SET done=1 WHERE id=1")
def public_contest(db,uid,now):
    rows=contest_rows(db)
    mine=db.execute("SELECT * FROM contest_scores WHERE uid=?",(uid,)).fetchone()
    return dict(end=CONTEST_END,active=now<CONTEST_END,score=mine["score"] if mine else 0,place=mine["place"] if mine else 0,breakdown=dict(views=(mine["views"]//1000)*20,subs=(mine["subs"]//100)*50,pubs=mine["pubs"]*10,days=mine["days"]*25,refs=mine["refs"]*100,active_refs=mine["active_refs"]*200,event_bonus=mine["event_bonus"]) if mine else {},leaders=[dict(name=json.loads(r["data"])["name"],vk_profile=vk_profile(r["uid"],json.loads(r["data"]).get("vk_profile")),score=r["score"],mine=r["uid"]==uid,place=i) for i,r in enumerate(rows,1)],prizes=CONTEST_PRIZES,vip=CONTEST_VIP)

def init_db():
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        winter_init_db(db)
        contest_init(db)
        weekend_events_init(db)
        db.execute("CREATE TABLE IF NOT EXISTS creators (uid TEXT PRIMARY KEY, data TEXT NOT NULL, subscribers INTEGER NOT NULL DEFAULT 0)")
        db.execute("CREATE INDEX IF NOT EXISTS creators_rank ON creators(subscribers DESC)")
        db.execute("""CREATE TABLE IF NOT EXISTS donation_orders(id INTEGER PRIMARY KEY AUTOINCREMENT,mode TEXT NOT NULL,order_id TEXT NOT NULL,receiver TEXT NOT NULL,sku TEXT NOT NULL,price INTEGER NOT NULL,state TEXT NOT NULL,created INTEGER NOT NULL,updated INTEGER NOT NULL,reward TEXT NOT NULL,UNIQUE(mode,order_id))""")
        db.execute("CREATE INDEX IF NOT EXISTS donation_receiver ON donation_orders(receiver,id DESC)")
        db.execute("""CREATE TABLE IF NOT EXISTS campaigns(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,code TEXT UNIQUE,title TEXT NOT NULL,body TEXT NOT NULL,cash INTEGER NOT NULL,energy INTEGER NOT NULL,scaled INTEGER NOT NULL,max_claims INTEGER NOT NULL,audience TEXT NOT NULL,created REAL NOT NULL,expires REAL NOT NULL,active INTEGER NOT NULL,claims INTEGER NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS campaigns_active ON campaigns(kind,active,expires,id)")
        db.execute("""CREATE TABLE IF NOT EXISTS campaign_claims(campaign_id INTEGER NOT NULL,uid TEXT NOT NULL,cash INTEGER NOT NULL,energy INTEGER NOT NULL,debt_paid INTEGER NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(campaign_id,uid))""")
        db.execute("CREATE INDEX IF NOT EXISTS campaign_claims_uid ON campaign_claims(uid,created DESC)")
        db.execute("""CREATE TABLE IF NOT EXISTS promo_attempts(uid TEXT PRIMARY KEY,started REAL NOT NULL,attempts INTEGER NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS support_tickets(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL,request_id TEXT NOT NULL,category TEXT NOT NULL,body TEXT NOT NULL,target TEXT NOT NULL,status TEXT NOT NULL,reply TEXT NOT NULL,created INTEGER NOT NULL,answered INTEGER,operator TEXT,UNIQUE(uid,request_id))""")
        db.execute("CREATE INDEX IF NOT EXISTS support_uid_time ON support_tickets(uid,created DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS support_status ON support_tickets(status,id DESC)")
        db.execute("CREATE TABLE IF NOT EXISTS admin_bans(uid TEXT PRIMARY KEY,reason TEXT NOT NULL,created INTEGER NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS admin_log(id INTEGER PRIMARY KEY AUTOINCREMENT,operator TEXT NOT NULL,target TEXT NOT NULL,action TEXT NOT NULL,reason TEXT NOT NULL,created INTEGER NOT NULL,request_id TEXT NOT NULL,fingerprint TEXT NOT NULL,UNIQUE(operator,request_id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS admin_reset_backups(
            operator TEXT NOT NULL,request_id TEXT NOT NULL,uid TEXT NOT NULL,created INTEGER NOT NULL,
            snapshot TEXT NOT NULL,PRIMARY KEY(operator,request_id,uid))""")
        db.execute("CREATE TABLE IF NOT EXISTS admin_reset_revoked_orders(order_id INTEGER PRIMARY KEY)")
        db.execute("""CREATE TABLE IF NOT EXISTS season_scores(
            uid TEXT NOT NULL,season INTEGER NOT NULL,league TEXT NOT NULL,day INTEGER NOT NULL,day_count INTEGER NOT NULL,points INTEGER NOT NULL,claimed INTEGER NOT NULL,PRIMARY KEY(uid,season))""")
        db.execute("CREATE INDEX IF NOT EXISTS season_rank ON season_scores(season,league,points DESC,uid)")
        columns={r["name"] for r in db.execute("PRAGMA table_info(creators)")}
        if "week_start" not in columns:db.execute("ALTER TABLE creators ADD COLUMN week_start INTEGER NOT NULL DEFAULT -1")
        if "week_views" not in columns:db.execute("ALTER TABLE creators ADD COLUMN week_views INTEGER NOT NULL DEFAULT 0")
        db.execute("CREATE INDEX IF NOT EXISTS creators_week ON creators(week_start,week_views DESC)")
        if "week_league" not in columns:db.execute("ALTER TABLE creators ADD COLUMN week_league TEXT NOT NULL DEFAULT ''")
        if "week_subs" not in columns:db.execute("ALTER TABLE creators ADD COLUMN week_subs INTEGER NOT NULL DEFAULT 0")
        # For an in-progress v6 week, freeze each existing participant's current saved size.
        # This is idempotent and does not change any counted views or completed results.
        case=" ".join("WHEN subscribers >= "+str(l["minimum"])+" THEN '"+l["id"]+"'" for l in reversed(LEAGUES))
        db.execute("UPDATE creators SET week_league=CASE "+case+" ELSE 'rookie' END,week_subs=subscribers WHERE week_league='' AND week_start>=0")
        db.execute("CREATE INDEX IF NOT EXISTS creators_league_week ON creators(week_start,week_league,week_views DESC)")

        db.execute("CREATE TABLE IF NOT EXISTS tournament_meta (id INTEGER PRIMARY KEY CHECK(id=1), next_week INTEGER NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS tournament_results (
            week INTEGER NOT NULL, uid TEXT NOT NULL, scope TEXT NOT NULL, place INTEGER NOT NULL,
            name TEXT NOT NULL, score INTEGER NOT NULL, reward INTEGER NOT NULL, claimed INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(week,uid))""")
        db.execute("CREATE INDEX IF NOT EXISTS tournament_scope ON tournament_results(scope,week DESC,place)")
        db.execute("CREATE INDEX IF NOT EXISTS tournament_claims ON tournament_results(uid,claimed,week DESC)")
        tournament_columns={r["name"] for r in db.execute("PRAGMA table_info(tournament_results)")}
        if "league" not in tournament_columns:db.execute("ALTER TABLE tournament_results ADD COLUMN league TEXT NOT NULL DEFAULT 'legacy'")
        db.execute("CREATE INDEX IF NOT EXISTS tournament_league ON tournament_results(scope,league,week DESC,place)")
        db.execute("""CREATE TABLE IF NOT EXISTS weekly_goals (
            week INTEGER NOT NULL, uid TEXT NOT NULL, league TEXT NOT NULL, target INTEGER NOT NULL,
            reward INTEGER NOT NULL, score INTEGER NOT NULL, claimed INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(week,uid))""")
        db.execute("CREATE INDEX IF NOT EXISTS weekly_goal_claims ON weekly_goals(uid,claimed,week DESC)")

        db.execute("""CREATE TABLE IF NOT EXISTS battles (id TEXT PRIMARY KEY, sender TEXT NOT NULL, receiver TEXT NOT NULL, created REAL NOT NULL, status TEXT NOT NULL, started REAL, ends REAL)""")
        battle_columns={r["name"] for r in db.execute("PRAGMA table_info(battles)")}
        for name,default in (("prize_win",500),("prize_draw",200),("prize_loss",100),("prize_subs",0),("duration",86400)):
            if name not in battle_columns:db.execute(f"ALTER TABLE battles ADD COLUMN {name} INTEGER NOT NULL DEFAULT {default}")
        db.execute("CREATE INDEX IF NOT EXISTS battles_sender ON battles(sender,status,created)")
        db.execute("CREATE INDEX IF NOT EXISTS battles_receiver ON battles(receiver,status,created)")
        db.execute("""CREATE TABLE IF NOT EXISTS battle_entries (battle_id TEXT NOT NULL, uid TEXT NOT NULL, post TEXT NOT NULL, PRIMARY KEY(battle_id,uid))""")
        db.execute("""CREATE TABLE IF NOT EXISTS battle_claims (battle_id TEXT NOT NULL, uid TEXT NOT NULL, reward INTEGER NOT NULL, PRIMARY KEY(battle_id,uid))""")
        db.execute("""CREATE TABLE IF NOT EXISTS collabs (id TEXT PRIMARY KEY, sender TEXT NOT NULL, receiver TEXT NOT NULL, created INTEGER NOT NULL, status TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS collabs_receiver ON collabs(receiver, status)")
        db.execute("CREATE INDEX IF NOT EXISTS collabs_sender ON collabs(sender, created)")
        db.execute("CREATE TABLE IF NOT EXISTS social_friends (a TEXT NOT NULL,b TEXT NOT NULL,sender TEXT NOT NULL,status TEXT NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(a,b))")
        db.execute("CREATE INDEX IF NOT EXISTS social_friends_b ON social_friends(b)")
        db.execute("CREATE TABLE IF NOT EXISTS social_gifts (sender TEXT NOT NULL,receiver TEXT NOT NULL,day INTEGER NOT NULL,PRIMARY KEY(sender,receiver,day))")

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

# Bounded in-process per-account request limiter; payment callbacks are separate.
_request_lock=threading.Lock()
_request_windows=OrderedDict()
def request_allowed(uid,action):
    now=time.monotonic()
    group="community" if action=="community_status" else "admin" if action.startswith("admin_") else "game"
    limit={"community":12,"admin":90,"game":180}[group]
    key=(uid,group)
    with _request_lock:
        q=_request_windows.get(key)
        if q is None:
            if len(_request_windows)>=20000:
                _request_windows.popitem(last=False)
            q=deque()
            _request_windows[key]=q
        _request_windows.move_to_end(key)
        while q and q[0]<=now-60:q.popleft()
        if len(q)>=limit:return False
        q.append(now)
        return True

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


REF_LEVELS = (
    (100, 500),
    (1000, 1500),
    (10000, 5000),
    (100000, 15000),
    (1000000, 50000),
)

REF_ACTIVE = (
    (1, 1000),
    (3, 3000),
    (5, 7500),
    (10, 20000),
    (25, 50000),
    (50, 100000),
    (100, 250000),
)

def referral_register(db, uid, data, now):
    if not re.fullmatch(r"vk:[1-9][0-9]{0,18}", uid):
        return
    ref = data.get("referral")
    if not isinstance(ref, str) or not re.fullmatch(r"[1-9][0-9]{0,18}", ref):
        return
    inviter = "vk:" + ref
    def audit(reason):
        print("[REFERRAL]", uid, inviter, reason, flush=True)
    if inviter == uid:
        audit("self"); return
    if db.execute("SELECT 1 FROM referral_links WHERE invited=?", (uid,)).fetchone():
        return
    if not db.execute("SELECT 1 FROM creators WHERE uid=?", (inviter,)).fetchone():
        audit("inviter_missing"); return
    if banned(db, uid) or banned(db, inviter):
        audit("banned"); return
    row = db.execute("SELECT data FROM creators WHERE uid=?", (uid,)).fetchone()
    if row:
        p = json.loads(row[0])
        age = now - float(p.get("joined", 0))
        if not (0 <= age <= 600) or p.get("count", 0) or p.get("subs", 0):
            audit("existing_account"); return
    cur = db.execute(
        "INSERT OR IGNORE INTO referral_links VALUES(?,?,?)",
        (uid, inviter, int(now))
    )
    if cur.rowcount:
        audit("accepted_pending_commit")

def referral_pay(db, uid, player, key, amount, now):
    cur = db.execute(
        "INSERT OR IGNORE INTO referral_rewards VALUES(?,?,?,?)",
        (uid, key, amount, int(now))
    )
    if cur.rowcount == 1:
        player["cash"] += amount

def referral_count_bonus(db, uid, p, now):
    if not uid.startswith("vk:") or banned(db, uid):
        return
    total = db.execute(
        "SELECT COUNT(*) FROM referral_links r JOIN creators c ON c.uid=r.invited "
        "WHERE r.inviter=? AND NOT EXISTS (SELECT 1 FROM admin_bans b WHERE b.uid=r.invited)",
        (uid,)
    ).fetchone()[0]
    for count, amount in REF_ACTIVE:
        if total >= count:
            referral_pay(db, uid, p, "active:" + str(count), amount, now)

def referral_update(db, uid, p, now):
    row = db.execute(
        "SELECT inviter,created FROM referral_links WHERE invited=?",
        (uid,)
    ).fetchone()
    if not row:
        return
    inviter = row[0]
    if not db.execute("SELECT 1 FROM creators WHERE uid=?", (inviter,)).fetchone():
        return
    other = load_player(db, inviter, now)
    subs = int(p.get("subs", 0))
    before = other["cash"]
    bonus_subs=False
    if black_friday(row["created"]) and not banned(db,uid) and not banned(db,inviter):
        bonus_subs=db.execute("INSERT OR IGNORE INTO weekend_referral_bonus VALUES(?,?,?)",(uid,inviter,int(now))).rowcount==1
        if bonus_subs:
            other["subs"]+=2
            other["subs_peak"]=max(other.get("subs_peak",0),other["subs"])
            other.setdefault("notices",[])
            add_notice(other,"award","Чёрная пятница","+2 подписчика за нового приглашённого игрока",now)
    referral_pay(db, inviter, other,
                 "join:" + uid, 500, now)
    for level, amount in REF_LEVELS:
        if subs >= level:
            referral_pay(db, inviter, other,
                "friend:" + uid + ":" + str(level),
                amount, now)
    if subs >= 100:
        referral_pay(db, uid, p, "welcome", 500, now)
    referral_count_bonus(db, inviter, other, now)
    if other["cash"] != before or bonus_subs:
        save_player(db, inviter, other)



def referral_ranking(db, uid):
    rows=db.execute("""
        SELECT c.uid,c.data,
        COUNT(r.invited) AS total,
        COUNT(w.reward_key) AS active
        FROM creators c
        JOIN referral_links r ON r.inviter=c.uid
        JOIN creators f ON f.uid=r.invited
        LEFT JOIN referral_rewards w
        ON w.uid=c.uid
        AND w.reward_key=('friend:' || r.invited || ':100')
        WHERE c.uid LIKE 'vk:%'
        AND NOT EXISTS(
            SELECT 1 FROM admin_bans b
            WHERE b.uid=c.uid OR b.uid=f.uid
        )
        GROUP BY c.uid,c.data
        ORDER BY active DESC,total DESC,c.uid ASC
    """).fetchall()
    result=[]
    place=None
    for i,r in enumerate(rows,1):
        q=json.loads(r["data"])
        if r["uid"]==uid:
            place=i
        if i<=100:
            result.append(dict(
                place=i,
                name=q.get("name","Блогер"),
                total=r["total"],
                active=r["active"],
                mine=r["uid"]==uid,
                vk_profile=vk_profile(
                    r["uid"],q.get("vk_profile")
                )
            ))
    return dict(rows=result,place=place)

def referral_state(db, uid):
    friends = []
    rows = db.execute(
        "SELECT r.invited,c.data FROM referral_links r "
        "JOIN creators c ON c.uid=r.invited "
        "WHERE r.inviter=? ORDER BY r.created DESC",
        (uid,)
    ).fetchall()

    for row in rows:
        player = json.loads(row[1])
        friends.append({
            "name": player.get("name", "Блогер"),
            "subs": player.get("subs", 0)
        })

    active = db.execute(
        "SELECT COUNT(*) FROM referral_links r "
        "JOIN referral_rewards w ON w.uid=r.inviter "
        "AND w.reward_key=('friend:' || r.invited || ':100') "
        "WHERE r.inviter=?", (uid,)
    ).fetchone()[0]

    earned = db.execute(
        "SELECT COALESCE(SUM(amount),0) "
        "FROM referral_rewards WHERE uid=?",
        (uid,)
    ).fetchone()[0]

    title = "Новичок"
    for count, name in (
        (1, "Нетворкер"),
        (5, "Амбассадор"),
        (10, "Продюсер"),
        (25, "Медиамагнат"),
        (50, "Король хайпа"),
        (100, "Легенда блогосферы")
    ):
        if active >= count:
            title = name

    return {
        "code": uid[3:] if uid.startswith("vk:") else "",
        "friends": friends,
        "total": len(friends),
        "active": active,
        "earned": earned,
        "title": title,
        "levels": REF_LEVELS,
        "bonuses": REF_ACTIVE
    }

def new_player(uid, now):
    return dict(name="Мой канал", cash=500, subs=0, views=0, likes=0, comments=0, revenue=0, count=0,
                energy=100, energy_at=now, gear=0, posts=[], last_publish=0, daily_day=-1, daily_count=0,
                daily_claimed=False, ad_day=-1, ads=[], boost=0, joined=now, login_day=-1, login_streak=0, milestones=[],week_start=week_start(now),week_views=0,battles_played=0,battle_wins=0)

def load_player(db, uid, now):
    row = db.execute("SELECT data,week_league,week_subs FROM creators WHERE uid=?", (uid,)).fetchone()
    if not row:return new_player(uid,now)
    p=json.loads(row["data"])
    if league_by_id(row["week_league"]):
        p["week_league"],p["week_subs"]=row["week_league"],row["week_subs"]
    return p

def save_player(db, uid, p):
    league=league_snapshot(p)
    p["week_league"]=league["id"]
    p.setdefault("week_subs",p["subs"])
    db.execute("""INSERT INTO creators(uid,data,subscribers,week_start,week_views,week_league,week_subs) VALUES (?,?,?,?,?,?,?)
        ON CONFLICT(uid) DO UPDATE SET data=excluded.data,subscribers=excluded.subscribers,week_start=excluded.week_start,
        week_views=excluded.week_views,week_league=excluded.week_league,week_subs=excluded.week_subs""",
        (uid,json.dumps(p,ensure_ascii=False,separators=(",",":")),p["subs"],p.get("week_start",-1),p.get("week_views",0),league["id"],p["week_subs"]))

def trend(now):
    rng = random.Random(int(now//86400)+54946097)
    return rng.sample([g["id"] for g in GENRES],2)


def week_start(now):
    day=int(now//86400)
    return (day-(day+3)%7)*86400  # Monday 00:00 UTC

def distribution(x,pattern="steady"):
    x=max(0.0,min(1.0,x))
    points=GROWTH_CURVES.get(pattern,GROWTH_CURVES["steady"])
    for (a,y),(b,z) in zip(points,points[1:]):
        if x<=b:return y+(z-y)*(x-a)/(b-a)
    return 1.0

def post_finished(v,now):
    return now>=v.get("growth_at",v["at"])+v["duration"]

def post_views_at(v,now):
    if now<v.get("growth_at",v["at"]):return v.get("growth_base",0)
    if post_finished(v,now):return v["target"]
    x=(now-v["growth_at"])/max(1,v["duration"])
    initial=v.get("initial_share",0)
    portion=initial+(1-initial)*distribution(x,v.get("growth_pattern","steady"))
    return min(v["target"],v["growth_base"]+max(1 if initial>0 else 0,int((v["target"]-v["growth_base"])*portion)))

def make_reach(p,g,f,trending,boost,rng):
    # Existing followers are a separate audience, not multiplied by very expensive equipment.
    subs=max(0,p["subs"])
    discovery=(50+1.7*math.sqrt(subs))*GEAR[p["gear"]]["factor"]*f["factor"]
    followers=subs*.12*f["factor"]**.45
    fatigue=max(.55, .90**max(0,p["daily_count"]-3))
    skill=specialty(p,g["id"])
    advantage=min(6,skill["level"]-1+(2 if hired(p,"editor") else 0))
    # More variation, not faster average growth: ~1.01x base expected reach at level 1,
    # with a 1% rare breakout, weak results, and ordinary uploads.
    viral=rng.choices([.30,.65,.98,1.65,5.0],[6,16-advantage,65,12+advantage,1])[0]
    quality="weak" if viral<.8 else "viral" if viral>=5 else "good" if viral>1 else "normal"
    career_multiplier=min(1.25,max(.9,.9+.002*p.get("reputation",50))*(1+skill["bonus"]/100)*(1.05 if hired(p,"editor") else 1))
    target=round((discovery+followers)*career_multiplier*fatigue*(TREND_FACTOR if trending else 1)*(BOOST_FACTOR if boost else 1)*rng.uniform(.8,1.25)*viral)
    return max(8,min(MAX_VIEWS,target)),viral>=5,quality

def migrate_video(v,now):
    if v.get("curve")==3:return
    # Keep every number already credited; slow only unfinished, uncredited distribution.
    old_views=v["views"]
    old_remaining=max(0,v["target"]-old_views)
    remaining=min(old_remaining,max(12,min(150_000,int(v["target"]*.12))))
    f=lookup(FORMATS,v["format"])
    duration=f["duration"] if f else 2700
    v.update(curve=3,legacy_balance=True,growth_at=now if remaining else now-duration,duration=duration,
             growth_base=old_views,initial_share=0,target=old_views+remaining,
             reaction_views=old_views,reaction_base={k:v[k] for k in ("subs","likes","comments","revenue")},
             conversion=.012,like_rate=.045,comment_rate=.004,rpm=40)

def video_values(v,now):
    views=post_views_at(v,now)
    added=max(0,views-v["reaction_views"])
    base=v["reaction_base"]
    return dict(views=views,subs=base["subs"]+int(added*v["conversion"]),
                likes=base["likes"]+int(added*v["like_rate"]),
                comments=base["comments"]+int(added*v["comment_rate"]),
                revenue=base["revenue"]+int(added*v["rpm"]/1000))

def refresh(p, now):
    finish_v2_live(p,now)
    career_init(p)
    day=int(now//86400)
    current_week=week_start(now)
    new_week=p.get("week_start")!=current_week
    if new_week:p.update(week_start=current_week,week_views=0)
    lock_league=new_week or not league_by_id(p.get("week_league"))
    new_day=p["daily_day"]!=day
    p.setdefault("weekly_goals_done",0)
    p.setdefault("battle_wins",0)
    p.setdefault("battles_played",0)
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
        gained=max(0,int(weekend_energy_elapsed(p["energy_at"],now)//ENERGY_PERIOD))
        p["energy"]=min(100,p["energy"]+gained)
        p["energy_at"]=now if p["energy"]==100 else weekend_energy_advance(p["energy_at"],gained*ENERGY_PERIOD)
    for v in p["posts"]:
        migrate_video(v,now)
        if "notice_views" not in v:
            v["notice_views"]=v["views"]
            v["notice_viral"]=bool(v.get("viral") and v["views"]>=max(40,min(500,math.ceil(v["target"]*.2))))
        for key,new in video_values(v,now).items():
            delta=max(0,new-v[key])
            v[key]+=delta
            p[key]+=delta
            if key=="revenue":p["cash"]+=delta
            if key=="views" and not v.get("legacy_balance") and v["at"]>=current_week:
                p["week_views"]+=delta
        p["subs_peak"]=max(p["subs_peak"],p["subs"])
        finish_reputation(p,v,now)
        check_video_notices(p,v,now)
    check_plaques(p,now)
    if lock_league:p.update(week_league=league_for(p["subs"])["id"],week_subs=p["subs"])
    if new_day or "daily_reward" not in p:p["daily_reward"]=daily_reward(p["subs"])
    refresh_brand(p,now)
    if not p["studio_event"] and p["count"]>=2 and (p["count"]>=p["event_count"]+3 or day>p["event_day"]):
        candidates=[e for e in EVENTS if e["id"]!=p["last_event_kind"]]
        event=random.SystemRandom().choice(candidates)
        unit=120+min(300_000,p["subs"]//20)
        p["studio_event"]=dict(id=uuid.uuid4().hex[:12],kind=event["id"],unit=unit)
        p["event_count"]=p["count"]
        p["event_day"]=day
        p["last_event_kind"]=event["id"]

def lookup(items, key):
    return next((x for x in items if x["id"]==key),None)

class GameError(Exception): pass

# Limited seasonal event. All snowflake balances and results are isolated
# from the permanent subscriber ranking and paid purchases.
from datetime import datetime, timezone, timedelta
_MSK=timezone(timedelta(hours=3))
WINTER_START=int(datetime(2026,12,21,tzinfo=_MSK).timestamp())
WINTER_END=int(datetime(2027,1,11,tzinfo=_MSK).timestamp())
WINTER_SHOP_END=int(datetime(2027,1,18,tzinfo=_MSK).timestamp())
WINTER_DAYS=(WINTER_END-WINTER_START)//86400
WINTER_ITEMS=[
    dict(id="tree",name="Ледяная ёлка",desc="Эксклюзивная ёлка в студии",icon="🎄",price=65,bit=1),
    dict(id="lights",name="Северное сияние",desc="Бирюзовая праздничная гирлянда",icon="✨",price=90,bit=2),
    dict(id="frost",name="Морозное окно",desc="Снег и ледяные узоры за окном",icon="❄️",price=120,bit=4),
]
WINTER_TITLES={g["id"]:[
    "Мой новогодний выпуск: "+g["name"].lower(),
    "Зимний челлендж — получилось ли?",
    "Последний выпуск в этом году"
] for g in GENRES}
WINTER_AWARDS=[dict(name="Первый снег",score=50),dict(name="Зимняя звезда",score=150),dict(name="Легенда зимы",score=300)]

def winter_active(now):
    return WINTER_START<=now<WINTER_END

def winter_ideas(now):
    return IDEAS+([dict(id="winter",name="Зимний выпуск",desc="+8 снежинок за ролик (первые 8 видео за день)")] if winter_active(now) else [])

def winter_init_db(db):
    db.execute("""CREATE TABLE IF NOT EXISTS winter_progress(uid TEXT PRIMARY KEY,snow INTEGER NOT NULL DEFAULT 0,score INTEGER NOT NULL DEFAULT 0,owned INTEGER NOT NULL DEFAULT 0,equipped INTEGER NOT NULL DEFAULT 0)""")
    db.execute("""CREATE INDEX IF NOT EXISTS winter_score ON winter_progress(score DESC,uid)""")
    db.execute("""CREATE TABLE IF NOT EXISTS winter_days(uid TEXT NOT NULL,day INTEGER NOT NULL,pubs INTEGER NOT NULL DEFAULT 0,gift INTEGER NOT NULL DEFAULT 0,task INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(uid,day))""")
    db.execute("""CREATE TABLE IF NOT EXISTS winter_results(uid TEXT PRIMARY KEY,scope TEXT NOT NULL,place INTEGER NOT NULL,name TEXT NOT NULL,score INTEGER NOT NULL,reward INTEGER NOT NULL,claimed INTEGER NOT NULL DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS winter_meta(id INTEGER PRIMARY KEY CHECK(id=1))""")

# Score is lifetime earned snow (not spendable snow). Retroactive XP therefore
# includes activity before v21 and cannot be purchased or increased by spending.
PASS_LEVELS=30
PASS_STEP=30
PASS_FREE_SPECIAL={
    5:dict(profile="frame_snow"),10:dict(profile="nick_frost"),
    15:dict(profile="title_winter_author"),25:dict(decor="pass_winter_wall"),
    30:dict(cash=1000),
}
PASS_PREMIUM_SPECIAL={
    5:dict(profile="frame_ice_crown"),10:dict(profile="nick_aurora"),
    15:dict(decor="pass_winter_hood"),20:dict(profile="title_winter_legend"),
    25:dict(cash=2000),30:dict(profile="frame_aurora"),
}
def pass_reward(level,premium):
    if premium:return dict(PASS_PREMIUM_SPECIAL.get(level,dict(cash=200+20*level)))
    if level in PASS_FREE_SPECIAL:return dict(PASS_FREE_SPECIAL[level])
    return dict(energy=10) if level%3==0 else dict(cash=100+10*level)

def appearance_owned(p):
    owned=set(p.get("donation_owned",[]))
    result={i["id"] for i in PROFILE_ITEMS if i["price"] is not None and i["id"] in owned}
    for premium,key in ((False,"pass_free_claimed"),(True,"pass_premium_claimed")):
        if premium and PASS_SKU not in owned:continue
        for level in p.get(key,[]):
            if type(level) is int and 1<=level<=PASS_LEVELS:
                reward=pass_reward(level,premium)
                if reward.get("profile"):result.add(reward["profile"])
    return result | set(p.get('contest_owned',[]))

def public_appearance(p):
    owned=appearance_owned(p)
    equipped=p.get("appearance",{})
    return {i["slot"]:i["id"] for i in PROFILE_ITEMS if i["id"] in owned and equipped.get(i["slot"])==i["id"]}

def clean_appearance(p):
    p["appearance"]=public_appearance(p)

def appearance_action(p,data):
    if data["action"]=="appearance_reset":
        slot=data.get("item")
        if slot not in ("frame","nick","title"):raise GameError("Оформление не найдено.")
        p["appearance"].pop(slot,None)
        return "Обычное оформление восстановлено."
    item=lookup(PROFILE_ITEMS,data.get("item"))
    if not item or item["id"] not in appearance_owned(p):raise GameError("Сначала получи оформление.")
    p["appearance"][item["slot"]]=item["id"]
    return "Оформление профиля установлено!"

def pass_progress(db,uid):
    row=db.execute("SELECT score FROM winter_progress WHERE uid=?",(uid,)).fetchone()
    xp=min(PASS_LEVELS*PASS_STEP,max(0,row["score"] if row else 0))
    return xp,xp//PASS_STEP

def pass_claims_open(now):
    return WINTER_START<=now<WINTER_SHOP_END

def pass_reward_public(reward):
    result=dict(reward)
    if reward.get("profile"):result["name"]=lookup(PROFILE_ITEMS,reward["profile"])["name"]
    elif reward.get("decor"):result["name"]=lookup(DECOR,reward["decor"])["name"]
    return result

def public_pass(db,uid,p,now):
    if now<WINTER_START:return None
    xp,level=pass_progress(db,uid)
    premium=PASS_SKU in p.get("donation_owned",[])
    # Preserve access to the completed pass after the deadline, without purchases.
    if now>=WINTER_SHOP_END and not (level or premium or p.get("pass_free_claimed")):return None
    rows=[];available=0;energy=p["energy"]
    for n in range(1,PASS_LEVELS+1):
        row={"level":n,"xp":n*PASS_STEP}
        for paid,key in ((False,"free"),(True,"premium")):
            reward=pass_reward(n,paid)
            claimed=n in p.get("pass_"+key+"_claimed",[])
            unlocked=level>=n and (not paid or premium)
            can=pass_claims_open(now) and unlocked and not claimed and energy+reward.get("energy",0)<=100
            if can:available+=1;energy+=reward.get("energy",0)
            row[key]=dict(pass_reward_public(reward),claimed=claimed,unlocked=unlocked,claimable=can)
        rows.append(row)
    return dict(xp=xp,level=level,step=PASS_STEP,max_level=PASS_LEVELS,active=winter_active(now),
                claim_open=pass_claims_open(now),end=WINTER_END,claim_end=WINTER_SHOP_END,premium=premium,
                sku=PASS_SKU,price=weekend_price(lookup(DONATE_CATALOG,PASS_SKU),now),rows=rows,available=available)

def claim_season_pass(db,uid,p,now):
    if not pass_claims_open(now):raise GameError("Срок получения наград завершён.")
    _,level=pass_progress(db,uid)
    owned=PASS_SKU in p.get("donation_owned",[])
    count=0
    for n in range(1,level+1):
        for paid,key in ((False,"pass_free_claimed"),(True,"pass_premium_claimed")):
            if paid and not owned or n in p[key]:continue
            reward=pass_reward(n,paid)
            if p["energy"]+reward.get("energy",0)>100:continue
            p["cash"]+=reward.get("cash",0)
            p["energy"]+=reward.get("energy",0)
            if reward.get("decor") and reward["decor"] not in p["decor_owned"]:p["decor_owned"].append(reward["decor"])
            p[key].append(n);count+=1
    if not count:raise GameError("Нет доступных наград. Для наград энергией сначала потрать энергию.")
    collect_debt(p)
    return "Получено наград пропуска: "+str(count)+"!"

def refund_season_pass(p):
    # Premium supplies cosmetics and cash only; free rewards remain untouched.
    cash=0
    for n in set(p.get("pass_premium_claimed",[])):
        if type(n) is not int or not 1<=n<=PASS_LEVELS:continue
        reward=pass_reward(n,True)
        cash+=reward.get("cash",0)
        if reward.get("decor"):
            p["decor_owned"]=[x for x in p["decor_owned"] if x!=reward["decor"]]
            p["decor_equipped"]={k:v for k,v in p["decor_equipped"].items() if v!=reward["decor"]}
    p["pass_premium_claimed"]=[]
    p["donation_debt"]+=cash
    collect_debt(p)
    clean_appearance(p)

def winter_day(now):
    return int((now-WINTER_START)//86400)

def winter_progress(db,uid):
    db.execute("INSERT OR IGNORE INTO winter_progress(uid) VALUES(?)",(uid,))
    return db.execute("SELECT * FROM winter_progress WHERE uid=?",(uid,)).fetchone()

def winter_today(db,uid,now):
    day=winter_day(now)
    db.execute("INSERT OR IGNORE INTO winter_days(uid,day) VALUES(?,?)",(uid,day))
    return db.execute("SELECT * FROM winter_days WHERE uid=? AND day=?",(uid,day)).fetchone()

def winter_credit(db,uid,amount):
    winter_progress(db,uid)
    db.execute("UPDATE winter_progress SET snow=snow+?,score=score+? WHERE uid=?",(amount,amount,uid))

def winter_publish(db,uid,p,idea,now):
    if not winter_active(now):return 0
    day=winter_today(db,uid,now)
    if day["pubs"]>=8:return 0
    db.execute("UPDATE winter_days SET pubs=pubs+1 WHERE uid=? AND day=?",(uid,day["day"]))
    amount=8 if idea=="winter" else 4
    winter_credit(db,uid,amount)
    return amount

def ensure_winter_promo(db,now):
    if winter_active(now):
        db.execute("""INSERT OR IGNORE INTO campaigns(kind,code,title,body,cash,energy,scaled,max_claims,audience,created,expires,active,claims)
                      VALUES('promo','NEWYEAR2027','Новогодний подарок','Счастливого Нового года!',1000,0,1,0,'all',?,?,1,0)""",(WINTER_START,WINTER_END))

def finalize_winter(db,now):
    if now<WINTER_END or db.execute("SELECT 1 FROM winter_meta WHERE id=1").fetchone():return
    rows=db.execute("""SELECT w.uid,w.score,c.data,c.subscribers FROM winter_progress w
        JOIN creators c ON c.uid=w.uid WHERE w.score>0
        AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=w.uid)
        ORDER BY w.score DESC,w.uid ASC""")
    places={}
    for row in rows:
        scope=row["uid"].split(":")[0]
        place=places.get(scope,0)+1;places[scope]=place
        if place>20:continue
        reward=([1500,1000,600][place-1]+min(50000,max(0,row["subscribers"])//(25*place))) if place<=3 else 0
        db.execute("INSERT INTO winter_results(uid,scope,place,name,score,reward) VALUES(?,?,?,?,?,?)",
                   (row["uid"],scope,place,json.loads(row["data"])["name"],row["score"],reward))
    db.execute("INSERT INTO winter_meta(id) VALUES(1)")

def winter_action(db,uid,p,data,now):
    cmd=data["action"]
    if cmd=="winter_rank_claim":
        finalize_winter(db,now)
        r=db.execute("SELECT * FROM winter_results WHERE uid=?",(uid,)).fetchone()
        if not r or not r["reward"] or r["claimed"]:raise GameError("Награда рейтинга недоступна.")
        db.execute("UPDATE winter_results SET claimed=1 WHERE uid=?",(uid,))
        p["cash"]+=r["reward"]
        return "Получена награда зимнего рейтинга!"
    if cmd in ("winter_gift","winter_task"):
        if not winter_active(now):raise GameError("Зимнее событие завершено.")
        day=winter_today(db,uid,now)
        if cmd=="winter_gift":
            if day["gift"]:raise GameError("Сегодняшний подарок уже получен.")
            db.execute("UPDATE winter_days SET gift=1 WHERE uid=? AND day=?",(uid,day["day"]))
            winter_credit(db,uid,15)
            p["cash"]+=120+min(5000,max(0,p["subs"])//100)
            return "Праздничный подарок: +15 снежинок и игровые ₽!"
        if day["pubs"]<3 or day["task"]:raise GameError("Задание ещё не выполнено или награда уже получена.")
        db.execute("UPDATE winter_days SET task=1 WHERE uid=? AND day=?",(uid,day["day"]))
        winter_credit(db,uid,12)
        return "Зимнее задание выполнено: +12 снежинок!"
    if cmd in ("winter_buy","winter_equip"):
        item=lookup(WINTER_ITEMS,data.get("item"))
        if not item:raise GameError("Предмет не найден.")
        r=winter_progress(db,uid);bit=item["bit"]
        if cmd=="winter_buy":
            if not WINTER_START<=now<WINTER_SHOP_END:raise GameError("Зимний магазин закрыт.")
            if r["owned"]&bit or r["snow"]<weekend_price(item,now):raise GameError("Предмет уже получен или не хватает снежинок.")
            db.execute("UPDATE winter_progress SET snow=snow-?,owned=owned|?,equipped=equipped|? WHERE uid=?",(weekend_price(item,now),bit,bit,uid))
            return "Украшение получено и установлено!"
        if not r["owned"]&bit:raise GameError("Сначала получи украшение.")
        db.execute("UPDATE winter_progress SET equipped=? WHERE uid=?",(r["equipped"]^bit,uid))
        return "Оформление студии обновлено."
    raise GameError("Неизвестное действие.")

def public_winter(db,uid,p,now):
    if now<WINTER_START:return None
    r=db.execute("SELECT * FROM winter_progress WHERE uid=?",(uid,)).fetchone()
    active=winter_active(now)
    shop=now<WINTER_SHOP_END
    if not active and not r:return None
    snow,score,owned,equipped=(r[k] for k in ("snow","score","owned","equipped")) if r else (0,0,0,0)
    days={d["day"]:d for d in db.execute("SELECT * FROM winter_days WHERE uid=?",(uid,))}
    day=winter_day(now);today=days.get(day)
    scope=uid.split(":")[0]
    ranking=[]
    if active:
        rows=db.execute("""SELECT w.uid,w.score,c.data FROM winter_progress w JOIN creators c ON c.uid=w.uid
          WHERE w.uid LIKE ? AND w.score>0 AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=w.uid)
          ORDER BY w.score DESC,w.uid ASC LIMIT 20""",(scope+":%",))
        for i,row in enumerate(rows,1):
            ranking.append(dict(place=i,name=json.loads(row["data"])["name"],score=row["score"],mine=row["uid"]==uid))
        place=(db.execute("""SELECT COUNT(*) FROM winter_progress w JOIN creators c ON c.uid=w.uid WHERE w.uid LIKE ?
                   AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=w.uid)
                   AND (w.score>? OR (w.score=? AND w.uid<?))""",(scope+":%",score,score,uid)).fetchone()[0]+1) if score else None
        result=None
    else:
        for row in db.execute("SELECT * FROM winter_results WHERE scope=? ORDER BY place",(scope,)):
            ranking.append(dict(place=row["place"],name=row["name"],score=row["score"],mine=row["uid"]==uid))
        rr=db.execute("SELECT place,reward,claimed FROM winter_results WHERE uid=?",(uid,)).fetchone()
        result=dict(rr) if rr else None
        place=result["place"] if result else None
    gifts=sum(d["gift"] for d in days.values())
    promo=db.execute("SELECT * FROM campaigns WHERE code='NEWYEAR2027'").fetchone() if active and uid.startswith("vk:") else None
    return dict(active=active,shop_open=shop,start=WINTER_START,end=WINTER_END,shop_end=WINTER_SHOP_END,day=day,
        snow=snow,score=score,place=place,ranking=ranking,result=result,
        calendar=["claimed" if days.get(i) and days[i]["gift"] else "today" if active and i==day else "missed" if i<day else "future" for i in range(WINTER_DAYS)],
        pubs=today["pubs"] if today else 0,gift_claimed=bool(today and today["gift"]),task_claimed=bool(today and today["task"]),
        gift_cash=120+min(5000,max(0,p["subs"])//100),
        items=[dict({k:v for k,v in weekend_product(x,now).items() if k!="bit"},owned=bool(owned&x["bit"]),equipped=bool(equipped&x["bit"])) for x in WINTER_ITEMS],
        achievements=[dict(a,earned=score>=a["score"]) for a in WINTER_AWARDS]+[dict(name="Семь зимних дней",days=7,earned=gifts>=7)],
        gift_days=gifts,titles=WINTER_TITLES if active else {},promo_code="NEWYEAR2027" if promo and active_campaign(promo,now) else None)


BATTLE_PERIOD=86400
BATTLE_MIN_SUBS=100
BATTLE_MAX_RATIO=3

def battle_busy(db,uid,now):
    return db.execute("""SELECT 1 FROM battles WHERE (sender=? OR receiver=?) AND
        ((status='pending' AND created>?) OR (status='active' AND ends>?)) LIMIT 1""",(uid,uid,now-BATTLE_PERIOD,now)).fetchone() is not None

def battle_peer_ok(p,other):
    a,b=p["subs"],other["subs"]
    return max(a,b)<=BATTLE_MAX_RATIO*max(100,min(a,b))

def battle_entries(db,r,now):
    entries={x["uid"]:json.loads(x["post"]) for x in db.execute("SELECT uid,post FROM battle_entries WHERE battle_id=?",(r["id"],))}
    scores={uid:post_views_at(v,min(now,r["ends"])) for uid,v in entries.items()}
    return entries,scores

def register_battle_entry(db,uid,video,now):
    r=db.execute("""SELECT * FROM battles WHERE (sender=? OR receiver=?) AND status='active' AND started<=? AND ends>? LIMIT 1""",(uid,uid,now,now)).fetchone()
    if r:
        # The first new publication is the entry. Store an immutable organic reach snapshot.
        # Paid promotion and later deletion cannot change the competition's score.
        db.execute("INSERT OR IGNORE INTO battle_entries(battle_id,uid,post) VALUES (?,?,?)",(r["id"],uid,json.dumps(video,ensure_ascii=False,separators=(",",":"))))

def battle_reward(r,uid,entries,scores):
    if len(entries)!=2:return 0
    other=r["receiver"] if uid==r["sender"] else r["sender"]
    a,b=scores[uid],scores[other]
    return r["prize_draw"] if a==b else r["prize_win"] if a>b else r["prize_loss"]

def battle_action(db,uid,p,data,now):
    cmd=data["action"]
    if cmd=="battle_invite":
        target=data.get("target")
        if not isinstance(target,str) or target==uid or target.split(":")[0]!=uid.split(":")[0]:
            raise GameError("Выбери другого участника.")
        row=db.execute("SELECT data FROM creators WHERE uid=?",(target,)).fetchone()
        if banned(db,target):raise GameError("Этот игрок недоступен.")
        if not row or not battle_peer_ok(p,json.loads(row["data"])):
            raise GameError("Выбери соперника похожего масштаба.")
        if battle_busy(db,uid,now) or battle_busy(db,target,now):
            raise GameError("У кого-то из вас уже есть батл или приглашение.")
        if db.execute("SELECT 1 FROM battles WHERE sender=? AND created>? LIMIT 1",(uid,now-BATTLE_PERIOD)).fetchone():
            raise GameError("Можно вызвать соперника один раз за 24 часа.")
        size=min(p["subs"],json.loads(row["data"])["subs"])
        win,draw,loss=battle_prizes(size)
        db.execute("INSERT INTO battles(id,sender,receiver,created,status,prize_win,prize_draw,prize_loss,prize_subs,duration) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (uuid.uuid4().hex,uid,target,now,"pending",win,draw,loss,size,1800 if data.get("quick") is True else 86400))
        social_notice(db,target,"Вызов на батл",p["name"]+" приглашает тебя на соревнование.",now)
        return "Вызов отправлен! Ждём согласия соперника."
    if cmd in ("battle_accept","battle_decline","battle_cancel"):
        r=db.execute("SELECT * FROM battles WHERE id=? AND status='pending' AND created>?",(str(data.get("item","")),now-BATTLE_PERIOD)).fetchone()
        if not r or uid!=(r["sender"] if cmd=="battle_cancel" else r["receiver"]):
            raise GameError("Приглашение уже недоступно.")
        if cmd=="battle_accept":
            if banned(db,r["sender"]):raise GameError("Этот игрок недоступен.")
            other=load_player(db,r["sender"],now)
            if not battle_peer_ok(p,other):
                raise GameError("Каналы теперь относятся к разным масштабам. Выбери другого соперника.")
            db.execute("UPDATE battles SET status='active',started=?,ends=? WHERE id=?",(now,now+r["duration"],r["id"]))
            return "Батл начался! Следующий ролик станет твоим участником."
        db.execute("UPDATE battles SET status=? WHERE id=?",("cancelled" if cmd=="battle_cancel" else "declined",r["id"]))
        return "Приглашение отменено." if cmd=="battle_cancel" else "Вызов отклонён."
    if cmd=="battle_claim":
        r=db.execute("SELECT * FROM battles WHERE id=? AND (sender=? OR receiver=?) AND status='active' AND ends<=?",(str(data.get("item","")),uid,uid,now)).fetchone()
        if not r:raise GameError("Батл ещё не завершён.")
        if db.execute("SELECT 1 FROM battle_claims WHERE battle_id=? AND uid=?",(r["id"],uid)).fetchone():
            raise GameError("Результат уже получен.")
        entries,scores=battle_entries(db,r,now)
        reward=battle_reward(r,uid,entries,scores)
        db.execute("INSERT INTO battle_claims VALUES(?,?,?)",(r["id"],uid,reward))
        if len(entries)==2:
            p["battles_played"]+=1
            if scores[uid]>scores[r["receiver"] if uid==r["sender"] else r["sender"]]:p["battle_wins"]+=1
        p["cash"]+=reward
        p["revenue"]+=reward
        return f"Награда за батл: +{reward} ₽." if reward else "Батл не состоялся: нужны публикации обоих участников."
    raise GameError("Неизвестное действие.")

def public_battles(db,uid,now):
    rows=db.execute("""SELECT * FROM battles WHERE (sender=? OR receiver=?) AND
      ((status='pending' AND created>?) OR status='active') AND created>=? ORDER BY created DESC LIMIT 50""",(uid,uid,now-BATTLE_PERIOD,load_player(db,uid,now).get("reset_at",0)))
    result=[]
    for r in rows:
        other=r["receiver"] if uid==r["sender"] else r["sender"]
        if r["status"]=="pending" and banned(db,other):continue
        other_row=db.execute("SELECT data FROM creators WHERE uid=?",(other,)).fetchone()
        other_name=json.loads(other_row["data"])["name"] if other_row else "Блогер"
        entry=dict(id=r["id"],opponent=other_name,opponent_id=other,incoming=r["receiver"]==uid,status=r["status"],prize_win=r["prize_win"],prize_draw=r["prize_draw"],prize_loss=r["prize_loss"],prize_subs=r["prize_subs"],duration=r["duration"])
        if r["status"]=="pending":
            entry["ends"]=r["created"]+BATTLE_PERIOD
        else:
            entries,scores=battle_entries(db,r,now)
            entry.update(ends=r["ends"],started=r["started"],mine=scores.get(uid,0),theirs=scores.get(other,0),
                         my_entry=uid in entries,their_entry=other in entries)
            if r["ends"]<=now:
                claimed=db.execute("SELECT reward FROM battle_claims WHERE battle_id=? AND uid=?",(r["id"],uid)).fetchone()
                entry.update(status="finished",reward=battle_reward(r,uid,entries,scores),claimed=claimed is not None)
                if claimed is not None and r["ends"]<now-7*86400:continue
        result.append(entry)
    # Active and still actionable first. Keep past results compact.
    result.sort(key=lambda i: (i["status"]=="finished",i.get("claimed",False),-i["ends"]))
    return result[:8]

def tournament_score(row,week):
    p=json.loads(row["data"])
    deadline=week+604800
    # Credited views include completed videos that may have left the 60-video history.
    # Account for the still-pending reach that took place before the deadline while offline.
    score=max(0,row["week_views"])
    for v in p["posts"]:
        if v.get("curve")==3 and not v.get("legacy_balance") and week<=v["at"]<deadline:
            score+=max(0,post_views_at(v,deadline)-v["views"])
    return score

def finalize_tournaments(db,now):
    current=week_start(now)
    meta=db.execute("SELECT next_week FROM tournament_meta WHERE id=1").fetchone()
    if meta is None:
        db.execute("INSERT INTO tournament_meta(id,next_week) VALUES(1,?)",(current,))
        return
    if current<=meta["next_week"]:return
    # Always finalize before any weekly reset, accounting for offline distribution.
    best={}
    rows=db.execute("SELECT uid,data,week_start,week_views,week_league,week_subs,subscribers FROM creators WHERE week_start>=? AND week_start<? AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=creators.uid)",(meta["next_week"],current))
    for row in rows:
        uid=row["uid"]
        scope=uid.split(":")[0]
        if scope not in ("vk","demo"):continue
        week=row["week_start"]
        score=tournament_score(row,week)
        if score<=0:continue
        league=league_by_id(row["week_league"]) or league_for(row["subscribers"])
        start_subs=row["week_subs"] if league_by_id(row["week_league"]) else row["subscribers"]
        target,reward=goal_terms(start_subs,league)
        if score>=target:
            db.execute("INSERT OR IGNORE INTO weekly_goals(week,uid,league,target,reward,score) VALUES(?,?,?,?,?,?)",(week,uid,league["id"],target,reward,score))
        entry=(score,uid,json.loads(row["data"])["name"])
        group=best.setdefault((week,scope,league["id"]),[])
        group.append(entry)
        group.sort(key=lambda e:(-e[0],e[1]))
        del group[3:]
    for (week,scope,lid),group in best.items():
        league=league_by_id(lid)
        for place,(score,uid,name) in enumerate(group,1):
            db.execute("INSERT OR IGNORE INTO tournament_results(week,uid,scope,place,name,score,reward,league) VALUES(?,?,?,?,?,?,?,?)",
                       (week,uid,scope,place,name,score,league["prizes"][place-1],lid))
    db.execute("UPDATE tournament_meta SET next_week=? WHERE id=1",(current,))

def weekly_goal_claim(db,uid,p,data,now):
    raw=data.get("item")
    if not isinstance(raw,str) or not re.fullmatch(r"[0-9]{1,12}",raw):raise GameError("Выбери недельную цель.")
    wk=int(raw)
    current=week_start(now)
    if wk==current:
        league=league_snapshot(p)
        target,reward=goal_terms(p.get("week_subs",p["subs"]),league)
        score=p["week_views"]
        if score<target:raise GameError("Цель ещё не выполнена.")
        db.execute("INSERT OR IGNORE INTO weekly_goals(week,uid,league,target,reward,score) VALUES(?,?,?,?,?,?)",(wk,uid,league["id"],target,reward,score))
    row=db.execute("SELECT * FROM weekly_goals WHERE week=? AND uid=? AND claimed=0",(wk,uid)).fetchone()
    if not row or wk>current:raise GameError("Награда недоступна или уже получена.")
    db.execute("UPDATE weekly_goals SET claimed=1 WHERE week=? AND uid=?",(wk,uid))
    p["cash"]+=row["reward"]
    p["weekly_goals_done"]=p.get("weekly_goals_done",0)+1
    return f"Недельная цель выполнена! +{row['reward']} ₽."

def public_weekly_goal(db,uid,p,now):
    wk=week_start(now)
    league=league_snapshot(p)
    target,reward=goal_terms(p.get("week_subs",p["subs"]),league)
    row=db.execute("SELECT claimed FROM weekly_goals WHERE week=? AND uid=?",(wk,uid)).fetchone()
    pending=[dict(r) for r in db.execute("SELECT week,target,reward,score,league FROM weekly_goals WHERE uid=? AND claimed=0 AND week<? ORDER BY week DESC LIMIT 20",(uid,wk))]
    return dict(week=wk,target=target,reward=reward,score=p["week_views"],claimed=bool(row and row["claimed"]),pending=pending)

def tournament_claim(db,uid,p,data,now):
    raw=data.get("item")
    if not isinstance(raw,str) or not re.fullmatch(r"[0-9]{1,12}",raw):raise GameError("Выбери завершённый турнир.")
    r=db.execute("SELECT * FROM tournament_results WHERE week=? AND uid=? AND claimed=0",(int(raw),uid)).fetchone()
    if not r or r["week"]+604800>now:raise GameError("Награда недоступна или уже получена.")
    db.execute("UPDATE tournament_results SET claimed=1 WHERE week=? AND uid=?",(r["week"],uid))
    p["cash"]+=r["reward"]
    p["tournament_medals"][str(r["place"])]+=1
    return f"Приз турнира: +{r['reward']} ₽!"

def public_tournament(db,uid,now,p=None):
    if p is None:p=load_player(db,uid,now)
    league=league_snapshot(p)
    scope=uid.split(":")[0]
    latest=db.execute("SELECT MAX(week) FROM tournament_results WHERE scope=? AND league=?",(scope,league["id"])).fetchone()[0]
    winners=[] if latest is None else [dict(week=r["week"],place=r["place"],name=r["name"],score=r["score"],reward=r["reward"],mine=r["uid"]==uid,league=r["league"])
        for r in db.execute("SELECT * FROM tournament_results WHERE scope=? AND league=? AND week=? ORDER BY place",(scope,league["id"],latest))]
    pending=[dict(week=r["week"],place=r["place"],score=r["score"],reward=r["reward"],league=r["league"]) for r in db.execute(
        "SELECT week,place,score,reward,league FROM tournament_results WHERE uid=? AND claimed=0 ORDER BY week DESC LIMIT 20",(uid,))]
    return dict(prizes=league["prizes"],league=league["id"],league_subs=p.get("week_subs",p["subs"]),leagues=LEAGUES,week=week_start(now),last_week=latest,winners=winners,pending=pending)

def v2_action(p,data,now):
    cmd=data["action"]
    day=int(now//86400)
    v=p.setdefault("v2",{})
    if cmd=="v2_daily":
        raise GameError("Получите подарок в общем календаре.")
    if cmd=="v2_achievement":
        goals={"posts10":(10,300),"posts50":(50,1200),"posts100":(100,3000)}
        key=data.get("item")
        if not isinstance(key,str) or key not in goals:raise GameError("Достижение не найдено.")
        target,reward=goals[key]
        claimed=v.setdefault("achievements",[])
        if key in claimed or p["count"]<target:raise GameError("Награда недоступна.")
        claimed.append(key)
        p["cash"]+=reward
        return f"Награда за достижение: +{reward} ₽"
    if cmd=="v2_live_start":
        if v.get("live") or v.get("live_day")==day:raise GameError("Эфир уже начат или проведён сегодня.")
        if p["energy"]<15:raise GameError("Нужно 15 энергии.")
        if p["energy"]==100:p["energy_at"]=now
        p["energy"]-=15
        v["live_day"]=day
        v["live"]=dict(start=now,duration=1800,chat_interval=60,chat_limit=30,interactions=0,last=None,base=min(500,3+int(math.sqrt(max(0,p["subs"])))))
        return "Эфир начался! До завершения 30 минут."
    live=v.get("live")
    if not live:
        if cmd=="v2_live_finish" and v.get("last_live"):
            return "Эфир уже завершён."
        raise GameError("Нет активного эфира.")
    duration=live.get("duration",120)
    interval=live.get("chat_interval",10)
    limit=live.get("chat_limit",5)
    if cmd=="v2_live_chat":
        if now>=live["start"]+duration:raise GameError("Эфир уже завершён.")
        if live["interactions"]>=limit:raise GameError("Лимит ответов за эфир достигнут.")
        last=live.get("last")
        if live["interactions"] and last is not None and now-last<interval:
            raise GameError(f"Следующий ответ через {math.ceil(interval-(now-last))} сек.")
        live["last"]=now
        live["interactions"]+=1
        return "Зрители оценили общение!"
    if cmd=="v2_live_finish":
        if now<live["start"]+duration:raise GameError("Эфир ещё не завершён.")
        return finish_v2_live(p,now)
    raise GameError("Неизвестная команда.")

def finish_v2_live(p,now):
    """Settle an expired broadcast exactly once; preserve the existing payout cap."""
    v=p.get("v2",{})
    live=v.get("live")
    if not live:return ""
    seconds=live.get("duration",120)
    if now<live["start"]+seconds:return ""
    viewers=live["base"]+live["interactions"]*2
    reward=min(250,viewers*seconds//60)
    p["cash"]+=reward
    v["last_live"]=dict(viewers=viewers,reward=reward,seconds=seconds,interactions=live["interactions"])
    v["live"]=None
    return "Эфир завершён: "+str(reward)+" ₽"


def social_action(db,uid,p,data,now):
    cmd=data["action"]
    target=data.get("item")
    if not isinstance(target,str) or target==uid or target.split(":")[0]!=uid.split(":")[0] or banned(db,target) or not db.execute("SELECT 1 FROM creators WHERE uid=?",(target,)).fetchone():
        raise GameError("Игрок недоступен.")
    a,b=sorted((uid,target))
    row=db.execute("SELECT * FROM social_friends WHERE a=? AND b=?",(a,b)).fetchone()
    if cmd=="friend_request":
        if row:raise GameError("Заявка или дружба уже существует.")
        if db.execute("SELECT COUNT(*) FROM social_friends WHERE a=? OR b=?",(uid,uid)).fetchone()[0]>=100 or db.execute("SELECT COUNT(*) FROM social_friends WHERE a=? OR b=?",(target,target)).fetchone()[0]>=100:
            raise GameError("Лимит друзей и заявок достигнут.")
        db.execute("INSERT INTO social_friends VALUES(?,?,?,?,?)",(a,b,uid,"pending",int(now)))
        social_notice(db,target,"Новая заявка в друзья",p["name"]+" хочет добавить тебя в друзья.",now)
        return "Заявка отправлена."
    if not row:raise GameError("Заявка недоступна.")
    if cmd=="friend_accept":
        if row["status"]!="pending" or row["sender"]==uid:raise GameError("Нет входящей заявки.")
        db.execute("UPDATE social_friends SET status='accepted' WHERE a=? AND b=?",(a,b))
        social_notice(db,target,"Новый друг",p["name"]+" принял заявку.",now)
        return "Теперь вы друзья!"
    if cmd=="friend_remove":
        db.execute("DELETE FROM social_friends WHERE a=? AND b=?",(a,b))
        return "Связь удалена."
    if cmd=="friend_gift":
        if row["status"]!="accepted":raise GameError("Подарки доступны только друзьям.")
        day=int(now//86400)
        if db.execute("SELECT COUNT(*) FROM social_gifts WHERE sender=? AND day=?",(uid,day)).fetchone()[0]>=3:
            raise GameError("Сегодня все три подарка отправлены.")
        if db.execute("SELECT 1 FROM social_gifts WHERE sender=? AND receiver=? AND day=?",(uid,target,day)).fetchone():
            raise GameError("Сегодня ты уже поддержал этого друга.")
        other=load_player(db,target,now)
        refresh(other,now)
        gain=min(10,max(0,100-other["energy"]))
        if gain<=0:raise GameError("У друга уже полная энергия.")
        other["energy"]+=gain
        add_notice(other,"social","Подарок энергии",p["name"]+f" подарил +{gain} энергии.",now)
        db.execute("INSERT INTO social_gifts VALUES(?,?,?)",(uid,target,day))
        save_player(db,target,other)
        return f"Друг получил +{gain} энергии!"
    raise GameError("Неизвестное действие.")

def social_notice(db,target,title,body,now):
    other=load_player(db,target,now)
    add_notice(other,"social",title,body,now)
    save_player(db,target,other)

def social_extra(db,uid,now):
    history=[]
    for row in db.execute("SELECT * FROM collabs WHERE sender=? OR receiver=? ORDER BY created DESC LIMIT 50",(uid,uid)):
        other=row["receiver"] if row["sender"]==uid else row["sender"]
        q=db.execute("SELECT data FROM creators WHERE uid=?",(other,)).fetchone()
        if not q or banned(db,other):continue
        status=row["status"]
        if status=="pending" and row["created"]<=now-86400:status="expired"
        history.append(dict(name=json.loads(q["data"])["name"],status=status,at=row["created"]))
    leaders=[]
    profiles={}
    for row in db.execute("SELECT uid,data FROM creators WHERE uid LIKE ? AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=creators.uid)",(uid.split(":")[0]+":%",)):
        q=json.loads(row["data"])
        item=dict(id=row["uid"],name=q["name"],subs=q["subs"],views=q.get("views",0),videos=q.get("count",0),wins=q.get("battle_wins",0),played=q.get("battles_played",0))
        if item["played"]:leaders.append(item)
        profiles[row["uid"]]=item
    leaders.sort(key=lambda x:(-x["wins"],-x["played"],x["id"]))
    return dict(history=history,leaders=leaders[:50],profiles=profiles)

def social_state(db,uid,now):
    result=[]
    day=int(now//86400)
    for row in db.execute("SELECT * FROM social_friends WHERE a=? OR b=? ORDER BY created DESC",(uid,uid)):
        other=row["b"] if row["a"]==uid else row["a"]
        if banned(db,other):continue
        q=db.execute("SELECT data FROM creators WHERE uid=?",(other,)).fetchone()
        if not q:continue
        p=json.loads(q["data"])
        result.append(dict(id=other,name=p["name"],subs=p["subs"],status=row["status"],incoming=row["sender"]!=uid,gifted=bool(db.execute("SELECT 1 FROM social_gifts WHERE sender=? AND receiver=? AND day=?",(uid,other,day)).fetchone())))
    return dict(rows=result,left=max(0,3-db.execute("SELECT COUNT(*) FROM social_gifts WHERE sender=? AND day=?",(uid,day)).fetchone()[0]))

def action(db,uid,p,data,now):
    cmd=data.get("action","state")
    day=int(now//86400)
    if cmd=="state": return ""
    if cmd=="wishlist_set":
        sku=data.get("item")
        if sku not in ("5000","20000","50000","vip7","vip30","energy3","energy10",""):raise GameError("Неверный подарок.")
        p["gift_wish"]=sku
        return "Желание сохранено."
    if cmd=="paid_energy_use":
        if p.get("paid_energy_units",0)<=0:raise GameError("Нет оплаченных восстановлений.")
        if p["energy"]>=100:raise GameError("Энергия уже полная.")
        p["paid_energy_units"]-=1
        p["energy"]=100
        return "Энергия восстановлена!"
    if cmd in ("friend_request","friend_accept","friend_remove","friend_gift"):return social_action(db,uid,p,data,now)
    if cmd in ("v2_daily","v2_achievement","v2_live_start","v2_live_chat","v2_live_finish"):return v2_action(p,data,now)
    if cmd in ("appearance_equip","appearance_reset"):return appearance_action(p,data)
    if cmd=="pass_claim":return claim_season_pass(db,uid,p,now)
    if isinstance(cmd,str) and cmd.startswith("winter_"):return winter_action(db,uid,p,data,now)
    if cmd=="support_submit":return support_submit(db,uid,data,now)
    if cmd in ("promo_redeem","gift_claim"):return campaign_action(db,uid,p,data,now)
    if cmd=="season_claim":return season_claim(db,uid,p,data,now)
    if cmd=="series_create":
        item=lookup(SERIES,data.get("item"))
        if not item or p["subs"]<100 or item["id"] in p["series"]:raise GameError("Серия пока недоступна или уже создана.")
        p["series"][item["id"]]=dict(title=item["name"],genre=item["genre"],episodes=0)
        return "Серия создана!"
    if cmd in ("decor_buy","decor_equip"):
        item=lookup(DECOR,data.get("item"))
        if not item:raise GameError("Предмет не найден.")
        key=item["id"]
        if cmd=="decor_buy":
            if key in p["decor_owned"] or item["price"] is None or p["subs"]<item["followers"] or p["cash"]<weekend_price(item,now):raise GameError("Покупка недоступна.")
            p["cash"]-=weekend_price(item,now);p["decor_owned"].append(key)
        elif key not in p["decor_owned"]:raise GameError("Сначала открой предмет.")
        p["decor_equipped"][item["slot"]]=key
        return "Студия обновлена!"
    if cmd=="decor_reset":
        slot=data.get("item")
        if slot not in ("hood","chair","light","wall"):raise GameError("Предмет не найден.")
        p["decor_equipped"].pop(slot,None)
        return "Обычное оформление восстановлено."
    if cmd=="notices_read":
        for notice in p["notices"]:notice["read"]=True
        return ""
    if cmd in ("brand_accept","brand_decline","brand_claim"):return brand_action(p,data,now)
    if cmd=="hire":
        role=lookup(TEAM,data.get("item"))
        if not role or hired(p,role["id"]) or p["subs"]<role["followers"]:raise GameError("Сотрудник недоступен или уже в команде.")
        if p["cash"]<weekend_price(role,now):raise GameError("Не хватает игровых денег.")
        p["cash"]-=weekend_price(role,now)
        p["team"].append(role["id"])
        return role["name"]+" в твоей команде!"
    if cmd=="studio_theme":
        theme=lookup(STUDIO_THEMES,data.get("item"))
        if not theme or p["gear"]<theme["gear"]:raise GameError("Оформление пока закрыто.")
        p["studio_theme"]=theme["id"]
        return "Оформление студии изменено."
    if cmd=="tournament_claim":return tournament_claim(db,uid,p,data,now)
    if cmd=="weekly_goal_claim":return weekly_goal_claim(db,uid,p,data,now)
    if isinstance(cmd,str) and cmd.startswith("battle_"):return battle_action(db,uid,p,data,now)
    if cmd=="publish":
        g=lookup(GENRES,data.get("genre"))
        f=lookup(FORMATS,data.get("format"))
        if not g or not f: raise GameError("Выбери жанр и формат.")
        idea=lookup(winter_ideas(now),data.get("idea","classic"))
        style=lookup(STYLES,data.get("style","natural"))
        if not idea or not style:raise GameError("Выбери идею и подачу.")
        sid=data.get("series_id","")
        if not isinstance(sid,str) or (sid and (sid not in p["series"] or p["series"][sid]["genre"]!=g["id"])):raise GameError("Серия не подходит этому жанру.")
        chosen_title=validate_video_title(data["title"]) if "title" in data else None
        chosen_cover=data.get("cover")
        if "cover" in data and (type(chosen_cover) is not int or chosen_cover not in range(COVER_COUNT)):
            raise GameError("Выбери доступную обложку.")
        cost=energy_cost(p,f)
        if p["energy"]<cost: raise GameError("Недостаточно энергии.")
        if now-p["last_publish"]<PUBLISH_COOLDOWN: raise GameError(f"Следующий ролик через {math.ceil(PUBLISH_COOLDOWN-(now-p['last_publish']))} сек.")
        if len(p["posts"])>=MAX_POSTS:
            if not post_finished(p["posts"][-1],now):
                raise GameError("Студия занята. Дождись завершения старых публикаций.")
            p["posts"].pop()
        rng=random.SystemRandom()
        trending=g["id"] in trend(now)
        boost=p["boost"]>0 or p["studio_boost"]>0
        target,viral,quality=make_reach(p,g,f,trending,boost,rng)
        bonus=.04 if (idea["id"]=="challenge" and f["id"]=="short") or (idea["id"]=="guide" and f["id"]!="short") else 0
        if (style["id"]=="dynamic" and f["id"]=="short") or (style["id"]=="story" and f["id"]!="short"):bonus+=.03
        if sid:bonus+=min(.05,p["series"][sid]["episodes"]*.01)
        target=min(MAX_VIEWS,max(8,round(target*(1+min(.10,bonus)))))
        recent=[v for v in p["posts"] if v["genre"]==g["id"]]
        recent_titles={v["title"] for v in recent[:9]}
        titles=WINTER_TITLES[g["id"]] if idea["id"]=="winter" else g["titles"]
        ideas=[t for t in titles if t not in recent_titles] or titles
        # Choose an illustration unused in the last four publications of this genre.
        recent_covers={cover_variant(v) for v in recent[:COVER_COUNT-1]}
        free_covers=[i for i in range(COVER_COUNT) if i not in recent_covers]
        cover=chosen_cover if chosen_cover is not None else rng.choice(free_covers)
        # Quality affects the kind of reaction, not just the number of views.
        conversion_range={"weak":(.006,.010),"normal":(.007,.015),"good":(.010,.018),"viral":(.006,.014)}[quality]
        like_range={"weak":(.018,.035),"normal":(.025,.060),"good":(.045,.065),"viral":(.027,.065)}[quality]
        v=dict(id=uuid.uuid4().hex[:12],genre=g["id"],format=f["id"],title=chosen_title if chosen_title is not None else rng.choice(ideas),cover=cover,at=now,duration=f["duration"],
               target=target,conversion=min(.018,rng.uniform(*conversion_range)*(1.12 if hired(p,"writer") else 1)),like_rate=rng.uniform(*like_range),comment_rate=rng.uniform(.0015,.007),rpm=rng.uniform(25,65),
               growth_at=now,growth_base=0,initial_share=.035,reaction_views=0,reaction_base=dict(subs=0,likes=0,comments=0,revenue=0),
               views=0,subs=0,likes=0,comments=0,revenue=0,viral=viral,trending=trending,curve=3,promoted=False,quality=quality,reputation_done=False,notice_views=0,notice_viral=False)
        # Hidden outcome and churn are fixed at publication, independent of polling.
        cap=min(500,max(1,p["subs"]//5000)) if p["subs"]>=500 and quality=="weak" else 0
        v.update(idea=idea["id"],style=style["id"],audience_v11=True,
                 growth_pattern=choose_trajectory(quality,f["id"],rng),
                 fan_roster=fan_roster(uid) if p["subs"]>=100 else [],
                 unsub_planned=rng.randint(0,cap) if cap else 0,unsubs=0)
        source_mix,retention=initial_analytics(p,g,f,quality,rng)
        v.update(source_mix=source_mix,retention_goal=retention,promotion_extra=0)
        if sid:
            p["series"][sid]["episodes"]+=1
            v.update(series_id=sid,episode=p["series"][sid]["episodes"])
        if p.get("paid_income_units",0)>0:
            p["paid_income_units"]-=1
            v["rpm"]*=2
        if judgment_day(now):v["rpm"]*=1.25
        p["posts"].insert(0,v)
        season_score(db,uid,p,g["id"],now)
        p["genre_xp"][g["id"]]=p["genre_xp"].get(g["id"],0)+1
        register_brand_entry(p,v,now)
        if p["energy"]==100:p["energy_at"]=now
        p["energy"]-=cost
        p["last_publish"]=now
        p["count"]+=1
        p["daily_count"]+=1
        if p["boost"]>0:p["boost"]-=1
        elif p["studio_boost"]>0:p["studio_boost"]-=1
        refresh(p,now)
        register_battle_entry(db,uid,v,now)
        snow=winter_publish(db,uid,p,idea["id"],now)
        return "Ролик опубликован!"+(f" +{snow} снежинок." if snow else "")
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
        if p["login_day"]==day or p.get("v2",{}).get("daily_day")==day: raise GameError("Сегодня бонус уже получен.")
        p["login_streak"]=min(7,p["login_streak"]+1) if p["login_day"]==day-1 else 1
        p["login_day"]=day
        reward=150+50*(p["login_streak"]-1)
        p["cash"]+=reward
        return f"Ежедневный подарок: +{reward} ₽"
    if cmd=="milestone":
        key=data.get("item")
        goal=next((x for x in MILESTONES if str(x[0])==key),None)
        if not goal or max(p["subs"],p.get("subs_peak",0))<goal[0] or goal[0] in p["milestones"]:
            raise GameError("Достижение ещё недоступно или уже получено.")
        p["milestones"].append(goal[0])
        p["cash"]+=goal[1]
        return f"Награда за {goal[0]} подписчиков: +{goal[1]} ₽"
    if cmd=="promote":
        v=next((v for v in p["posts"] if v["id"]==data.get("item")),None)
        if not v or v.get("promoted") or post_finished(v,now) or v["target"]>=MAX_VIEWS:
            raise GameError("Продвижение этого видео уже недоступно.")
        price=weekend_price({"price":PROMOTION[v["format"]]},now)
        if p["cash"]<price:raise GameError("Не хватает игровых денег.")
        p["cash"]-=price
        remaining=max(0,v["target"]-v["views"])
        duration=max(1,v["growth_at"]+v["duration"]-now)
        new_target=min(MAX_VIEWS,v["views"]+math.ceil(remaining*PROMOTE_FACTOR))
        if v.get("source_mix"):v["promotion_extra"]=max(0,new_target-v["target"])
        v.update(target=new_target,growth_at=now,
                 duration=duration,growth_base=v["views"],initial_share=0,promoted=True)
        return "Продвижение запущено: оставшийся охват +30%."
    if cmd=="buy":
        i=p["gear"]+1
        if i>=len(GEAR) or data.get("item")!=GEAR[i]["id"]:raise GameError("Сначала купи предыдущее улучшение.")
        if p["cash"]<weekend_price(GEAR[i],now):raise GameError("Не хватает денег.")
        p["cash"]-=weekend_price(GEAR[i],now)
        p["gear"]=i
        return "Оборудование улучшено."
    if cmd=="daily":
        if p["daily_count"]<3 or p["daily_claimed"]:raise GameError("Задание ещё не выполнено или награда уже получена.")
        reward=p.get("daily_reward",400)
        p["cash"]+=reward
        p["daily_claimed"]=True
        return f"Награда получена: {reward} ₽"
    if cmd=="ad":
        ad=lookup(ADS,data.get("item"))
        if not ad or p["subs"]<ad["followers"] or ad["id"] in p["ads"]:raise GameError("Контракт недоступен.")
        p["ads"].append(ad["id"])
        p["cash"]+=ad["reward"]
        p["revenue"]+=ad["reward"]
        return "Рекламный контракт выполнен!"
    if cmd=="rename":
        name=data.get("name")
        if not isinstance(name,str) or not 2<=len(name.strip())<=24 or any(unicodedata.category(c) in ("Cc","Cf","Cs") for c in name) or not any(c.isalnum() or unicodedata.category(c)=="So" for c in name):
            raise GameError("Название должно содержать от 2 до 24 символов.")
        p["name"]=name.strip()
        return "Название канала обновлено."
    if cmd=="invite":
        target=data.get("target")
        if not isinstance(target,str) or target==uid or target.split(":")[0]!=uid.split(":")[0]:
            raise GameError("Нельзя отправить такое приглашение.")
        row=db.execute("SELECT data FROM creators WHERE uid=?",(target,)).fetchone()
        if banned(db,target):raise GameError("Этот игрок недоступен.")
        if not row:raise GameError("Игрок не найден.")
        if db.execute("SELECT 1 FROM collabs WHERE sender=? AND created>=?",(uid,day*86400)).fetchone():
            raise GameError("Можно отправить одно приглашение в сутки.")
        if db.execute("SELECT 1 FROM collabs WHERE status='pending' AND ((sender=? AND receiver=?) OR (sender=? AND receiver=?)) AND created>?",(uid,target,target,uid,now-86400)).fetchone():
            raise GameError("Приглашение уже существует.")
        db.execute("INSERT INTO collabs VALUES(?,?,?,?,?)",(uuid.uuid4().hex,uid,target,int(now),"pending"))
        social_notice(db,target,"Коллаборация",p["name"]+" предлагает совместный проект.",now)
        return "Приглашение отправлено."
    if cmd in ("accept","decline"):
        r=db.execute("SELECT * FROM collabs WHERE id=? AND receiver=? AND status='pending' AND created>?",(str(data.get("item","")),uid,now-86400)).fetchone()
        if not r:raise GameError("Приглашение уже недоступно.")
        db.execute("UPDATE collabs SET status=? WHERE id=?",("accepted" if cmd=="accept" else "declined",r["id"]))
        if cmd=="accept":
            if banned(db,r["sender"]):raise GameError("Этот игрок недоступен.")
            other=load_player(db,r["sender"],now)
            refresh(other,now)
            other["boost"]+=1
            p["boost"]+=1
            save_player(db,r["sender"],other)
            return "Коллаборация! Следующее видео получит ×1,25 просмотров."
        return "Приглашение отклонено."
    raise GameError("Неизвестное действие.")

def row_subs(row):
    return json.loads(row["data"])["subs"]

def cover_variant(v):
    if v.get("cover") in range(COVER_COUNT):return v["cover"]
    return int(hashlib.sha256(v["id"].encode()).hexdigest()[:8],16)%3

def comment_entries(v):
    count=min(12,max(0,int(v["comments"])))
    if not count:return []
    rng=random.Random(v["id"])
    if v.get("audience_v11"):
        # Build a deterministic prefix regardless of current view count. Regulars
        # are fictional channel-specific viewers, not additional subscriptions.
        regulars=list(v.get("fan_roster",[]))
        names=[n for n in COMMENT_NAMES if n not in regulars];rng.shuffle(names)
        generic=list(dict.fromkeys(GENRE_COMMENTS.get(v["genre"],[])+COMMENTS+COMMENT_EXTRA+NEUTRAL_COMMENTS));rng.shuffle(generic)
        neutral=NEUTRAL_COMMENTS[:];rng.shuffle(neutral)
        critical=CRITIC_COMMENTS[:];rng.shuffle(critical)
        fans=FAN_COMMENTS[:];rng.shuffle(fans)
        hype=VIRAL_COMMENTS[:];rng.shuffle(hype)
        used=set();result=[]
        # A returning viewer appears in a different early position on each video.
        first_regular=rng.randrange(3)
        regular_positions={first_regular:regulars[0]} if regulars else {}
        if len(regulars)>1:regular_positions[7]=regulars[1]
        if len(regulars)>2 and rng.random()<.5:regular_positions[10]=regulars[2]
        quality=v.get("quality","normal")
        for i in range(count):
            if i in regular_positions:
                name=regular_positions[i];kind="fan";pool=fans
            else:
                name=names.pop()
                chance=rng.random()
                if chance<(.43 if quality=="weak" else .13):kind="critique";pool=critical
                elif quality=="viral" and chance>.52:kind="positive";pool=hype
                elif chance<.36:kind="neutral";pool=neutral
                else:kind="positive";pool=generic
            phrase=next((x for x in pool if x not in used),None)
            if phrase is None:phrase=next(x for x in generic+neutral+critical+fans+hype if x not in used)
            used.add(phrase)
            color=int(hashlib.sha256(name.encode()).hexdigest()[:4],16)%5
            result.append(dict(id=f'{v["id"]}:{i}',name=name,text=phrase,color=color,kind=kind))
        return result
    # Stable prefix: new comments never replace an earlier generated comment.
    choices=list(dict.fromkeys(GENRE_COMMENTS.get(v["genre"],[])+COMMENTS+COMMENT_EXTRA))
    rng.shuffle(choices)
    names=list(COMMENT_NAMES)
    rng.shuffle(names)
    return [dict(id=f'{v["id"]}:{i}',name=names[i],text=choices[i],color=rng.randrange(5)) for i in range(count)]

def video_comments(v):
    return [c["text"] for c in comment_entries(v)[:5]]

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
    rank_rows=db.execute("SELECT uid,data,subscribers FROM creators WHERE uid LIKE ? AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=creators.uid) ORDER BY subscribers DESC, uid ASC LIMIT 50",(scope,)).fetchall()
    rank=[]
    for i,r in enumerate(rank_rows,1):
        q=json.loads(r["data"])
        rank.append(dict(id=r["uid"],name=q["name"],subs=r["subscribers"],mine=r["uid"]==uid,place=i,vip=contest_vip(q),appearance=public_appearance(q),vk_profile=vk_profile(r["uid"],q.get("vk_profile"))))
    position=db.execute("SELECT COUNT(*) FROM creators WHERE uid LIKE ? AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=creators.uid) AND (subscribers>? OR (subscribers=? AND uid<?))",(scope,p["subs"],p["subs"],uid)).fetchone()[0]+1
    incoming=[]
    for r in db.execute("SELECT c.id,u.data FROM collabs c JOIN creators u ON u.uid=c.sender WHERE c.receiver=? AND c.status='pending' AND c.created>? AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=c.sender) ORDER BY c.created DESC LIMIT 50",(uid,now-86400)):
        incoming.append(dict(id=r["id"],name=json.loads(r["data"])["name"]))
    safe=dict(p)
    safe['vip']=contest_vip(p)
    safe["vk_profile"]=vk_profile(uid,p.get("vk_profile"))
    safe["appearance"]=public_appearance(p)
    for key in ("studio_event","last_event_kind","event_day","event_count","brand_contract","brand_day","plaques_seen","notices"):safe.pop(key,None)
    hidden={"target","conversion","like_rate","comment_rate","rpm","reaction_base","reaction_views","growth_base","initial_share","notice_views","notice_viral","growth_pattern","fan_roster","unsub_planned","source_mix","retention_goal","promotion_extra"}
    safe["posts"]=[dict({k:v for k,v in item.items() if k not in hidden and (k!="quality" or item.get("reputation_done"))},cover=cover_variant(item),comment_preview=video_comments(item),comment_entries=comment_entries(item),analytics=video_analytics(item),
                         viral=bool(item.get("viral") and (not item.get("audience_v11") or item.get("notice_viral") or post_finished(item,now))),
                         momentum=audience_momentum(item,now) if item.get("audience_v11") else None,
                         delivery_progress=100 if post_finished(item,now) else (min(99,max(0,round(100*(now-item.get("growth_at",item["at"]))/max(1,item["duration"])))) if item.get("audience_v11") else min(99,round(100*item["views"]/max(1,item["target"])))) ,
                         can_promote=not item.get("promoted") and not post_finished(item,now) and item["target"]<MAX_VIEWS) for item in p["posts"]]
    wk=week_start(now)
    weekly=[]
    league=league_snapshot(p)
    for i,r in enumerate(db.execute("SELECT uid,data,week_views FROM creators WHERE uid LIKE ? AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=creators.uid) AND week_start=? AND week_league=? AND week_views>0 ORDER BY week_views DESC,uid ASC LIMIT 20",(scope,wk,league["id"])),1):
        q=json.loads(r["data"])
        weekly.append(dict(id=r["uid"],name=q["name"],views=r["week_views"],mine=r["uid"]==uid,place=i,vip=contest_vip(q),appearance=public_appearance(q),vk_profile=vk_profile(r["uid"],q.get("vk_profile"))))
    week_place=db.execute("SELECT COUNT(*) FROM creators WHERE uid LIKE ? AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=creators.uid) AND week_start=? AND week_league=? AND (week_views>? OR (week_views=? AND uid<?))",(scope,wk,league["id"],p["week_views"],p["week_views"],uid)).fetchone()[0]+1 if p["week_views"] else None
    return dict(player=safe,admin=admin_available(uid),admin_auth=ADMIN_AUTH if admin_available(uid) else None,donation=public_donation(db,uid,p,now),campaigns=public_campaigns(db,uid,p,now),support=public_support(db,uid),genres=GENRES,formats=[dict(f,energy=energy_cost(p,f),base_energy=f["energy"]) for f in FORMATS],gear=[weekend_product(x,now) for x in GEAR],stages=STAGES,ads=ADS,
                trends=trend(now),ranking=rank,place=position,incoming=incoming,now=now,energy_period=ENERGY_PERIOD//2 if judgment_day(now) else ENERGY_PERIOD,energy_next_at=weekend_energy_advance(p["energy_at"],ENERGY_PERIOD),weekend_events=weekend_events_public(now),
                day_end=(int(now//86400)+1)*86400,milestones=MILESTONES,promotion={k:weekend_price({"price":v},now) for k,v in PROMOTION.items()},version=23,cover_count=COVER_COUNT,notices=p.get("notices",[]),plaques=[dict(a,earned=a["id"] in p.get("plaques_seen",[]) or p["subs"]>=a["minimum"]) for a in PLAQUES],event=public_event(p),message=message,demo=uid.startswith("demo:"),comments=COMMENTS,
                publish_wait=max(0,math.ceil(p["last_publish"]+PUBLISH_COOLDOWN-now)),trend_factor=TREND_FACTOR,boost_factor=BOOST_FACTOR,
                promotion_factor=PROMOTE_FACTOR,battles=public_battles(db,uid,now),weekly=weekly,week_end=wk+604800,week_place=week_place,
                specialties=[specialty(p,g["id"]) for g in GENRES],team=[weekend_product(x,now) for x in TEAM],studio_themes=STUDIO_THEMES,studio_rooms=STUDIO_ROOMS,
                winter=public_winter(db,uid,p,now),season_pass=public_pass(db,uid,p,now),
                profile_items=[dict(i,price=weekend_price(i,now) if i["price"] is not None else None,owned=i["id"] in appearance_owned(p)) for i in PROFILE_ITEMS],ideas=winter_ideas(now),styles=STYLES,series_catalog=SERIES,decor_items=[weekend_product(x,now) for x in DECOR],season=public_season(db,uid,p,now),brand=public_brand(p,now),tournament=public_tournament(db,uid,now,p),weekly_goal=public_weekly_goal(db,uid,p,now))


def community_status(uid):
    import os
    import json
    import urllib.request
    import urllib.parse

    def vk(method, **params):
        params.update(
            access_token=os.environ["BLOGGER_CHAT_TOKEN"],
            v="5.199"
        )
        req = urllib.request.Request(
            "https://api.vk.com/method/" + method,
            data=urllib.parse.urlencode(params).encode()
        )
        with urllib.request.urlopen(req, timeout=4) as r:
            result = json.load(r)
            print("[COMMUNITY]", method, "error_code:", result.get("error", {}).get("error_code"), "has_response:", "response" in result, flush=True)
            return result["response"]

    group = None
    chat = None

    try:
        group = bool(vk(
            "groups.isMember",
            group_id=244387159,
            user_id=int(str(uid).removeprefix("vk:"))
        ))
    except Exception as e:
        print("[COMMUNITY ERROR]", type(e).__name__, getattr(e, "code", ""), flush=True)

    try:
        members = vk(
            "messages.getConversationMembers",
            peer_id=2000000001
        )
        chat = any(
            x.get("member_id") == int(str(uid).removeprefix("vk:"))
            for x in members["items"]
        )
    except Exception as e:
        print("[COMMUNITY ERROR]", type(e).__name__, getattr(e, "code", ""), flush=True)

    return {"group": group, "chat": chat}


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
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-XSS-Protection","0")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        target=urlsplit(self.path)
        path=target.path
        # Public, immutable cosmetic images: exact catalog IDs only; no player state.
        if path=="/api/blogger" and target.query.startswith("frame="):
            try:
                pairs=parse_qsl(target.query,keep_blank_values=True,max_num_fields=3)
                args=dict(pairs)
                if len(args)!=len(pairs) or set(args)-{"frame","v"}:
                    raise ValueError()
                frame=args.get("frame","")
                if not any(i["slot"]=="frame" and i["id"]==frame for i in PROFILE_ITEMS):
                    self.reply(404,{"error":"Рамка не найдена"});return
                asset=ROOT/"frames"/(frame+".webp")
                if not asset.is_file():
                    self.reply(404,{"error":"Рамка не найдена"});return
                self.send_response(200)
                self.send_header("Content-Type","image/webp")
                self.send_header("Cache-Control","public, max-age=86400")
                self.send_header("X-Content-Type-Options","nosniff")
                body=asset.read_bytes()
                self.send_header("Content-Length",str(len(body)))
                self.end_headers();self.wfile.write(body);return
            except ValueError:
                self.reply(400,{"error":"Неверный запрос"});return
        # Public, read-only legal pages: no login, no DB writes, no payment code.
        if path in ("/privacy","/rules","/api/blogger/legal") or (path in ("/","/index.html","/api/blogger") and target.query.startswith("legal=")):
            try:
                pairs=parse_qsl(target.query,keep_blank_values=True,max_num_fields=10)
                args=dict(pairs)
                if len(args)!=len(pairs):raise ValueError()
            except ValueError:
                self.reply(400,{"error":"Неверный запрос"});return
            kind=path[1:] if path in ("/privacy","/rules") else args.get("legal","")
            doc=get_document(kind)
            if doc is None:
                self.reply(404,{"error":"Документ не найден"});return
            if args.get("format")=="json" or path=="/api/blogger/legal":
                self.reply(200,doc);return
            self.reply(200,document_html(kind),"text/html; charset=utf-8");return
        if path in ("/","/index.html"):
            self.reply(200,(ROOT/"index.html").read_bytes(),"text/html; charset=utf-8")
        elif path=="/health":
            self.reply(200,{"ok":True,"game":"blogger","version":21})
        else:self.reply(404,{"error":"Не найдено"})
    def do_payment(self):
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=20000:raise ValueError()
            pairs=parse_qsl(self.rfile.read(n).decode("utf-8"),keep_blank_values=True,max_num_fields=100)
            fields=dict(pairs)
            if len(fields)!=len(pairs):raise ValueError()
        except (ValueError,UnicodeDecodeError):
            self.reply(200,payment_error(11,"Invalid request"));return
        try:
            with connect() as db:
                db.execute("BEGIN IMMEDIATE")
                result=payment_callback(db,fields,time.time())
                if "error" in result:db.rollback()
            self.reply(200,result)
        except (sqlite3.Error,OSError):
            self.reply(200,payment_error(2,"Temporary server error",False))
    def do_POST(self):
        path=urlsplit(self.path).path
        if path in ("/api/blogger","/api/blogger/payments") and self.headers.get("Content-Type","").split(";")[0].strip().lower()=="application/x-www-form-urlencoded":
            self.do_payment();return
        if path!="/api/blogger":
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
        cmd=data.get("action")
        if not isinstance(cmd,str) or not 1<=len(cmd)<=80:
            self.reply(400,{"error":"Неверная команда"});return
        if not request_allowed(uid,cmd):
            self.reply(429,{"error":"Слишком много запросов. Подожди немного."});return
        if cmd in ("yoo_test_create","yoo_test_check"):
            if not yookassa_checkout.enabled() or not admin_available(uid):
                self.reply(403,{"error":"Тестовые платежи недоступны"});return
            try:
                with connect() as db:
                    if banned(db,uid):self.reply(403,{"error":"Тестовые платежи недоступны"});return
                    sku=data.get("sku")
                    item=(lookup(DONATE_CATALOG,sku) or paid_gift_item(db,uid,sku)) if cmd=="yoo_test_create" and isinstance(sku,str) else None
                if cmd=="yoo_test_create" and (not item or (item.get("season_pass") and not winter_active(time.time()))):
                    self.reply(409,{"error":"Товар недоступен"});return
                result=yookassa_checkout.process(uid,cmd.removeprefix("yoo_test_"),data.get("token"),item,black_friday(time.time()))
                self.reply(200,result)
            except (ValueError,TypeError,AttributeError,KeyError,OSError,sqlite3.Error):
                self.reply(409,{"error":"Тестовый заказ не обработан. Проверь настройки или повтори запрос."})
            return
        if cmd=="community_status":
            self.reply(200,community_status(uid));return
        now=time.time()
        try:
            with connect() as db:
                db.execute("BEGIN IMMEDIATE")
                if isinstance(data.get("action"),str) and data["action"].startswith("admin_"):
                    if not admin_authorized(uid,data.get("admin_key")):
                        self.reply(403,{"error":"Доступ запрещён."});return
                    try:result=admin_action(db,uid,data,now)
                    except GameError as e:
                        db.rollback();self.reply(409,{"error":str(e)});return
                    db.commit();self.reply(200,result);return
                if banned(db,uid):
                    if data.get("action")=="support_submit":
                        try:msg=support_submit(db,uid,data,now)
                        except GameError as e:
                            db.rollback();self.reply(409,{"error":str(e)});return
                        db.commit()
                        self.reply(200,dict(blocked=True,support=public_support(db,uid),message=msg));return
                    self.reply(403,dict(error="Аккаунт заблокирован.",blocked=True,support=public_support(db,uid)));return
                finalize_tournaments(db,now)
                ensure_winter_promo(db,now)
                finalize_winter(db,now)
                contest_finalize(db,now)
                referral_register(db,uid,data,now)
                p=load_player(db,uid,now)
                contest_before={k:p.get(k,0) for k in ('views','subs','count')}
                refresh(p,now)
                collect_debt(p)
                sync_vk_profile(uid,p,data.get("vk_profile"))
                try:
                    msg=action(db,uid,p,data,now)
                except GameError as e:
                    # Roll back all changes on rejected actions, including side effects.
                    db.rollback()
                    self.reply(409,{"error":str(e)});return
                collect_debt(p)
                referral_update(db,uid,p,now)
                referral_count_bonus(db,uid,p,now)
                contest_tick(db,uid,p,contest_before,now)
                save_player(db,uid,p)
                db.commit()
                db.execute("BEGIN")
                result=public_state(db,uid,p,now,msg)
                if yookassa_checkout.enabled() and admin_available(uid):
                    result["yookassa_test"]=[dict(yookassa_quote(i,black_friday(now)),name=i["name"]) for i in DONATE_CATALOG if not i.get("season_pass") or winter_active(now)]
                result["contest"]=public_contest(db,uid,now)
                result["referral"]=referral_state(db,uid)
                result["social"]=social_state(db,uid,now)
                result["social"].update(social_extra(db,uid,now))
                reward_count, reward_total = 0, 0
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='community_like_rewards'").fetchone():
                    rewards = db.execute("SELECT COUNT(*), COALESCE(SUM(amount),0) FROM community_like_rewards WHERE uid=? AND owner_id=?", (uid,-244387159)).fetchone()
                    reward_count, reward_total = rewards[0], rewards[1]
                result["community_rewards"] = {"count":reward_count,"total":reward_total,"group_id":244387159,"uid":uid}
                result["referral_rank"]=referral_ranking(db,uid)
            self.reply(200,result)
        except (sqlite3.Error,OSError):
            self.reply(503,{"error":"Сервер временно занят. Попробуй ещё раз."})
if __name__=="__main__":
    if not DEMO and not SECRET:raise SystemExit("Set VK_APP_SECRET before starting the game.")
    init_db()
    ThreadingHTTPServer(("127.0.0.1",int(os.environ.get("BLOGGER_PORT",os.environ.get("GOSPODSTVO_PORT","18196")))),Handler).serve_forever()
