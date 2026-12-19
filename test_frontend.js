/* Lightweight DOM-free render smoke test; run with node test_frontend.js. */
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const code = fs.readFileSync('index.html','utf8').match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const state = {
  player:{name:'Мой канал',cash:500,subs:15,views:200,likes:15,comments:1,revenue:32,count:1,energy:90,energy_at:1800000000,gear:0,posts:[{id:'one',genre:'games',format:'short',title:'Тестовый ролик',at:1800000000,duration:180,views:200,subs:15,likes:15,comments:1,revenue:32,can_promote:true}],daily_count:1,daily_claimed:false,login_day:-1,login_streak:0,milestones:[],ads:[],boost:0},
  genres:[{id:'games',name:'Игры',color:'#8954ed',icon:'🎮'}],formats:[{id:'short',name:'Короткий ролик',energy:10,duration:180}],gear:[{id:'phone',name:'Смартфон',factor:1,price:0,desc:'Старт'}],trends:['games'],milestones:[[10,100],[100,400]],stages:[[0,'Новичок'],[1000,'Микроблогер']],promotion:{short:100},ranking:[{id:'vk:1',name:'Мой канал',mine:true,place:1,subs:15}],ads:[],incoming:[],comments:['Класс!'],energy_period:20,now:1800000010,place:1,version:2
};
const els = new Map();
function makeEl(){return {innerHTML:'',textContent:'',className:'',style:{},classList:{add(){},remove(){},toggle(){}},addEventListener(){},querySelector(){return {focus(){}}},focus(){}}}
const document={getElementById(id){if(!els.has(id))els.set(id,makeEl());return els.get(id)},querySelector:makeEl,querySelectorAll:()=>[],addEventListener(){},activeElement:null};
const context=vm.createContext({document,location:{search:''},window:{},URLSearchParams,crypto:require('crypto').webcrypto,localStorage:{getItem(){return 'demo-token'},setItem(){}},AbortController,fetch:()=>new Promise(()=>{}),setTimeout:()=>0,clearTimeout(){},setInterval(){},console});
vm.runInContext(code,context);
context.fixture=state;
vm.runInContext('data=fixture;busy=false;render()',context);
assert(document.getElementById('main').innerHTML.includes('Ежедневный подарок'));
assert(document.getElementById('main').innerHTML.includes('var(--cover-games'));
for(const name of ['video','shop','rank','profile'])vm.runInContext('tab='+JSON.stringify(name)+';render()',context);
vm.runInContext('openCompose("games")',context);
assert(document.getElementById('modal-body').innerHTML.includes('3 мин'));
assert(document.getElementById('modal-body').innerHTML.includes('cover-icon'));
vm.runInContext('recording();recordStep("Монтаж",50);showResult(data.player.posts[0])',context);
assert(document.getElementById('modal-body').innerHTML.includes('Видео опубликовано!'));
vm.runInContext('showDetails("one")',context);
assert(document.getElementById('modal-body').innerHTML.includes('Продвинуть видео'));
assert(!fs.readFileSync('index.html','utf8').includes('data:image/webp'));
console.log('Frontend render smoke test passed.');
