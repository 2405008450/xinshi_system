"""真实对账单工具栏布局及交互检查；业务接口均使用演示数据。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;import Dialog from '/src/components/common/InterpretationStatementDialog.vue';createApp({render:()=>h(Dialog,{modelValue:true,projectId:'p1',module:MODULE,initialMode:'sub_client',initialMonths:['2026-11'],projects:[{id:'p1',order_no:'IP-DEMO-001',billing_month:'2026-11',settlement_mode:'sub_client'}]})}).use(createRouter({history:createWebHistory(),routes:[{path:'/statement-toolbar-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
project=dict(id='p1',client_id='c1',order_no='IP-DEMO-001',project_name='合并结算演示项目',billing_month='2026-11',settlement_mode='sub_client',project_status='ended',ready=True,revision=1,directions=[],pricing_mode='fixed',payload={'settlement':{'payment_method':'sub_client','tax_basis':'incl_tax'},'rates':[]},billing_totals={'CNY':'100.00'},totals_incl_tax={'CNY':'100.00'})
paper=dict(company='演示公司',title='对账单',client_name='演示客户',month='2026-11',months=['2026-11'],issue_date='2026-12-06',settings={},rows=[],totals={'CNY':'100.00'},pending=[],private_settings_available=False)
board=dict(id='b1',name='2026-11 对账单',number='IB-DEMO-001',status='active',mode='sub_client',months=['2026-11'],removed_projects=[],statement=paper)
state=dict(client_id='c1',client_name='演示客户',revision=1,mode='sub_client',documents=[board],candidates=[project],pending=[],history=[],private_settings_editable=False)
def api(route):
 path=urlsplit(route.request.url).path
 if path.endswith('/statement-workspace/project/p1'):data=state
 elif path.endswith('/project/p1'):data=project
 elif path.endswith('/page'):data={'items':[project],'total':1}
 else:data={'items':[],'users':[],'documents':[],'total':0}
 route.fulfill(json=data)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge')
 for module in ['interpretation','annotation','recruitment']:
  page=browser.new_page(viewport={'width':1600,'height':1050});errors=[]
  page.add_init_script("localStorage.setItem('user_id','toolbar-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read','finance:write']));")
  page.on('pageerror',lambda e:errors.append(str(e)));page.route(BASE+'/api/**',api)
  page.route(BASE+'/statement-toolbar-check',lambda r:r.fulfill(content_type='text/html',body=html.replace('MODULE',json.dumps(module))))
  page.goto(BASE+'/statement-toolbar-check');dialog=page.locator('.interpretation-statement-dialog:visible');expect(dialog).to_be_visible()
  panel=dialog.locator('.oral-customer-projects');panel.locator('summary').first.click()
  settings=panel.get_by_role('button',name='显示设置',exact=True);expect(settings).to_be_visible()
  expect(dialog.get_by_role('button',name='显示设置',exact=True)).to_have_count(1)
  generate=panel.get_by_role('button',name='生成对账单',exact=True)
  a,b=settings.bounding_box(),generate.bounding_box();assert abs(a['y']-b['y'])<3 and a['x']>b['x']
  assert panel.locator('.project-month-toolbar').bounding_box()['y']<a['y']<panel.locator('.statement-output-toolbar').bounding_box()['y']
  expect(dialog.locator('h4').filter(has_text='演示客户 ·')).to_have_count(0)
  settings.click();popover=page.locator('.el-popover:visible');expect(popover.get_by_text('显示栏目',exact=True)).to_be_visible()
  popover.locator('label.el-checkbox').filter(has_text='备注').click();expect(popover.get_by_label('备注',exact=True)).not_to_be_checked()
  page.screenshot(path=str(ROOT/f'frontend/public/help/20261206/statement-toolbar-settings-{module}.png'),animations='disabled')
  popover.get_by_role('button',name='关闭窗口',exact=True).click();expect(popover).not_to_be_visible();panel.get_by_role('button',name='导出 / 打印 ▾',exact=True).click()
  menu=page.locator('.el-dropdown-menu:visible');expect(menu.get_by_text('全部下载 Excel',exact=True)).to_be_visible();expect(menu.get_by_text('全部打印',exact=True)).to_be_visible();panel.locator('.project-month-toolbar>span').click()
  page.screenshot(path=str(ROOT/f'frontend/public/help/20261206/statement-toolbar-{module}.png'),animations='disabled')
  page.set_viewport_size({'width':680,'height':900});expect(settings).to_be_visible()
  bounds=dialog.bounding_box();assert bounds['x']>=0 and bounds['x']+bounds['width']<=681
  assert not errors,errors
  page.close()
 browser.close()
print('PASS: 三类项目工具栏位置、显示设置、导出菜单、小屏窗口及重复标题移除')
