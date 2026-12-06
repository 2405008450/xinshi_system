"""四类项目查账追账：高级筛选、订单号及客户简称，全部模拟接口。"""
import json,re,os
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE=os.environ.get('XINSHI_UI_TEST_BASE','http://127.0.0.1:4179')
CID='22222222-2222-4222-8222-222222222222'
def run():
 compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
 dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
 prefix='<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:20px;font-family:Arial}</style><div id="app"></div><script type="module">import {createApp,h} from '+dep('vue')+';import {createRouter,createWebHistory} from '+dep('vue-router')+';'
 suffix=".use(createRouter({history:createWebHistory(),routes:[{path:'/finance-ledger-test',component:{render:()=>null}}]})).mount('#app')</script>"
 out=ROOT/'frontend/public/help/20261205';out.mkdir(parents=True,exist_ok=True);errors=[]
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
   page=mount('FinanceProcessQuery',{'module':module});expect(page.get_by_text('演示项目2',exact=True)).to_be_visible();expect(page.get_by_role('columnheader',name='客户简称',exact=True)).to_be_visible();expect(page.get_by_text('不应显示的客户全称',exact=True)).to_have_count(0)
   page.get_by_role('button',name='高级筛选',exact=True).click();panel=page.locator('.common-advanced-filter-popover:visible');expect(panel).to_be_visible()
   field=panel.locator('.el-select').nth(1);field.locator('.el-select__wrapper').click();page.get_by_role('option',name='未填写',exact=True).click()
   expect(page.get_by_text('演示项目1',exact=True)).to_be_visible();panel.get_by_role('button',name='确定',exact=True).click();expect(page.get_by_text('演示项目1',exact=True)).to_have_count(0);expect(page.get_by_text('演示项目2',exact=True)).to_be_visible();page.get_by_role('button',name=re.compile('高级筛选.*1')).click();expect(panel).to_be_visible();expect(field).to_contain_text('未填写');page.wait_for_timeout(250);page.screenshot(path=str(out/f'process-advanced-{module}.png'))
   panel.get_by_role('button',name='关闭',exact=True).click();expect(page.get_by_text('演示项目1',exact=True)).to_have_count(0);page.get_by_role('button',name=re.compile('高级筛选.*1')).click();panel.get_by_role('button',name='清空高级条件',exact=True).click();expect(page.get_by_text('演示项目1',exact=True)).to_be_visible();page.close()
   page=mount('CollectionFollowupPanel',{'module':module});expect(page.get_by_text('演示简称',exact=True)).to_be_visible();expect(page.get_by_text('不应显示的客户全称',exact=True)).to_have_count(0);expect(page.get_by_role('columnheader',name='客户全称',exact=True)).to_have_count(0);page.get_by_role('button',name='高级筛选',exact=True).click();panel=page.locator('.common-advanced-filter-popover:visible');expect(panel).to_be_visible();field=panel.get_by_role('spinbutton').first;field.fill('1');expect(page.get_by_text('另一简称',exact=True)).to_be_visible();panel.get_by_role('button',name='确定',exact=True).click();expect(page.get_by_text('另一简称',exact=True)).to_have_count(0);expect(page.get_by_text('演示简称',exact=True)).to_be_visible();page.close()
   component='ProjectPaymentDialog' if module=='translation' else 'BusinessFinanceLedgerDialog';props={'modelValue':True,'ledgerOnly':True} if module=='translation' else {'modelValue':True,'module':module}
   page=mount(component,props)
   for tab in ['查账','追账']:
    page.get_by_role('tab',name=tab,exact=True).click();tables=page.locator('.el-table').filter(has=page.get_by_role('columnheader',name='订单号',exact=True));expect(tables.first).to_be_visible();expect(tables.first.get_by_role('columnheader',name='序号',exact=True)).to_be_visible();expect(tables.first.locator('tbody tr').first.locator('td').first).to_have_text('1')
    for number in numbers:expect(tables.first.locator('.ledger-order-numbers').filter(has_text=number).first).to_be_visible()
    expect(page.get_by_text('不应显示的客户全称',exact=True)).to_have_count(0)
    if tab=='查账':page.wait_for_timeout(250);page.screenshot(path=str(out/f'ledger-order-numbers-{module}.png'))
    else:
     followup=page.locator('.collection-followup-panel');followup.get_by_role('button',name='高级筛选',exact=True).click();panel=page.locator('.common-advanced-filter-popover:visible');expect(panel).to_be_visible();minimum=panel.get_by_role('spinbutton').first;minimum.fill('1');panel.get_by_role('button',name='确定',exact=True).click();expect(followup.get_by_text('另一简称',exact=True)).to_have_count(0);expect(followup.get_by_text('演示简称',exact=True)).to_be_visible();followup.get_by_role('button',name=re.compile('高级筛选.*1')).click();expect(minimum).to_have_value('1');page.wait_for_timeout(300);page.screenshot(path=str(out/f'followup-advanced-{module}.png'));panel.get_by_role('button',name='关闭',exact=True).click()
   page.get_by_role('tab',name='财务流程查询',exact=True).click();page.locator('.finance-process-query').get_by_role('button',name='高级筛选',exact=True).click();panel=page.locator('.common-advanced-filter-popover:visible');expect(panel).to_be_visible();panel.locator('.el-select__wrapper').first.click();expect(page.get_by_role('option',name='未填写',exact=True)).to_be_visible();page.get_by_role('option',name='未填写',exact=True).click();panel.get_by_role('button',name='确定',exact=True).click()

   page.close()
   rows=[{**rows[0],'id':'page-'+str(i),'order_no':prefix_no+'-PAGE-'+str(i),'project_name':'分页项目'+str(i)} for i in range(1,24)]
   state['clients']=[{'id':'client-'+str(i),'name':'不展示全称'+str(i),'short_name':'分页客户'+str(i),'code':'PAGE-'+str(i)} for i in range(1,24)]
   for component in ['FinanceProcessQuery','CollectionFollowupPanel']:
    page=mount(component,{'module':module});table=page.locator('.el-table').first;expect(table.get_by_role('columnheader',name='序号',exact=True)).to_be_visible();expect(table.locator('tbody tr').first.locator('td').first).to_have_text('1');page.locator('.el-pagination .btn-next').click();expect(table.locator('tbody tr').first.locator('td').first).to_have_text('21')
    search=page.get_by_placeholder('客户简称、订单号或项目名称',exact=True) if component=='FinanceProcessQuery' else page.get_by_placeholder('客户简称或编号',exact=True);search.fill('分页项目22' if component=='FinanceProcessQuery' else '分页客户22');search.press('Enter');expect(table.locator('tbody tr').first.locator('td').first).to_have_text('1');expect(table.locator('tbody tr')).to_have_count(1);page.close()
  browser.close()
 assert not errors,errors
 print('PASS: 四类列表序号、第二页21及筛选后重置1； 四类流程查询与追款高级筛选可打开、确认、保留、清空；查账追账显示真实合并订单号和客户简称。')
if __name__=='__main__':run()
