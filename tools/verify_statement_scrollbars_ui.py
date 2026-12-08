import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000';OUT=ROOT/'tmp/statement-scroll-ui';OUT.mkdir(exist_ok=True)
compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode();dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
rows=[dict(id='p'+str(i),root_id='p'+str(i),order_no='DEMO-'+str(i),project_name='演示项目 '+str(i),client_id='c1',billing_month='2026-11',first_billing_period={'month':'2026-11','number':1},client_short_name='演示客户',pricing_mode='fixed',currency='CNY',children=[],prices=[],word_count_matrix={},payload={'rates':[],'settlement':{}},statement_required=True) for i in range(60)]
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';import Finance from '/src/views/project/translation/CustomerFinance.vue';import Table from '/src/components/common/StatementProjectFinanceTable.vue';import {installTableScrollVisibility} from '/src/utils/tableScrollVisibility.js';import '/src/styles/tableScrollVisibility.css';const module=ref('translation'),rows=ROWS;window.demo={set(v){module.value=v}};createApp({render:()=>h('div',{id:'outer',style:'height:700px;overflow:auto;padding:20px'},[h('div',{style:'height:130px'},'客户项目区域 · 演示数据'),module.value==='translation'?h(Finance,{key:module.value,clientId:'c1',clientScope:true,statementClientView:true,initialMonth:'2026-11',managerQuery:{only_mine:false}}):h(Table,{key:module.value,module:module.value,rows,canWrite:false}),h('div',{style:'height:800px'},'下方对账单区域')])}).use(ElementPlus).use(createRouter({history:createWebHistory(),routes:[{path:'/scroll-test',component:{render:()=>null}}]})).mount('#app');installTableScrollVisibility();</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router')).replace('ROWS',json.dumps(rows,ensure_ascii=False))
errors=[]
def api(route):
 path=urlsplit(route.request.url).path
 result={'items':rows,'total':len(rows),'client_subtotals':[]} if path.endswith('/page') else {'items':[],'total':0,'revision':0}
 route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge');ctx=browser.new_context(viewport={'width':1450,'height':1000});ctx.add_init_script("localStorage.setItem('user_permissions','[]')");ctx.route(re.compile(r'^http://localhost:3000/api/'),api);ctx.route(BASE+'/scroll-test',lambda r:r.fulfill(content_type='text/html',body=html));page=ctx.new_page();page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/scroll-test')
 for module in ['translation','interpretation','annotation','recruitment']:
  page.evaluate('v=>demo.set(v)',module);table=page.locator('.el-table[data-native-table-scroll]');expect(table).to_have_count(1);expect(table.locator('.el-table__body tr').first).to_be_visible()
  page.wait_for_timeout(300)
  def position():return table.evaluate('(t)=>{const b=t.querySelector(".el-scrollbar__bar.is-horizontal");return {bottom:b.getBoundingClientRect().bottom-t.getBoundingClientRect().bottom,transform:b.style.transform}}')
  before=position()
  table.locator('.el-table__body-wrapper .el-scrollbar__wrap').evaluate('(e)=>e.scrollTop=450');page.locator('#outer').evaluate('(e)=>e.scrollTop=70');page.wait_for_timeout(120);after=position();assert abs(after['bottom']-before['bottom'])<1,(module,before,after)
  wrap=table.locator('.el-table__body-wrapper .el-scrollbar__wrap');wrap.evaluate('(e)=>e.scrollLeft=500');assert wrap.evaluate('(e)=>e.scrollLeft')>0
  page.screenshot(path=str(OUT/(module+'-stable-scroll.png')))
 assert not errors,errors
 browser.close()
print('PASS: four project tables with global scroll enhancement; native horizontal bars stable during inner and outer vertical scroll; horizontal scrolling works')
