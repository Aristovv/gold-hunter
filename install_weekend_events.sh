#!/usr/bin/env bash
# Apply only the scheduled weekend events to the live game, not unrelated branch files.
set -euo pipefail
cd /var/www/gold-hunter
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -p index.html server.py "$stage/"
cat > "$stage/weekend24.patch" <<'WEEKEND_PATCH'
--- server.py
+++ server.py
@@ -385,5 +385,72 @@
 
+# Weekly weekend events, from the first scheduled dates in UTC+3 (Moscow).
+BLACK_FRIDAY_START, BLACK_FRIDAY_END, JUDGMENT_START, JUDGMENT_END = (1798146000, 1798232400, 1798318800, 1798405200)
+WEEKEND_DAY=86400
+WEEKEND_WEEK=7*WEEKEND_DAY
+
+def weekend_active(now,first):
+    return now>=first and (now-first)%WEEKEND_WEEK<WEEKEND_DAY
+
+def weekend_window(now,first):
+    """Current window, if active; otherwise the next occurrence."""
+    if now<first:return first,first+WEEKEND_DAY
+    start=first+int((now-first)//WEEKEND_WEEK)*WEEKEND_WEEK
+    if now>=start+WEEKEND_DAY:start+=WEEKEND_WEEK
+    return start,start+WEEKEND_DAY
+
+def black_friday(now):
+    return weekend_active(now,BLACK_FRIDAY_START)
+
+def judgment_day(now):
+    return weekend_active(now,JUDGMENT_START)
+
+def weekend_events_init(db):
+    db.execute("CREATE TABLE IF NOT EXISTS weekend_referral_bonus(invited TEXT PRIMARY KEY, inviter TEXT NOT NULL, created INTEGER NOT NULL)")
+    db.execute("CREATE TABLE IF NOT EXISTS weekend_sale_quotes(mode TEXT NOT NULL,uid TEXT NOT NULL,sku TEXT NOT NULL,price INTEGER NOT NULL,quoted INTEGER NOT NULL,PRIMARY KEY(mode,uid,sku,price))")
+
+def weekend_events_public(now):
+    events=[]
+    for event_id,first in (("black_friday",BLACK_FRIDAY_START),("judgment",JUDGMENT_START)):
+        start,end=weekend_window(now,first)
+        events.append(dict(id=event_id,start=start,end=end))
+    return dict(active=next((x["id"] for x in events if x["start"]<=now<x["end"]),None),events=events)
+
+def weekend_discount(item):
+    return 50 if item.get("price") else 0
+
+def weekend_price(item,now):
+    price=item["price"]
+    if not price:return price
+    return max(1,price//2) if black_friday(now) else price
+
+def weekend_product(item,now):
+    return dict(item,price=weekend_price(item,now),original_price=item["price"],discount=weekend_discount(item) if black_friday(now) else 0)
+
+def judgment_bonus_elapsed(t):
+    """Cumulative seconds in Judgment Day windows (no bonuses before launch)."""
+    elapsed=max(0,t-JUDGMENT_START)
+    weeks,offset=divmod(elapsed,WEEKEND_WEEK)
+    return weeks*WEEKEND_DAY+min(offset,WEEKEND_DAY)
+
+def weekend_energy_elapsed(start,end):
+    if end<=start:return 0
+    return end-start+judgment_bonus_elapsed(end)-judgment_bonus_elapsed(start)
+
+def weekend_energy_advance(start,units):
+    """Invert weighted energy time even when offline across several weekends."""
+    if units<=0:return start
+    if start<JUDGMENT_START:
+        span=min(units,JUDGMENT_START-start)
+        start+=span;units-=span
+        if not units:return start
+    elapsed=start-JUDGMENT_START
+    weeks,offset=divmod(elapsed,WEEKEND_WEEK)
+    weighted=weeks*(WEEKEND_WEEK+WEEKEND_DAY)+offset+min(offset,WEEKEND_DAY)+units
+    weeks,offset=divmod(weighted,WEEKEND_WEEK+WEEKEND_DAY)
+    return JUDGMENT_START+weeks*WEEKEND_WEEK+(offset/2 if offset<=2*WEEKEND_DAY else offset-WEEKEND_DAY)
+
 def public_donation(db,uid,p,now=None):
+    now=time.time() if now is None else now
     rows=db.execute("SELECT sku,price,state,mode,updated FROM donation_orders WHERE receiver=? ORDER BY id DESC LIMIT 10",(uid,))
-    return dict(mode=payment_mode(uid),catalog=[dict(i,owned=purchase_owned(p,i),available=not i.get("season_pass") or winter_active(time.time() if now is None else now)) for i in DONATE_CATALOG],
+    return dict(mode=payment_mode(uid),catalog=[dict(i,price=weekend_price(i,now),original_price=i["price"],discount=weekend_discount(i) if black_friday(now) else 0,owned=purchase_owned(p,i),available=not i.get("season_pass") or winter_active(now)) for i in DONATE_CATALOG],
                 debt=p.get("donation_debt",0),orders=[dict(r) for r in rows])
@@ -417,3 +484,6 @@
         if item.get("season_pass") and not winter_active(now):return payment_error(21,"Season ended")
-        return {"response":{"title":item["name"][:48],"price":item["price"],"item_id":sku,"expiration":0}}
+        price=weekend_price(item,now)
+        if price!=item["price"]:
+            db.execute("INSERT OR REPLACE INTO weekend_sale_quotes VALUES(?,?,?,?,?)",(mode,uid,sku,price,int(now)))
+        return {"response":{"title":item["name"][:48],"price":price,"item_id":sku,"expiration":0}}
     if event!="order_status_change":return payment_error(11,"Unknown notification")
@@ -464,3 +534,9 @@
     if item.get("season_pass") and not winter_active(now):return payment_error(21,"Season ended")
-    if fields.get("item_price")!=str(item["price"]) or fields.get("item_id",sku)!=sku:return payment_error(11,"Incorrect price or item")
+    raw_price=fields.get("item_price")
+    if raw_price!=str(item["price"]):
+        if not isinstance(raw_price,str) or not re.fullmatch(r"[1-9][0-9]{0,8}",raw_price):return payment_error(11,"Incorrect price or item")
+        quoted=db.execute("SELECT quoted FROM weekend_sale_quotes WHERE mode=? AND uid=? AND sku=? AND price=?",(mode,uid,sku,int(raw_price))).fetchone()
+        if not quoted or quoted[0]>now or not black_friday(quoted[0]):return payment_error(11,"Incorrect price or item")
+        item=dict(item,price=int(raw_price))
+    if fields.get("item_id",sku)!=sku:return payment_error(11,"Incorrect price or item")
     if not db.execute("SELECT 1 FROM creators WHERE uid=?",(uid,)).fetchone() or banned(db,uid):return payment_error(22,"User unavailable")
@@ -1133,2 +1209,4 @@
         db.execute("ALTER TABLE contest_scores ADD COLUMN reached REAL NOT NULL DEFAULT 0")
+    if "event_bonus" not in {r["name"] for r in db.execute("PRAGMA table_info(contest_scores)")}:
+        db.execute("ALTER TABLE contest_scores ADD COLUMN event_bonus INTEGER NOT NULL DEFAULT 0")
 def contest_vip(p):
@@ -1145,3 +1223,3 @@
     db.execute("UPDATE contest_scores SET refs=?,active_refs=? WHERE uid=?",(refs,active,uid))
-    expr="(views/1000)*20+(subs/100)*50+pubs*10+days*25+refs*100+active_refs*200"
+    expr="(views/1000)*20+(subs/100)*50+pubs*10+days*25+refs*100+active_refs*200+event_bonus"
     db.execute("UPDATE contest_scores SET reached=CASE WHEN score<>"+expr+" THEN ? ELSE reached END,score="+expr+" WHERE uid=?",(now,uid))
@@ -1152,3 +1230,7 @@
     delta=[max(0,int(p.get(k,0))-int(before.get(k,0))) for k in ("views","subs","count")]
-    db.execute("UPDATE contest_scores SET views=views+?,subs=subs+?,pubs=pubs+?,days=days+(last_day<>?),last_day=? WHERE uid=?",(*delta,day,day,uid))
+    bonus=0
+    if judgment_day(now):
+        old=db.execute("SELECT views,subs,pubs,days,last_day FROM contest_scores WHERE uid=?",(uid,)).fetchone()
+        bonus=((old["views"]+delta[0])//1000-old["views"]//1000)*20+((old["subs"]+delta[1])//100-old["subs"]//100)*50+delta[2]*10+(old["last_day"]!=day)*25
+    db.execute("UPDATE contest_scores SET views=views+?,subs=subs+?,pubs=pubs+?,days=days+(last_day<>?),last_day=?,event_bonus=event_bonus+? WHERE uid=?",(*delta,day,day,bonus,uid))
     contest_refs(db,uid,now)
@@ -1175,3 +1257,3 @@
     mine=db.execute("SELECT * FROM contest_scores WHERE uid=?",(uid,)).fetchone()
-    return dict(end=CONTEST_END,active=now<CONTEST_END,score=mine["score"] if mine else 0,place=mine["place"] if mine else 0,breakdown=dict(views=(mine["views"]//1000)*20,subs=(mine["subs"]//100)*50,pubs=mine["pubs"]*10,days=mine["days"]*25,refs=mine["refs"]*100,active_refs=mine["active_refs"]*200) if mine else {},leaders=[dict(name=json.loads(r["data"])["name"],vk_profile=vk_profile(r["uid"],json.loads(r["data"]).get("vk_profile")),score=r["score"],mine=r["uid"]==uid,place=i) for i,r in enumerate(rows,1)],prizes=CONTEST_PRIZES,vip=CONTEST_VIP)
+    return dict(end=CONTEST_END,active=now<CONTEST_END,score=mine["score"] if mine else 0,place=mine["place"] if mine else 0,breakdown=dict(views=(mine["views"]//1000)*20,subs=(mine["subs"]//100)*50,pubs=mine["pubs"]*10,days=mine["days"]*25,refs=mine["refs"]*100,active_refs=mine["active_refs"]*200,event_bonus=mine["event_bonus"]) if mine else {},leaders=[dict(name=json.loads(r["data"])["name"],vk_profile=vk_profile(r["uid"],json.loads(r["data"]).get("vk_profile")),score=r["score"],mine=r["uid"]==uid,place=i) for i,r in enumerate(rows,1)],prizes=CONTEST_PRIZES,vip=CONTEST_VIP)
 
@@ -1182,2 +1264,3 @@
         contest_init(db)
+        weekend_events_init(db)
         db.execute("CREATE TABLE IF NOT EXISTS creators (uid TEXT PRIMARY KEY, data TEXT NOT NULL, subscribers INTEGER NOT NULL DEFAULT 0)")
@@ -1399,3 +1482,3 @@
     row = db.execute(
-        "SELECT inviter FROM referral_links WHERE invited=?",
+        "SELECT inviter,created FROM referral_links WHERE invited=?",
         (uid,)
@@ -1410,2 +1493,10 @@
     before = other["cash"]
+    bonus_subs=False
+    if black_friday(row["created"]) and not banned(db,uid) and not banned(db,inviter):
+        bonus_subs=db.execute("INSERT OR IGNORE INTO weekend_referral_bonus VALUES(?,?,?)",(uid,inviter,int(now))).rowcount==1
+        if bonus_subs:
+            other["subs"]+=2
+            other["subs_peak"]=max(other.get("subs_peak",0),other["subs"])
+            other.setdefault("notices",[])
+            add_notice(other,"award","Чёрная пятница","+2 подписчика за нового приглашённого игрока",now)
     referral_pay(db, inviter, other,
@@ -1420,3 +1511,3 @@
     referral_count_bonus(db, inviter, other, now)
-    if other["cash"] != before:
+    if other["cash"] != before or bonus_subs:
         save_player(db, inviter, other)
@@ -1631,5 +1722,5 @@
     else:
-        gained=max(0,int((now-p["energy_at"])//ENERGY_PERIOD))
+        gained=max(0,int(weekend_energy_elapsed(p["energy_at"],now)//ENERGY_PERIOD))
         p["energy"]=min(100,p["energy"]+gained)
-        p["energy_at"]=now if p["energy"]==100 else p["energy_at"]+gained*ENERGY_PERIOD
+        p["energy_at"]=now if p["energy"]==100 else weekend_energy_advance(p["energy_at"],gained*ENERGY_PERIOD)
     for v in p["posts"]:
@@ -1782,3 +1873,3 @@
                 claim_open=pass_claims_open(now),end=WINTER_END,claim_end=WINTER_SHOP_END,premium=premium,
-                sku=PASS_SKU,price=lookup(DONATE_CATALOG,PASS_SKU)["price"],rows=rows,available=available)
+                sku=PASS_SKU,price=weekend_price(lookup(DONATE_CATALOG,PASS_SKU),now),rows=rows,available=available)
 
@@ -1891,4 +1982,4 @@
             if not WINTER_START<=now<WINTER_SHOP_END:raise GameError("Зимний магазин закрыт.")
-            if r["owned"]&bit or r["snow"]<item["price"]:raise GameError("Предмет уже получен или не хватает снежинок.")
-            db.execute("UPDATE winter_progress SET snow=snow-?,owned=owned|?,equipped=equipped|? WHERE uid=?",(item["price"],bit,bit,uid))
+            if r["owned"]&bit or r["snow"]<weekend_price(item,now):raise GameError("Предмет уже получен или не хватает снежинок.")
+            db.execute("UPDATE winter_progress SET snow=snow-?,owned=owned|?,equipped=equipped|? WHERE uid=?",(weekend_price(item,now),bit,bit,uid))
             return "Украшение получено и установлено!"
@@ -1933,3 +2024,3 @@
         gift_cash=120+min(5000,max(0,p["subs"])//100),
-        items=[dict({k:v for k,v in x.items() if k!="bit"},owned=bool(owned&x["bit"]),equipped=bool(equipped&x["bit"])) for x in WINTER_ITEMS],
+        items=[dict({k:v for k,v in weekend_product(x,now).items() if k!="bit"},owned=bool(owned&x["bit"]),equipped=bool(equipped&x["bit"])) for x in WINTER_ITEMS],
         achievements=[dict(a,earned=score>=a["score"]) for a in WINTER_AWARDS]+[dict(name="Семь зимних дней",days=7,earned=gifts>=7)],
@@ -2305,4 +2396,4 @@
         if cmd=="decor_buy":
-            if key in p["decor_owned"] or item["price"] is None or p["subs"]<item["followers"] or p["cash"]<item["price"]:raise GameError("Покупка недоступна.")
-            p["cash"]-=item["price"];p["decor_owned"].append(key)
+            if key in p["decor_owned"] or item["price"] is None or p["subs"]<item["followers"] or p["cash"]<weekend_price(item,now):raise GameError("Покупка недоступна.")
+            p["cash"]-=weekend_price(item,now);p["decor_owned"].append(key)
         elif key not in p["decor_owned"]:raise GameError("Сначала открой предмет.")
@@ -2322,4 +2413,4 @@
         if not role or hired(p,role["id"]) or p["subs"]<role["followers"]:raise GameError("Сотрудник недоступен или уже в команде.")
-        if p["cash"]<role["price"]:raise GameError("Не хватает игровых денег.")
-        p["cash"]-=role["price"]
+        if p["cash"]<weekend_price(role,now):raise GameError("Не хватает игровых денег.")
+        p["cash"]-=weekend_price(role,now)
         p["team"].append(role["id"])
@@ -2391,2 +2482,3 @@
             v["rpm"]*=2
+        if judgment_day(now):v["rpm"]*=1.25
         p["posts"].insert(0,v)
@@ -2446,3 +2538,3 @@
             raise GameError("Продвижение этого видео уже недоступно.")
-        price=PROMOTION[v["format"]]
+        price=weekend_price({"price":PROMOTION[v["format"]]},now)
         if p["cash"]<price:raise GameError("Не хватает игровых денег.")
@@ -2459,4 +2551,4 @@
         if i>=len(GEAR) or data.get("item")!=GEAR[i]["id"]:raise GameError("Сначала купи предыдущее улучшение.")
-        if p["cash"]<GEAR[i]["price"]:raise GameError("Не хватает денег.")
-        p["cash"]-=GEAR[i]["price"]
+        if p["cash"]<weekend_price(GEAR[i],now):raise GameError("Не хватает денег.")
+        p["cash"]-=weekend_price(GEAR[i],now)
         p["gear"]=i
@@ -2603,10 +2695,10 @@
     week_place=db.execute("SELECT COUNT(*) FROM creators WHERE uid LIKE ? AND NOT EXISTS(SELECT 1 FROM admin_bans b WHERE b.uid=creators.uid) AND week_start=? AND week_league=? AND (week_views>? OR (week_views=? AND uid<?))",(scope,wk,league["id"],p["week_views"],p["week_views"],uid)).fetchone()[0]+1 if p["week_views"] else None
-    return dict(player=safe,admin=admin_available(uid),admin_auth=ADMIN_AUTH if admin_available(uid) else None,donation=public_donation(db,uid,p,now),campaigns=public_campaigns(db,uid,p,now),support=public_support(db,uid),genres=GENRES,formats=[dict(f,energy=energy_cost(p,f),base_energy=f["energy"]) for f in FORMATS],gear=GEAR,stages=STAGES,ads=ADS,
-                trends=trend(now),ranking=rank,place=position,incoming=incoming,now=now,energy_period=ENERGY_PERIOD,
-                day_end=(int(now//86400)+1)*86400,milestones=MILESTONES,promotion=PROMOTION,version=23,cover_count=COVER_COUNT,notices=p.get("notices",[]),plaques=[dict(a,earned=a["id"] in p.get("plaques_seen",[]) or p["subs"]>=a["minimum"]) for a in PLAQUES],event=public_event(p),message=message,demo=uid.startswith("demo:"),comments=COMMENTS,
+    return dict(player=safe,admin=admin_available(uid),admin_auth=ADMIN_AUTH if admin_available(uid) else None,donation=public_donation(db,uid,p,now),campaigns=public_campaigns(db,uid,p,now),support=public_support(db,uid),genres=GENRES,formats=[dict(f,energy=energy_cost(p,f),base_energy=f["energy"]) for f in FORMATS],gear=[weekend_product(x,now) for x in GEAR],stages=STAGES,ads=ADS,
+                trends=trend(now),ranking=rank,place=position,incoming=incoming,now=now,energy_period=ENERGY_PERIOD//2 if judgment_day(now) else ENERGY_PERIOD,energy_next_at=weekend_energy_advance(p["energy_at"],ENERGY_PERIOD),weekend_events=weekend_events_public(now),
+                day_end=(int(now//86400)+1)*86400,milestones=MILESTONES,promotion={k:weekend_price({"price":v},now) for k,v in PROMOTION.items()},version=23,cover_count=COVER_COUNT,notices=p.get("notices",[]),plaques=[dict(a,earned=a["id"] in p.get("plaques_seen",[]) or p["subs"]>=a["minimum"]) for a in PLAQUES],event=public_event(p),message=message,demo=uid.startswith("demo:"),comments=COMMENTS,
                 publish_wait=max(0,math.ceil(p["last_publish"]+PUBLISH_COOLDOWN-now)),trend_factor=TREND_FACTOR,boost_factor=BOOST_FACTOR,
                 promotion_factor=PROMOTE_FACTOR,battles=public_battles(db,uid,now),weekly=weekly,week_end=wk+604800,week_place=week_place,
-                specialties=[specialty(p,g["id"]) for g in GENRES],team=TEAM,studio_themes=STUDIO_THEMES,studio_rooms=STUDIO_ROOMS,
+                specialties=[specialty(p,g["id"]) for g in GENRES],team=[weekend_product(x,now) for x in TEAM],studio_themes=STUDIO_THEMES,studio_rooms=STUDIO_ROOMS,
                 winter=public_winter(db,uid,p,now),season_pass=public_pass(db,uid,p,now),
-                profile_items=[dict(i,owned=i["id"] in appearance_owned(p)) for i in PROFILE_ITEMS],ideas=winter_ideas(now),styles=STYLES,series_catalog=SERIES,decor_items=DECOR,season=public_season(db,uid,p,now),brand=public_brand(p,now),tournament=public_tournament(db,uid,now,p),weekly_goal=public_weekly_goal(db,uid,p,now))
+                profile_items=[dict(i,price=weekend_price(i,now) if i["price"] is not None else None,owned=i["id"] in appearance_owned(p)) for i in PROFILE_ITEMS],ideas=winter_ideas(now),styles=STYLES,series_catalog=SERIES,decor_items=[weekend_product(x,now) for x in DECOR],season=public_season(db,uid,p,now),brand=public_brand(p,now),tournament=public_tournament(db,uid,now,p),weekly_goal=public_weekly_goal(db,uid,p,now))
 
--- index.html
+++ index.html
@@ -8,2 +8,11 @@
 <title>Блогер: путь к славе</title>
+<style id="weekend-events-style">
+.weekend-event{margin:0 0 12px;padding:15px 16px;border:1px solid #635b8b;border-radius:16px;background:linear-gradient(125deg,#181625,#302747);color:#f5edff}
+.weekend-event.judgment{background:linear-gradient(125deg,#281116,#561821);border-color:#a44d57;color:#fff4ed}
+.weekend-event.weekend-ended{opacity:.6}.weekend-info{display:block;margin-top:3px}.weekend-event h3{margin:0 0 5px;font-size:19px;letter-spacing:.02em}.weekend-event p{margin:0;font-size:12px;line-height:1.55}.weekend-event .weekend-clock{font-weight:800;font-variant-numeric:tabular-nums;white-space:nowrap;color:#f8ccdd}
+body.judgment-event #main{--panel:#24171d;--sub:#342028;--line:#6e3740}.judgment-event #main .card:not(.weekend-event){border-color:#864650}
+.judgment-event .hero,.judgment-event .studio-controls,.judgment-event .hero-compact{background-color:#301a20!important;border-color:#98505b!important}
+.judgment-event .tab.active{color:#ffb1b8!important;background:#43232e!important}
+.donate-buy-btn s{font-size:10px;opacity:.72;margin-right:5px}
+</style>
 <style>
@@ -1186,3 +1195,3 @@
  const potential=mine&&mine.place<=10?number(c.prizes[mine.place-1])+' ₽ · VIP '+c.vip[mine.place-1]+' д.':'Пока вне призовой зоны';
- const breakdown=Object.entries({pubs:'Ролики',views:'Просмотры',subs:'Подписчики',days:'Входы',refs:'Приглашения',active_refs:'Активные друзья'}).map(([k,v])=>'<div class="contest-row"><span>'+v+'</span><b>+'+number(c.breakdown?.[k]||0)+'</b></div>').join('');
+ const breakdown=Object.entries({pubs:'Ролики',views:'Просмотры',subs:'Подписчики',days:'Входы',refs:'Приглашения',active_refs:'Активные друзья',event_bonus:'Бонус Судного дня'}).filter(([k])=>k!=='event_bonus'||c.breakdown?.event_bonus).map(([k,v])=>'<div class="contest-row"><span>'+v+'</span><b>+'+number(c.breakdown?.[k]||0)+'</b></div>').join('');
  const podium=[2,1,3].map(i=>{const r=c.leaders[i-1];return '<div class="contest-podium cp-'+i+'">'+'<div class="ct-medallion">'+contestAvatar(r)+ctArt(i-1)+'</div>'+'<b>'+contestLink(r)+'</b><small>'+number(r?.score||0)+' оч.</small><strong>'+'#'+i+'</strong></div>'}).join('');
@@ -1195,4 +1204,23 @@
 setInterval(()=>{if(data?.contest)document.querySelectorAll('[data-contest-clock]').forEach(e=>e.textContent=contestClock())},1000);
+function weekendEventBanner(onlySale=false){
+ const w=data?.weekend_events;if(!w||!w.events?.length)return '';
+ return w.events.filter(e=>!onlySale||e.id==='black_friday').map(ev=>{
+ const active=w.active===ev.id,ended=Number(data.now)>=ev.end,isJudgment=ev.id==='judgment';
+ const title=isJudgment?'🔥 Судный день':'🖤 Чёрная пятница';
+ const startDate=new Date(Number(ev.start)*1000).toLocaleDateString('ru-RU',{day:'numeric',month:'long',timeZone:'Europe/Moscow'});
+ const info=isJudgment?'×2 очки конкурса · ×2 энергия · +25% доход от новых роликов':'За нового приглашённого +2 подписчика · скидка 50% на весь магазин';
+ return '<article class="weekend-event '+(isJudgment?'judgment':'black-friday')+(ended?' weekend-ended':'')+'"><div class="split"><h3>'+title+'</h3>'+(ended?'<span class="weekend-clock">Завершено</span>':'<span class="weekend-clock" data-weekend-time="'+(active?ev.end:ev.start)+'">--:--:--</span>')+'</div><p>'+(ended?'Событие закончилось':(active?'До окончания':'До начала · '+startDate+' · 00:00 МСК')+'<span class="weekend-info">'+info+'</span>')+'</p></article>';
+ }).join('');
+}
+function updateWeekendClocks(){
+ if(!data)return;
+ const now=Number(data.now)+(Date.now()-Number(data.received||Date.now()))/1000;
+ document.querySelectorAll('[data-weekend-time]').forEach(e=>{
+   const n=Math.max(0,Math.ceil(Number(e.dataset.weekendTime)-now));
+   e.textContent=(n>=86400?Math.floor(n/86400)+'д ':'')+[Math.floor(n%86400/3600),Math.floor(n%3600/60),n%60].map(v=>String(v).padStart(2,'0')).join(':');
+ });
+}
+setInterval(updateWeekendClocks,1000);
 function home(){
- return homeHero()+studioPreview()+contestCard()+studioTrendCenter()+v2Hub()+'<div class="stats">'+stat('eye','Просмотры',p().views)+stat('heart','Лайки',p().likes)+stat('video','Ролики',p().count)+'</div>'+foldSection('События и сезон',winterHome()+passEntry()+campaignHome())+onboarding()+foldSection('Тренды и бонусы',seasonSummary()+boostStrip())+'<div class="dashboard"><div>'+foldSection('Контракты, турниры и батлы',brandSummary()+tournamentSummary()+battleSummary()+eventCard())+titleRow('Новые публикации','<button class="link-btn" data-tab="video">Все видео →</button>')+postList(3)+'</div><div>'+foldSection('Задания и цели',milestone()+daily()+weeklyGoalCard())+foldSection('Аналитика канала',reputationCard()+analytics()+chart())+'</div></div>';
+ return weekendEventBanner()+homeHero()+studioPreview()+contestCard()+studioTrendCenter()+v2Hub()+'<div class="stats">'+stat('eye','Просмотры',p().views)+stat('heart','Лайки',p().likes)+stat('video','Ролики',p().count)+'</div>'+foldSection('События и сезон',winterHome()+passEntry()+campaignHome())+onboarding()+foldSection('Тренды и бонусы',seasonSummary()+boostStrip())+'<div class="dashboard"><div>'+foldSection('Контракты, турниры и батлы',brandSummary()+tournamentSummary()+battleSummary()+eventCard())+titleRow('Новые публикации','<button class="link-btn" data-tab="video">Все видео →</button>')+postList(3)+'</div><div>'+foldSection('Задания и цели',milestone()+daily()+weeklyGoalCard())+foldSection('Аналитика канала',reputationCard()+analytics()+chart())+'</div></div>';
 }
@@ -1310,3 +1338,3 @@
 function donateButton(i,enabled){
- return '<button class="donate-buy-btn'+(i.owned?' owned':'')+'" data-action="donate_buy" data-item="'+esc(i.id)+'" '+(!enabled||i.available===false||i.owned||donateBusy?'disabled':'')+'>'+(i.owned?'Куплено':voteLabel(i.price))+'</button>';
+ return '<button class="donate-buy-btn'+(i.owned?' owned':'')+'" data-action="donate_buy" data-item="'+esc(i.id)+'" '+(!enabled||i.available===false||i.owned||donateBusy?'disabled':'')+'>'+(i.owned?'Куплено':(i.discount?'<s>'+voteLabel(i.original_price)+'</s>':'')+voteLabel(i.price))+'</button>';
 }
@@ -1423,3 +1451,3 @@
  const vipCard=vip?'<article class="card donate-vip-card"><div class="donate-vip-top"><div><span class="donate-vip-label">VIP</span><h3>'+esc(vip.name)+'</h3><p>'+esc(vip.desc)+'</p></div><div class="donate-vip-art"><div class="donate-vip-orbit"></div><div class="donate-vip-orbit"></div>'+donateIcon(vip)+'</div></div><div class="donate-vip-bottom"><small>Разовая покупка<br>Без ежемесячной оплаты</small>'+donateButton(vip,enabled)+'</div></article>':'';
- return '<section class="donate-shop"><div class="donate-header"><span class="donate-kicker">BLOGGER STORE</span><h2>Магазин блогера</h2><p>Прокачай студию. Создай свой стиль.</p></div>'+
+ return '<section class="donate-shop">'+(data.weekend_events?.active==='black_friday'?weekendEventBanner(true):'')+'<div class="donate-header"><span class="donate-kicker">BLOGGER STORE</span><h2>Магазин блогера</h2><p>Прокачай студию. Создай свой стиль.</p></div>'+
  '<div class="donate-status '+(d.mode==='live'?'live':d.mode==='test'?'test':'off')+'"><span class="donate-status-dot" aria-hidden="true"></span>'+(d.mode==='test'?'Тестовый режим · игровой баланс не изменяется':enabled?'Оплата голосами ВКонтакте':'Оплата пока выключена')+'</div>'+
@@ -1447,3 +1475,3 @@
  const f=friends.find(x=>x.id===giftRecipient);
- return wish+'<div class="card donate-friends"><h3>Получатель</h3><select id="gift-recipient"><option value="">Выбери друга</option>'+friends.map(x=>'<option value="'+esc(x.id)+'" '+(x.id===giftRecipient?'selected':'')+'>'+esc(x.name)+'</option>').join('')+'</select>'+(f?'<h3>Выбери подарок</h3><div class="button-row">'+products.map(([amount,label,price])=>'<button class="secondary" data-action="paid_gift_buy" data-item="gift_'+amount+'_'+f.id.slice(3)+'" '+(!enabled||donateBusy?'disabled':'')+'>'+label+' · '+price+' голосов</button>').join('')+'</div>':'<p class="tiny">Сначала выбери получателя.</p>')+'</div>';
+ return wish+'<div class="card donate-friends"><h3>Получатель</h3><select id="gift-recipient"><option value="">Выбери друга</option>'+friends.map(x=>'<option value="'+esc(x.id)+'" '+(x.id===giftRecipient?'selected':'')+'>'+esc(x.name)+'</option>').join('')+'</select>'+(f?'<h3>Выбери подарок</h3><div class="button-row">'+products.map(([amount,label,price])=>'<button class="secondary" data-action="paid_gift_buy" data-item="gift_'+amount+'_'+f.id.slice(3)+'" '+(!enabled||donateBusy?'disabled':'')+'>'+label+' · '+(data.weekend_events?.active==='black_friday'?Math.max(1,Math.floor(price/2)):price)+' голосов</button>').join('')+'</div>':'<p class="tiny">Сначала выбери получателя.</p>')+'</div>';
 }
@@ -1727,3 +1755,3 @@
  const nav='<div class="shop-switch" aria-label="Раздел магазина">'+options.map(([id,label])=>'<button data-shop-mode="'+id+'" class="'+(shopMode===id?'active':'')+'" aria-pressed="'+(shopMode===id)+'">'+label+'</button>').join('')+'</div>';
- return nav+({gear:gearPanel,team:teamPanel,brands:()=>headerTitle('Рекламные предложения','Бренды предлагают условия, сроки и награды.')+brandPanel()+adPanel(),studio:studioPanel,donate:donationPanel}[shopMode]||gearPanel)();
+ return (data.weekend_events?.active==='black_friday'&&shopMode!=='donate'?weekendEventBanner(true):'')+nav+({gear:gearPanel,team:teamPanel,brands:()=>headerTitle('Рекламные предложения','Бренды предлагают условия, сроки и награды.')+brandPanel()+adPanel(),studio:studioPanel,donate:donationPanel}[shopMode]||gearPanel)();
 }
@@ -2018,2 +2046,3 @@
  syncWinterTheme();
+ document.body?.classList.toggle('judgment-event',data.weekend_events?.active==='judgment');
  const name=document.activeElement?.id==='channel-name';if(name&&tab==='profile')return;
@@ -2143,3 +2172,3 @@
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&modalMode!=='recording')closeModal()});
-setInterval(()=>{if(!data)return;if(modalMode==='compose'){const btn=$('modal-body').querySelector('[data-action=publish]');const f=data.formats.find(x=>x.id===format);const wait=publishWait();if(btn&&f){btn.disabled=!!(busy||wait||p().energy<f.energy||!validPackaging());btn.textContent=wait?'Следующий ролик через '+wait+' сек':'Опубликовать · '+f.energy+' эн.'}}const x=$('energy-timer');if(x&&p().energy<100){const now=data.now+(Date.now()-data.received)/1000;const sec=Math.max(0,Math.ceil(data.energy_period-(now-p().energy_at)));x.textContent='Следующая энергия через '+sec+' сек'}},1000);
+setInterval(()=>{if(!data)return;if(modalMode==='compose'){const btn=$('modal-body').querySelector('[data-action=publish]');const f=data.formats.find(x=>x.id===format);const wait=publishWait();if(btn&&f){btn.disabled=!!(busy||wait||p().energy<f.energy||!validPackaging());btn.textContent=wait?'Следующий ролик через '+wait+' сек':'Опубликовать · '+f.energy+' эн.'}}const x=$('energy-timer');if(x&&p().energy<100){const now=data.now+(Date.now()-data.received)/1000;const sec=Math.max(0,Math.ceil((data.energy_next_at??(p().energy_at+data.energy_period))-now));x.textContent='Следующая энергия через '+sec+' сек'}},1000);
 setInterval(()=>{if(!document.hidden&&!busy)api('state').then(ok=>{if(!ok)return;if(modalOpen){if(document.activeElement?.id!=='video-title-input')drawModal()}else if(modalMode==='details'&&activeDetail)showDetails(activeDetail,true);else if(modalMode==='comments')showComments(true);else if(modalMode==='notices')showNotices(true);else if(modalMode==='winter')showWinter(true);else if(modalMode==='pass')showPass(true);else if(modalMode==='contest')showContest(true);else if(modalMode==='appearance')showAppearance(true);else if(modalMode==='campaigns')showCampaigns(true);else if(modalMode==='support')showSupport(true)})},12000);
WEEKEND_PATCH
cat > "$stage/weekly.patch" <<'WEEKLY_PATCH'
--- server.py
+++ server.py
@@ -385,9 +385,22 @@
 
-# Weekend events: one-time calendar windows in UTC+3 (Moscow).
+# Weekly weekend events, from the first scheduled dates in UTC+3 (Moscow).
 BLACK_FRIDAY_START, BLACK_FRIDAY_END, JUDGMENT_START, JUDGMENT_END = (1798146000, 1798232400, 1798318800, 1798405200)
+WEEKEND_DAY=86400
+WEEKEND_WEEK=7*WEEKEND_DAY
+
+def weekend_active(now,first):
+    return now>=first and (now-first)%WEEKEND_WEEK<WEEKEND_DAY
+
+def weekend_window(now,first):
+    """Current window, if active; otherwise the next occurrence."""
+    if now<first:return first,first+WEEKEND_DAY
+    start=first+int((now-first)//WEEKEND_WEEK)*WEEKEND_WEEK
+    if now>=start+WEEKEND_DAY:start+=WEEKEND_WEEK
+    return start,start+WEEKEND_DAY
+
 def black_friday(now):
-    return BLACK_FRIDAY_START <= now < BLACK_FRIDAY_END
+    return weekend_active(now,BLACK_FRIDAY_START)
 
 def judgment_day(now):
-    return JUDGMENT_START <= now < JUDGMENT_END
+    return weekend_active(now,JUDGMENT_START)
 
@@ -398,4 +411,7 @@
 def weekend_events_public(now):
-    events=[dict(id="black_friday",start=BLACK_FRIDAY_START,end=BLACK_FRIDAY_END),dict(id="judgment",start=JUDGMENT_START,end=JUDGMENT_END)]
-    return dict(active=next((x["id"] for x in events if x["start"]<=now<x["end"]),None),events=events if now<JUDGMENT_END else [])
+    events=[]
+    for event_id,first in (("black_friday",BLACK_FRIDAY_START),("judgment",JUDGMENT_START)):
+        start,end=weekend_window(now,first)
+        events.append(dict(id=event_id,start=start,end=end))
+    return dict(active=next((x["id"] for x in events if x["start"]<=now<x["end"]),None),events=events)
 
@@ -412,6 +428,15 @@
 
+def judgment_bonus_elapsed(t):
+    """Cumulative seconds in Judgment Day windows (no bonuses before launch)."""
+    elapsed=max(0,t-JUDGMENT_START)
+    weeks,offset=divmod(elapsed,WEEKEND_WEEK)
+    return weeks*WEEKEND_DAY+min(offset,WEEKEND_DAY)
+
 def weekend_energy_elapsed(start,end):
-    return max(0,end-start)+max(0,min(end,JUDGMENT_END)-max(start,JUDGMENT_START))
+    if end<=start:return 0
+    return end-start+judgment_bonus_elapsed(end)-judgment_bonus_elapsed(start)
 
 def weekend_energy_advance(start,units):
+    """Invert weighted energy time even when offline across several weekends."""
+    if units<=0:return start
     if start<JUDGMENT_START:
@@ -419,6 +444,8 @@
         start+=span;units-=span
-    if start<JUDGMENT_END and units>0:
-        span=min(units/2,JUDGMENT_END-start)
-        start+=span;units-=span*2
-    return start+units
+        if not units:return start
+    elapsed=start-JUDGMENT_START
+    weeks,offset=divmod(elapsed,WEEKEND_WEEK)
+    weighted=weeks*(WEEKEND_WEEK+WEEKEND_DAY)+offset+min(offset,WEEKEND_DAY)+units
+    weeks,offset=divmod(weighted,WEEKEND_WEEK+WEEKEND_DAY)
+    return JUDGMENT_START+weeks*WEEKEND_WEEK+(offset/2 if offset<=2*WEEKEND_DAY else offset-WEEKEND_DAY)
 
@@ -510,4 +537,4 @@
         if not isinstance(raw_price,str) or not re.fullmatch(r"[1-9][0-9]{0,8}",raw_price):return payment_error(11,"Incorrect price or item")
-        quoted=db.execute("SELECT 1 FROM weekend_sale_quotes WHERE mode=? AND uid=? AND sku=? AND price=? AND quoted>=? AND quoted<?",(mode,uid,sku,int(raw_price),BLACK_FRIDAY_START,BLACK_FRIDAY_END)).fetchone()
-        if not quoted:return payment_error(11,"Incorrect price or item")
+        quoted=db.execute("SELECT quoted FROM weekend_sale_quotes WHERE mode=? AND uid=? AND sku=? AND price=?",(mode,uid,sku,int(raw_price))).fetchone()
+        if not quoted or quoted[0]>now or not black_friday(quoted[0]):return payment_error(11,"Incorrect price or item")
         item=dict(item,price=int(raw_price))
--- index.html
+++ index.html
@@ -1209,4 +1209,5 @@
  const title=isJudgment?'🔥 Судный день':'🖤 Чёрная пятница';
+ const startDate=new Date(Number(ev.start)*1000).toLocaleDateString('ru-RU',{day:'numeric',month:'long',timeZone:'Europe/Moscow'});
  const info=isJudgment?'×2 очки конкурса · ×2 энергия · +25% доход от новых роликов':'За нового приглашённого +2 подписчика · скидка 50% на весь магазин';
- return '<article class="weekend-event '+(isJudgment?'judgment':'black-friday')+(ended?' weekend-ended':'')+'"><div class="split"><h3>'+title+'</h3>'+(ended?'<span class="weekend-clock">Завершено</span>':'<span class="weekend-clock" data-weekend-time="'+(active?ev.end:ev.start)+'">--:--:--</span>')+'</div><p>'+(ended?'Событие закончилось':(active?'До окончания':'До начала · '+(isJudgment?'27 декабря':'25 декабря')+' · 00:00 МСК')+'<span class="weekend-info">'+info+'</span>')+'</p></article>';
+ return '<article class="weekend-event '+(isJudgment?'judgment':'black-friday')+(ended?' weekend-ended':'')+'"><div class="split"><h3>'+title+'</h3>'+(ended?'<span class="weekend-clock">Завершено</span>':'<span class="weekend-clock" data-weekend-time="'+(active?ev.end:ev.start)+'">--:--:--</span>')+'</div><p>'+(ended?'Событие закончилось':(active?'До окончания':'До начала · '+startDate+' · 00:00 МСК')+'<span class="weekend-info">'+info+'</span>')+'</p></article>';
  }).join('');
WEEKLY_PATCH
if grep -Fq 'BLACK_FRIDAY_START, BLACK_FRIDAY_END, JUDGMENT_START, JUDGMENT_END = (1798138800, 1798225200, 1798311600, 1798398000)' "$stage/server.py"; then
    # Update a deployed UTC+5 version without replacing any unrelated code.
    python3 - "$stage" <<'WEEKEND_TZ'
from pathlib import Path
import sys
stage=Path(sys.argv[1])
server=stage/"server.py"
html=stage/"index.html"
s=server.read_text()
h=html.read_text()
old="BLACK_FRIDAY_START, BLACK_FRIDAY_END, JUDGMENT_START, JUDGMENT_END = (1798138800, 1798225200, 1798311600, 1798398000)"
new="BLACK_FRIDAY_START, BLACK_FRIDAY_END, JUDGMENT_START, JUDGMENT_END = (1798146000, 1798232400, 1798318800, 1798405200)"
if s.count(old)!=1 or h.count("00:00 ЕКБ")!=1 or "function weekendEventBanner(" not in h:
    raise SystemExit("STOP: unexpected event code; nothing changed.")
server.write_text(s.replace(old,new).replace("UTC+5 (Yekaterinburg)","UTC+3 (Moscow)"))
html.write_text(h.replace("00:00 ЕКБ","00:00 МСК"))
print("Weekend event times changed to Moscow.")
WEEKEND_TZ
fi
if grep -Fq '# Weekend events: one-time calendar windows in UTC+3 (Moscow).' "$stage/server.py"; then
    (cd "$stage" && patch --dry-run --batch --forward --fuzz=0 -p0 < weekly.patch)
    (cd "$stage" && patch --batch --forward --fuzz=0 -p0 < weekly.patch)
elif (cd "$stage" && patch --dry-run --batch --reverse --fuzz=0 -p0 < weekly.patch >/dev/null 2>&1); then
    echo "Weekly events already installed"; exit 0
elif (cd "$stage" && patch --dry-run --batch --forward --fuzz=0 -p0 < weekend24.patch); then
    (cd "$stage" && patch --batch --forward --fuzz=0 -p0 < weekend24.patch)
elif (cd "$stage" && patch --dry-run --batch --reverse --fuzz=0 -p0 < weekend24.patch >/dev/null 2>&1); then
    echo "Weekend events already installed"; exit 0
else
    echo "STOP: live files differ from this patch. Nothing changed." >&2; exit 1
fi
python3 -m py_compile "$stage/server.py"
backup="weekend24-backup-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$backup"
cp -p index.html server.py "$backup/"
rollback() {
    echo "Check failed; restoring previous files from $backup" >&2
    cp -p "$backup/index.html" "$backup/server.py" .
    systemctl restart gospodstvo.service || true
    exit 1
}
cp -p "$stage/index.html" index.html.weekend24-new
cp -p "$stage/server.py" server.py.weekend24-new
mv index.html.weekend24-new index.html
mv server.py.weekend24-new server.py
systemctl restart gospodstvo.service || rollback
ok=0
for attempt in $(seq 1 12); do
    if curl -fsS http://127.0.0.1:18196/health >/dev/null && systemctl is-active --quiet gospodstvo.service; then ok=1;break;fi
    sleep 1
done
[ "$ok" = 1 ] || rollback
echo "OK: WEEKLY BLACK FRIDAY / JUDGMENT DAY (MSK) installed. Backup: $backup"
