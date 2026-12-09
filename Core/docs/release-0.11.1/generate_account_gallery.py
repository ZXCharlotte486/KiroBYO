#!/usr/bin/env python3
"""Build the offline 44-case gallery from this checkout, without API access."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, re

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
UI = CORE / 'ui'
info = json.loads((CORE / 'BUILD_INFO.json').read_text(encoding='utf-8'))
fixtures = json.loads((CORE / 'tests/fixtures/account_gallery_110.json').read_text(encoding='utf-8'))
locale = json.loads((CORE / 'src/kiro_byo/locales/zh-CN.json').read_text(encoding='utf-8'))
assert len(fixtures) == 43
# The original fixtures are illustrative. Current service timestamps use epoch seconds.
for c in fixtures:
    r = c['row']
    if isinstance(r.get('updated_at'), str):
        r['updated_at'] = datetime.fromisoformat(r['updated_at']).replace(tzinfo=timezone.utc).timestamp()
    r.setdefault('query_capability', 'unsupported' if r['state']=='unsupported' else 'account')
    u = r.setdefault('local_usage', {'completed_rounds': 0})
    u.setdefault('recording_enabled', True)
    u.setdefault('source', 'retained_records')
    # Sample the current record projection without pretending these are live calls.
    if u.get('completed_rounds'):
        u.setdefault('from', r['updated_at']-3600)
        u.setdefault('to', r['updated_at']-60)
# Show newly supported retained-record metadata using the existing partial-usage case.
u = fixtures[41]['row']['local_usage']
u['reported_rounds'] = {'input_tokens':1}
u['unassigned_turns'] = 1
fixtures[41]['desc'] += '；演示字段上报覆盖率与历史未分配提示。'

def js_json(x):
    return json.dumps(x, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')

def source(name):
    return (UI/name).read_text(encoding='utf-8')

def script(name):
    return re.sub(r'^export ', '', re.sub(r'^import .*\n', '', source(name), flags=re.M), flags=re.M)

def css(name):
    s = source(name)
    return s[s.index('`')+1:s.rindex('`')]

sources = ['records_sync.mjs','account_view.mjs','styles.mjs','workspace.mjs']
manifest = {n:hashlib.sha256((UI/n).read_bytes()).hexdigest() for n in sources}
# Production account component and styles are included verbatim except module syntax.
# The outer browser gallery uses its own host theme tokens and height; it is not Electron.
intro = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'"><title>Kiro BYO 0.11.1 · 账户界面图鉴</title><style>'''
outer = '''*{box-sizing:border-box}body{margin:0;font:14px/1.5 system-ui,"Microsoft YaHei",sans-serif;background:#e9edf4;color:#455063}body.dark{background:#171d28;color:#e1e6ee}button{font:inherit;cursor:pointer;color:inherit}.gallery-head{padding:18px 24px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}.gallery-head h1{font-size:23px;margin:0}.gallery-head p{font-size:12px;margin:5px 0}.controls{display:flex;gap:8px}.controls button{border:1px solid #a5afc0;border-radius:8px;padding:7px 10px;background:transparent}.gallery-layout{display:grid;grid-template-columns:270px minmax(0,1fr);gap:14px;padding:0 24px 24px}.gallery-menu{max-height:calc(100vh - 125px);overflow:auto;padding:8px;border:1px solid #a5afc080;border-radius:12px}.gallery-menu h3{margin:14px 8px 5px;font-size:12px;opacity:.7}.gallery-menu button{display:block;width:100%;border:0;background:transparent;text-align:left;padding:9px 10px;border-radius:7px}.gallery-menu button.active{background:#4f71942b;font-weight:650}.gallery-case{margin-bottom:18px;min-width:0}.gallery-case h2{font-size:18px;margin:0 0 3px}.gallery-desc{font-size:12px;margin:5px 0 12px}.gallery-root{--bg:#e9edf4;--text:#4b5465;--accent:#486b96;--accent-fg:#fff;--border:#d9dfe8;--card:#fff;--panel:#e9edf4;--input:#fff;--ok:#659467;--warn:#bc924e;--danger:#bc6268;height:740px;min-width:0;border-radius:12px}.dark .gallery-root{--bg:#171d28;--text:#dbe3f1;--accent:#84a8d9;--accent-fg:#171d28;--border:#394657;--card:#202938;--panel:#293448;--input:#202938;--ok:#8cba92;--warn:#e2b567;--danger:#f09b9d}.gallery-root .ka-account-page{height:100%;padding:0;display:flex;flex-direction:column;gap:12px;overflow:auto}.gallery-root .ka-account-status{display:flex;flex-direction:column;min-height:0;flex:1 1 auto}.gallery-root .ka-panel-body{display:flex;flex-direction:column;flex:1 1 auto;min-height:0;min-width:0}.gallery-root .ka-account-workspace{min-height:400px}.gallery-note{font-size:11px;opacity:.8;margin:5px 0}.all .gallery-root{height:740px}@media(max-width:850px){.gallery-layout{grid-template-columns:1fr;padding:0 12px 12px}.gallery-menu{max-height:185px}.gallery-head{padding:12px}.gallery-root{height:880px}}'''
body = '''</style></head><body><header class="gallery-head"><div><h1>Kiro BYO · 44 种账户界面图鉴</h1><p>0.11.1 · BUILD_ID · 当前源码渲染器 / 离线模拟数据 · 不请求 API</p><p>厂商名称仅用于展示数据结构；不代表实际账户、接口或商业套餐已经认证。</p></div><div class="controls"><button id="theme">深色模式</button><button id="all">展开全部</button></div></header><div class="gallery-layout"><nav class="gallery-menu" id="menu"></nav><main id="main"></main></div><script>'''.replace('BUILD_ID',info['build_id'])
wrapper = r'''
let selected=0,all=false;
function h(tag,props,...children){const svg=['svg','circle','path'].includes(tag);const el=svg?document.createElementNS('http://www.w3.org/2000/svg',tag):document.createElement(tag);for(const [k,v] of Object.entries(props||{})){if(v==null||k==='key')continue;if(k==='className'){el.setAttribute('class',v);continue}if(k==='onClick'){el.addEventListener('click',v);continue}if(k==='style'){Object.assign(el.style,v);continue}if(k==='disabled'){el.disabled=!!v;continue}const attr=({strokeWidth:'stroke-width',strokeDasharray:'stroke-dasharray',strokeDashoffset:'stroke-dashoffset',strokeLinecap:'stroke-linecap'})[k]||k;el.setAttribute(attr,String(v))}for(const c of children.flat(Infinity)){if(c==null||c===false||c===true)continue;el.append(c instanceof Node?c:document.createTextNode(String(c)))}return el}
const tr=(k,vars={})=>{let v=locale[k]||k;for(const [x,y] of Object.entries(vars))v=v.replaceAll('{'+x+'}',String(y));return v};const nfmt=v=>{const n=Number(v||0);return Number.isFinite(n)?n.toLocaleString('zh-CN'):'0'};
const when=ts=>{const stamp=Number(ts),date=new Date(stamp*1000);return !stamp||!Number.isFinite(date.getTime())?'—':date.toLocaleString('zh-CN',{hour:'2-digit',minute:'2-digit',second:'2-digit'})};
function select(i){selected=i;all=false;render();window.scrollTo(0,0)}
function render(){const menu=document.getElementById('menu');menu.replaceChildren();let last='';cases.forEach((c,i)=>{if(last!==c.group){menu.append(h('h3',null,c.group));last=c.group}menu.append(h('button',{className:i===selected&&!all?'active':'',onClick:()=>select(i)},String(i+1).padStart(2,'0')+' · '+c.title))});menu.append(h('button',{className:selected===cases.length&&!all?'active':'',onClick:()=>select(cases.length)},(cases.length+1)+' · 未配置供应商'));
const main=document.getElementById('main');main.replaceChildren();main.className=all?'all':'';const indices=all?Array.from({length:cases.length+1},(_,i)=>i):[selected];for(const i of indices){const c=cases[i],row=c?.row||null,accounts=row?[row,...cases.filter((x,j)=>j!==i&&x.group===c.group).slice(0,2).map(x=>x.row)]:[];const metrics=h('div',{className:'ka-metrics'},...['已配置供应商','支持账户查询','查询成功','查询异常'].map((k,j)=>h('div',{className:'ka-metric'},h('div',{className:'k'},k),h('div',{className:'v'},[accounts.length,accounts.filter(x=>x.query_capability!=='unsupported').length,accounts.filter(x=>x.state==='ok').length,accounts.filter(x=>x.state==='error').length][j]))));const args={h,tr,tOptional:(k,f)=>locale[k]||f,nfmt,when,locale:'zh-CN',account:row,accounts,onSelect:id=>select(cases.findIndex(x=>x.row.provider_id===id)),onRefresh:()=>{document.getElementById('feedback-'+i).textContent='模拟刷新：未发送网络请求'},emptyMessage:'暂无已配置供应商'};const view=accountView(args);main.append(h('section',{className:'gallery-case','data-case':i+1},h('h2',null,String(i+1).padStart(2,'0')+' · '+(c?.title||'未配置供应商')),h('p',{className:'gallery-desc'},c?c.row.provider_name+'｜'+c.desc:'未配置供应商时保留刷新入口与空态。'),h('div',{className:'ka-root gallery-root','data-ka-scheme':document.body.classList.contains('dark')?'dark':'light'},h('div',{className:'ka-page ka-account-page'},metrics,h('div',{className:'ka-panel fill ka-account-status'},h('div',{className:'ka-panel-body'},view)))),h('div',{className:'gallery-note',id:'feedback-'+i},'模拟数据 · 当前 0.11.1 账户渲染器 · 非真实账户')))}document.getElementById('all').textContent=all?'返回单例':'展开全部'}
document.getElementById('theme').onclick=()=>{document.body.classList.toggle('dark');document.getElementById('theme').textContent=document.body.classList.contains('dark')?'浅色模式':'深色模式';render()};document.getElementById('all').onclick=()=>{all=!all;render()};render();
'''
output = intro + css('styles.mjs') + '\n' + css('workspace.mjs') + '\n' + outer + body + '\n// UI source SHA-256: '+js_json(manifest)+'\n'+script('records_sync.mjs')+'\n'+script('account_view.mjs')+'\nconst cases='+js_json(fixtures)+';\nconst locale='+js_json(locale)+';\n'+wrapper+'\n</script></body></html>\n'
(HERE/'Kiro_BYO_Account_Gallery_Aligned.html').write_text(output, encoding='utf-8', newline='\n')
print(f'Generated {len(fixtures)+1} cases for {info["build_id"]}')
