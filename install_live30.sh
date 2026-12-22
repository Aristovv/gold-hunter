#!/usr/bin/env bash
# Apply only the broadcast timing change to the live game, not unrelated branch files.
set -euo pipefail
cd /var/www/gold-hunter
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -p index.html server.py "$stage/"
cat > "$stage/live30.patch" <<'LIVE30_PATCH'
--- server.py
+++ server.py
@@ -1601,6 +1601,7 @@
                 revenue=base["revenue"]+int(added*v["rpm"]/1000))
 
 def refresh(p, now):
+    finish_v2_live(p,now)
     career_init(p)
     day=int(now//86400)
     current_week=week_start(now)
@@ -2153,26 +2154,45 @@
         if p["energy"]==100:p["energy_at"]=now
         p["energy"]-=15
         v["live_day"]=day
-        v["live"]=dict(start=now,interactions=0,last=0,base=min(500,3+int(math.sqrt(max(0,p["subs"])))))
-        return "Эфир начался!"
+        v["live"]=dict(start=now,duration=1800,chat_interval=60,chat_limit=30,interactions=0,last=None,base=min(500,3+int(math.sqrt(max(0,p["subs"])))))
+        return "Эфир начался! До завершения 30 минут."
     live=v.get("live")
-    if not live:raise GameError("Нет активного эфира.")
+    if not live:
+        if cmd=="v2_live_finish" and v.get("last_live"):
+            return "Эфир уже завершён."
+        raise GameError("Нет активного эфира.")
+    duration=live.get("duration",120)
+    interval=live.get("chat_interval",10)
+    limit=live.get("chat_limit",5)
     if cmd=="v2_live_chat":
-        if now-live["start"]>=120 or live["interactions"]>=5 or now-live["last"]<10:raise GameError("Действие пока недоступно.")
+        if now>=live["start"]+duration:raise GameError("Эфир уже завершён.")
+        if live["interactions"]>=limit:raise GameError("Лимит ответов за эфир достигнут.")
+        last=live.get("last")
+        if live["interactions"] and last is not None and now-last<interval:
+            raise GameError(f"Следующий ответ через {math.ceil(interval-(now-last))} сек.")
         live["last"]=now
         live["interactions"]+=1
         return "Зрители оценили общение!"
     if cmd=="v2_live_finish":
-        if now-live["start"]<30:raise GameError("Эфир должен длиться хотя бы 30 секунд.")
-        seconds=min(120,int(now-live["start"]))
-        viewers=live["base"]+live["interactions"]*2
-        reward=min(250,viewers*seconds//60)
-        p["cash"]+=reward
-        v["last_live"]=dict(viewers=viewers,reward=reward,seconds=seconds)
-        v["live"]=None
-        return "Эфир завершён: "+str(reward)+" ₽"
+        if now<live["start"]+duration:raise GameError("Эфир ещё не завершён.")
+        return finish_v2_live(p,now)
     raise GameError("Неизвестная команда.")
 
+def finish_v2_live(p,now):
+    """Settle an expired broadcast exactly once; preserve the existing payout cap."""
+    v=p.get("v2",{})
+    live=v.get("live")
+    if not live:return ""
+    seconds=live.get("duration",120)
+    if now<live["start"]+seconds:return ""
+    viewers=live["base"]+live["interactions"]*2
+    reward=min(250,viewers*seconds//60)
+    p["cash"]+=reward
+    v["last_live"]=dict(viewers=viewers,reward=reward,seconds=seconds,interactions=live["interactions"])
+    v["live"]=None
+    return "Эфир завершён: "+str(reward)+" ₽"
+
+
 def social_action(db,uid,p,data,now):
     cmd=data["action"]
     target=data.get("item")
--- index.html
+++ index.html
@@ -1099,7 +1099,7 @@
  const v=p().v2||{},l=v.live,day=Math.floor((data.now||Date.now()/1000)/86400),last=v.last_live;
  const btn=(action,label,disabled=false)=>'<button class="secondary" data-action="'+action+'" '+(disabled?'disabled':'')+'>'+label+'</button>';
  const goals=[[10,'Первые 10 публикаций',p().count,'posts10',300],[50,'50 публикаций',p().count,'posts50',1200],[100,'100 публикаций',p().count,'posts100',3000]];
- return '<section class="card v2-hub"><h3>Прямые эфиры</h3><small>Виртуальная аудитория · игровые донаты · один эфир в сутки</small>'+ (l?'<div class="v2-live"><b>🔴 В ЭФИРЕ</b><strong>'+ (l.base+l.interactions*2)+' зрителей</strong><small>Чат: '+['Привет!','Классный эфир!','Расскажи о канале!'][l.interactions%3]+'</small>'+btn('v2_live_chat','Ответить зрителям',l.interactions>=5)+btn('v2_live_finish','Завершить эфир')+'</div>':btn('v2_live_start','Начать эфир · 15 энергии',v.live_day===day))+(last?'<small>Последний эфир: '+last.viewers+' зрителей · '+last.reward+' ₽ · '+last.seconds+' сек.</small>':'')+'</section><section class="card v2-hub"><h3>Серия ежедневных подарков</h3><div class="v2-days">'+Array.from({length:7},(_,i)=>'<span class="'+(i<(p().login_streak||0)&&p().login_day>=day-1?'done':'')+'">'+(i+1)+'<small>'+(150+i*50)+' ₽</small></span>').join('')+'</div><small>После пропуска дня серия начинается заново.</small></section><section class="card v2-hub"><h3>Достижения</h3>'+goals.map(([n,t,x,key,reward],i)=>'<div class="v2-goal"><span class="v2-medal '+(Number(x)>=n?'earned':'')+'">'+['★','◆','▶','♛'][i]+'</span><b>'+t+'</b><small>'+Math.min(n,Number(x)||0)+' / '+n+'</small><div class="v2-career-track"><i style="width:'+Math.min(100,Math.max(0,(Number(x)||0)/n*100))+'%"></i></div><button class="secondary v2-claim" data-action="v2_achievement" data-item="'+key+'" '+((v.achievements||[]).includes(key)||Number(x)<n?'disabled':'')+'>'+((v.achievements||[]).includes(key)?'Получено':'Забрать '+money(reward))+'</button></div>').join('')+'</section>';
+ return '<section class="card v2-hub"><h3>Прямые эфиры</h3><small>30 минут · до 30 ответов чату · один эфир в сутки</small>'+ (l?'<div class="v2-live"><b>🔴 В ЭФИРЕ</b><strong>'+ (l.base+l.interactions*2)+' зрителей</strong><small>Чат: '+['Привет!','Классный эфир!','Расскажи о канале!'][l.interactions%3]+'</small><small class="v2-chat-count">Ответов: '+l.interactions+' / '+(l.chat_limit??5)+'</small>'+btn('v2_live_chat','Ответить зрителям',true)+btn('v2_live_finish','Завершить эфир',true)+'</div>':btn('v2_live_start','Начать эфир · 15 энергии',v.live_day===day))+(last?'<small>Последний эфир: '+last.viewers+' зрителей · '+last.reward+' ₽ · '+Math.floor(last.seconds/60)+' мин. '+(last.seconds%60)+' сек.</small>':'')+'</section><section class="card v2-hub"><h3>Серия ежедневных подарков</h3><div class="v2-days">'+Array.from({length:7},(_,i)=>'<span class="'+(i<(p().login_streak||0)&&p().login_day>=day-1?'done':'')+'">'+(i+1)+'<small>'+(150+i*50)+' ₽</small></span>').join('')+'</div><small>После пропуска дня серия начинается заново.</small></section><section class="card v2-hub"><h3>Достижения</h3>'+goals.map(([n,t,x,key,reward],i)=>'<div class="v2-goal"><span class="v2-medal '+(Number(x)>=n?'earned':'')+'">'+['★','◆','▶','♛'][i]+'</span><b>'+t+'</b><small>'+Math.min(n,Number(x)||0)+' / '+n+'</small><div class="v2-career-track"><i style="width:'+Math.min(100,Math.max(0,(Number(x)||0)/n*100))+'%"></i></div><button class="secondary v2-claim" data-action="v2_achievement" data-item="'+key+'" '+((v.achievements||[]).includes(key)||Number(x)<n?'disabled':'')+'>'+((v.achievements||[]).includes(key)?'Получено':'Забрать '+money(reward))+'</button></div>').join('')+'</section>';
 }
 function v2Hub(){const v=p().v2||{};return '<section class="card v2-launchpad"><button class="secondary" data-action="v2_open" data-item="daily">🎁 Календарь <small>'+ (p().login_streak||0)+' дней</small></button><button class="secondary" data-action="v2_open" data-item="goals">🏆 Достижения</button><button class="secondary" data-action="v2_open" data-item="team">👥 Команда <small>'+ (p().team||[]).length+'</small></button></section>'}
 let v2Page='live';
@@ -1111,7 +1111,24 @@
  if(page==='team')body=teamPanel(true);if(page==='goals')body+=milestone();if(page==='daily')body=loginReward()+body;
  $('modal-body').innerHTML='<div class="split"><h2>'+({live:'Прямой эфир',daily:'Календарь',goals:'Достижения',team:'Команда'}[page])+'</h2><button class="close" data-action="close">✕</button></div>'+body;updateV2Clock();
 }
-function updateV2Clock(){const el=document.querySelector('.v2-clock');if(!el)return;const sec=Math.max(0,Math.min(120,Math.floor(Date.now()/1000-Number(el.dataset.liveStart))));el.textContent=String(Math.floor(sec/60)).padStart(2,'0')+':'+String(sec%60).padStart(2,'0');const finish=document.querySelector('[data-action="v2_live_finish"]');if(finish)finish.disabled=sec<30;const chat=document.querySelector('[data-action="v2_live_chat"]');if(chat){const l=p().v2?.live;chat.disabled=!l||sec>=120||l.interactions>=5||Date.now()/1000-l.last<10;}}
+function updateV2Clock(){
+ const el=document.querySelector('.v2-clock');if(!el||!data)return;
+ const l=p().v2?.live;
+ if(!l){if(modalMode==='v2'&&v2Page==='live')showV2('live');return}
+ const duration=l.duration??120,interval=l.chat_interval??10,limit=l.chat_limit??5;
+ const now=Number(data.now)+(Date.now()-Number(data.received||Date.now()))/1000;
+ const left=Math.max(0,Math.ceil(Number(l.start)+duration-now));
+ const clock=s=>String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');
+ el.textContent=clock(left);
+ const finish=document.querySelector('[data-action="v2_live_finish"]');
+ if(finish){finish.disabled=left>0||!!busy;finish.textContent=left?'Эфир завершится через '+clock(left):'Завершить эфир'}
+ const chat=document.querySelector('[data-action="v2_live_chat"]');
+ if(chat){
+   const wait=l.interactions?Math.max(0,Math.ceil(Number(l.last)+interval-now)):0;
+   chat.disabled=left===0||l.interactions>=limit||wait>0||!!busy;
+   chat.textContent=left===0?'Эфир завершён':l.interactions>=limit?'Все ответы использованы':wait?'Следующий ответ через '+clock(wait):'Ответить зрителям';
+ }
+}
 setInterval(updateV2Clock,1000);
 function studioCareerProgress(){
  const subs=Math.max(0,Number(p().subs)||0),peak=Math.max(subs,Number(p().subs_peak)||0);
LIVE30_PATCH
if (cd "$stage" && patch --dry-run --batch --forward --fuzz=0 -p0 < live30.patch); then
    (cd "$stage" && patch --batch --forward --fuzz=0 -p0 < live30.patch)
elif (cd "$stage" && patch --dry-run --batch --reverse --fuzz=0 -p0 < live30.patch >/dev/null 2>&1); then
    echo "Live 30 already installed"; exit 0
else
    echo "STOP: live files differ from this patch. Nothing changed." >&2; exit 1
fi
python3 -m py_compile "$stage/server.py"
backup="live30-backup-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$backup"
cp -p index.html server.py "$backup/"
rollback() {
    echo "Check failed; restoring previous files from $backup" >&2
    cp -p "$backup/index.html" "$backup/server.py" .
    systemctl restart gospodstvo.service || true
    exit 1
}
cp -p "$stage/index.html" index.html.live30-new
cp -p "$stage/server.py" server.py.live30-new
mv index.html.live30-new index.html
mv server.py.live30-new server.py
systemctl restart gospodstvo.service || rollback
ok=0
for attempt in $(seq 1 12); do
    if curl -fsS http://127.0.0.1:18196/health >/dev/null && systemctl is-active --quiet gospodstvo.service; then ok=1;break;fi
    sleep 1
done
[ "$ok" = 1 ] || rollback
echo "OK: LIVE 30 MINUTES / 30 ANSWERS installed. Backup: $backup"
