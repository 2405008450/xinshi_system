"""四类项目查账追账：高级筛选、订单号及客户简称，全部模拟接口。"""
import json,re,os
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE=os.environ.get('XINSHI_UI_TEST_BASE','http://127.0.0.1:3000')
CID='22222222-2222-4222-8222-222222222222'
def run():
 compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
 dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
 prefix='<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:20px;font-family:Arial}</style><div id="app"></div><script type="module">import {createApp,h} from '+dep('vue')+';import {createRouter,createWebHistory} from '+dep('vue-router')+';'
 suffix=".use(createRouter({history:createWebHistory(),routes:[{path:'/finance-ledger-test',component:{render:()=>null}}]})).mount('#app')</script>"
 errors=[]
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge')
  for module,prefix_no in [('translation','TP'),('interpretation','IP'),('annotation','AP'),('recruitment','HP')]:
   numbers=[prefix_no+'-261205-001',prefix_no+'-261205-002']
   rows=[{'id':'p'+str(i),'root_id':'p'+str(i),'order_no':numbers[i-1],'project_name':'演示项目'+str(i),'client_id':CID,'client_name':'不应显示的客户全称','client_short_name':'演示简称','client_manager_name':'演示经理','billing_month':'2026-12','settlement_mode':'monthly','ledger_word_count_filled':i==1,'ledger_unit_price_filled':i==1,'statement_required':True,'statement_status':[{'id':'valid','number':'演示有效单'}] if i==1 else [],'billing_totals':{'CNY':'100'},'received_totals':{},'payment_difference':{'CNY':'-100'},'payload':{'settlement':{'statement_required':True,'payment_method':'monthly','payment_status':'unrecorded'},'rates':[{'quantity':0 if i==1 else None,'amount':2 if i==1 else None}]}} for i in [1,2]]
   ledger_rows=[{**rows[0],'order_no':'IB-NOT-ORDER','project_name':'演示合并账单','ledger_label':'演示合并账单','ledger_orders':[{'order_no':number,'project_name':'演示项目'} for number in numbers],'ledger_amounts':{'CNY':'200'},'ledger_received_totals':{},'ledger_payment_difference':{'CNY':'-200'},'payment_status':'unpaid'}]
   state={'ledger':False}
   def api(route):
    path=urlsplit(route.request.url).path;params=parse_qs(urlsplit(route.request.url).query)
    if path.endswith('/page'):data={'items':ledger_rows if module=='translation' and state['ledger'] else rows,'total':len(ledger_rows) if module=='translation' and state['ledger'] else len(rows),'invoice_filter_applied':True}
    elif path.endswith('/ledger'):data={'items':rows,'units':[{'id':'unit','name':'演示合并账单','client_id':CID,'client_name':'不应显示的客户全称','mode':'monthly','project_ids':['p1','p2'],'months':['2026-12'],'paid_full':False,'billing_totals':{'CNY':'200'},'payment_difference':{'CNY':'-200'}}],'covered_project_ids':['p1','p2']}
    elif path.endswith('/progress'):data={'documents':[{'id':'valid','name':'演示有效单','status':'active','project_ids':['p1']}]}
    elif path.endswith('/clients'):data={'items':state.get('clients') or [{'id':CID,'name':'不应显示的客户全称','short_name':'演示简称','code':'DEMO-A'},{'id':'c2','name':'另一个客户全称','short_name':'另一简称','code':'DEMO-B'}],'total':len(state.get('clients') or [1,2])}
    elif path.endswith('/summary'):data={'items':[{'client_id':CID,'count':2,'people':[]},{'client_id':'c2','count':0,'people':[]}],'people':[]}
    else:data={'items':[],'total':0,'allowed':False,'documents':[]}
    route.fulfill(json=data)
   def mount(component,props):
    state['ledger']=component in ['ProjectPaymentDialog','BusinessFinanceLedgerDialog']
    page=browser.new_page(viewport={'width':1600,'height':1150});page.set_default_timeout(15000)
    page.add_init_script("localStorage.setItem('user_id','ledger-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:write']));")
    html=prefix+f"import Component from '/src/components/common/{component}.vue';createApp({{setup(){{return()=>h(Component,{json.dumps(props)})}}}})"+suffix
    page.route(BASE+'/finance-ledger-test',lambda r:r.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',api);page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/finance-ledger-test');return page
   page=mount('FinanceProcessQuery',{'module':module});form=page.locator('.finance-process-query .el-form').first
   expect(page.get_by_role('button',name='高级筛选',exact=True)).to_have_count(0)
   expect(page.get_by_text('演示项目1',exact=True)).to_be_visible()
   for label in ['工作量','单价','有效对账单','账单月份']:
    expect(form.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile('^'+label+'$')))).to_be_visible()
   def select(label,option):
    field=form.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile('^'+label+'$')))
    field.locator('.el-select__wrapper').click();popup=field.get_by_role('combobox').get_attribute('aria-controls');page.locator('[id="'+popup+'"]').get_by_role('option',name=option,exact=True).click()
   select('工作量','未填写');expect(page.get_by_text('演示项目1',exact=True)).to_have_count(0);expect(page.get_by_text('演示项目2',exact=True)).to_be_visible()
   page.get_by_role('button',name='重置',exact=True).click();expect(page.get_by_text('演示项目1',exact=True)).to_be_visible()
   select('单价','已填写');expect(page.get_by_text('演示项目2',exact=True)).to_have_count(0)
   select('有效对账单','需对账单且已有有效单');expect(page.get_by_text('演示项目1',exact=True)).to_be_visible()
   select('有效对账单','需对账单但尚无有效单');expect(page.locator('.el-table__empty-text')).to_be_visible()
   page.get_by_role('button',name='重置',exact=True).click();expect(page.get_by_text('演示项目2',exact=True)).to_be_visible()
   page.close();print('PASS',module,flush=True)
  browser.close()
 assert not errors,errors
 print('PASS: four modules show process filters directly; workload/price/statement AND filters and reset work.')
if __name__=='__main__':run()
