"""真实口译财务操作菜单，全部接口模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
code=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',code).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;import Finance from '/src/views/project/interpretation/CustomerFinance.vue';createApp({render:()=>h(Finance)}).use(createRouter({history:createWebHistory(),routes:[{path:'/oral-finance-menu-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
rows=[dict(id=f'p{index}',client_id='c1',sub_client_id='s1',order_no=f'IP-DEMO-00{index}',project_name='演示'+mode,ready=True,revision=1,billing_month='2026-11',settlement_mode=mode,pricing_mode='fixed',directions=[],payload={'rates':[],'settlement':{'payment_method':mode,'tax_basis':'incl_tax'}},billing_totals={},received_totals={},payment_difference={},totals_excl_tax={},totals_incl_tax={}) for index,mode in enumerate(['special','sub_client'],1)]
def api(route):
 path=urlsplit(route.request.url).path
 data={'items':rows,'total':2} if path.endswith('/page') else {'items':[],'total':0,'users':[]}
 route.fulfill(json=data)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':950});errors=[]
 page.add_init_script("localStorage.setItem('user_id','menu-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read']));")
 page.on('pageerror',lambda e:errors.append(str(e)));page.route(BASE+'/api/**',api);page.route(BASE+'/oral-finance-menu-check',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/oral-finance-menu-check')
 for index in range(2):
  page.get_by_role('button',name='更多操作',exact=True).nth(index).click();menu=page.locator('.el-dropdown-menu:visible').last
  if index==0:
   expect(menu.get_by_role('menuitem')).to_have_count(2);expect(menu.get_by_text('特殊结算',exact=True)).to_be_visible();expect(menu.get_by_text('修改记录',exact=True)).to_be_visible()
  else:
   expect(menu.get_by_text('对账单',exact=True)).to_be_visible();expect(menu.get_by_text('发票',exact=True)).to_be_visible();expect(menu).not_to_contain_text('子客户');expect(menu.get_by_role('menuitem')).to_have_count(4);expect(menu).not_to_contain_text('报价单')
  menu.screenshot(path=str(ROOT/f'frontend/public/help/20261206/oral-finance-menu-{index}.png'),animations='disabled');page.keyboard.press('Escape')
 assert not errors,errors
 browser.close()
print('PASS: 特殊结算菜单统一入口；普通模式菜单为价格与付款、对账单、发票、修改记录')
