/* Lightweight DOM-free render smoke test; run with node test_frontend.js. */
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const code = fs.readFileSync('index.html','utf8').match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const state = {
  player:{name:'Мой канал',cash:500,subs:15,views:200,likes:15,comments:1,revenue:32,events_done:1,studio_boost:2,count:1,energy:90,energy_at:1800000000,gear:0,posts:[{id:'one',genre:'games',format:'short',title:'Тестовый ролик',at:1800000000,duration:2700,views:200,subs:15,likes:15,comments:1,revenue:32,can_promote:true,cover:2,comment_preview:["Отличный игровой момент!"]}],daily_count:1,daily_claimed:false,login_day:-1,login_streak:0,milestones:[],ads:[],boost:0},
  genres:[{id:'games',name:'Игры',color:'#8954ed',icon:'🎮'}],formats:[{id:'short',name:'Короткий ролик',energy:10,duration:2700}],gear:[{id:'phone',name:'Смартфон',factor:1,price:0,desc:'Старт'}],trends:['games'],milestones:[[10,100],[100,400]],stages:[[0,'Новичок'],[1000,'Микроблогер']],promotion:{short:100},ranking:[{id:'vk:1',name:'Мой канал',mine:true,place:1,subs:15}],ads:[],incoming:[],comments:['Класс!'],energy_period:60,now:1800000010,place:1,version:5,event:{id:"event-a",genre:"games",title:"Творческий челлендж",desc:"Игровое событие",options:[{id:"entry",title:"Участвовать",energy:10,cash:120,boost:1}]}
};
const els = new Map();
function makeEl(){return {innerHTML:'',textContent:'',className:'',style:{},classList:{add(){},remove(){},toggle(){}},addEventListener(){},querySelector(){return {focus(){}}},focus(){}}}
const document={getElementById(id){if(!els.has(id))els.set(id,makeEl());return els.get(id)},querySelector:makeEl,querySelectorAll:()=>[],addEventListener(){},activeElement:null};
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
assert(document.getElementById('main').innerHTML.includes('Твоя позиция за неделю'));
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
assert(!fs.readFileSync('index.html','utf8').includes('data:image/webp'));
console.log('Frontend render smoke test passed.');
