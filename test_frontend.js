/* Lightweight DOM-free render smoke test; run with node test_frontend.js. */
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const code = fs.readFileSync('index.html','utf8').match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const state = {
  player:{name:'Мой канал',cash:500,subs:15,views:200,likes:15,comments:1,revenue:32,events_done:1,studio_boost:2,count:1,energy:90,energy_at:1800000000,gear:0,posts:[{id:'one',genre:'games',format:'short',title:'Тестовый ролик',at:1800000000,duration:2700,views:200,subs:15,likes:15,comments:1,revenue:32,can_promote:true,cover:2,comment_preview:["Отличный игровой момент!"]}],daily_count:1,daily_claimed:false,login_day:-1,login_streak:0,milestones:[],ads:[],boost:0},
  genres:[{id:'games',name:'Игры',color:'#8954ed',icon:'🎮'}],formats:[{id:'short',name:'Короткий ролик',energy:10,duration:2700}],gear:[{id:'phone',name:'Смартфон',factor:1,price:0,desc:'Старт'}],trends:['games'],milestones:[[10,100],[100,400]],stages:[[0,'Новичок'],[1000,'Микроблогер']],promotion:{short:100},ranking:[{id:'vk:1',name:'Мой канал',mine:true,place:1,subs:15}],ads:[],incoming:[],comments:['Класс!'],energy_period:60,now:1800000010,place:1,version:5,event:{id:"event-a",genre:"games",title:"Творческий челлендж",desc:"Игровое событие",options:[{id:"entry",title:"Участвовать",energy:10,cash:120,boost:1}]}
};
const els = new Map();
function makeEl(){return {innerHTML:'',textContent:'',className:'',style:{},classList:{add(){},remove(){},toggle(){}},addEventListener(){},querySelector(){return {focus(){}}},focus(){}}}
const bodyClasses=new Set();
const document={body:{classList:{toggle(name,on){if(on)bodyClasses.add(name);else bodyClasses.delete(name)}}},getElementById(id){if(!els.has(id))els.set(id,makeEl());return els.get(id)},querySelector:makeEl,querySelectorAll:()=>[],addEventListener(){},activeElement:null};
const context=vm.createContext({document,location:{search:''},window:{},URLSearchParams,URL,crypto:require('crypto').webcrypto,localStorage:{getItem(){return 'demo-token'},setItem(){}},AbortController,fetch:()=>new Promise(()=>{}),setTimeout:()=>0,clearTimeout(){},setInterval(){},console});
vm.runInContext(code,context);
context.fixture=state;
vm.runInContext('data=fixture;busy=false;render()',context);
assert(document.getElementById('main').innerHTML.includes('Ежедневный подарок'));
assert(document.getElementById('main').innerHTML.includes('var(--cover-games-2'));
assert(document.getElementById('main').innerHTML.includes('Творческий челлендж'));
for(const name of ['video','shop','rank','profile'])vm.runInContext('tab='+JSON.stringify(name)+';render()',context);
state.player.subs=150;
state.ranking=[
 {id:'vk:1',name:'aristov',mine:true,place:1,subs:150,vk_profile:{id:'1',first_name:'Иван',last_name:'Иванов',photo_200:'https://sun9-2.userapi.com/a.jpg?x=1&y=2'}},
 {id:'vk:2',name:'Другой канал',mine:false,place:2,subs:120,vk_profile:{id:'2',first_name:'Анна',last_name:'Петрова',photo_200:'https://evil.test/a.jpg'}},
 {id:'vk:3',name:'Старый канал',mine:false,place:3,subs:7,vk_profile:null}
];
vm.runInContext('tab="rank";render()',context);
const leaderboard=document.getElementById('main').innerHTML;
assert(leaderboard.includes('Иван Иванов (ты)'));
assert(leaderboard.includes('Анна Петрова'));
assert(leaderboard.includes('aristov'));
assert(leaderboard.includes('href="https://vk.com/id1"'));
assert(leaderboard.includes('href="https://vk.com/id2"'));
assert(leaderboard.includes('href="https://vk.com/id3"'));
assert(leaderboard.includes('src="https://sun9-2.userapi.com/a.jpg?x=1&amp;y=2"'));
assert(!leaderboard.includes('evil.test'));
assert(leaderboard.includes('data-item="vk:2"'));
assert(leaderboard.includes('Старый канал'));
assert(!vm.runInContext('rankCard({id:"demo:123",name:"Демо",place:1,subs:0,vk_profile:{id:"123",first_name:"A",last_name:"B"}})',context).includes('href='));
state.player.vk_profile=state.ranking[0].vk_profile;
state.player.week_views=85;
state.week_place=1;state.week_end=state.now+50000;
state.weekly=[{...state.ranking[0],views:85}];
vm.runInContext('tab="rank";rankMode="subs";render()',context);
assert(document.getElementById('main').innerHTML.includes('data-action="battle_invite"'));
state.battles=[{id:'onebattle',opponent:'Другой канал',opponent_id:'vk:2',status:'active',mine:23,theirs:12,my_entry:true,their_entry:true,started:state.now-600,ends:state.now+85800},{id:'finished',opponent:'Старый канал',status:'finished',mine:100,theirs:50,my_entry:true,their_entry:true,reward:500,claimed:false,ends:state.now-10}];
state.publish_wait=20;
vm.runInContext('tab="rank";rankMode="subs";render()',context);
assert(!document.getElementById('main').innerHTML.includes('data-action="battle_invite"'));
assert(document.getElementById('main').innerHTML.includes('data-action="battle_claim"'));
assert(document.getElementById('main').innerHTML.includes('Победа!'));
vm.runInContext('rankMode="week";render()',context);
assert(document.getElementById('main').innerHTML.includes('Твоя позиция в лиге'));
assert(document.getElementById('main').innerHTML.includes('85<small>просмотров'));
vm.runInContext('tab="home";render()',context);
assert(document.getElementById('main').innerHTML.includes('hero-name-link'));
assert(document.getElementById('main').innerHTML.includes('Аналитика канала'));
assert(document.getElementById('main').innerHTML.includes('Батл с Другой канал'));
vm.runInContext('openCompose("games")',context);
assert(document.getElementById('modal-body').innerHTML.includes('45 мин'));
assert(document.getElementById('modal-body').innerHTML.includes('cover-icon'));
const composer=document.getElementById('modal-body').innerHTML;
assert(composer.includes('Следующий ролик через 20 сек'));
assert(composer.indexOf('compose-scroll')<composer.indexOf('compose-footer'));
assert(composer.indexOf('data-action="publish"')>composer.indexOf('compose-footer'));
vm.runInContext('showEvent()',context);
assert(document.getElementById('modal-body').innerHTML.includes('Участвовать'));
assert(document.getElementById('modal-body').innerHTML.includes('data-option="entry"'));
vm.runInContext('recording();recordStep("Монтаж",50);showResult(data.player.posts[0])',context);
assert(document.getElementById('modal-body').innerHTML.includes('Видео опубликовано!'));
vm.runInContext('showDetails("one")',context);
assert(document.getElementById('modal-body').innerHTML.includes('Продвинуть видео'));
assert(document.getElementById('modal-body').innerHTML.includes('Активность аудитории'));
assert(document.getElementById('modal-body').innerHTML.includes('Отличный игровой момент!'));
// The approved logo is the only embedded raster asset; room and cover art remain vector.
assert.strictEqual((fs.readFileSync('index.html','utf8').match(/data:image\/webp/g)||[]).length,1);
state.version=6;
state.player.reputation=72;
state.player.team=['editor'];
state.player.studio_theme='neon';
state.player.battle_wins=1;
state.player.brands_done=2;
state.player.tournament_medals={'1':1,'2':0,'3':2};
state.player.gear=2;
state.player.cash=5000;
state.gear=[{id:'phone',name:'Смартфон',factor:1,price:0,desc:'Старт'},{id:'mic',name:'Микрофон',factor:1.12,price:350,desc:'Звук'},{id:'light',name:'Свет',factor:1.25,price:1200,desc:'Свет'}];
state.studio_rooms=[[0,'Домашняя комната'],[3,'Первая съёмочная'],[5,'Профессиональная студия'],[8,'Медиацентр'],[11,'Глобальная студия']];
state.studio_themes=[{id:'midnight',name:'Полночь',gear:0,color:'#9170e8'},{id:'neon',name:'Неоновая',gear:2,color:'#40d9b8'},{id:'warm',name:'Тёплый свет',gear:4,color:'#f3a761'}];
state.specialties=[{id:'games',level:2,bonus:3,count:4,next:10,previous:3}];
state.team=[{id:'editor',name:'Монтажёр',icon:'setup',price:700,followers:100,desc:'Охват +5%'},{id:'writer',name:'Сценарист',icon:'studio',price:1800,followers:100,desc:'Конверсия'}];
state.brand={id:'brand1',name:'Пиксель',genre:'games',status:'offered',accept_until:state.now+86400,ends:null,required_count:1,required_views:45,max_entries:3,reward:390,count:0,views:0};
state.tournament={prizes:[1500,900,500],week:state.now-1000,last_week:state.now-604800,winners:[{week:state.now-604800,place:1,name:'aristov',score:420,reward:1500,mine:true}],pending:[{week:state.now-604800,place:1,score:420,reward:1500}]};
vm.runInContext('tab="home";render()',context);
let home6=document.getElementById('main').innerHTML;
assert(home6.includes('studio-art'));
assert(home6.includes('Новое предложение бренда'));
assert(home6.includes('Недельные награды'));
assert(home6.includes('72/100'));
const art1=vm.runInContext('studioArt()',context);
state.player.gear=11;
const art2=vm.runInContext('studioArt()',context);
assert(art1!==art2&&art2.includes('Глобальная студия'));
state.player.gear=2;
vm.runInContext('tab="shop";shopMode="team";render()',context);
assert(document.getElementById('main').innerHTML.includes('Нанят'));
assert(document.getElementById('main').innerHTML.includes('data-action="hire"'));
vm.runInContext('shopMode="studio";render()',context);
assert(document.getElementById('main').innerHTML.includes('Неоновая'));
assert(document.getElementById('main').innerHTML.includes('🔒'));
vm.runInContext('shopMode="brands";render()',context);
assert(document.getElementById('main').innerHTML.includes('data-action="brand_accept"'));
state.brand.status='active';state.brand.ends=state.now+20000;state.brand.count=1;state.brand.views=20;
vm.runInContext('render()',context);
assert(document.getElementById('main').innerHTML.includes('Снять ролик для бренда'));
state.brand.status='complete';
vm.runInContext('render()',context);
assert(document.getElementById('main').innerHTML.includes('data-action="brand_claim"'));
vm.runInContext('tab="rank";rankMode="week";render()',context);
assert(document.getElementById('main').innerHTML.includes('Недельный турнир'));
assert(document.getElementById('main').innerHTML.includes('data-action="tournament_claim"'));
assert(document.getElementById('main').innerHTML.includes('Последний турнир'));
vm.runInContext('tab="profile";render()',context);
assert(document.getElementById('main').innerHTML.includes('Специализация'));
assert(document.getElementById('main').innerHTML.includes('Турнирные достижения'));
state.player.posts[0].quality='good';state.player.posts[0].reputation_done=true;state.player.posts[0].reputation_change=2;
vm.runInContext('showDetails("one")',context);
assert(document.getElementById('modal-body').innerHTML.includes('Удачная публикация'));
vm.runInContext('openCompose("games")',context);
assert(document.getElementById('modal-body').innerHTML.includes('Ур. 2 · +3%'));
state.version=7;
state.player.subs=1200;
state.player.daily_reward=448;
state.player.weekly_goals_done=1;
state.tournament.league='silver';
state.tournament.league_subs=1100;
state.tournament.prizes=[5000,3000,1500];
state.tournament.leagues=[
 {id:'rookie',name:'Стартовая',minimum:0,prizes:[500,300,150],battle:500,color:'#abc'},
 {id:'silver',name:'Серебряная',minimum:1000,prizes:[5000,3000,1500],battle:1500,color:'#def'},
 {id:'legend',name:'Легендарная',minimum:10000000,prizes:[1000000,600000,300000],battle:150000,color:'#def'}
];
state.weekly_goal={week:state.tournament.week,target:2100,reward:1000,score:2100,claimed:false,pending:[{week:state.tournament.last_week,target:1200,reward:300,score:1300}]};
vm.runInContext('tab="rank";rankMode="week";leagueTableOpen=true;render()',context);
let weekly7=document.getElementById('main').innerHTML;
assert(weekly7.includes('Серебряная лига'));
assert(weekly7.includes('Легендарная'));
assert(weekly7.includes('Личная цель недели'));
assert(weekly7.includes('Выполненная цель недели'));
assert(weekly7.includes('data-action="weekly_goal_claim"'));
assert(weekly7.includes('5 000')||weekly7.includes('5 000'));
state.battles=[];
state.ranking[1].subs=1400;
vm.runInContext('rankMode="subs";render()',context);
assert(document.getElementById('main').innerHTML.includes('⚔ Батл · 1 500')||document.getElementById('main').innerHTML.includes('⚔ Батл · 1 500'));
state.battles=[{id:'prizes',opponent:'Другой канал',incoming:true,status:'pending',ends:state.now+50000,prize_win:1500,prize_draw:600,prize_loss:300,prize_subs:1200}];
vm.runInContext('render()',context);
assert(document.getElementById('main').innerHTML.includes('Ничья'));
assert(document.getElementById('main').innerHTML.includes('Расчёт по'));
vm.runInContext('tab="home";render()',context);
assert(document.getElementById('main').innerHTML.includes('448'));
// v8: illustrated home, single record action, shop displays, podium and accessible place marks.
state.version=8;
state.player.gear=0;
vm.runInContext('tab="home";render()',context);
let home8=document.getElementById('main').innerHTML;
assert(home8.includes('hero-compact'));
assert(home8.includes('studio-main'));
assert(home8.indexOf('studio-main')<home8.indexOf('class="stats"'));
assert((home8.match(/class="main-btn record-action"/g)||[]).length===1);
assert(home8.includes('data-shop-mode="studio"'));
assert(home8.includes('energy-count'));
const artLevels=new Set();
for(let i=0;i<12;i++){
 state.player.gear=i;
 artLevels.add(vm.runInContext('studioArt()',context));
}
assert.equal(artLevels.size,12);
state.player.gear=0;
state.player.cash=5000;
vm.runInContext('tab="shop";shopMode="gear";render()',context);
let shop8=document.getElementById('main').innerHTML;
assert(shop8.includes('gear-shelf'));
assert(shop8.includes('gear-wide-phone'));
assert(shop8.includes('current-gear'));
assert(shop8.includes('data-action="buy" data-item="mic"'));
assert(!shop8.includes('data-action="buy" data-item="light"'));
vm.runInContext('tab="video";render()',context);
assert(document.getElementById('main').innerHTML.includes('content-grid'));
vm.runInContext('tab="rank";rankMode="subs";render()',context);
let rank8=document.getElementById('main').innerHTML;
assert(rank8.includes('aria-label="Лидеры рейтинга"'));
assert(rank8.includes('podium-first'));
assert(rank8.includes('podium-second'));
assert(rank8.includes('podium-third'));
assert(rank8.includes('href="https://vk.com/id1"'));
assert(!rank8.includes('evil.test'));
assert(!rank8.includes('🥇'));
vm.runInContext('rankMode="week";leagueTableOpen=true;render()',context);
assert(document.getElementById('main').innerHTML.includes('league-emblem'));
assert(document.getElementById('main').innerHTML.includes('1 место'));
assert(document.getElementById('main').innerHTML.includes('data-action="weekly_goal_claim"'));
assert(document.getElementById('tabs').innerHTML.includes('<path d="M2 14h6'));
console.log('Frontend render smoke test passed.');
// v9: real alerts, stable fictional audience, collectible plaques and animated recording.
state.version=9;
state.player.subs=500;
state.plaques=[{id:'first100',name:'Первая сотня',minimum:100,finish:'silver',earned:true},{id:'silver',name:'Серебряная кнопка',minimum:1000,finish:'silver',earned:false}];
state.notices=[{id:'n1',kind:'viral',title:'Ролик залетел!',body:'Тестовый ролик · 600 просмотров',at:state.now,read:false,post:'one'}];
state.player.posts[0].cover=4;
state.player.posts[0].comment_entries=[{id:'a',name:'Мята',text:'Отличный игровой момент!',color:2}];
vm.runInContext('tab="home";render()',context);
assert(document.getElementById('main').innerHTML.includes('wall-plaque'));
assert(document.getElementById('notifications').innerHTML.includes('новых: 1'));
assert(document.getElementById('main').innerHTML.includes('var(--cover-games-4'));
vm.runInContext('showNotices()',context);
assert(document.getElementById('modal-body').innerHTML.includes('Ролик залетел!'));
assert(document.getElementById('modal-body').innerHTML.includes('data-action="notices_read"'));
assert(document.getElementById('modal-body').innerHTML.includes('data-action="details" data-item="one"'));
vm.runInContext('showComments()',context);
assert(document.getElementById('modal-body').innerHTML.includes('Мята'));
assert(document.getElementById('modal-body').innerHTML.includes('вымышленные зрители'));
vm.runInContext('recording()',context);
assert(document.getElementById('modal-body').innerHTML.includes('studio-recording'));
assert(document.getElementById('modal-body').innerHTML.includes('studio-back-recording'));
assert(document.getElementById('modal-body').innerHTML.includes('REC'));
vm.runInContext('closeModal();tab="profile";render()',context);
assert(document.getElementById('main').innerHTML.includes('Серебряная кнопка'));
assert(document.getElementById('main').innerHTML.includes('plaque-tile earned'));
console.log('Version 9 render tests passed.');
state.version=10;
state.player.subs=150;state.player.series={games:{title:'Игровой марафон',genre:'games',episodes:2}};
state.player.posts[0].series_id='games';state.player.posts[0].episode=2;
state.series_catalog=[{id:'games',name:'Игровой марафон',genre:'games'}];
state.ideas=[{id:'classic',name:'Своя идея',desc:'Без бонуса'},{id:'challenge',name:'Челлендж',desc:'+4% коротким роликам'}];
state.styles=[{id:'natural',name:'Живой',desc:'Без бонуса'}];
state.decor_items=[{id:'hood_mint',slot:'hood',color:'#54c8ae',price:250,followers:0,name:'Мятная толстовка'},{id:'wall_wave',slot:'wall',color:'#59cecf',price:400,followers:0,name:'Постер «Волна»'}];
state.player.decor_owned=['hood_mint'];state.player.decor_equipped={hood:'hood_mint'};
state.season={id:123,genre:'games',ends:state.now+50000,league:'Бронзовая',points:10,day_count:5,place:1,goals:[{item:'123:0',target:8,reward:150,claimed:false},{item:'123:2',target:40,reward:450,exclusive:true,claimed:false}],pending:[],leaders:[{...state.ranking[0],views:10,points:10}]};
state.brand={...state.brand,status:'offered',packages:[{id:'quick',name:'Блиц',required_count:1,required_views:40,reward:250,hours:12}]};
vm.runInContext('closeModal();tab="home";render()',context);
assert(document.getElementById('main').innerHTML.includes('Сезон: Игры'));
vm.runInContext('tab="rank";rankMode="season";render()',context);
assert(document.getElementById('main').innerHTML.includes('data-action="season_claim"'));
assert(document.getElementById('main').innerHTML.includes('href="https://vk.com/id1"'));
assert(document.getElementById('main').innerHTML.includes('очков'));
vm.runInContext('tab="video";render()',context);
assert(document.getElementById('main').innerHTML.includes('выпуск 2'));
assert(document.getElementById('main').innerHTML.includes('data-series-id="games"'));
vm.runInContext('openCompose("games","games")',context);
assert(document.getElementById('modal-body').innerHTML.includes('data-series="games"'));
assert(document.getElementById('modal-body').innerHTML.includes('data-idea="challenge"'));
vm.runInContext('closeModal();tab="shop";shopMode="studio";render()',context);
assert(document.getElementById('main').innerHTML.includes('Мятная толстовка'));
assert(vm.runInContext('studioArt()',context).includes('fill="#54c8ae"'));
vm.runInContext('shopMode="brands";render()',context);
assert(document.getElementById('main').innerHTML.includes('data-package="quick"'));
vm.runInContext('tab="profile";render()',context);
assert(document.getElementById('main').innerHTML.includes('data-action="sound_toggle"'));
console.log('Version 10 render tests passed.');
state.version=11;
state.player.subs_peak=1000000;state.player.subs=999;
state.player.unsubs=3;
const v11=state.player.posts[0];
v11.audience_v11=true;v11.momentum='rising';v11.delivery_progress=57;v11.unsubs=4;v11.subs=2;
v11.comment_entries=[{id:'one:0',name:'Пиксель',text:'Снова в числе первых!',kind:'fan',color:1},{id:'one:1',name:'Сова',text:'Не хватило объяснений.',kind:'critique',color:3}];
vm.runInContext('closeModal();tab="video";render()',context);
let output11=document.getElementById('main').innerHTML;
assert(output11.includes('Охват ускорился'));
assert(output11.includes('−2 подп.'));
vm.runInContext('showDetails("one")',context);
assert(document.getElementById('modal-body').innerHTML.includes('Постоянный зритель'));
v11.delivery_progress=100;v11.momentum='finished';v11.quality='weak';v11.reputation_done=true;
vm.runInContext('showDetails("one")',context);
assert(document.getElementById('modal-body').innerHTML.includes('Отписались: 4'));
vm.runInContext('closeModal();tab="home";render()',context);
assert(document.getElementById('main').innerHTML.includes('Отписались за всё время: 3'));
assert.strictEqual(vm.runInContext('sceneCareer()',context),5);
const highScene=vm.runInContext('studioArt()',context);
assert(highScene.includes('fill="#b8e4ff"'));
assert(highScene.includes('fill="#54c8ae"')); // bought apparel is retained
state.player.subs_peak=state.player.subs=0;
assert.strictEqual(vm.runInContext('sceneCareer()',context),0);
const lowScene=vm.runInContext('studioArt()',context);
assert.notStrictEqual(highScene,lowScene);
if(process.env.STUDIO_QA_DIR){
  for(const subs of [0,100,1000,10000,100000,1000000]){
    state.player.subs_peak=state.player.subs=subs;
    state.player.gear=0;state.player.studio_theme='midnight';state.player.decor_equipped={};
    fs.writeFileSync(process.env.STUDIO_QA_DIR+'/career-'+subs+'.svg',vm.runInContext('studioArt()',context));
  }
}
console.log('Version 11 render tests passed.');
state.version=12;state.cover_count=5;
state.genres[0].titles=['Первый вариант','Второй вариант','Третий вариант','Четвёртый вариант'];
state.player.posts[0].title='Первый вариант';state.player.posts[0].cover=0;
vm.runInContext('closeModal();openCompose("games")',context);
let compose12=document.getElementById('modal-body').innerHTML;
assert(compose12.includes('Название и обложка'));
assert(compose12.includes('Второй вариант'));
assert.strictEqual(vm.runInContext('videoCover',context),1);
assert(!compose12.includes('id="video-title-input"'));
vm.runInContext('packagingOpen=true;drawModal()',context);
compose12=document.getElementById('modal-body').innerHTML;
assert(compose12.includes('id="video-title-input"'));
assert.strictEqual((compose12.match(/data-video-cover=/g)||[]).length,5);
assert(compose12.includes('data-title-preset="2"'));
vm.runInContext('videoTitle="Мой <особый> ролик";videoCover=4;drawModal()',context);
compose12=document.getElementById('modal-body').innerHTML;
assert(compose12.includes('Мой &lt;особый&gt; ролик'));
assert(compose12.includes('data-video-cover="4" class="selected"'));
assert(vm.runInContext('validPackaging()',context));
vm.runInContext('videoTitle="x";drawModal()',context);
assert(!vm.runInContext('validPackaging()',context));
assert(document.getElementById('modal-body').innerHTML.includes('data-action="publish" disabled'));
const video12=state.player.posts[0];
video12.analytics={retention:68,minimum_views:15,sources:{recommendations:100,search:20,followers:80,promotion:0}};
video12.quality='good';video12.reputation_done=true;video12.delivery_progress=100;video12.momentum='finished';
vm.runInContext('closeModal();showDetails("one")',context);
const details12=document.getElementById('modal-body').innerHTML;
assert(details12.includes('Удержание аудитории'));
assert(details12.includes('68%'));
assert(details12.includes('Источники просмотров'));
assert(details12.includes('Рекомендации')&&details12.includes('Поиск')&&details12.includes('Подписчики')&&details12.includes('Продвижение'));
vm.runInContext('closeModal();tab="home";render()',context);
assert(document.getElementById('main').innerHTML.includes('studio-mood-good'));
assert(document.getElementById('main').innerHTML.includes('Удачный ролик'));
assert(vm.runInContext('studioArt("recording")',context).includes('studio-mood-normal'));
video12.quality='weak';video12.analytics.retention=null;
vm.runInContext('showDetails("one")',context);
assert(document.getElementById('modal-body').innerHTML.includes('Появится от 15 просмотров'));
vm.runInContext('closeModal();tab="home";render()',context);
assert(document.getElementById('main').innerHTML.includes('studio-mood-weak'));
const v12Weak=vm.runInContext('studioArt()',context);
video12.quality='viral';
const v12Viral=vm.runInContext('studioArt()',context);
assert(v12Viral.includes('class="mood-sparks"'));
assert.notStrictEqual(v12Weak,v12Viral);
if(process.env.STUDIO_QA_DIR){
  for(const q of ['normal','weak','good','viral']){
    video12.quality=q;state.player.subs_peak=state.player.subs=1000;state.player.gear=3;state.player.studio_theme='midnight';state.player.decor_equipped={};
    fs.writeFileSync(process.env.STUDIO_QA_DIR+'/mood-'+q+'.svg',vm.runInContext('studioArt()',context));
  }
}
console.log('Version 12 render tests passed.');
state.version=13;state.admin=false;state.player.vip=true;
state.donation={mode:'off',debt:0,catalog:[
 {id:'vip_forever',name:'VIP навсегда',desc:'Толстовка',price:99,vip:true,cash:0,color:'#9b78e9',owned:false,decor:['vip_hood']},
 {id:'cash_5000',name:'5 000 ₽',desc:'Игровые рубли',price:29,vip:false,cash:5000,color:'#60c5a5',owned:false,decor:[]}
],orders:[]};
vm.runInContext('tab="shop";shopMode="donate";render()',context);
let donationHtml=document.getElementById('main').innerHTML;
assert(donationHtml.includes('Оплата пока выключена'));
assert(donationHtml.includes('data-item="vip_forever" disabled'));
state.donation.mode='live';
vm.runInContext('render()',context);
donationHtml=document.getElementById('main').innerHTML;
assert(donationHtml.includes('99 голосов'));
assert(!donationHtml.includes('data-item="vip_forever" disabled'));
state.donation.catalog[0].owned=true;
vm.runInContext('render()',context);
assert(document.getElementById('main').innerHTML.includes('Куплено'));
vm.runInContext('tab="profile";render()',context);
assert(!document.getElementById('main').innerHTML.includes('data-action="admin_open"'));
assert(document.getElementById('main').innerHTML.includes('class="vip-mark"'));
state.admin=true;
vm.runInContext('render();showAdmin()',context);
assert(document.getElementById('main').innerHTML.includes('data-action="admin_open"'));
assert(document.getElementById('modal-body').innerHTML.includes('type="password"'));
vm.runInContext(`adminData={mode:"test",query:"",page:0,total:1,players:1,blocked:0,orders:0,votes:0,audit:[],purchases:[],users:[{id:"vk:100",name:"<svg>",profile:{first_name:"Иван",last_name:"Иванов"},subs:5,cash:500,energy:100,videos:0,banned:false}]};adminSelected="vk:100";drawAdmin()`,context);
assert(document.getElementById('modal-body').innerHTML.includes('Управление игроком'));
assert(document.getElementById('modal-body').innerHTML.includes('&lt;svg&gt;'));
assert(document.getElementById('modal-body').innerHTML.includes('data-action="admin_ban"'));
vm.runInContext('adminKey="test";closeModal()',context);
assert.strictEqual(vm.runInContext('adminKey',context),'');
console.log('Version 13 donation and admin render tests passed.');
state.version=14;state.admin=true;
state.campaigns={enabled:true,news:[{id:1,title:'Новая <версия>',body:'Объявление & подарок',expires:state.now+3600}],gifts:[{id:2,title:'Подарок',body:'От команды',cash:500,energy:10,expires:state.now+3600}],history:[]};
vm.runInContext('tab="home";render()',context);
assert(document.getElementById('main').innerHTML.includes('campaign-banner'));
assert(document.getElementById('main').innerHTML.includes('Новая &lt;версия&gt;'));
vm.runInContext('showCampaigns()',context);
let campaignHTML=document.getElementById('modal-body').innerHTML;
assert(campaignHTML.includes('id="promo-code"'));
assert(campaignHTML.includes('data-action="gift_claim" data-item="2"'));
assert(campaignHTML.includes('Объявление &amp; подарок'));
assert(campaignHTML.includes('500'));
state.campaigns.gifts=[];state.campaigns.history=[{kind:'gift',title:'Подарок',cash:500,energy:10,debt_paid:200,created:state.now}];
vm.runInContext('showCampaigns()',context);
campaignHTML=document.getElementById('modal-body').innerHTML;
assert(!campaignHTML.includes('data-action="gift_claim"'));
assert(campaignHTML.includes('Полученные награды'));
assert(campaignHTML.includes('погашено'));
vm.runInContext('closeModal();tab="profile";render();showAdmin()',context);
assert(document.getElementById('main').innerHTML.includes('Промокоды и подарки'));
vm.runInContext(`adminData={mode:"test",query:"",page:0,total:0,players:0,blocked:0,orders:0,votes:0,audit:[],purchases:[],users:[],campaigns:[{id:1,kind:"promo",code:"START2026",title:"<script>",body:"",available:true,active:true,cash:400,energy:10,scaled:true,claims:1,max_claims:10,expires:1800000000}]};adminSection="campaigns";drawAdmin()`,context);
campaignHTML=document.getElementById('modal-body').innerHTML;
assert(campaignHTML.includes('Создать акцию'));
assert(campaignHTML.includes('id="camp-code"'));
assert(campaignHTML.includes('START2026'));
assert(campaignHTML.includes('&lt;script&gt;'));
assert(campaignHTML.includes('data-action="admin_campaign_stop_preview"'));
vm.runInContext('adminKind="gift";drawAdmin()',context);
assert(document.getElementById('modal-body').innerHTML.includes('id="camp-audience"'));
assert(!document.getElementById('modal-body').innerHTML.includes('id="camp-code"'));
assert(/id="camp-max_claims"[^>]+value="0"/.test(document.getElementById('modal-body').innerHTML));
vm.runInContext('adminKind="news";drawAdmin()',context);
assert(!document.getElementById('modal-body').innerHTML.includes('id="camp-cash"'));
vm.runInContext('closeModal()',context);
state.campaigns={enabled:false,news:[],gifts:[],history:[]};state.admin=false;
vm.runInContext('tab="profile";render()',context);
assert(!document.getElementById('main').innerHTML.includes('data-action="campaigns_open"'));
console.log('Version 14 promotions, gifts and news render tests passed.');
(async()=>{
 state.version=15;state.admin=true;state.admin_auth='vk';
 let requests=[];
 context.fetch=async (url,options)=>{
   requests.push(JSON.parse(options.body));
   return {ok:true,json:async()=>({mode:'test',query:'',page:0,total:0,players:0,blocked:0,orders:0,votes:0,audit:[],purchases:[],users:[],campaigns:[]})};
 };
 await vm.runInContext('showAdmin()',context);
 assert(document.getElementById('modal-body').innerHTML.includes('Игроки и донат'));
 assert(!document.getElementById('modal-body').innerHTML.includes('id="admin-key"'));
 assert.strictEqual(requests[0].action,'admin_dashboard');
 assert(!('admin_key' in requests[0]));
 vm.runInContext('closeModal()',context);
 await vm.runInContext('showAdmin()',context);
 assert.strictEqual(requests.length,2);
 vm.runInContext('closeModal()',context);
 state.admin=false;state.admin_auth=null;
 await vm.runInContext('showAdmin()',context);
 assert.strictEqual(requests.length,2);
 console.log('Version 15 keyless VK admin render and request tests passed.');
 state.version=16;state.support={enabled:true,contact:'',privacy:'',rules:'',tickets:[{id:1,category:'technical',body:'<script> & текст',target:'',status:'answered',reply:'Ответ <b>',created:state.now}]};
 vm.runInContext('tab="profile";render();showSupport()',context);
 assert(document.getElementById('main').innerHTML.includes('Помощь и данные'));
 assert(document.getElementById('modal-body').innerHTML.includes('&lt;script&gt; &amp; текст'));
 assert(document.getElementById('modal-body').innerHTML.includes('Ответ &lt;b&gt;'));
 vm.runInContext('closeModal();tab="shop";shopMode="donate";render()',context);
 assert(document.getElementById('main').innerHTML.includes('Вопрос по покупке?'));
 context.fetch=async()=>{throw new Error('offline')};
 assert.strictEqual(await vm.runInContext('api("state")',context),false);
 assert(document.getElementById('connection-text').textContent.includes('Связь потеряна'));
 context.fetch=async()=>({ok:true,json:async()=>state});
 assert.strictEqual(await vm.runInContext('api("state")',context),true);
 assert.strictEqual(document.getElementById('connection-text').textContent,'');
 context.fetch=async()=>({ok:false,status:403,json:async()=>({blocked:true,support:state.support,error:'Аккаунт заблокирован.'})});
 assert.strictEqual(await vm.runInContext('api("state")',context),false);
 assert(document.getElementById('main').innerHTML.includes('Написать в поддержку'));
 vm.runInContext('showSupport()',context);
 assert(document.getElementById('modal-body').innerHTML.includes('Ответ &lt;b&gt;'));
 context.fetch=async()=>({ok:true,json:async()=>state});
 vm.runInContext('closeModal()',context);await vm.runInContext('api("state")',context);
 assert.strictEqual(vm.runInContext('blockedSupport',context),null);
 console.log('Version 16 support, offline recovery and appeal render tests passed.');
 vm.runInContext('tab="profile";render()',context);
 const profileDocs=document.getElementById('main').innerHTML;
 assert(profileDocs.includes('data-action="legal_open" data-item="rules"'));
 assert(profileDocs.includes('data-action="legal_open" data-item="privacy"'));
 vm.runInContext('tab="shop";shopMode="donate";render()',context);
 assert(document.getElementById('main').innerHTML.includes('Политика конфиденциальности'));
 vm.runInContext('showSupport()',context);
 assert(document.getElementById('modal-body').innerHTML.includes('Правила игры'));
 let legalRequests=[];
 context.fetch=async (url,opts)=>{
   legalRequests.push({url,opts});
   return {ok:true,json:async()=>({kind:'privacy',status:'Проект редакции',sections:[{title:'Оператор',paragraphs:['Текст <script> & условия']}]})};
 };
 await vm.runInContext('showLegal("privacy")',context);
 assert.strictEqual(legalRequests[0].url,'/api/blogger?legal=privacy&format=json');
 assert.strictEqual(legalRequests[0].opts.credentials,'omit');
 assert(!legalRequests[0].opts.body);
 assert(document.getElementById('modal-body').innerHTML.includes('Текст &lt;script&gt; &amp; условия'));
 assert(document.getElementById('modal-body').innerHTML.includes('Официальное сообщество'));
 assert(document.getElementById('modal-body').innerHTML.includes('data-item="rules"'));
 context.fetch=async()=>{throw new Error('offline')};
 await vm.runInContext('showLegal("rules")',context);
 assert(document.getElementById('modal-body').innerHTML.includes('Не удалось загрузить документ'));
 assert(document.getElementById('modal-body').innerHTML.includes('href="/api/blogger?legal=rules"'));
 vm.runInContext('closeModal()',context);
 assert.strictEqual(vm.runInContext('modalMode',context),'');
 console.log('Legal document render, anonymous GET and retry tests passed.');

 state.version=17;
 state.campaigns.enabled=true;
 state.winter={active:true,shop_open:true,start:1797800400,end:1799614800,snow:75,score:105,place:1,calendar:['claimed','today',...Array(19).fill('future')],pubs:3,gift_claimed:false,task_claimed:false,gift_cash:120,items:[{id:'tree',name:'Ледяная ёлка',desc:'Елка в студии',icon:'🎄',price:65,owned:false,equipped:false},{id:'frost',name:'Морозное окно',desc:'Узоры',icon:'❄️',price:120,owned:true,equipped:true}],ranking:[{place:1,name:'<script> & игрок',score:105,mine:true}],achievements:[{name:'Первый снег',score:50,earned:true}],titles:{games:['Зимняя история']},promo_code:'NEWYEAR2027'};
 state.ideas.push({id:'winter',name:'Зимний выпуск',desc:'+8 снежинок'});
 vm.runInContext('tab="home";render();showWinter()',context);
 const winterHTML=document.getElementById('modal-body').innerHTML;
 assert(winterHTML.includes('Зимний хайп'));
 assert(winterHTML.includes('&lt;script&gt; &amp; игрок'));
 assert(winterHTML.includes('data-action="winter_buy"'));
 assert(winterHTML.includes('NEWYEAR2027'));
 assert(document.getElementById('main').innerHTML.includes('data-action="winter_open"'));
 assert(bodyClasses.has('winter-season'));
 assert(document.getElementById('main').innerHTML.includes('НОВЫЙ ГОД 2027'));
 assert(document.getElementById('main').innerHTML.includes('winter-banner-art'));
 assert(document.getElementById('winter-ambient').innerHTML.includes('winter-flake'));
 assert(document.getElementById('winter-header-decoration').innerHTML.includes('holiday-garland'));
 assert(winterHTML.includes('winter-art-event-sky'));
 assert(vm.runInContext('winterHat()',context).includes('#e65c79'));
 assert(vm.runInContext('winterStudioGifts()',context).includes('#de91ad'));
 vm.runInContext('tab="rank";render()',context);
 assert(bodyClasses.has('winter-season'));
 assert(document.getElementById('main').innerHTML.includes('data-rank-mode="subs"'));

 vm.runInContext('openCompose("games");idea="winter";resetPackaging();drawModal()',context);
 assert.strictEqual(vm.runInContext('videoTitle',context),'Зимняя история');
 state.winter.active=false;state.winter.shop_open=false;state.winter.result={place:1,reward:1500,claimed:false};
 vm.runInContext('drawModal();showWinter()',context);
 assert.strictEqual(vm.runInContext('idea',context),'classic');
 assert(document.getElementById('modal-body').innerHTML.includes('winter_rank_claim'));
 assert(vm.runInContext('winterWindow()',context).includes('M30 25v29'));
 vm.runInContext('closeModal();tab="home";render()',context);
 assert(!bodyClasses.has('winter-season'));
 assert(!document.getElementById('winter-ambient').innerHTML);
 assert(!document.getElementById('main').innerHTML.includes('НОВЫЙ ГОД 2027'));
 assert.strictEqual(vm.runInContext('winterHat()',context),'');

 vm.runInContext('closeModal()',context);
 console.log('Version 17 winter event render tests passed.');
 state.version=18;state.admin=true;state.admin_auth='vk';
 const resetDashboard={mode:'test',query:'one',page:0,total:1,players:25,blocked:0,orders:0,votes:0,audit:[],purchases:[],campaigns:[],reset_available:true,users:[{id:'vk:100',name:'Канал',profile:{first_name:'Иван',last_name:'Иванов'},subs:10,cash:600,energy:12,videos:3,banned:false}]};
 requests=[];
 context.fetch=async (url,options)=>{
   const req=JSON.parse(options.body);requests.push(req);
   return {ok:true,json:async()=>req.action==='state'?state:resetDashboard};
 };
 await vm.runInContext('showAdmin()',context);
 assert(document.getElementById('modal-body').innerHTML.includes('Обнулить всех игроков'));
 assert(!document.getElementById('modal-body').innerHTML.includes('Обнулить игрока'));
 await vm.runInContext('adminClick("admin_select",{dataset:{item:"vk:100"}})',context);
 assert(document.getElementById('modal-body').innerHTML.includes('Обнулить игрока'));
 document.getElementById('admin-reset-reason-one').value='Проверка';
 await vm.runInContext('adminClick("admin_reset_prepare",{dataset:{item:"one"}})',context);
 assert(document.getElementById('modal-body').innerHTML.includes('СБРОСИТЬ vk:100'));
 assert.strictEqual(requests.length,1);
 document.getElementById('admin-reset-confirmation').value='нет';
 await vm.runInContext('adminClick("admin_reset_commit",{})',context);
 assert.strictEqual(requests.length,1);
 await vm.runInContext('adminClick("admin_cancel",{})',context);
 document.getElementById('admin-reset-reason-all').value='Проверка';
 await vm.runInContext('adminClick("admin_reset_prepare",{dataset:{item:"all"}})',context);
 assert(document.getElementById('modal-body').innerHTML.includes('СБРОСИТЬ ВСЕХ'));
 assert.strictEqual(requests.length,1);
 document.getElementById('admin-reset-confirmation').value='СБРОСИТЬ ВСЕХ';
 await vm.runInContext('adminClick("admin_reset_commit",{})',context);
 assert.strictEqual(requests[1].action,'admin_reset');assert.strictEqual(requests[1].scope,'all');
 assert.strictEqual(requests[1].expected_count,25);assert.strictEqual(requests[1].target,'');
 assert.strictEqual(requests[1].confirmation,'СБРОСИТЬ ВСЕХ');
 vm.runInContext('closeModal()',context);
 console.log('Version 18 full reset confirmation and request tests passed.');

 state.version=20;state.admin=false;state.winter.active=true;
 const setItems=[
 ['creator','hood','Толстовка «Creator»','#1b8c93'],['creator','chair','Кресло «Creator»','#367d85'],
 ['creator','light','Бирюзовый неон','#79f0db'],['creator','wall','Постер «Хайп»','#63dfd0'],
 ['winter','hood','Толстовка «Снежинка»','#729dce'],['winter','chair','Кресло «Мороз»','#7198b9'],
 ['winter','light','Полярное сияние','#c5eaff'],['winter','wall','Постер «Снежная ночь»','#bed7f7']
 ].map(([collection,slot,name,color])=>({id:collection+'_'+slot,slot,name,color,price:null,followers:0}));
 state.decor_items.push(...setItems);
 state.donation.catalog.push(
 {id:'cash_20000',name:'20 000 ₽',price:89,cash:20000,decor:[]},
 {id:'cash_30000',name:'30 000 ₽',price:119,cash:30000,bonus_cash:5000,decor:[]},
 {id:'cash_50000',name:'50 000 ₽',price:179,cash:50000,bonus_cash:10000,decor:[]},
 {id:'creator_studio',name:'Creator Studio',price:99,cash:0,collection:'creator',decor:setItems.slice(0,4).map(x=>x.id)},
 {id:'winter_studio',name:'Зимняя сказка',price:79,cash:0,collection:'winter',decor:setItems.slice(4).map(x=>x.id)}
 );
 state.donation.mode='off';
 const beforeDecor=JSON.stringify([state.player.decor_owned,state.player.decor_equipped]);
 vm.runInContext('tab="shop";shopMode="donate";render()',context);
 const shop19=document.getElementById('main').innerHTML;
 assert(shop19.includes('Зимняя коллекция')&&shop19.includes('Creator Studio')&&shop19.includes('Зимняя сказка'));
 for(const item of state.donation.catalog)assert(shop19.includes('data-item="'+item.id+'" disabled'));
 assert(shop19.includes('119 голосов')&&shop19.includes('179 голосов')&&shop19.includes('99 голосов')&&shop19.includes('79 голосов')&&shop19.includes('89 голосов')&&shop19.includes('29 голосов'));
 assert(shop19.includes('donate-bonus">+'+vm.runInContext('money(5000)',context)));
 assert(shop19.includes('donate-bonus">+'+vm.runInContext('money(10000)',context)));
 for(const item of setItems)assert(shop19.includes(item.name));
 for(const mode of ['donate-winter','donate-creator'])assert(shop19.includes('id="studio-back-'+mode+'"'));
 assert.strictEqual(JSON.stringify([state.player.decor_owned,state.player.decor_equipped]),beforeDecor);
 state.donation.mode='live';
 vm.runInContext('render()',context);
 assert(!document.getElementById('main').innerHTML.includes('data-item="winter_studio" disabled'));
 state.donation.catalog.find(i=>i.id==='winter_studio').owned=true;
 state.donation.mode='test';
 vm.runInContext('render()',context);
 const owned19=document.getElementById('main').innerHTML;
 assert(owned19.includes('data-item="winter_studio" disabled'));
 assert(owned19.includes('Открыть оформление →'));
 assert(owned19.includes('Тестовый режим · игровой баланс не изменяется'));
 console.log('Version 19 donation cards, bonuses, collection previews and purchase states passed.');
 // V21: profile appearance and both season-pass tracks, using synthetic players.
 state.version=21;state.donation.mode='live';
 state.profile_items=[
 {id:'frame_fire',slot:'frame',name:'Огонь',desc:'Анимация',price:49,owned:true},
 {id:'frame_neon',slot:'frame',name:'Неон',desc:'Анимация',price:69,owned:false},
 {id:'nick_teal',slot:'nick',name:'Бирюзовый',desc:'Стиль',price:29,owned:true},
 {id:'frame_aurora',slot:'frame',name:'Полярная звезда',desc:'Награда',price:null,owned:false}
 ];
 state.player.appearance={frame:'frame_fire',nick:'nick_teal'};
 state.donation.catalog.push(
 {id:'frame_fire',name:'Огонь',price:49,profile_slot:'frame',owned:true,cash:0,decor:[]},
 {id:'frame_neon',name:'Неон',price:69,profile_slot:'frame',owned:false,cash:0,decor:[]},
 {id:'nick_teal',name:'Бирюзовый',price:29,profile_slot:'nick',owned:true,cash:0,decor:[]},
 {id:'pass_winter_2027',name:'Зимний пропуск',price:149,season_pass:true,owned:false,cash:0,decor:[],available:true});
 state.season_pass={xp:60,level:2,max_level:30,step:30,active:true,claim_open:true,end:1799614800,claim_end:1800219600,premium:false,sku:'pass_winter_2027',price:149,available:2,
 rows:Array.from({length:30},(_,i)=>({level:i+1,free:{cash:110+i*10,claimed:false,unlocked:i<2,claimable:i<2},premium:i===29?{profile:'frame_aurora',name:'Полярная звезда',claimed:false,unlocked:false,claimable:false}:{cash:220+i*20,claimed:false,unlocked:false,claimable:false}}))};
 state.ranking[0].appearance={...state.player.appearance};
 vm.runInContext('closeModal();tab="home";render()',context);
 const main21=document.getElementById('main').innerHTML;
 assert(main21.includes('pf-frame_fire')&&main21.includes('pf-nick_teal')&&main21.includes('data-action="pass_open"'));
 vm.runInContext('tab="profile";render();showAppearance()',context);
 assert(document.getElementById('main').innerHTML.includes('data-action="appearance_open"'));
 const profile21=document.getElementById('modal-body').innerHTML;
 assert(profile21.includes('data-action="appearance_reset"')&&profile21.includes('Установлено')&&profile21.includes('69 голосов')&&profile21.includes('В пропуске'));
 vm.runInContext('closeModal();tab="rank";rankMode="subs";render()',context);
 let rank21=document.getElementById('main').innerHTML;
 assert(rank21.includes('pf-frame_fire')&&rank21.includes('pf-nick_teal')&&rank21.includes('Иван Иванов'));
 const unsafeRank=vm.runInContext('rankCard({id:"demo:100",name:"<script>",place:4,subs:0,appearance:{frame:"invalid-style",nick:"invalid-style"}})',context);
 assert(!unsafeRank.includes('invalid-style')&&!unsafeRank.includes('<script>')&&unsafeRank.includes('&lt;script&gt;'));
 vm.runInContext('showPass()',context);
 const pass21=document.getElementById('modal-body').innerHTML;
 assert.strictEqual((pass21.match(/class="pass-track(?: pass-final)?"/g)||[]).length,30);
 assert(pass21.includes('Полярная звезда')&&pass21.includes('149 голосов')&&pass21.includes('Забрать награды · 2'));
 state.season_pass.active=false;state.season_pass.claim_open=false;state.season_pass.available=0;state.season_pass.premium=true;
 vm.runInContext('showPass(true,true)',context);
 assert(document.getElementById('modal-body').innerHTML.includes('data-action="pass_claim" disabled'));
 assert(document.getElementById('modal-body').innerHTML.includes('Premium активен'));
 state.season_pass.active=true;state.season_pass.claim_open=true;state.season_pass.premium=false;
 vm.runInContext('closeModal();tab="shop";shopMode="donate";render()',context);
 const store21=document.getElementById('main').innerHTML;
 assert(store21.includes('Рамки аватара')&&store21.includes('Стиль никнейма')&&store21.includes('data-item="frame_neon"')&&store21.includes('149 голосов'));
 assert(!store21.includes('data-item="pass_winter_2027"'));
 console.log('Version 21 appearance, seasonal pass and purchase render tests passed.');
 vm.runInContext('closeModal();resetAdmin()',context);
 state.admin=true;state.admin_auth='vk';
 resetDashboard.donation_catalog=[
  {id:'vip_forever',name:'VIP навсегда',cash:0,available:true},
  {id:'cash_5000',name:'5 000 ₽',cash:5000,available:true},
  {id:'frame_fire',name:'Пламя',cash:0,profile_slot:'frame',available:true},
  {id:'nick_rainbow',name:'Радуга',cash:0,profile_slot:'nick',available:true},
  {id:'pass_winter_2027',name:'Зимний пропуск',cash:0,season_pass:true,available:true}
 ];
 resetDashboard.users[0].donation_owned=['vip_forever'];
 requests=[];
 context.fetch=async (url,options)=>{
   const req=JSON.parse(options.body);requests.push(req);
   return {ok:true,json:async()=>req.action==='state'?state:resetDashboard};
 };
 await vm.runInContext('showAdmin()',context);
 await vm.runInContext('adminClick("admin_select",{dataset:{item:"vk:100"}})',context);
 let grantPanel=document.getElementById('modal-body').innerHTML;
 assert(grantPanel.includes('Выдать донат')&&grantPanel.includes('value="vip_forever" disabled')&&grantPanel.includes('value="all_catalog"')&&grantPanel.includes('value="pass_winter_2027"'));
 document.getElementById('admin-donate-sku').value='all_catalog';
 document.getElementById('admin-donate-reason').value='Тест выдачи';
 await vm.runInContext('adminClick("admin_donate_prepare",{})',context);
 assert.strictEqual(requests.length,1);
 grantPanel=document.getElementById('modal-body').innerHTML;
 assert(grantPanel.includes('Подтвердить операцию?')&&grantPanel.includes('без оплаты')&&grantPanel.includes('5')&&grantPanel.includes('Зимний пропуск'));
 assert(!grantPanel.includes('VIP навсегда'));
 await vm.runInContext('adminClick("admin_confirm",{})',context);
 assert.strictEqual(requests[1].action,'admin_donation_grant');
 assert.strictEqual(requests[1].target,'vk:100');assert.strictEqual(requests[1].sku,'all_catalog');
 assert.strictEqual(requests[1].reason,'Тест выдачи');
 assert.strictEqual(requests[1].request_id.length,36);
 console.log('Version 22 admin donation grant confirmation and request tests passed.');
 state.version=23;state.winter.active=true;state.winter.shop_open=true;
 vm.runInContext('closeModal();tab="home";render()',context);
 const home23=document.getElementById('main').innerHTML;
 assert(home23.indexOf('studio-main')>=0&&home23.indexOf('studio-main')<home23.indexOf('winter-banner-art'));
 assert(home23.includes('record-action')&&home23.includes('winter-art-entry-sky'));
 const banner23=vm.runInContext('winterBannerArt("event")',context);
 assert(banner23.includes('winter-art-event-sky')&&!banner23.includes('winter-art-entry-sky'));
 for(let i=0;i<state.gear.length;i++){
   state.player.gear=i;
   const scene=vm.runInContext('studioArt()',context);
   for(const id of ['studio-skin-idle','studio-hair-idle','studio-chair-idle','studio-desk-idle','studio-moonlight-idle']) assert(scene.includes(id));
   assert(scene.includes('studio-city'));
 }
 if(process.env.STUDIO_QA_DIR){
  for(const [subs,gear] of [[0,2],[1000000,11]]){
   state.player.subs_peak=state.player.subs=subs;
   state.player.gear=gear;state.player.studio_theme='midnight';state.player.decor_equipped={};
   state.player.last_result=null;
   fs.writeFileSync(process.env.STUDIO_QA_DIR+'/winter-studio-'+gear+'.svg',vm.runInContext('studioArt()',context));
  }
  fs.writeFileSync(process.env.STUDIO_QA_DIR+'/winter-banner.svg',banner23);
 }
 console.log('Version 23 visual layers, home ordering, winter art and equipment render tests passed.');







})().catch(err=>{console.error(err);process.exitCode=1});
