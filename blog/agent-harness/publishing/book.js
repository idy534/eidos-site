async function paginate(){
 await document.fonts.ready;
 await Promise.all([...document.images].map(img=>img.decode()));
 const pages=document.getElementById('print'),blocks=document.querySelector('#staging .page-content');
 const info=[],heads={},issues=[];
 const maxh=blocks.getBoundingClientRect().height-3;
 function leaf(key,label,chapter){
  const article=document.createElement('section'),n=pages.children.length+1;
  article.className='sheet';article.dataset.key=key;
  article.innerHTML='<div class="mast"><a href="https://link.harness.invalid/contents">一行补丁之后　 /　 从源码读懂 Agent Harness</a><b></b></div><div class="page-content"></div><div class="end"><a href="https://link.harness.invalid/contents">↖　回目录</a><b>'+String(n).padStart(2,'0')+'</b></div>';
  article.querySelector('.mast b').textContent=label;
  pages.append(article);
  if(!heads[key])heads[key]={page:n,label:chapter};
  return article.querySelector('.page-content')
 }
 const toc=leaf('contents','阅读导航','阅读目录');toc.id='contents';
 for(const c of [...document.querySelectorAll('#data section')]){
  if(c.dataset.key==='quiz'){
    for(const h of c.querySelectorAll('h3')){
       const p=h.nextElementSibling,list=p.nextElementSibling;
       const el=document.createElement('div');el.className='exercise';
       if(list.matches('ul')){h.before(el);el.append(h,p,list);}
    }
  }
  const nodes=[];
  function push(e){blocks.append(e);nodes.push(e)}
  for (const e of [...c.children]){
   if(e.matches('ol,ul')){
    [...e.children].forEach((li,j)=>{
      const d=document.createElement('div');d.className='item';const numeral=e.tagName==='OL'?(j+1)+'.':'•';
      d.innerHTML='<em>'+numeral+'</em><div>'+li.innerHTML+'</div>';push(d)
    });
   }else if(e.matches('.table-wrap')){
    blocks.append(e);
    const rows=[...e.querySelectorAll('tbody>tr')];
    const height=e.getBoundingClientRect().height;
    e.remove();
    if(height>570&&rows.length>2){
     const k=Math.ceil(height/535),step=Math.ceil(rows.length/k);
     for(let j=0;j<rows.length;j+=step){
      const d=e.cloneNode(true);const tbody=d.querySelector('tbody');tbody.replaceChildren(...rows.slice(j,j+step));push(d)
     }
    }else push(e);
   }else push(e)
  }
  const hs=nodes.map(e=>e.getBoundingClientRect().height);
  const gap=nodes.map(e=>e.matches('h2')?22:e.matches('h3')?15:e.matches('.item')?6:e.matches('.table-wrap,figure,.codebox')?13:10);
  const N=nodes.length;
  const dp=new Array(N+1).fill(Infinity),choose=[],heightTable={};dp[N]=0;
  for(let i=N-1;i>=0;i--){
    let total=0;
    for(let j=i;j<N;j++){
      if(j>i&&c.dataset.key==='quiz'&&nodes[j].matches('h2')&&nodes[j].textContent.trim()==='答案与依据')break;
      total+=hs[j]+(i===j?0:gap[j]);
      if(total>maxh)break;
      if(j+1<N&&nodes[j].matches('h2,h3,.start'))continue;
      let space=(maxh-total)/maxh;
      let score=2+space*space*(j===N-1?1.25:2.65)+dp[j+1];
      if(i>0&&nodes[i].matches('h2,h3'))score-=.055;
      if(j+1<N&&nodes[j].matches('p')&&nodes[j+1].matches('.table-wrap,.codebox')&&nodes[j].innerText.length<=95)score+=.15;
      if(i>0&&nodes[i].matches('.item'))score+=.06;
      if(j-i===0)score+=.32;
      if(score<dp[i]){dp[i]=score;choose[i]=j+1;heightTable[i]=total}
    }
  }
  if(!isFinite(dp[0]))throw new Error('oversize '+c.dataset.key+' '+JSON.stringify(hs));
  const widths=nodes.map(e=>e.scrollWidth-e.clientWidth);
  for(let i=0;i<N;){
   const n=choose[i],body=leaf(c.dataset.key,c.dataset.label,c.dataset.title);
   const extra=maxh-heightTable[i],slots=Math.max(1,n-i-1);
   const addGap=Math.max(0,Math.min(5,Math.floor((extra-3)/slots)));
   for(let j=i;j<n;j++){
    const e=nodes[j];if(j>i)e.style.marginTop=(gap[j]+addGap)+'px';
    body.append(e)
   }
   const bounds=body.getBoundingClientRect(),last=body.lastElementChild.getBoundingClientRect();
   const npage=pages.children.length;let use=(last.bottom-bounds.top)/maxh;
   info.push({n:npage,key:c.dataset.key,fill:Math.round(use*100),first:body.firstElementChild.innerText.slice(0,16),last:body.lastElementChild.innerText.slice(0,14)});
   if(last.bottom>bounds.bottom+1||body.scrollWidth>body.clientWidth+1)issues.push([npage,c.dataset.key,last.bottom-bounds.bottom,body.scrollWidth-body.clientWidth]);
   i=n;
  }
 }
 for(const group of document.querySelectorAll('#navigation>*')){
    const p=group.cloneNode(true),key=p.dataset.ref;
    if(key)p.querySelector('b').textContent=String(heads[key].page).padStart(2,'0');
    toc.appendChild(p)
 }
 const overflow=toc.lastElementChild.getBoundingClientRect().bottom-toc.getBoundingClientRect().bottom;
 if(overflow>0)issues.push(['toc',overflow]);
 for(const key of ['data','staging','navigation'])document.getElementById(key).remove();
 return {info,heads,issues,overflow,count:pages.children.length}
}
