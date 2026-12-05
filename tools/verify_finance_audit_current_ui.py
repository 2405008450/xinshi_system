"""四类查账窗口实组件验收；全部API为演示数据，无业务写入。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]

def run():
 compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
 dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
 html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;import Translation from '/src/components/common/ProjectPaymentDialog.vue';import Business from '/src/components/common/BusinessFinanceLedgerDialog.vue';const module=ref('translation'),selected=ref('');window.setModule=m=>{module.value=m;selected.value=''};createApp({setup(){return()=>h('div',[h('p',{'aria-label':'价格弹窗目标',style:{display:'none'}},selected.value),module.value==='translation'?h(Translation,{key:module.value,modelValue:true,ledgerOnly:true,onEdit:row=>selected.value=row.id}):h(Business,{key:module.value,modelValue:true,module:module.value,onPrice:row=>selected.value=row.id})])}}).use(createRouter({history:createWebHistory(),routes:[{path:'/audit-current-test',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
 project={'id':'p1','root_id':'p1','order_no':'DEMO-261001-001','project_name':'演示项目','client_id':'c1','client_short_name':'演示客户','first_billing_period':{'month':'2026-10','number':1},'second_billing_period':{'month':'2026-12','number':2},'payment_method':'individual','billing_totals':{'CNY':'100'},'payload':{'rates':[],'settlement':{'payment_status':'unrecorded'}}}
 unit={**project,'ledger_kind':'statement','ledger_label':'演示对账单','ledger_board_id':'b1','ledger_anchor_id':'p1','ledger_root_ids':['p1'],'ledger_months':['2026-10'],'audit_projects':[project],'ledger_amounts':{'CNY':'100'},'ledger_orders':[{'order_no':project['order_no'],'project_name':project['project_name']}],'ledger_received_totals':{},'ledger_payment_difference':{'CNY':'-100'}}
 total={'client_count':1,'project_count':1,'unit_count':1};counts={key:total if key in ['total','unpaid'] else {} for key in ['total','paid','partial','full_difference','unpaid']}
 def api(r):
  if r.request.url.split('?')[0].endswith('/page'):result={'items':[unit],'total':1,'ledger_summary':{'collection_counts':counts,'invoice_totals':{'CNY':'100'},'unissued_totals':{'CNY':'100'}},'settlement_summary':{'billing_totals':{'CNY':'100'},'received_totals':{},'payment_difference_totals':{'CNY':'-100'}}}
  elif r.request.url.split('?')[0].endswith('/ledger'):result={'items':[project],'audit_units':[unit],'units':[],'covered_project_ids':['p1']}
  else:result={'items':[],'total':0,'allowed':False}
  r.fulfill(json=result)
 errors=[]
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1600,'height':1050});page.set_default_timeout(15000)
  page.add_init_script("localStorage.setItem('user_id','audit-current-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']))")
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.route(BASE+'/api/**',api);page.route(BASE+'/audit-current-test',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/audit-current-test')
  for module in ['translation','interpretation','annotation','recruitment']:
   page.evaluate('window.setModule',module)
   table=page.locator('.finance-audit-table');expect(table).to_be_visible()
   expect(table.get_by_role('columnheader',name='序号',exact=True)).to_be_visible()
   expect(table.get_by_role('columnheader',name='账单月份／账期',exact=False)).to_have_count(0)
   expect(table.get_by_role('columnheader',name='填写情况',exact=False)).to_have_count(0)
   summary=page.locator('.ledger-audit-summary');expect(summary).to_be_visible();assert summary.get_attribute('open') is None
   assert summary.bounding_box()['y']>=table.bounding_box()['y']+table.bounding_box()['height']
   expect(page.get_by_role('button',name='字段设置',exact=True)).to_be_visible()
   headers=table.locator('thead th.column-order-draggable');assert headers.count()>=5
   source=headers.nth(1);target=headers.nth(3);source.drag_to(target)
   page.get_by_role('button',name='字段设置',exact=True).click()
   settings=page.locator('.table-column-settings-popover:visible');expect(settings).to_be_visible()
   label=settings.get_by_text('账单月份／账期',exact=True);label.click();page.keyboard.press('Escape')
   expect(table.get_by_role('columnheader',name='账单月份／账期',exact=False)).to_be_visible()
   page.get_by_role('button',name='价格与付款',exact=True).click()
   expect(page.get_by_label('价格弹窗目标')).to_have_text('p1')
   expect(table).to_be_visible();assert page.url==BASE+'/audit-current-test'
   table.locator('.el-scrollbar__wrap').first.evaluate('(e)=>e.scrollLeft=0')
   page.screenshot(path=str(ROOT/f'frontend/public/help/20261205/audit-current-{module}.png'),animations='disabled')
  assert not errors,errors;browser.close()
 print('PASS: 四类查账序号、字段默认隐藏与勾选、表头拖动、统计合并下置且默认折叠、价格事件保留窗口与路由')
if __name__=='__main__':run()
