"""Build a single offline HTML from the neighboring Markdown, figures and labs.
Python >=3.11. Dependencies: markdown-it-py, beautifulsoup4.
"""
from pathlib import Path
from html import escape as esc
import re,json,base64,os,posixpath
from markdown_it import MarkdownIt
from bs4 import BeautifulSoup
HERE=Path(__file__).resolve().parent
O=Path(os.environ.get('OUT') or HERE.parent)
MD=MarkdownIt('commonmark',{'html':False, 'typographer':False}).enable('table')
files=sorted((O/'chapters').glob('*.md'))+[O/'LABS.md',O/'GUIDE.md',O/'PRACTICE.md']
ids=['c'+str(i).zfill(2) for i in range(1,len(files)-2)]+['labs','guide','quiz']
targets={p.relative_to(O).as_posix():k for k,p in zip(ids,files)}|{'README.md':'home','index.html':'home'}
titles={k:f.read_text(encoding='utf-8').splitlines()[0][2:] for k,f in zip(ids,files)}
short=['完成与验收','执行循环','流式响应与重试','上下文与检索','压缩与记忆','工具调用','审批与沙箱','终端与后台进程','中断与恢复','事件、取消与关停','工作树与回退','计划与长期目标','技能、MCP 与 Hook','多 Agent 协作','自动化与渠道','评测与可观测性','成熟实现对比','Eidos 优化路线','动手写一个 Harness','实验手册','术语与源码','十题自测']
groups=[(1,5,'一','模型与运行时','把一次请求拆成可追踪的步骤。'),(6,10,'二','工具与可靠性','沿一行补丁，排查动作前后的故障。'),(11,15,'三','长任务与协作','从工作区出发，看多人和多入口如何共享状态。'),(16,19,'四','评测与实践','验证结果，对照源码，再写一个自己的执行器。')]
widgets={
 1:('goal','把 answer.txt 换掉，结论会变吗？','goal.json'),
 2:('trace','逐步查看这次 Run 收到了什么','trace.json'),
 4:('budget','试算一次上下文预算','budgets.json'),
 5:('cut','保留多少，哪些记录可以一起压缩？','cut.json'),
 9:('crash','把进程中断在不同位置','crash.json'),
 10:('outbox','少一次本地确认，会收到几次通知？','outbox.json'),
 11:('roots','沿时间看三个目录的版本','roots.json'),
 16:('checks','试试判分器的边界','checks.json'),
 17:('graph','把计数动作移到别的地方','graph.json'),
 19:('mini','在五种执行结果之间切换','mini.json')
}
packages={p.relative_to(O).as_posix():p.read_text(encoding='utf-8') for folder in ['labs','evidence'] for p in sorted((O/folder).glob('*')) if p.is_file() and p.suffix in {'.py','.mjs','.txt','.csv','.json'}}
def imgurl(f):return 'data:image/svg+xml;base64,'+base64.b64encode(f.read_bytes()).decode()
def group(n):return next(g for g in groups if g[0]<=n<=g[1])
def btn(label,attrs='',cls=''):return f'<button type="button" class="{cls}" {attrs}>{esc(label)}</button>'
def link(k,label,cls=''):return f'<a class="{cls}" href="#{k}">{esc(label)}</a>'
def render(n,key,file):
 raw=file.read_text(encoding='utf-8')
 if file.parent.name=='chapters':raw=raw.rsplit('\n---\n',1)[0]
 doc=BeautifulSoup(MD.render(raw),'html.parser')
 title=doc.h1.get_text()
 doc.h1.decompose()
 article_sources=[]
 for a in doc.find_all('a'):
  ref=a['href']
  if ref.startswith('https://'):
   a['target']='_blank';a['rel']='noopener noreferrer'
   if '/blob/' in ref:
    label=re.sub(r'https://github.com/([^/]+/[^/]+)/blob/[^/]+/',r'\1 / ',ref)
    a['title']=label
    a['class']='source'
    article_sources.append((a.get_text(),ref,label))
   continue
  dest=posixpath.normpath(posixpath.join(file.parent.relative_to(O).as_posix(),ref))
  if dest in targets:a['href']='#'+targets[dest]
  elif dest in packages:
   a['href']=dest
   a['data-file']=dest
   a['title']='查看 '+dest
  else:raise ValueError((file,dest))
 for img in doc.find_all('img'):
  dest=posixpath.normpath(posixpath.join(file.parent.relative_to(O).as_posix(),img['src']))
  img['src']=imgurl(O/dest)
  img['decoding']='async'
  wrap=doc.new_tag('figure')
  b=doc.new_tag('button',attrs={'type':'button','class':'enlarge','aria-label':'放大图解　'+img['alt']})
  img.parent.replace_with(wrap);wrap.append(b);b.append(img)
  cap=doc.new_tag('figcaption');cap.string=img['alt'];wrap.append(cap)
 for table in doc.find_all('table'):
  tb=doc.new_tag('div',attrs={'class':'table-wrap','tabindex':'0','role':'region','aria-label':'数据表格，可横向滚动'})
  table.wrap(tb)
  tb['data-cols']=str(len(table.find_all('th')))
 for pre in doc.find_all('pre'):
  name=(pre.code.get('class') or ['language-text'])[0].replace('language-','')
  box=doc.new_tag('div',attrs={'class':'codebox','data-language':name})
  pre.wrap(box)
  b=doc.new_tag('button',attrs={'class':'copy','type':'button','aria-label':'复制代码'})
  b.string='复制';box.insert(0,b)
 toc=[]
 for j,h in enumerate(doc.find_all(['h2','h3'])):
  h['id']=key+'-s'+str(j+1)
  if h.name=='h2':toc.append((h['id'],h.get_text()))
 if n in widgets:
  name,caption,f=widgets[n]
  widget=f'''<section class="widget" id="{key}-demo" data-demo="{name}" aria-label="{caption}">
   <div class="wid-meta"><span>{"策略试算" if name=="budget" else "实验记录回放"}</span><a data-file="evidence/{f}" href="evidence/{f}">查看数据 ↗</a></div>
   <div class="wid-title">{caption}</div><div class="wid-ctrl"></div>
   <div class="wid-body" aria-live="polite"></div></section>'''
  node=BeautifulSoup(widget,'html.parser')
  if n in (1,2,4,5,9,10,11,16,17,19):
   matches={1:'已核对',2:'第一行很容易看错',4:'只改第二',5:'把预算改成 4',9:'第二、三行',10:'脚本在临时',11:'实验调用',16:'最后一行',17:'每种布局',19:'教学程序用异常'}
   target=next((p for p in doc.find_all('p') if matches[n] in p.get_text()),None)
   if target is None:doc.figure.insert_after(node)
   elif n==1:
    doc.find('div',class_='table-wrap').insert_after(node)
   else:target.insert_before(node)
 mini=''.join(link(k,s,'sub') for k,s in toc)
 if n in widgets:mini+=link(key+'-demo','打开本篇交互','jump-demo')
 if n<20:
  g=group(n)
  meta=f'<span>{n:02}</span> 第{g[2]}辑　/　{g[3]}'
 else:meta='<span>附</span> 学习资料'
 more=''
 if article_sources:
  lis=''.join(f'<li><a href="{ref}" target="_blank" rel="noopener noreferrer"><strong>{esc(a)}</strong><small>{esc(label)}</small></a></li>' for a,ref,label in article_sources)
  more=f'<details class="sources"><summary>本篇源码定位　{len(article_sources)}</summary><ol>{lis}</ol></details>'
 prev=ids[n-2] if n>1 else 'home';nxt=ids[n] if n<len(files) else 'home'
 before=short[n-2] if n>1 else '专栏目录'
 after=short[n] if n<len(files) else '专栏目录'
 pager=f'<div class="pager"><a href="#{prev}">←　{before}</a><a href="#{nxt}">{after}　→</a></div>'
 return f'''<section class="entry" id="{key}" data-title="{esc(title)}">
 <article><div class="article-head">{meta}</div><h1 tabindex="-1">{esc(title)}</h1><div class="story">{doc}</div>{more}{pager}</article>
 <aside class="onthis"><div class="sticky"><span>本篇要点</span>{mini}<a href="#{key}" class="backtop">↑　回到篇首</a></div></aside></section>'''
def menu():
 s='<a class="back-home" href="#home">←　专栏目录</a>'
 for a,b,g,label,note in groups:
  s+=f'<div class="group-tag">{g}　{label}</div>'
  for i in range(a,b+1):
   s+=f'<a href="#c{i:02}"><i>{i:02}</i>{short[i-1]}</a>'
 s+='<div class="group-tag">附　学习资料</div>'+link('labs','实验手册')+link('guide','术语与源码')+link('quiz','十题自测')
 return s
def home():
 s=f'''<section class="home" id="home">
   <div class="hero">
   <div class="hero-copy">
    <p class="eyebrow">源码研读 <b>／</b> AGENT HARNESS</p>
    <h1>一行补丁之后</h1>
    <p class="subtitle">从源码读懂 Agent Harness</p>
    <p class="lead">文件已经写入，程序却没来得及保存结果。<br class="wide">重启之后，Agent 还敢再写一次吗？</p>
    <p class="project">以开源桌面 Agent <a href="https://eidos.cn.com/" target="_blank" rel="noopener">Eidos</a> 的源码为主线。Eidos 让 Agent 在本地项目里读代码、改文件、运行命令，并负责审批、沙盒和中断恢复。</p>
    <div class="begin"><a class="primary" href="#c01">从第一篇读起　→</a><a class="quiet" href="#c09-demo">先看中断实验 <span>↗</span></a></div>
    <a class="resume" id="resume" hidden></a>
   </div>
   <figure class="cover"><img width="580" height="432" alt="同一次写入的两个中断窗口。写入前磁盘上没有文件，写入后已有内容，两种情况都只留下意图。" src="{imgurl(O/'figures'/'cover.svg')}"></figure></div>
   <div class="edition"><span>19 篇文章</span><span>9 组源码实验</span><span>6 个项目</span><span>1 个教学程序</span><span class="edition-time">2026 年 12 月版</span></div>
   <div class="catalog" id="catalog"><div class="cat-top"><h2>阅读目录</h2>
    <div class="routes" role="group" aria-label="选择阅读路线">
    <button data-route="all" aria-pressed="true">全部</button><button data-route="new" aria-pressed="false">快速入门</button>
    <button data-route="labs" aria-pressed="false">动手实验</button><button data-route="senior" aria-pressed="false">架构评审</button></div></div>'''
 for lo,hi,g,label,note in groups:
  s+=f'<div class="cat-group"><div class="group-title"><div>第{g}辑</div><h3>{label}</h3><p>{note}</p></div><div class="cat-links">'
  for n in range(lo,hi+1):
   t=titles[f'c{n:02}']
   s+=f'<a href="#c{n:02}" data-n="{n}"><i>{n:02}</i><span>{esc(t)}</span>'+('<small>交互</small>' if n in widgets else '')+'<b>→</b></a>'
  s+='</div></div>'
 s+='''</div>
 <div class="home-about"><h2>这套专栏的依据</h2><div><p>以 Eidos 的执行路径为主线，对照 Codex、DeepSeek Harness、LangGraph 和 Anthropic 的两项公开组件。所有源码链接都固定到具体版本。</p>
 <p>本机验证了 279 项 Eidos 定向测试、7 个 Eidos 实验、1 个 LangGraph 实验、1 个 DeepSeek Harness 选区实验和教学程序的 14 条测试。其他项目只读源码。未运行完整套件、真实模型对赛或 Windows 真机测试。</p>
 <div class="quick"><a href="#labs">实验手册 ↗</a><a href="#guide">术语与版本 ↗</a><a href="#quiz">十题自测 ↗</a><a href="evidence/sources.csv" data-file="evidence/sources.csv">源码索引 ↗</a></div></div></div></section>'''
 return s
def main():
 docs=''.join(render(n,k,f) for n,(k,f) in enumerate(zip(ids,files),1))
 assets=json.dumps(packages,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
 mark='''<svg viewBox="0 0 36 36" width="33" height="33" aria-hidden="true"><rect x="2" y="2" width="32" height="32" rx="8" fill="currentColor"/><path d="M10 10V26M26 10V26M10 18H16Q18 18 20 15L26 10M15 18Q19 18 21 22L26 26" stroke="#fdfaf2" fill="none" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>'''
 search='''<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/></svg>'''
 html=f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
 <meta name="color-scheme" content="light"><meta name="referrer" content="no-referrer">
 <title>一行补丁之后 · 从源码读懂 Agent Harness</title><style>{(HERE/'reader.css').read_text()}</style></head>
 <body><header><div class="bar"><a class="brand" href="#home">{mark}<span>一行补丁之后</span></a>
 <nav><a class="desk" href="#catalog">目录</a><a class="desk" href="#labs">实验手册</a><a class="desk" href="#guide">术语与源码</a>
 <button id="search-open" type="button" aria-label="站内搜索">{search}<span>搜索</span><kbd>/</kbd></button>
 <button id="size" type="button" aria-label="切换正文字号" title="切换正文字号">Aa</button>
 <button id="mobile-open" type="button" aria-label="展开目录">目录</button>
 </nav></div><div id="progress"></div></header>
 <main>{home()}<div class="reader"><aside class="shelf"><div class="sticky">{menu()}</div></aside><div class="entries">{docs}</div></div></main>
 <footer><span>一行补丁之后　/　Agent Harness</span><a href="#catalog">返回目录 ↑</a></footer>
 <dialog id="find"><div class="dialog-head"><strong>搜索专栏</strong><button data-close>关闭</button></div><label class="findrow">{search}<input id="query" type="search" placeholder="输入关键词，例如审批、重试、Goal" autocomplete="off" aria-label="搜索关键词"></label><div id="hits"></div></dialog>
 <dialog id="menu-dialog"><div class="dialog-head"><strong>阅读目录</strong><button data-close>关闭</button></div><nav class="shelf">{menu()}</nav></dialog>
 <dialog id="file-dialog"><div class="dialog-head"><strong id="filename">实验记录</strong><span><a id="save-file">保存文件</a><button data-close>关闭</button></span></div><div id="file-content"></div></dialog>
 <dialog id="image-dialog"><div class="dialog-head"><strong>图解</strong><span><button id="zoom" type="button">放大</button><button data-close>关闭</button></span></div><div id="picture"><img alt="放大图解"></div></dialog>
 <script type="application/json" id="library">{assets}</script>
 <script>{(HERE/'reader.js').read_text()}</script></body></html>'''
 (O/'index.html').write_text(html,encoding='utf-8')
 print('Built index.html',len(html.encode()),'bytes,',len(packages),'embedded sources and data files')
if __name__=='__main__':main()
