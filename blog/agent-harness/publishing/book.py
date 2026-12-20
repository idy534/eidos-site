"""Render the editorial print edition with Chrome, a linked contents page and embedded labs."""
from pathlib import Path
import json,os,sys,re,zipfile,io
from bs4 import BeautifulSoup
from html import escape as esc
from playwright.sync_api import sync_playwright
import pymupdf as fitz
import build_reader as reader
from build_reader import O,files,ids,titles,short,groups,imgurl,group
B=Path(__file__).resolve().parent
WORK=Path(os.environ.get('B',B/'output'));WORK.mkdir(exist_ok=True)
contents='<h1>阅读目录</h1>'
def toc(title,key,num):
    return f'<a class="line" data-ref="{key}" href="https://link.harness.invalid/{key}"><i>{num}</i><span>{esc(title)}</span><b></b></a>'
for first,last,num,title,desc in groups:
    contents+=f'<div class="section-key"><span>第{num}辑　{title}</span></div>'
    for i in range(first,last+1):
        k=ids[i-1];contents+=toc(titles[k],k,f'{i:02}')
contents+='<div class="section-key"><span>附录　实验与资料</span></div>'
contents+=toc(titles['labs'],'labs','A')+toc(titles['guide'],'guide','B')+toc(titles['quiz'],'quiz','C')+toc('随书程序与原始记录','resources','D')
cover=f'''<section class="sheet cover"><div class="over"><span>AGENT HARNESS</span><span>2026  /  12</span></div>
<h1>一行补丁之后</h1><h2>从源码读懂 Agent Harness</h2>
<div class="begin">文件已经写入，程序却没来得及保存结果。<br>重启之后，Agent 还敢再写一次吗？</div>
<img src="{imgurl(O/'figures/cover.svg')}" alt="两次不同的中断">
<div class="cover-bottom"><span>19 篇文章　·　9 组源码实验　·　1 个教学程序</span><a href="https://link.harness.invalid/contents">进入目录　→</a></div></section>'''
sections=''
for i,(k,f) in enumerate(zip(ids,files),1):
    section=BeautifulSoup(reader.render(i,k,f),'html.parser')
    root=section.find('div',class_='story')
    for e in root.select('.widget,.copy'):e.decompose()
    for a in root.find_all('a'):
        if 'data-file' in a.attrs:a['href']='https://link.harness.invalid/resources'
        if a['href'].startswith('#'):a['href']='https://link.harness.invalid/'+a['href'].lstrip('#')
        if a['href'].endswith('/home'):a['href']='https://link.harness.invalid/contents'
    for b in root.find_all('button'):b.unwrap()
    part='第'+group(i)[2]+'辑　/　'+group(i)[3] if i<20 else '附录　/　实验与资料'
    n=f'{i:02}' if i<20 else 'A' if i==20 else 'B' if i==21 else 'C'
    intro=f'<div class="start"><div class="series"><i>{n}</i>{part}</div><h1>{esc(titles[k])}</h1></div>'
    sections+=f'<section data-key="{k}" data-title="{esc(titles[k])}" data-label="{n}  /  {esc(short[i-1])}">'+intro+root.decode_contents()+'</section>'
sections+='''<section data-key="resources" data-title="随书程序与原始记录" data-label="D  /  资料索引">
<div class="start"><div class="series"><i>D</i>附录　/　实验与资料</div><h1>随书程序与原始记录</h1></div>
<p>本书附带一个名为 <code>experiments.zip</code> 的压缩包。支持 PDF 附件的阅读器可以从附件面板保存它，包内也有完整的离线网页。如果阅读器没有附件面板，可在专栏目录中找到同一套文件，或在离线网页里点开并单独保存。源码行号链接指向固定 GitHub 版本，打开时需要网络。</p>
<h2>一个晚上怎样读完最重要的部分</h2>
<p>先读<a href="https://link.harness.invalid/c01">两字节实验</a>，再看<a href="https://link.harness.invalid/c09">写文件时的四个中断点</a>。读完<a href="https://link.harness.invalid/c17">恢复粒度对照</a>后，运行<a href="https://link.harness.invalid/c19">最后一篇的教学程序</a>。把模型改成始终说“已完成”，验证验收器依旧能发现缺失的文件。</p>
<h2>附件中的路径</h2>
<div class="table-wrap"><table><thead><tr><th>主题</th><th>程序</th><th>结果</th></tr></thead><tbody>'''
for text,py,record in [
 ('目标验收','goal_probe','goal'),('执行轨迹','trace_probe','trace'),('上下文预算','budget_probe','budgets'),('压缩切点','deepseek_probe','cut'),('中断恢复','crash_probe','crash'),('事件投递','outbox_probe','outbox'),('多根回退','roots_probe','roots'),
 ('判分与 CLI','checks_probe','checks'),('图中断实验','graph_probe','graph'),('教学程序','mini_harness','mini')]:
    ext='mjs' if py=='deepseek_probe' else 'py'
    sections+=f'<tr><td>{text}</td><td><code>labs/{py}.{ext}</code></td><td><code>evidence/{record}.json</code></td></tr>'
sections+='''</tbody></table></div><p>测试清单以 <code>selection.txt</code> 结尾，测试明细以 <code>tests.json</code> 结尾。教学程序另有 <code>labs/test_mini_harness.py</code> 和 <code>evidence/mini-tests.txt</code>。</p>
<p>从 <code>evidence/sources.csv</code> 查篇目与源码行。<code>evidence/revisions.json</code> 记录每个项目版本，<code>evidence/paired-eval.csv</code> 是一张空白配对试验表。具体方法见<a href="https://link.harness.invalid/labs">附录 A</a>。</p></section>'''
html=f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>一行补丁之后</title><style>{(B/'book.css').read_text()}</style></head><body><div id="print">{cover}</div><div id="staging"><div class="sheet"><div class="page-content"></div></div></div><div style="display:none" id="navigation">{contents}</div><div style="display:none" id="data">{sections}</div><script>{(B/'book.js').read_text()}</script></body></html>'''
(WORK/'print-raw.html').write_text(html,encoding='utf-8')
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ.get('CHROME','/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),headless=True)
    pg=b.new_page(viewport={'width':1000,'height':1190},offline=True)
    pg.on('pageerror',lambda e:print('PAGE ERROR',e))
    pg.emulate_media(media='print')
    pg.goto((WORK/'print-raw.html').as_uri(),wait_until='load')
    d=pg.evaluate('paginate()')
    (WORK/'layout.json').write_text(json.dumps(d,indent=2,ensure_ascii=False))
    print('pages',d['count'],'issues',d['issues'],'toc',d['overflow'],'sparse',[(t['n'],t['fill']) for t in d['info'] if t['fill']<65],flush=True)
    if d['issues']:sys.exit(3)
    pg.pdf(path=str(WORK/'raw.pdf'),prefer_css_page_size=True,print_background=True,tagged=True)
    b.close()
doc=fitz.open(str(WORK/'raw.pdf'))
assert len(doc)==d['count'],(len(doc),d['count'])
dest={key:meta['page']-1 for key,meta in d['heads'].items()}
ext=internal=0
for page in doc:
    for link in page.get_links():
        uri=link.get('uri','')
        if uri.startswith('https://link.harness.invalid/'):
            k=uri.split('/')[-1]
            if not k:raise ValueError(uri)
            link.pop('uri')
            link.update(kind=fitz.LINK_GOTO,page=dest[k],to=fitz.Point(0,0),zoom=0)
            page.update_link(link);internal+=1
        elif uri.startswith('https://github.com/'):ext+=1
        else:raise ValueError(('unexpected link',link))
outline=[[1,'一行补丁之后',1],[1,'阅读目录',2]]
for i,(key,meta) in enumerate(d['heads'].items()):
    if key=='contents':continue
    g=next((g for g in groups if g[0]==i),None)
    if g: outline.append([1,'第'+g[2]+'辑　'+g[3],meta['page']])
    if key=='labs':outline.append([1,'附录',meta['page']])
    outline.append([2,(f'{i:02}　' if key.startswith('c') else '')+meta['label'],meta['page']])
doc.set_toc(outline)
doc.set_metadata(dict(title='一行补丁之后 · 从源码读懂 Agent Harness',subject='Eidos 源码、故障实验与实现对照',keywords='Agent Harness, Eidos, Codex, DeepSeek Harness, LangGraph'))
zipdata=io.BytesIO()
with zipfile.ZipFile(zipdata,'w',zipfile.ZIP_DEFLATED) as z:
    for key in reader.packages:z.write(O/key,key)
    for key in ('LABS.md','GUIDE.md','PRACTICE.md','index.html'):z.write(O/key,key)
    z.writestr('README.md',(O/'README.md').read_text().replace('[打印版 PDF](Agent-Harness.pdf)','打印版即本附件所在的 PDF'))
    for sub in ('chapters','figures','publishing'):
        for f in sorted((O/sub).glob('*')):
            if f.is_file() and not f.name.startswith('.') and f.suffix in {'.md','.svg','.css','.py','.js','.txt'}:z.write(f,f.relative_to(O).as_posix())
doc.embfile_add('experiments.zip',zipdata.getvalue(),filename='experiments.zip',desc='Offline examples, test results, Markdown and diagrams')
doc.save(str(O/'Agent-Harness.pdf'),garbage=4,deflate=True)
print('saved',len(doc),'pages',internal,'internal links',ext,'source link regions',len(outline),'bookmarks')
doc.close()
