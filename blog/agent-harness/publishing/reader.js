(()=>{
'use strict';
const $=(s,e=document)=>e.querySelector(s), $$=(s,e=document)=>[...e.querySelectorAll(s)];
const id=n=>document.getElementById(n), entries=$$('.entry'), lib=JSON.parse(id('library').textContent);
const escape=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const get=(k)=>{try{return localStorage.getItem('harness-reader-'+k)}catch{return null}};
const put=(k,v)=>{try{localStorage.setItem('harness-reader-'+k,v)}catch{}};
const book='一行补丁之后';
let active, lastFile;
const unmodal=()=>$$('dialog[open]').forEach(d=>d.close());

const routes={all:null,new:[1,2,6,9,19],labs:[1,2,4,5,9,10,11,16,17,19],senior:[2,5,7,9,10,11,12,14,16,17,18]};
function filter(name){
 const keep=routes[name];
 $$('[data-route]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.route===name));
 $$('.cat-links a').forEach(a=>a.hidden=keep?!keep.includes(+a.dataset.n):false);
 $$('.cat-group').forEach(g=>g.hidden=!$('.cat-links a:not([hidden])',g));
}
$$('[data-route]').forEach(b=>b.onclick=()=>filter(b.dataset.route));
function position(){
 if(!active){id('progress').style.width='0';return}
 let end=active.querySelector('article').offsetHeight-window.innerHeight+70;
 id('progress').style.width=Math.max(0,Math.min(100,100*window.scrollY/Math.max(end,1)))+'%';
 let headings=$$('h2',active).filter(h=>h.getBoundingClientRect().top<=112);
 const here=headings.at(-1)?.id;
 $$('.onthis .sub',active).forEach(a=>a.classList.toggle('current',a.hash==='#'+here));
}
function route(){
 unmodal();
 let key=location.hash.slice(1)||'home', el=id(key);
 active=el?.closest('.entry')||null;
 id('home').hidden=!!active;$('.reader').hidden=!active;
 entries.forEach(e=>e.hidden=e!==active);
 if(active)put('resume',active.id);
 const saved=id(get('resume')||'');
 id('resume').hidden=!saved?.matches('.entry');
 if(saved?.matches('.entry')){id('resume').href='#'+saved.id;id('resume').textContent='继续阅读　'+($('a[href="#'+saved.id+'"]',id('menu-dialog'))?.innerText.trim().replace(/^(\d\d)/,'$1 · ')||saved.dataset.title)+' →'}
 $$('.shelf a').forEach(a=>{
  const selected=active&&a.hash==='#'+active.id;
  a.classList.toggle('current',!!selected);
  if(selected)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
 });
 document.title=active?active.dataset.title+' · '+book:book+' · 从源码读懂 Agent Harness';
 const sc=$('.shelf .sticky'),cur=$('a.current',sc);
 if(cur)sc.scrollTop=Math.max(0,cur.offsetTop-sc.clientHeight/2);
 if(el&&(active&&el!==active||key==='catalog'))el.scrollIntoView({block:'start'});
 else window.scrollTo(0,0);
 if(active&&el===active)$('h1',active).focus({preventScroll:true});
 position();
}
let scheduled=false;
addEventListener('scroll',()=>{if(!scheduled){scheduled=true;requestAnimationFrame(()=>{position();scheduled=false})}},{passive:true});
addEventListener('resize',position);
addEventListener('hashchange',route);
function size(large){
 document.documentElement.classList.toggle('big',large);id('size').setAttribute('aria-pressed',large);
 id('size').title=large?'使用标准字号':'使用大字号';
}
size(get('big')==='1');
id('size').onclick=()=>{const big=!document.documentElement.classList.contains('big');size(big);put('big',big?'1':'0');position()};
id('mobile-open').onclick=()=>id('menu-dialog').showModal();
$$('dialog').forEach(d=>{d.addEventListener('click',e=>{
 if(e.target.closest('[data-close]')){d.close();return}
 if(e.target===d){const b=d.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)d.close()}
})});
function showFile(name){
 const source=lib[name];if(source===undefined)return;
 const panel=id('file-dialog'),fileBox=id('file-content');fileBox.textContent='';id('filename').textContent=name;
 if(name.endsWith('sources.csv')){
  const splitRow=s=>{const parts=[];let q=false,tmp='';for(let c of s){if(c==='"'){q=!q}else if(c===','&&!q){parts.push(tmp);tmp=''}else tmp+=c}parts.push(tmp);return parts};
  const rows=source.trim().split(/\r?\n/).map(splitRow);
  fileBox.innerHTML='<table>'+rows.map((cells,i)=>'<tr>'+cells.map((t,x)=>i===0?'<th>'+escape(t)+'</th>':x===5&&t.startsWith('https://github.com/')?'<td><a target="_blank" rel="noreferrer" href="'+escape(t)+'">源码 ↗</a></td>':'<td>'+escape(t.replace(/^chapters\//,''))+'</td>').join('')+'</tr>').join('')+'</table>';
 }else{
  const pre=document.createElement('pre');pre.textContent=source;fileBox.append(pre);
 }
 if(lastFile)URL.revokeObjectURL(lastFile);
 lastFile=URL.createObjectURL(new Blob([source],{type:'text/plain;charset=utf-8'}));
 id('save-file').download=name.split('/').at(-1);id('save-file').href=lastFile;
 panel.showModal();fileBox.scrollTop=0;fileBox.scrollLeft=0;
}
function zoom(){
 const big=id('picture').classList.toggle('large');id('zoom').textContent=big?'适合窗口':'放大';
}
id('zoom').onclick=zoom;$('#picture img').onclick=zoom;
document.addEventListener('click',async ev=>{
 const el=ev.target;
 const file=el.closest('a[data-file]');
 if(file){ev.preventDefault();showFile(file.dataset.file);return}
 const art=el.closest('button.enlarge');
 if(art){const source=$('img',art);$('#picture img').src=source.src;$('#picture img').alt=source.alt;
 id('picture').classList.remove('large');id('zoom').textContent='放大';id('image-dialog').showModal();
 if(innerWidth<640)zoom();id('picture').scrollLeft=0;id('picture').scrollTop=0;return}
 const link=el.closest('a[href^="#"]');
 if(link){if(link.closest('dialog'))unmodal();if(link.hash===location.hash){ev.preventDefault();route()}return}
 const copy=el.closest('.copy');
 if(copy){
  const t=$('code',copy.parentElement).textContent;
  try{await navigator.clipboard.writeText(t);copy.textContent='已复制'}catch{
    const rr=document.createRange();rr.selectNodeContents($('code',copy.parentElement));const sel=getSelection();sel.removeAllRanges();sel.addRange(rr);
    try{copy.textContent=document.execCommand('copy')?'已复制':'已选中'}catch{copy.textContent='已选中'}
  }
  setTimeout(()=>copy.textContent='复制',1800);
 }
});
const index=entries.map(e=>{
 const a=$('article',e),parts=[];let anchor=e.id;
 for(const h of $$('h1,.story h2,.story h3,.story p,.story li,.story tr,.story pre',a)){
  if(h.id)anchor=h.id;
  parts.push({anchor,s:h.textContent.trim().replace(/\s+/g,' ')});
 }
 return {key:e.id,title:e.dataset.title,parts}
});
function search(){
 const q=id('query').value.trim().toLowerCase(),results=[];
 for(const e of index){
  const part=e.parts.find(p=>p.s.toLowerCase().includes(q));if(!part)continue;
  const where=part.s.toLowerCase().indexOf(q),start=Math.max(0,where-24);
  const cut=(start>0?'…':'')+part.s.slice(start,start+90)+(part.s.length>start+90?'…':'');
  const label=e.key.startsWith('c')?e.key.slice(1)+'　':'附　';
  results.push('<a href="#'+part.anchor+'"><b>'+label+escape(e.title)+'</b>'+(q&&part.s!==e.title?'<small>'+escape(cut)+'</small>':'')+'</a>');
 }
 id('hits').innerHTML=results.join('')||'<p>未找到匹配内容，试试更短的关键词。</p>';id('hits').scrollTop=0;
}
function openSearch(){unmodal();id('query').value='';search();id('find').showModal();id('query').focus()}
id('search-open').onclick=openSearch;id('query').oninput=search;
id('query').onkeydown=e=>{if(e.isComposing)return;if(e.key==='Enter'&&$('#hits a')){$('#hits a').click()}else if(e.key==='ArrowDown'){$('#hits a')?.focus();e.preventDefault()}};
addEventListener('keydown',e=>{
 if(e.isComposing||e.ctrlKey||e.metaKey||e.altKey||e.key!=='/'||$('dialog[open]')||e.target.matches('input,select,textarea'))return;
 e.preventDefault();openSearch()
});
const data=n=>JSON.parse(lib['evidence/'+n+'.json']);
function metrics(entries,note){
 return '<div class="metrics">'+entries.map(([label,value,warn])=>'<div class="metric"><small>'+escape(label)+'</small><b'+(warn?' class="warn"':'')+'>'+escape(value)+'</b></div>').join('')+'</div><p>'+escape(note)+'</p>'
}
function group(s,values,defaultIndex,callback){
 const q=document.createElement('div');q.setAttribute('role','group');s.append(q);
 values.forEach((val,i)=>{
  const b=document.createElement('button');b.type='button';b.textContent=val;b.setAttribute('aria-pressed',i===defaultIndex);
  b.onclick=()=>{$$('button',q).forEach(e=>e.setAttribute('aria-pressed',e===b));callback(i)};
  q.append(b);
 });
}
function makeDemo(panel){
 const name=panel.dataset.demo,ctrl=$('.wid-ctrl',panel),out=$('.wid-body',panel);
 let i=0,k=0,draw;
 const opts=(values,j=0)=>{i=j;group(ctrl,values,i,index=>{i=index;draw()})};
 const toggle=(values,j=0)=>{k=j;group(ctrl,values,k,index=>{k=index;draw()})};
 const fmt=n=>n.toLocaleString('en-US');
 if(name==='goal'){
  const a=data('goal');
  opts(['文件为 42','文件为 24','文件缺失'],2);toggle(['先登记再声明','只声明']);
  draw=()=>{const r=a[i+(k?0:3)],decl=k?'未登记':r.tools[0][1];
    out.innerHTML=metrics([['产物登记',decl,decl==='file_unavailable'],['Run',r.run],['Goal',r.goal],['独立验收',r.accepted?'通过':'失败',!r.accepted]],
    (r.accepted?'内容与任务要求一致。':i===2?'临时目录中找不到文件。':'文件存在，字节顺序却与要求不同。')+'脚本模型的完成声明被记录为 '+r.reason+'。')};
 }else if(name==='trace'){
  const a=data('trace');opts(['1 · 初次读取','2 · 写入补丁','3 · 再读文件','4 · 最后回答']);
  draw=()=>{const r=a.attempts[i],tool=a.tools[i];
   out.innerHTML=metrics([['已有结果数',r.visibleResults.length],['本次动作',tool?.name??'文字答复'],['调用状态',tool?.status??'无调用'],['结果',tool?.code??a.run,i===0]],
   ['工具完成了读取尝试。目标并不存在，明确的错误将被放进下一份请求。','上一份错误已经可见。写入走完了持久意图与结果提交。','同一个路径这次可以读到了。请求里已经有前两次结果。','三次工具结果都已进入上下文，第四步没有新的调用。'][i])};
 }else if(name==='budget'){
  ctrl.innerHTML='<label>模型窗口<input id="window-n" type="number" min="8192" max="2000000" step="1" value="128000"></label><label>输出预留<input id="reserve-n" type="number" min="0" step="1" value="8192"></label>';
  const w=id('window-n'),r=id('reserve-n'),samples=data('budgets');
  draw=()=>{
   const W=w.valueAsNumber,O=r.valueAsNumber,M=Math.min(8192,Math.max(1024,Math.ceil(W*.02))),U=W-O-M;
   if(!Number.isSafeInteger(W)||!Number.isSafeInteger(O)||O<0||W<8192||W>2000000||U<=0){out.innerHTML='<p>试算范围为 8,192 到 2,000,000。请输入整数，并为输入和安全余量保留空间。</p>';return}
   const K=Math.min(32768,Math.max(1024,Math.floor(U/8))),C=Math.max(1,Math.min(Math.floor(3*U/4),Math.max(65536,Math.min(262144,Math.floor(U/2))))),P=Math.max(Math.floor(3*U/4),U-K,1);
   out.innerHTML=metrics([['可用输入',fmt(U)],['近期工作集',fmt(K)],['清理线',fmt(C)],['提前压缩线',fmt(P)]],
    '可用输入 '+fmt(U)+'，输出预留 '+fmt(O)+'，安全余量 '+fmt(M)+'。阈值按本篇公式计算，不代表供应商实测。')+
    '<div class="band" aria-hidden="true">'+[U,O,M].map(n=>'<i style="width:'+(100*n/W)+'%"></i>').join('')+'</div>';
  };
  group(ctrl,['32,768 / 4,096','128,000 / 8,192','128,000 / 32,768','1,000,000 / 64,000'],1,j=>{w.value=samples[j].window;r.value=samples[j].output;draw()});
  w.oninput=r.oninput=()=>{$$('button',ctrl).forEach(b=>b.setAttribute('aria-pressed','false'));draw()};
}else if(name==='cut'){
  const a=data('cut'),labels=['系统','用户','调用 A、B','结果 A','结果 B','答复'];
  opts(a.cases.map(v=>'下限 '+v.retain),2);
  draw=()=>{
   const r=a.cases[i],end=r.range?.end??1;
   const strip=a.nodes.map((n,j)=>{
    const kind=j===0?'fixed':j<end?'replaced':'kept';
    const value=j===0?'单列':j<end?'可压缩':'保留';
    return '<div class="'+kind+'"><span>'+escape(labels[j])+'</span><b>'+escape(n.tokens)+'</b><small>'+value+'</small></div>'
   }).join('');
   const note=r.range===null?'第 3 至 6 条合计只有 32。再留下用户消息，系统消息后就没有可压缩的前缀了。':r.retain===0?'代码先累计权重，再比较预算。要求为零时也留下最后一条。':end===5?'最后一条已满足要求。两条结果和产生它们的调用都能进入摘要候选。':'只有把同批的两个调用和结果一起留下，才能在合法边界满足这一档下限。';
   out.innerHTML='<div class="cut-strip">'+strip+'</div>'+metrics([['要求至少保留',r.retain],['实际尾部',r.tailWeight],['可压缩记录',end===1?'无':end===2?'第 2 条':'第 2 至 5 条'],['超出本档下限',r.tailWeight-r.retain]],note);
  };
 }else if(name==='crash'){
  const a=data('crash');opts(['调用前','意图提交后','写入后','下次采样','正常对照'],2);
  draw=()=>{const r=a[i],disk=r.afterRecovery===null?'不存在':'once + 换行';
   const explain=['已有工具调用记录，但没有未决写入意图。','磁盘上尚无文件。只从意图和 Run 标志无法排除已发生的动作。','文件在重启之前已经落盘，结果还未提交。恢复程序保留未知。','重新领取后，模型看到了原来的 apply_patch 结果。结束时仍只有一条工具记录。','工具和回答正常结束。'][i];
   out.innerHTML=metrics([['意图',r.intents[0]||'未创建'],['重开后的 Run',r.run],['需要核对',r.reconciliation?'是':'否',r.reconciliation],['磁盘内容',disk]],explain)};
 }else if(name==='outbox'){
  const a=data('outbox');opts(['正常标记','确认写入失败'],1);
  draw=()=>{const r=a[i];out.innerHTML=metrics([['标题事件',r.storedTitleEvents],['重开前积压',r.pendingBeforeRestart],['收到通知',r.observations.length,i===1],['重试后积压',r.pendingAfterRetry]],i?'第一次通知已到达，发送方来不及记下结果。重开后接收回调再次看到相同标题。':'第一次投递已记录。重开后没有需要补发的标题。')};
 }else if(name==='roots'){
  const a=data('roots');opts(['捕获时','修改后','回退后'],2);
  draw=()=>{const r=a[['before','changed','rewound'][i]];out.innerHTML=metrics([['原始 api',r.original_api],['托管 api',r.managed_api],['共享 web',r.web,i===2]],['源仓库和工作树版本相同。','实验只编辑托管 api 和共享的 web 目录。','主工作树的回退成功。第二个仓库没有随之回到 v1。'][i])};
 }else if(name==='checks'){
  const a=data('checks').evaluations;opts(['正确的 42','多了一个 1','错序 24','否定句','仅标记字段'],1);
  draw=()=>{const r=a[i];out.innerHTML=metrics([['文件内容',r.file??'缺失'],['脚本答复',r.reply],['基础判分',r.baselinePassed?'通过':'失败',!r.baselinePassed],['精确字节',r.expectedBytes?'通过':'失败',!r.expectedBytes]],
   ['正常对照。','字符串包含 42，实际内容却多了一个字节。','包含检查也能识别缺失片段。','答复中的否定没有阻止关键词匹配。','此组只配了 fileAssertions 中的哨兵。所引基础运行器没有消费它。'][i])};
 }else if(name==='graph'){
  const a=data('graph').cases;opts(['同节点 · 动作在前','已完成的前置节点','同意后才做']);toggle(['回答同意','回答拒绝'],1);
  draw=()=>{const r=a[2*i+k];out.innerHTML=metrics([['暂停时计数',r.callsAtPause],['恢复后累计',r.callsAfterResume,k&&r.callsAfterResume>0],['本次回答',r.approve?'同意':'拒绝']],['恢复从节点开头重入，中断前的动作被调用两次。','准备节点已经完成，动作发生一次，早于用户决定。',k?'拒绝后没有调用计数动作。':'收到同意后才执行一次。'][i])};
 }else if(name==='mini'){
  const a=Object.values(data('mini'));opts(['正确写入','错误内容','拒绝写入','写入前中断','写入后中断']);
  draw=()=>{const r=a[i];out.innerHTML=metrics([['执行状态',r.status],['写入状态',r.calls.w1??'无意图'],['磁盘内容',r.disk??'不存在'],['验收',r.accepted===null?'未验证':r.accepted?'通过':'失败',r.accepted!==true]],r.observations.join(' → '))};
 }
 if(draw)draw();
}
function setupQuiz(){
 const box=$('#quiz .story');
 if(!box)return;
 const heads=$$('h3',box).filter(e=>/^[0-9]{2}　/.test(e.textContent)), all=$$('h2',box);
 const decoder=$$('p>strong:first-child',box).filter(e=>/^\d\d · [ABC]$/.test(e.textContent));
 if(!heads.length||heads.length!==decoder.length||all.length!==3)return;
 const bar=document.createElement('div'), meter=document.createElement('span'), reset=document.createElement('button');
 const verdicts=[], cards=[];
 bar.className='quiz-bar';meter.setAttribute('role','status');
 reset.textContent='重新作答';reset.type='button';
 bar.append(meter,reset);all[0].after(bar);
 const progress=()=>{
   const n=verdicts.filter(v=>v!==undefined).length;
   meter.textContent='已答 '+n+' / '+heads.length+'　当前答对 '+verdicts.filter(Boolean).length+' 题';
   reset.disabled=n===0;
 };
 const details=document.createElement('details'),summary=document.createElement('summary');
 details.className='answer-list';summary.textContent='查看全部解析';details.append(summary);all[1].after(details);
 heads.forEach((title,i)=>{
   const choices=title.nextElementSibling.nextElementSibling;
   if(!choices.matches('ul')||choices.children.length!==3)throw Error('Invalid question '+i);
   const answer=decoder[i].parentElement, correct=decoder[i].textContent.at(-1);
   details.append(answer);
   choices.className='quiz-options';choices.setAttribute('aria-labelledby',title.id);
   const explain=document.createElement('div');
   explain.className='quiz-note';explain.setAttribute('aria-live','polite');explain.hidden=true;
   choices.after(explain);cards.push([choices,explain]);
   for(const li of $$('li',choices)){
     const b=document.createElement('button');b.type='button';
     b.append(...li.childNodes);li.append(b);
     b.setAttribute('aria-pressed',false);
     b.onclick=()=>{
       const yes=b.textContent.trim()[0]===correct;
       verdicts[i]=yes;
       for(const opt of $$('button',choices))opt.setAttribute('aria-pressed',opt===b);
       choices.classList.toggle('wrong',!yes);
       explain.hidden=false;explain.classList.toggle('wrong',!yes);
       const msg=document.createElement('b');msg.textContent=yes?'判断正确。':'再看一下依据。';
       explain.replaceChildren(msg,answer.cloneNode(true));progress();position();
     };
   }
 });
 reset.onclick=()=>{
   verdicts.length=0;details.open=false;
   cards.forEach(([list,note])=>{
    for(const b of $$('button',list))b.setAttribute('aria-pressed',false);
    list.classList.remove('wrong');note.hidden=true;note.replaceChildren();
   });
   progress();$('button',cards[0][0]).focus({preventScroll:true});all[0].scrollIntoView({block:'start'});position();
 };
 progress();
}
setupQuiz();

$$('.widget').forEach(makeDemo);
route();
})();
