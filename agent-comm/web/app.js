'use strict';
const $=id=>document.getElementById(id), body=$('body'),log=$('log'),picker=$('picker'),dialog=$('dialog');
const paths={
search:'M21 21l-5-5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
chat:'M5 18l-2 3v-9a9 9 0 1 1 9 9c-3 0-5-1-7-3Z',
at:'M16 8v7c0 4 6 1 6-3a10 10 0 1 0-5 8.66M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
clip:'M21 11l-9 9a6 6 0 0 1-8.5-8.5l9-9a4 4 0 0 1 5.7 5.7l-9 9a2 2 0 0 1-2.8-2.8L15 6',
user:'M17 7a5 5 0 1 1-10 0 5 5 0 1 1 10 0M3 21v-1a9 6 0 0 1 18 0v1Z',
gear:'M9 3l.7-2h4.6l.7 2 2.4 1.4 2.2-.3 2.3 4-1.5 1.7v4.4l1.5 1.7-2.3 4-2.2-.3L15 21l-.7 2H9.7L9 21l-2.4-1.4-2.2.3-2.3-4 1.5-1.7V9.8L2.1 8.1l2.3-4 2.2.3Z M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
clock:'M12 6v6l4 2M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0',
filter:'M2 4h20l-8 9v6l-4 2v-8Z',menu:'M3 5h18M3 12h18M3 19h18',
download:'M12 2v14m-6-6 6 6 6-6M3 16v5h18v-5',send:'M22 2 15 22l-5-8-8-5Z M10 14 22 2',reply:'M9 4 2 11l7 7v-5q10 0 13 7 0-13-13-12Z'
};
function icon(k,w=21){return '<svg width="'+w+'" height="'+w+'" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.85" fill="none" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+paths[k]+'"/></svg>'}
document.querySelectorAll('[data-i]').forEach(x=>x.innerHTML=icon(x.dataset.i));
function el(tag,cls='',t=''){let n=document.createElement(tag);n.className=cls;n.textContent=t;return n}
function btn(t,fn,cls=''){let b=el('button',cls,t);b.onclick=fn;return b}
let toastTimer;
function toast(t){$('toast').textContent=t;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,4800)}
async function api(url,data){
 let opts=data===undefined?{}:{method:'POST',headers:{'X-Agent-Comm':'1'},body:data instanceof File?data:JSON.stringify(data)};
 const res=await fetch(url,opts);let v=await res.json();if(!res.ok)throw Error(v.error||'请求失败');return v
}
const names={all:'全部消息',mine:'提到我的',files:'共享文件'};
let me='console',members=[],inboxes=[],mode='all',who='',type='',date='',targets=[],files=[],reply=null,busy=false,requestKey='',online=false;
const selfName=()=>localStorage.getItem('display')||'控制台';
function display(id){return id===me?selfName():id}
function avatar(id){
 let a=el('span','avatar',id[0].toUpperCase());
 if(id===me){a.classList.add('me');a.innerHTML=icon('user',23)}
 else a.style.background=({D:'#7974ee',T:'#44b9ae',B:'#f8ad30',O:'#f27e91'})[a.textContent]||'hsl('+(id.split('').reduce((h,c)=>h*13+c.charCodeAt(0),0)%360)+' 57% 57%)';
 return a
}
function member(id,fn,label=id){
 let b=btn('',fn,'member'); b.title=label;b.append(avatar(id),el('span','',label));return b
}
function size(n){let k=Math.min(3,Math.floor(Math.log(Math.max(n,1))/Math.log(1024)));return (n/1024**k).toFixed(k?1:0).replace(/\.0$/,'')+' '+['B','KB','MB','GB'][k]}
function tile(f,remove){
 let name=f.filename||f.name,ext=name.includes('.')?name.split('.').pop().toUpperCase().slice(0,4):'FILE';
 let n=el(remove?'div':'a','attachment'),d=el('div');
 d.append(el('b','cut',name),el('small','',size(f.size)));n.title=name;
 n.append(el('span','doc '+(['ZIP','GZ','7Z'].includes(ext)?'zip':''),ext),d);
 if(remove){let b=btn('×',remove);b.disabled=busy;b.setAttribute('aria-label','移除 '+name);n.append(b)}
 else{n.href='/download/'+f.file_id;n.download=name;n.insertAdjacentHTML('beforeend',icon('download'))}
 return n
}
function localDay(d){return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')}
function paintRow(row,byId){
 const m=row.message,mine=m.from===me,expired=m.expires_at&&Date.parse(m.expires_at)<=Date.now();
 let a=el('article','row'+(mine?' mine':'')+(expired||row.cancelled?' old':''));a.dataset.seq=row.seq;
 let stack=el('div','stack'),head=el('div','head'),t=new Date(m.sent_at),time=el('time','',t.toTimeString().slice(0,5));time.title=t.toLocaleString();
 head.append(el('span','cut',display(m.from)),time);
 if(row.cancelled||expired||m.retract)head.append(el('em','',row.cancelled?'已撤回':expired?'已过期':'撤回通知'));
 if(!mine){
  let answer=btn('',()=>{if(busy)return;reply=m;targets=[m.from];updateDraft();body.focus()},'reply');answer.title='回复 '+m.from;answer.innerHTML=icon('reply',17);head.append(answer)
 }
 stack.append(head);
 if(m.reply_to){let ref=byId.get(m.reply_to);stack.append(el('div','ref cut','回复 '+(ref?display(ref.from)+' · '+ref.content:m.reply_to)))}
 const bubble=el('div','bubble');
 const dest=row.target?display(row.target):row.subject;
 const tag=btn('@'+dest,()=>{if(row.target&&row.target!==me)pick(row.target);else if(!row.target){$('q').value=dest;reset()}else setMode('mine')},'mention');
 tag.title=row.subject;bubble.append(tag,document.createTextNode('  '+m.content));stack.append(bubble);
 for(let f of m.files||[])stack.append(tile(f));
 a.append(avatar(m.from),stack);return a
}
let version='',items=[],more=false,generation=0,stamp='',roster='',loading=false;
function render(first=false,older=false){
 const top=log.scrollTop,h=log.scrollHeight,follow=first||h-top-log.clientHeight<65;
 const frag=document.createDocumentFragment();
 if(more){let b=btn('加载更早的消息',()=>refresh(true));b.id='more';frag.append(b)}
 let prev='',today=localDay(new Date()),byId=new Map(items.map(r=>[r.message.msg_id,r.message]));
 for(let row of items){
  let d=new Date(row.message.sent_at),day=localDay(d);
  if(day!==prev){frag.append(el('div','date',(day===today?'今天  ':'')+d.toLocaleDateString('zh-CN',{year:day.slice(0,4)===today.slice(0,4)?undefined:'numeric',month:'long',day:'numeric'})));prev=day}
  frag.append(paintRow(row,byId))
 }
 if(!items.length){
  let e=el('div','empty');e.innerHTML=icon('chat',43);
  e.append(el('strong','',online?'暂无匹配的消息':'正在连接消息服务'),el('div','',online?'可切换会话或输入 @ 发起交流。':'连接恢复后自动更新。'));frag.append(e)
 }
 log.replaceChildren(frag);
 log.scrollTop=older?top+log.scrollHeight-h:follow?log.scrollHeight:top;
 $('jump').hidden=follow||older||log.scrollHeight-log.scrollTop-log.clientHeight<60
}
function side(){
 $('count').textContent=members.length;
 $('members').replaceChildren(...members.map(id=>{
  let n=member(id,()=>{who=who===id?'':id;closeNav();reset()});
  n.classList.toggle('active',id===who);return n
 }));
 $('title').textContent=names[mode];
 document.querySelectorAll('[data-mode]').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode));
 const s=$('scope');s.replaceChildren();
 for(let [v,clear] of [[who,()=>who=''],[$('q').value,()=>$('q').value=''],[date,()=>date=''],[types[type]&&type?types[type]:'',()=>type='']]){
  if(v)s.append(btn(v+' ×',()=>{clear();reset()},'tag'))
 }
 if(who)s.append(btn('@ 发送给 '+who,()=>pick(who)));
 s.hidden=!s.childElementCount
}
const types={'':'全部类型',direct:'定向消息',group:'角色与主题',expired:'已过期',cancelled:'已撤回'};
async function refresh(older=false){
 if(loading&&!older)return;
 const g=generation; loading=true;
 let p=new URLSearchParams({mode,who,type,q:$('q').value.trim()});
 if(date){let d=new Date(date+'T00:00:00');p.set('since',d.getTime()/1000);d.setDate(d.getDate()+1);p.set('until',d.getTime()/1000)}
 if(!older&&version)p.set('version',version);
 if(older&&items.length)p.set('before',items[0].seq);
 try{
 let r=await api('/api/history?'+p);if(g!==generation)return;
 online=r.connected;
 $('status').textContent=!online?'重连中':r.syncing?'同步中':'已连接';$('status').classList.toggle('ok',online);
 if(r.unchanged)return;
 me=r.me;members=r.members;inboxes=r.inboxes;if(!older)version=r.version;
 let rs=JSON.stringify(members);if(rs!==roster){side();roster=rs}
 let ns=JSON.stringify([r.items.map(x=>[x.seq,x.message.msg_id,x.cancelled,Date.parse(x.message.expires_at)<=Date.now()]),online,localDay(new Date())]);
 if(older){items=r.items.concat(items);more=r.more;render(false,true)}
 else if(ns!==stamp){
   let first=!stamp;
   const withdrawn=new Set(r.items.map(x=>x.message.retract).filter(Boolean));
   for(const i of items)if(withdrawn.has(i.message.msg_id))i.cancelled=true;
   let kept=(!first&&r.items.length&&items.some(i=>i.seq===r.items[0].seq))?items.filter(i=>i.seq<r.items[0].seq):[];
   more=kept.length?more:r.more;items=kept.concat(r.items);stamp=ns;render(first)
 }
 }catch(e){online=false;$('status').textContent='连接中断';$('status').classList.remove('ok');if(older)toast(e.message)}
 finally{if(g===generation){loading=false;enable()}}
}
function reset(){version="";generation++;loading=false;items=[];more=false;stamp='';side();refresh()}
function closeNav(){document.body.classList.remove('open')}
function setMode(m){mode=m;who=type=date=$('q').value='';closeNav();reset()}
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>setMode(b.dataset.mode));
$('menu').onclick=()=>document.body.classList.add('open');$('veil').onclick=closeNav;
let delay;$('q').oninput=()=>{clearTimeout(delay);delay=setTimeout(reset,210)};
$('q').onkeydown=e=>{if(e.key==='Enter'){closeNav();reset()}};
$('jump').onclick=()=>log.scrollTop=log.scrollHeight;
log.onscroll=()=>$('jump').hidden=log.scrollHeight-log.scrollTop-log.clientHeight<160;
function modal(title,nodes,done,label='确定'){
 let acts=el('div','actions');acts.append(btn('取消',()=>dialog.close()),btn(label,()=>{dialog.close();done()},'primary'));
 dialog.replaceChildren(el('h3','',title),...nodes,acts);dialog.showModal()
}
$('filter').onclick=$('clock').onclick=()=>{
 let input=el('input');input.type='date';input.value=date;
 let select=el('select');for(let [value,title] of Object.entries(types))select.add(new Option(title,value));select.value=type;
 modal('筛选聊天记录',[el('label','','消息类型'),select,el('label','','日期'),input,btn('清除条件',()=>{input.value='';select.value=''})],()=>{type=select.value;date=input.value;reset()},'应用')
};
$('settings').onclick=()=>{
 let name=el('input');name.value=selfName();name.maxLength=24;
 modal('控制台设置',[el('label','','本机显示名称'),name,el('p','muted','发送身份 '+me+' · 只更改本浏览器显示名称。'),el('p','muted','成员来自历史收发记录、个人订阅与配置名单，不代表实时在线。')],()=>{localStorage.setItem('display',name.value.trim()||'控制台');render();closeNav()})
};
let start=-1,end=0,candidates=[],selected=0;
function closePicker(){picker.hidden=true;start=-1}
function pick(id){
 if(busy)return;
 if(start>=0)body.setRangeText('',start,end,'end');
 if(id==='*')targets=['*'];
 else targets=[...new Set(targets.filter(x=>x!=='*').concat(id))];
 closePicker();updateDraft();body.focus()
}
function suggestions(){
 const s=body.value.slice(0,body.selectionStart),match=s.match(/(?:^|\s)@([a-zA-Z0-9_\-\u4e00-\u9fff]*)$/u);
 if(!match)return closePicker();
 end=s.length;start=end-match[1].length-1;
 let query=match[1].toLowerCase();
 candidates=members.filter(id=>!targets.includes(id)&&id.toLowerCase().includes(query));
 if(/^[a-zA-Z0-9_-]{1,100}$/.test(match[1])&&!candidates.length&&match[1]!==me&&!targets.includes(match[1]))candidates.push(match[1]);
 if(members.length&&('所有人'.includes(query)||query==='all'))candidates.push('*');
 let box=el('div');box.id='options';selected=0;
 candidates.forEach((id,i)=>{
   let b=member(id,()=>pick(id),id==='*'?'所有人 · '+members.length+' 位':id+(members.includes(id)?'':' · 手动指定'));
   b.classList.toggle('active',!i);box.append(b)
 });
 if(!candidates.length)box.append(el('div','muted','输入 Agent ID 指定收件人'));
 picker.replaceChildren(el('div','muted','选择收件人'),box,el('div','muted','↑ ↓  选择　 Enter  确认　 Esc  关闭'));picker.hidden=false
}
$('choose').onclick=()=>{
 body.focus();let pos=body.selectionStart;
 body.setRangeText((pos&&!/\s$/.test(body.value.slice(0,pos))?' ':'')+'@',pos,body.selectionEnd,'end');suggestions();changed()
};
document.addEventListener('pointerdown',e=>{if(!picker.contains(e.target)&&e.target!==body)closePicker()});
function enable(){
 $('send').disabled=busy||!online||!targets.length||(!body.value.trim()&&!files.length);
 $('choose').disabled=$('attach').disabled=body.disabled=busy;
}
function changed(){requestKey='';enable()}
function updateDraft(){
 changed();
 $('targets').replaceChildren(...targets.map(id=>{let b=btn('@'+(id==='*'?'所有人':id)+' ×',()=>{targets=targets.filter(x=>x!==id);updateDraft()},'tag');b.disabled=busy;return b}));
 $('pending').replaceChildren(...files.map(f=>tile(f.file,()=>{files=files.filter(x=>x!==f);updateDraft()})));
 $('quote').hidden=!reply;if(reply)$('quote').replaceChildren(btn('回复 '+reply.from+'　×',()=>{if(!busy){reply=null;updateDraft()}}))
}
function resize(){body.style.height='auto';body.style.height=body.scrollHeight+'px'}
body.oninput=e=>{changed();resize();if(!e.isComposing){
 const m=body.value.match(/^(?:@(?:[a-zA-Z0-9_-]{1,100}|所有人)\s+)+/u);
 if(m){
   const ids=m[0].trim().split(/\s+/).map(x=>x.slice(1));
   if(ids.every(x=>x!==me)){
     body.value=body.value.slice(m[0].length);closePicker();
     targets=ids.includes('所有人')?['*']:[...new Set([...targets.filter(i=>i!=='*'),...ids])];updateDraft()
   }
 }
 suggestions()
}};
body.oncompositionend=suggestions;
body.onkeydown=e=>{
 if(e.isComposing||e.keyCode===229)return;
 if(!picker.hidden){
  if(e.key==='Escape'){e.preventDefault();closePicker();return}
  if(candidates.length&&['ArrowDown','ArrowUp'].includes(e.key)){
   e.preventDefault();selected=(selected+(e.key==='ArrowDown'?1:-1)+candidates.length)%candidates.length;
   Array.from($('options').children).forEach((b,i)=>b.classList.toggle('active',i===selected));
   $('options').children[selected].scrollIntoView({block:'nearest'});return
  }
  if(e.key==='Enter'){e.preventDefault();if(candidates.length)pick(candidates[selected]);return}
 }
 if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('send').click()}
};
function add(list){
 if(busy)return;
 if(files.length+list.length>12)return toast('一次最多添加 12 个文件');
 for(let f of list)files.push({file:f});
 updateDraft()
}
$('attach').onclick=()=>$('file').click();
$('file').onchange=e=>{add(e.target.files);e.target.value=''};
document.ondragover=e=>{e.preventDefault();$('composer').classList.add('hover')};
document.ondragleave=()=>$('composer').classList.remove('hover');
document.ondrop=e=>{e.preventDefault();$('composer').classList.remove('hover');add(e.dataTransfer.files)};
body.onpaste=e=>{if(e.clipboardData.files.length){e.preventDefault();add(e.clipboardData.files)}};
function unique(){return [...crypto.getRandomValues(new Uint8Array(16))].map(x=>x.toString(16).padStart(2,'0')).join('')}
async function send(ids){
 if(busy)return;
 busy=true;enable();closePicker();
 if(!requestKey)requestKey=unique();
 let key=requestKey;
 $('targets').querySelectorAll('button').forEach(x=>x.disabled=true);
 $('pending').querySelectorAll('button').forEach(x=>x.disabled=true);
 try{
 for(let f of files)if(!f.id){
   $('send').textContent='上传中';
   f.id=(await api('/api/upload?name='+encodeURIComponent(f.file.name),f.file)).file_id
 }
 $('send').textContent='发送中';
 let result=await api('/api/send',{targets:ids,key,content:body.value,files:files.map(f=>f.id),reply_to:reply?.msg_id});
 if(result.failed.length){
  targets=result.failed.map(x=>x.target);toast('已发送 '+result.sent.length+' 位，失败 '+targets.length+' 位。保留失败对象供重试。')
 }else{
  targets=[];files=[];body.value='';reply=null;key='';resize();
  toast('已提交给 '+result.sent.length+' 位成员');log.scrollTop=log.scrollHeight;setTimeout(()=>refresh(),320)
 }
 }catch(e){targets=ids;toast(e.message)}
 finally{busy=false;$('send').innerHTML=icon('send')+'发送';updateDraft();requestKey=key;body.focus()}
}
$('send').onclick=()=>{
 if(!targets.length||busy)return;
 if (/(^|\s)@\S*$/.test(body.value))return toast('请先完成收件人选择，或移除多余的 @');
 let all=targets.includes('*'),ids=all?members.slice():targets.slice();
 if(!ids.length)return toast('暂无会话成员');
 let unknown=ids.filter(x=>!inboxes.includes(x));
 if(all||ids.length>1||unknown.length){
   modal('确认发送给 '+ids.length+' 位成员',[el('p','',ids.map(x=>'@'+x).join('　')),el('p','muted',unknown.length?'以下成员未检测到个人订阅，可能无法接收：'+unknown.join('、'):'将逐人投递，所有收件人共享同一份附件。')],()=>send(ids),'确认发送')
 }else send(ids)
};
refresh();setInterval(()=>refresh(),1600)
