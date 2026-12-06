"""四类查账点击编号原地打开指定对账单；全部接口模拟，无业务写入。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]

def run():
 compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
 dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
 html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;import Translation from '/src/components/common/ProjectPaymentDialog.vue';import Business from '/src/components/common/BusinessFinanceLedgerDialog.vue';const module=ref('translation'),selected=ref('');window.setModule=m=>{module.value=m;selected.value=''};createApp({setup(){return()=>h('div',[h('p',{'aria-label':'价格弹窗目标',style:{display:'none'}},selected.value),module.value==='translation'?h(Translation,{key:module.value,modelValue:true,ledgerOnly:true,onEdit:row=>selected.value=row.id}):h(Business,{key:module.value,modelValue:true,module:module.value,onPrice:row=>selected.value=row.id})])}}).use(createRouter({history:createWebHistory(),routes:[{path:'/audit-current-test',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
 project={'id':'p1','root_id':'p1','order_no':'DEMO-261001-001','project_name':'演示项目','client_id':'c1','client_short_name':'演示客户','first_billing_period':{'month':'2026-10','number':1},'second_billing_period':{'month':'2026-12','number':2},'billing_month':'2026-10','settlement_mode':'individual','payment_method':'individual','billing_totals':{'CNY':'100'},'payload':{'rates':[],'settlement':{'payment_status':'unrecorded'}}}
 unit={**project,'ledger_kind':'statement','ledger_label':'演示对账单','ledger_board_id':'b1','ledger_anchor_id':'p1','ledger_root_ids':['p1'],'ledger_months':['2026-10'],'audit_projects':[project],'ledger_amounts':{'CNY':'100'},'ledger_orders':[{'order_no':project['order_no'],'project_name':project['project_name']}],'ledger_received_totals':{},'ledger_payment_difference':{'CNY':'-100'}}
 statement={'company':'演示公司','title':'对账单','client_name':'演示客户','month':'2026-10','months':['2026-10'],'rows':[],'totals':{'CNY':'100'},'pending':[],'settings':{}}
 board={'id':'b1','number':'TB-DEMO-001','name':'演示对账单','status':'active','removed_projects':[],'month':'2026-10','months':['2026-10'],'mode':'individual','statement':statement}
 other_board={**board,'id':'b2','name':'另一张不应打开的对账单','number':'TB-DEMO-002'}
 other_project={**project,'id':'p2','root_id':'p2','order_no':'DEMO-261001-002','project_name':'独立项目'}
 other_unit={**unit,'id':'unit2','ledger_kind':'project','ledger_label':'独立项目','audit_projects':[other_project]}
 total={'client_count':1,'project_count':1,'unit_count':1};counts={key:total if key in ['total','unpaid'] else {} for key in ['total','paid','partial','full_difference','unpaid']}
 def api(r):
  if '/statement-workspace/project/' in r.request.url or '/translation-statement-workspaces/c1' in r.request.url:result={'client_id':'c1','client_name':'演示客户','revision':0,'documents':[other_board,board],'payload':{'tasks':{},'boards':{}},'pending_tasks':[],'pending':[],'candidates':[project],'history':[]}
  elif r.request.url.split('?')[0].endswith('/page'):result={'items':[unit,other_unit],'total':2,'ledger_summary':{'collection_counts':counts,'invoice_totals':{'CNY':'100'},'unissued_totals':{'CNY':'100'}},'settlement_summary':{'billing_totals':{'CNY':'100'},'received_totals':{},'payment_difference_totals':{'CNY':'-100'}}}
  elif r.request.url.split('?')[0].endswith('/ledger'):result={'items':[project,other_project],'audit_units':[unit,other_unit],'units':[],'covered_project_ids':['p1']}
  elif r.request.url.split('?')[0].endswith('/clients'):result={'items':[{'id':'c1','short_name':'演示客户','name':'演示客户'}],'total':1}
  elif r.request.url.split('?')[0].endswith('/summary'):result={'items':[{'client_id':'c1','count':1,'people':[]}],'people':[]}
  else:result={'items':[],'total':0,'allowed':False}
  r.fulfill(json=result)
 errors=[]
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1600,'height':1050});page.set_default_timeout(15000)
  page.add_init_script("localStorage.setItem('user_id','audit-current-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']))")
  page.on('pageerror',lambda e:(errors.append(str(e)),print('JSERROR',e.stack,flush=True)))
  page.route(BASE+'/api/**',api);page.route(BASE+'/audit-current-test',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/audit-current-test')
  for module in ['translation','interpretation','annotation','recruitment']:
   print('checking',module,flush=True)
   page.evaluate('window.setModule',module)
   table=page.locator('.finance-audit-table');expect(table).to_be_visible()
   expect(table.locator('td[rowspan="2"]').filter(has_text='演示客户')).to_be_visible()
   before=page.url
   table.get_by_role('button',name='演示对账单',exact=True).click()
   popup=page.locator('.customer-statement-dialog:visible') if module=='translation' else page.locator('.interpretation-statement-dialog:visible')
   expect(popup).to_be_visible()
   expect(popup.locator('[data-statement-board="b1"]')).to_be_visible()
   expect(popup.locator('[data-statement-board="b2"]')).to_have_count(0)
   expect(popup.locator('.statement-paper:visible').first).to_be_visible()
   assert page.url==before
   expect(table).to_be_visible()
   page.screenshot(path=str(ROOT/f'frontend/public/help/20261205/audit-statement-local-{module}.png'),animations='disabled')
   # 标题可拖动、关闭后查账表仍在，重新打开恢复预设位置。
   rect=popup.bounding_box()
   page.mouse.move(rect['x']+200,rect['y']+18);page.mouse.down();page.mouse.move(rect['x']+220,rect['y']+28);page.mouse.up()
   assert popup.bounding_box()['x']>=0
   popup.get_by_role('button',name='关闭窗口',exact=True).click()
   expect(popup).to_have_count(0);expect(table).to_be_visible();assert page.url==before
   table.get_by_role('button',name='演示对账单',exact=True).click();expect(popup).to_be_visible()
   assert abs(popup.bounding_box()['x']-rect['x'])<2
   popup.get_by_role('button',name='关闭窗口',exact=True).click();expect(popup).to_have_count(0)
   page.get_by_role('tab',name='追账',exact=True).click()
   expect(table.locator('td[rowspan="2"]').filter(has_text='演示客户')).to_be_visible()
   table.get_by_role('button',name='演示对账单',exact=True).click();expect(popup).to_be_visible();expect(popup.locator('.statement-paper:visible').first).to_be_visible()
   popup.get_by_role('button',name='关闭窗口',exact=True).click();expect(popup).to_have_count(0)
   assert page.url==before
  assert not errors,errors;browser.close()
 print('PASS: 四类查账点击指定对账单原地弹窗、路由与查账表保留、关闭返回、拖动及重开复位')
if __name__=='__main__':run()
