import json, time, sqlite3, secrets, random, threading, os
import hmac, hashlib, base64, html
from urllib.parse import parse_qsl, urlencode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
DB=os.environ.get('GOSPODSTVO_DB','/var/lib/gospodstvo/world.db')
os.makedirs(os.path.dirname(DB),exist_ok=True)
lock=threading.RLock()
db=sqlite3.connect(DB,check_same_thread=False)
db.execute('CREATE TABLE IF NOT EXISTS world (id INTEGER PRIMARY KEY, data TEXT)')
row=db.execute('SELECT data FROM world WHERE id=1').fetchone()
names=['Алекс','Макс','Виктор','Роман','Даниил','Артур','Марк','Лев','Игорь','Олег']
W=json.loads(row[0]) if row else dict(last=time.time(),players={str(i):dict(name=names[i%10]+' '+str(i+1),cash=10000,bot=True) for i in range(500)},agents=[dict(id=i,name='Агент '+str(i+1),price=1000+i*i//8,income=max(1,(1000+i*i//8)//(250+i//2)),owner=None) for i in range(500)])
# Migrate legacy AI competitors into passive market inventory.
for a in W['agents']:
 if a['owner'] in W['players'] and W['players'][a['owner']]['bot']:
  a['owner']=None
  a['price']=1000+a['id']*a['id']//8
W['players']={k:p for k,p in W['players'].items() if not p['bot']}
def save():
 db.execute('INSERT OR REPLACE INTO world VALUES (1,?)',(json.dumps(W,ensure_ascii=False),));db.commit()
def rates():
 r={k:0 for k in W['players']}
 for a in W['agents']:
  if a['owner'] in r:r[a['owner']]+=a['income']
 return r
def tick():
 now=time.time();last=min(now,W['last']);rs=rates()
 week=lambda t:int((t+259200)//604800)
 current=week(now)
 if 'race_week' not in W:W['race_week']=current
 if W['race_week']!=current:
  old=W['race_week']
  boundary=(old+1)*604800-259200
  for k,r in rs.items():
   p=W['players'][k];p['race_score']=p.get('race_score',0)+r*max(0,min(now,boundary)-last)/3600
  winners=sorted((k for k in rs if W['players'][k].get('vk_id') and W['players'][k].get('race_score',0)>0),key=lambda k:(-W['players'][k]['race_score'],k))[:3]
  for k,reward in zip(winners,[5000,3000,1000]):W['players'][k]['cash']+=reward
  for p in W['players'].values():p['race_score']=0
  W['race_week']=current
 start=current*604800-259200
 for k,r in rs.items():
  p=W['players'][k];p['pending']=p.get('pending',0)+r*((now-last)+max(0,min(now,p.get('boost_until',0))-last))/3600
  p['race_score']=p.get('race_score',0)+r*max(0,now-max(last,start))/3600
 W['last']=now
# Economy v2: base payback 250–500 hours, fixed income after resale.
def base_price(i):
 return 1000+i*i//8
def agent_income(i):
 return max(1,base_price(i)//(250+i//2))
if W.get('economy_version',0)<2:
 tick()
 for a in W['agents']:
  a['income']=agent_income(a['id'])
 W['economy_version']=2
 save()
# Expand the market without changing existing agents or holdings.
if W.get('economy_version',0)<3:
 tick()
 for i in range(len(W['agents']),2000):
  t=(i-500)/1499
  income=65+int(435*t**1.5)
  price=income*(500+int(220*t))
  W['agents'].append(dict(id=i,name='Агент '+str(i+1),price=price,income=income,owner=None))
 W['economy_version']=3
 save()
# Economy v4: irregular prices on a progressive income curve.
if W.get('economy_version',0)<4:
 tick()
 anchors=[(1,247),(2,553),(5,1987),(10,5039),(25,19973),(50,74983),(100,249817),(200,1001387),(300,3990987),(400,15003819),(500,49987317)]
 def quote(income,i):
  for (lo,p),(hi,q) in zip(anchors,anchors[1:]):
   if income<=hi:
    t=(income-lo)/(hi-lo)
    raw=p*(q/p)**t
    break
  else:raw=anchors[-1][1]
  return max(1,int(raw*(0.94+((i*7919)%1201)/10000)))
 for a in W['agents']:
  i=a['id']
  income=1+int(499*(i/1999)**2.4)
  oldbase=(1000+i*i//8) if i<500 else (65+int(435*((i-500)/1499)**1.5))*(500+int(220*((i-500)/1499)))
  premium=max(1,a['price']/oldbase)
  a['income']=income
  a['price']=max(1,int(quote(income,i)*premium))
 W['economy_version']=4
 save()
# Add affordable inventory for new players without repricing existing holdings.
if W.get('economy_version',0)<5:
 tick()
 for i in range(len(W['agents']),5000):
  income=1+int(499*((i-2000)/2999)**4)
  anchors=[(1,247),(2,553),(5,1987),(10,5039),(25,19973),(50,74983),(100,249817),(200,1001387),(300,3990987),(400,15003819),(500,49987317)]
  for (lo,p),(hi,q) in zip(anchors,anchors[1:]):
   if income<=hi:
    price=int(p*(q/p)**((income-lo)/(hi-lo))*(0.94+((i*7919)%1201)/10000))
    break
  W['agents'].append(dict(id=i,name='Агент '+str(i+1),price=price,income=income,owner=None))
 W['economy_version']=5
 save()
if W.get('economy_version',0)<6:
 for p in W['players'].values():p['limit']=1000+max(0,p.get('limit',100)-100)
 W['economy_version']=6
 save()
if W.get('economy_version',0)<7:
 for p in W['players'].values():p['limit']=min(50000,((p.get('limit',1000)+999)//1000)*1000)
 W['economy_version']=7
 save()
# Expand gradually to 100000 agents as existing inventory is acquired.
def replenish():
 total=len(W['agents'])
 free=sum(a['owner'] is None for a in W['agents'])
 if free>=2500 or total>=100000:return
 anchors=[(1,247),(2,553),(5,1987),(10,5039),(25,19973),(50,74983),(100,249817),(200,1001387),(300,3990987),(400,15003819),(500,49987317)]
 for i in range(total,min(total+1000,100000)):
  t=((i*7919)%10000)/9999
  income=1+int(499*t**4)
  for (lo,p),(hi,q) in zip(anchors,anchors[1:]):
   if income<=hi:
    price=int(p*(q/p)**((income-lo)/(hi-lo))*(0.94+((i*3571)%1201)/10000))
    break
  W['agents'].append(dict(id=i,name='Агент '+str(i+1),price=price,income=income,owner=None))
def expansion_cost(p):
 n=p.get('limit',1000)//1000
 return 249873*n*n+137*n+19
def offers():
 hour=int(time.time()//3600)
 rng=random.Random(hour+54946097)
 return set(rng.sample(range(len(W['agents'])),min(12,len(W['agents']))))
def market_price(a):
 return max(1,a['price']*85//100) if a['owner'] is None and a['id'] in offers() else a['price']
def buy(k,i):
 a=W['agents'][i];p=W['players'][k];cost=market_price(a)
 if a['owner'] is not None and max(a.get('protected_until',0),W['players'].get(a['owner'],{}).get('immunity_until',0))>time.time():return False
 if sum(a['owner']==k for a in W['agents'])>=p.get('limit',1000) or a['owner']==k or p['cash']<cost:return False
 p['cash']-=cost
 if a['owner'] in W['players']:
  prev=W['players'][a['owner']]
  prev['cash']+=a['price']*.7
  prev['lost_count']=prev.get('lost_count',0)+1
  prev['lost_compensation']=prev.get('lost_compensation',0)+a['price']*.7
 a['owner']=k;a['price']=(a['price']*12+9)//10
 a['protected_until']=int(time.time())+1800
 replenish()
 return True
def contracts_for(p,day,income):
 if p.get('contract_day')!=day:
  scale=max(1,min(10,int((income/100)**0.5)+1))
  pool=[('buy','Приобрести агентов',5*scale,500*scale),('income','Увеличить доход покупками',5*scale,250*scale),('free','Нанять свободных агентов',3*scale,300*scale),('take','Перекупить чужих агентов',scale,500*scale)]
  if income>=100:pool.append(('rare','Приобрести редких или лучших агентов',scale,1000*scale))
  chosen=random.sample(pool,3)
  p.update(contract_day=day,contracts=[dict(id=i,title=t,goal=g,reward=w,progress=0,claimed=False) for i,t,g,w in chosen])
 week=(day+3)//7
 if p.get('weekly_contract_week')!=week:
  scale=max(1,min(10,int((income/100)**0.5)+1))
  p.update(weekly_contract_week=week,weekly_contracts=[dict(id='week_'+i,title=t,goal=g*scale,reward=w*scale,progress=0,claimed=False) for i,t,g,w in [('buy','Приобрести агентов',30,2500),('income','Получить доход от новых агентов',40,2000),('free','Нанять свободных агентов',20,1500)]])
 return p['contracts']+p['weekly_contracts']
def vk_identity(raw):
 if not isinstance(raw,str) or len(raw)>12000:return None
 pairs=parse_qsl(raw.lstrip('?'),keep_blank_values=True)
 if len(dict(pairs))!=len(pairs):return None
 p=dict(pairs)
 secret=os.environ.get('VK_APP_SECRET')
 if not secret or p.get('vk_app_id')!=os.environ.get('VK_APP_ID'):return None
 msg=urlencode(sorted((k,v) for k,v in pairs if k.startswith('vk_')))
 sig=base64.urlsafe_b64encode(hmac.new(secret.encode(),msg.encode(),hashlib.sha256).digest()).decode().rstrip('=')
 if not hmac.compare_digest(sig,p.get('sign','')):return None
 uid=p.get('vk_user_id','')
 if not uid.isascii() or not uid.isdigit() or int(uid)<=0:return None
 try:
  if abs(time.time()-int(p['vk_ts']))>86400:return None
 except (KeyError,ValueError):return None
 return uid
# Fixed product catalog; fulfillment must only follow verified VK payment.
SHOP_PRODUCTS={}
for amount,votes in [(1000,5),(5000,20),(15000,50),(40000,120),(100000,250),(250000,500)]:
 SHOP_PRODUCTS['cash_'+str(amount)]=dict(title=str(amount)+' игровых рублей',price=votes,kind='cash',amount=amount)
for hours,votes in [(1,5),(6,20),(12,35),(24,60)]:
 SHOP_PRODUCTS['boost_'+str(hours)]=dict(title='Ускоритель ×2 на '+str(hours)+' ч',price=votes,kind='boost',seconds=hours*3600)
for hours,votes in [(1,5),(6,25),(12,45),(24,80)]:
 SHOP_PRODUCTS['immunity_'+str(hours)]=dict(title='Иммунитет на '+str(hours)+' ч',price=votes,kind='immunity',seconds=hours*3600)
SHOP_PRODUCTS['limit_1000']=dict(title='Расширение лимита на 1000',price=150,kind='limit',amount=1000)
class H(BaseHTTPRequestHandler):
 def do_POST(self):
  if self.path not in ('/api/state','/api/buy','/api/collect','/api/expand','/api/ack','/api/daily','/api/achievement','/api/contract','/api/promo','/api/admin','/api/expedition'):return self.send_error(404)
  try:
   n=int(self.headers.get('Content-Length',0))
   if n>16384:return self.send_error(413)
   data=json.loads(self.rfile.read(n) or b'{}')
   with lock:
    tick();k=data.get('token')
    if data.get('vk_launch'):
     uid=vk_identity(data['vk_launch'])
     if not uid:return self.send_error(401)
     k=next((x for x,p in W['players'].items() if p.get('vk_id')==uid),None)
     if k is None:
      if self.path!='/api/state':return self.send_error(401)
      k=secrets.token_urlsafe(32)
      W['players'][k]=dict(name='VK '+uid,cash=10000,bot=False,vk_id=uid)
    elif isinstance(k,str) and W['players'].get(k,{}).get('vk_id'):
     return self.send_error(401)
    if not isinstance(k,str) or k not in W['players'] or W['players'][k]['bot']:
     if self.path!='/api/state':return self.send_error(401)
     k=secrets.token_urlsafe(32);W['players'][k]=dict(name='Игрок '+str(len(W['players'])+1),cash=10000,bot=False)
    if data.get('vk_launch') and isinstance(data.get('profile'),dict):
     info=data['profile']; p=W['players'][k]
     name=info.get('name')
     photo=info.get('photo')
     if isinstance(name,str) and 1<=len(name.strip())<=100:
      p['display_name']=name.strip()
     if isinstance(photo,str) and len(photo)<=1024 and photo.startswith('https://'):
      p['photo']=photo
    ok=True
    p=W['players'][k]
    day=int(time.time()//86400)
    if p.get('quest_day')!=day:p.update(quest_day=day,quest_buys=0,quest_claimed=False)
    is_admin=bool(p.get('vk_id') and p['vk_id'] in os.environ.get('GOSPODSTVO_ADMIN_IDS','').split(','))
    admin_result=None
    if self.path=='/api/admin':
     if not is_admin:return self.send_error(403)
     action=data.get('action')
     if action=='create_promo':
      code=data.get('code','')
      reward=data.get('reward');uses=data.get('uses');days=data.get('days')
      if not isinstance(code,str) or not code.isascii() or not 3<=len(code)<=40 or not all(c.isalnum() or c in '-_' for c in code) or any(type(v)!=int for v in (reward,uses,days)) or not (1<=reward<=10000000 and 1<=uses<=100000 and 1<=days<=365):return self.send_error(400)
      code=code.upper();promos=W.setdefault('promos',{})
      if code in promos:return self.send_error(409)
      promos[code]=dict(reward=reward,remaining=uses,expires=int(time.time())+days*86400)
     elif action=='disable_promo':
      code=data.get('code')
      if not isinstance(code,str) or code not in W.get('promos',{}):return self.send_error(400)
      W['promos'][code]['expires']=0
     elif action=='grant':
      uid=data.get('uid');kind=data.get('kind');amount=data.get('amount')
      target=next((x for x in W['players'].values() if x.get('vk_id')==uid and isinstance(uid,str)),None)
      if target is None or type(amount)!=int:return self.send_error(400)
      if kind=='cash' and 1<=amount<=10000000:target['cash']+=amount
      elif kind=='limit' and 1000<=amount<=49000 and amount%1000==0 and target.get('limit',1000)+amount<=50000:target['limit']=target.get('limit',1000)+amount
      elif kind in ('boost','immunity') and 1<=amount<=168:
       field=kind+'_until';target[field]=max(time.time(),target.get(field,0))+amount*3600
      else:return self.send_error(400)
      W.setdefault('admin_log',[]).append(dict(admin=p['vk_id'],target=uid,kind=kind,amount=amount,time=int(time.time())))
     elif action not in ('list','search'):return self.send_error(400)
     query=str(data.get('query',''))[:100].casefold()
     admin_result=dict(log=W.get('admin_log',[])[-30:],promos=W.get('promos',{}),players=[dict(vk_id=x.get('vk_id'),name=x.get('display_name',x['name']),cash=x['cash'],limit=x.get('limit',1000)) for x in W['players'].values() if x.get('vk_id') and query and (query in x.get('display_name',x['name']).casefold() or query==x['vk_id'])][:50])
    promo_message=''
    if self.path=='/api/promo':
     code=data.get('promo','')
     code=code.strip().upper() if isinstance(code,str) else ''
     item=W.get('promos',{}).get(code)
     used=p.setdefault('used_promos',[])
     ok=False
     if not item or item.get('expires',0)<=time.time():promo_message='Промокод недействителен'
     elif code in used:promo_message='Вы уже активировали этот промокод'
     elif item.get('remaining',0)<=0:promo_message='Лимит активаций исчерпан'
     else:
      p['cash']+=item['reward'];item['remaining']-=1;used.append(code);ok=True
      promo_message='Получено '+str(item['reward'])+' ₽'
    contracts=contracts_for(p,day,rates()[k])
    if self.path=='/api/contract':
     c=next((c for c in contracts if c['id']==data.get('contract') and not c['claimed'] and c['progress']>=c['goal']),None)
     ok=c is not None
     if ok:p['cash']+=c['reward'];c['claimed']=True
    if self.path=='/api/daily':
     ok=p.get('quest_buys',0)>=3 and not p.get('quest_claimed',False)
     if ok:p['cash']+=500;p['quest_claimed']=True
    if self.path=='/api/buy':
     i=data.get('id')
     if type(i)!=int or not 0<=i<len(W['agents']):return self.send_error(400)
     old_owner=W['agents'][i]['owner'];income=W['agents'][i]['income']
     ok=buy(k,i)
     if ok:
      p['quest_buys']+=1
      increments=dict(buy=1,income=income,free=int(old_owner is None),take=int(old_owner is not None),rare=int(income>=20))
      for c in contracts:c['progress']=min(c['goal'],c['progress']+increments[c['id'].removeprefix('week_')])
    p=W['players'][k]
    expedition_message=''
    if self.path=='/api/expedition':
     action=data.get('expedition_action')
     active=p.get('expedition')
     if action=='start':
      mode=data.get('expedition_mode')
      missions={'scout':(900,0.25,'Разведка'),'supply':(3600,0.9,'Снабжение'),'operation':(14400,3.2,'Дальняя операция')}
      if active and not active.get('claimed') and active.get('ends',0)>time.time():
       ok=False;expedition_message='Экспедиция уже выполняется'
      elif mode not in missions or rates().get(k,0)<=0:
       ok=False;expedition_message='Нужны действующие агенты для экспедиции'
      else:
       duration,multiplier,title=missions[mode]
       reward=max(10,int(rates()[k]*multiplier))
       p['expedition']=dict(mode=mode,title=title,started=int(time.time()),ends=int(time.time())+duration,reward=reward,claimed=False)
       ok=True;expedition_message='Экспедиция началась'
     elif action=='claim':
      active=p.get('expedition')
      if active and not active.get('claimed') and active.get('ends',0)<=time.time():
       p['cash']+=int(active.get('reward',0));active['claimed']=True;ok=True;expedition_message='Награда за экспедицию получена'
      else:
       ok=False;expedition_message='Экспедиция ещё не завершена'
     else:
      ok=False;expedition_message='Неизвестное действие'
    if self.path=='/api/ack':
     p['lost_count']=0;p['lost_compensation']=0
    if self.path=='/api/collect':
     p['cash']+=p.get('pending',0);p['pending']=0
    if self.path=='/api/expand':
     cost=expansion_cost(p)
     ok=p['cash']>=cost and p.get('limit',1000)<50000
     if ok:p['cash']-=cost;p['limit']=min(50000,p.get('limit',1000)+1000)
    r=rates();p=W['players'][k];rank=sorted((x for x in W['players'] if x==k or W['players'][x].get('vk_id') or r[x]>0),key=lambda x:r[x],reverse=True)
    counts={}
    for a in W['agents']:
     owner=a['owner']
     if owner is not None:counts[owner]=counts.get(owner,0)+1
    milestones=[('agents10','Приобрести 10 агентов',10,500,'count'),('agents50','Владеть 50 агентами',50,2000,'count'),('agents100','Владеть 100 агентами',100,5000,'count'),('income100','Доход 100 ₽/час',100,2500,'income'),('income500','Доход 500 ₽/час',500,10000,'income'),('income1000','Доход 1 000 ₽/час',1000,20000,'income')]
    milestones.extend(('influence'+str(l),'Влияние: уровень '+str(l),[0,5,20,45,80,125,180,245,320,405,500,605,720,845,980,1125,1280,1445,1620,1805,2000,2205,2420,2645,2880,3125,3380,3645,3920,4205,4445,5165,6360,8035,10190,12825,15940,19530,23605,28155,33185,38690,44680,51145,58090,65515,73415,81800,90660,100000][l-1],250*l,'income') for l in [5,10,15,20,25,30,35,40,45,50])
    claimed=p.setdefault('achievements',[])
    achievements=[dict(id=i,title=t,goal=g,reward=w,progress=counts.get(k,0) if m=='count' else r[k],claimed=i in claimed) for i,t,g,w,m in milestones]
    if self.path=='/api/achievement':
     a=next((a for a in achievements if a['id']==data.get('achievement')),None)
     ok=bool(a and not a['claimed'] and a['progress']>=a['goal'])
     if ok:p['cash']+=a['reward'];claimed.append(a['id']);a['claimed']=True
    featured=offers()
    out=dict(token=k,ok=ok,is_admin=is_admin,admin_result=admin_result,promo_message=promo_message,expedition_message=expedition_message,expedition=p.get('expedition'),contracts=contracts,contract_end=(day+1)*86400,weekly_contract_end=(((day+3)//7+1)*7-3)*86400,shop_products=SHOP_PRODUCTS,shop_checkout_enabled=False,boost_until=p.get('boost_until',0),immunity_until=p.get('immunity_until',0),effective_income=r[k]*(2 if p.get('boost_until',0)>time.time() else 1),race_end=(W['race_week']+1)*604800-259200,achievements=achievements,quest_buys=p.get('quest_buys',0),quest_claimed=p.get('quest_claimed',False),cash=p['cash'],pending=p.get('pending',0),lost_count=p.get('lost_count',0),lost_compensation=p.get('lost_compensation',0),limit=p.get('limit',1000),expand_cost=expansion_cost(p),income=r[k],name=p['name'],display_name=p.get('display_name',p['name']),photo=p.get('photo',''),rank=rank.index(k)+1,agents=[dict(id=a['id'],name=a['name'],price=max(1,a['price']*85//100) if a['owner'] is None and a['id'] in featured else a['price'],offer=a['owner'] is None and a['id'] in featured,protected_until=max(a.get('protected_until',0),W['players'].get(a['owner'],{}).get('immunity_until',0)),income=a['income'],mine=a['owner']==k,owner=W['players'][a['owner']]['name']+(' · ИИ' if W['players'][a['owner']]['bot'] else '') if a['owner'] in W['players'] else 'Свободен') for a in W['agents']],ranking=[dict(race_score=W['players'][x].get('race_score',0),name=W['players'][x]['name'],display_name=W['players'][x].get('display_name',W['players'][x]['name']),photo=W['players'][x].get('photo',''),capital=W['players'][x]['cash'],count=counts.get(x,0),bot=W['players'][x]['bot'],income=r[x],mine=x==k) for x in rank])
    market_tag=hashlib.sha256(json.dumps(out['agents'],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    out['market_tag']=market_tag
    if data.get('market_tag')==market_tag:out.pop('agents')
    save()
   body=json.dumps(out,ensure_ascii=False).encode();self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
  except (ValueError,TypeError,KeyError):self.send_error(400)
if __name__=='__main__':
 save()
 ThreadingHTTPServer(('127.0.0.1',int(os.environ.get('GOSPODSTVO_PORT','18196'))),H).serve_forever()
