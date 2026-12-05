"""四类财务流程：真实子订单、填写情况、一致性筛选及定位；业务接口全部模拟。"""
import json,re,os
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE=os.environ.get('XINSHI_UI_TEST_BASE','http://127.0.0.1:3000')
CID='22222222-2222-4222-8222-222222222222'
def capture(page,path):
 page.wait_for_timeout(300)
 page.screenshot(path=path,animations='disabled')

def run():
 compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
 dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
 prefix='<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:20px;font-family:Arial}</style><div id="app"></div><script type="module">import {createApp,h,ref} from '+dep('vue')+';import {createRouter,createWebHistory} from '+dep('vue-router')+';'
 suffix=".use(createRouter({history:createWebHistory(),routes:[{path:'/finance-ledger-test',component:{render:()=>null}}]})).mount('#app')</script>"
 errors=[]
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge')
  for module,prefix_no in [('translation','TP'),('interpretation','IP'),('annotation','AP'),('recruitment','HP')]:
   numbers=[prefix_no+'-261205-001',prefix_no+'-261205-002']
   def child(uid,metrics,units=None,missing=False):
    units=metrics if units is None else units
    return dict(id=uid,order_no=prefix_no+'-DEMO.'+uid,project_name='子订单'+uid,language_pair='' if missing else '英语→中文',word_count_matrix={'company':{metric:0 for metric in metrics}},prices=[dict(metric=metric,amount=None if missing else '1',quantity_metric=metric) for metric in units],payload={'settlement':{'quotation_required':False,'statement_required':False,'tax_basis':'excl_tax'},'rates':[{'unit':metric,'quantity':None if missing else 0,'amount':None if missing else 1} for metric in units]},quotation_required=False,statement_required=False,billing_tax_mode='excl_tax')
   def mother(uid,children):
    return dict(id=uid,order_no=prefix_no+'-'+uid,project_name='母订单'+uid,client_id=CID,client_short_name='演示简称',client_manager='演示经理',language_pair='英语→中文',billing_month='2026-12',price_aggregate=True,children=children,quotation_required=False,statement_required=False,billing_tax_mode='excl_tax',payload={'settlement':{'quotation_required':False,'statement_required':False,'tax_basis':'excl_tax'}})
   rows=[mother('NONE',[child('n1',['words']),child('n2',['characters_no_spaces'])]),mother('PARTIAL',[child('p1',['words','characters_no_spaces']),child('p2',['words'])]),mother('MISSING',[child('m1',['words']),child('m2',[],['words'],True)]),mother('SAME',[child('s1',['words']),child('s2',['words'])])]
   ledger_rows=[{**rows[0],'order_no':'IB-NOT-ORDER','project_name':'演示合并账单','ledger_label':'演示合并账单','ledger_orders':[{'order_no':number,'project_name':'演示项目'} for number in numbers],'ledger_amounts':{'CNY':'200'},'ledger_received_totals':{},'ledger_payment_difference':{'CNY':'-200'},'payment_status':'unpaid'}]
   state={'ledger':False}
   def api(route):
    path=urlsplit(route.request.url).path;params=parse_qs(urlsplit(route.request.url).query)
    if path.endswith('/page'):data={'items':ledger_rows if module=='translation' and state['ledger'] else rows,'total':len(ledger_rows) if module=='translation' and state['ledger'] else len(rows),'invoice_filter_applied':True}
    elif path.endswith('/ledger'):data={'items':rows,'units':[{'id':'unit','name':'演示合并账单','client_id':CID,'client_name':'不应显示的客户全称','mode':'monthly','project_ids':['p1','p2'],'months':['2026-12'],'paid_full':False,'billing_totals':{'CNY':'200'},'payment_difference':{'CNY':'-200'}}],'covered_project_ids':['p1','p2']}
    elif path.endswith('/progress'):data={'documents':[{'id':'valid','name':'演示有效单','status':'active','project_ids':['p1']}]}
    elif path.endswith('/clients'):data={'items':state.get('clients') or [{'id':CID,'name':'不应显示的客户全称','short_name':'演示简称','code':'DEMO-A'},{'id':'c2','name':'另一个客户全称','short_name':'另一简称','code':'DEMO-B'}],'total':len(state.get('clients') or [1,2])}
    elif path.endswith('/summary'):data={'items':[{'client_id':CID,'count':2,'people':[]},{'client_id':'c2','count':0,'people':[]}],'people':[]}
    elif '/word-count-matrices/' in path:data={'company':{},'customer':{},'preliminary':{},'translator_estimate':{},'translators':[]}
    else:data={'items':[],'total':0,'allowed':False,'documents':[]}
    route.fulfill(json=data)
   def mount(component,props):
    state['ledger']=component in ['ProjectPaymentDialog','BusinessFinanceLedgerDialog']
    page=browser.new_page(viewport={'width':1600,'height':1150});page.set_default_timeout(15000)
    page.add_init_script("localStorage.setItem('user_id','ledger-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:write']));")
    html=prefix+f"import Component from '/src/components/common/{component}.vue';createApp({{setup(){{const clicked=ref('');return()=>h('div',[h('output',{{id:'clicked'}},clicked.value),h(Component,{{...{json.dumps(props)},onPrice:row=>clicked.value=row.id+':'+row.rootId}})])}}}})"+suffix
    page.route(BASE+'/finance-ledger-test',lambda r:r.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',api);page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/finance-ledger-test');return page
   page=mount('FinanceProcessQuery',{'module':module});table=page.locator('.finance-process-query > .el-table');expect(table.locator('tbody tr:visible')).to_have_count(4)
   out=ROOT/'frontend/public/help/20261205';out.mkdir(parents=True,exist_ok=True)
   capture(page,str(out/f'process-filters-{module}.png'))
   advanced_labels=['选用计量单位','同级统计口径','翻译方向','报价单需求','对账单需求','发票（是否含税）']
   page.get_by_role('button',name=re.compile('^高级筛选')).click();advanced=page.locator('.finance-process-advanced-popper:visible');expect(advanced.locator('.el-form-item')).to_have_count(6)
   page.wait_for_timeout(300);advanced.screenshot(path=str(out/f'process-advanced-conditions-{module}.png'),animations='disabled');advanced.get_by_role('button',name='关闭',exact=True).click();expect(advanced).not_to_be_visible()
   for label in advanced_labels:expect(page.locator('.finance-process-query > form .el-form-item__label').filter(has_text=re.compile('^'+re.escape(label)+'$'))).not_to_be_visible()
   expect(page.locator('.finance-process-query > form .el-form-item__label').filter(has_text=re.compile('^账单月份$'))).to_be_visible()
   def select(label,option):
    advanced=label in advanced_labels
    before=table.locator('tbody tr:visible').count()
    if advanced:page.get_by_role('button',name=re.compile('^高级筛选')).click()
    scope=page.locator('.finance-process-advanced-popper:visible') if advanced else page.locator('.finance-process-query')
    field=scope.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile('^'+re.escape(label)+('' if advanced else '$'))))
    field.locator('.el-select__wrapper').click();popup=field.get_by_role('combobox').get_attribute('aria-controls');page.locator('[id="'+popup+'"]').get_by_role('option',name=option,exact=True).click()
    if advanced:
     expect(table.locator('tbody tr:visible')).to_have_count(before)
     scope.get_by_role('button',name='确定',exact=True).click();expect(scope).not_to_be_visible()
   select('选用计量单位','完全不符');expect(table.locator('tbody tr:visible')).to_have_count(1);expect(table).to_contain_text('母订单NONE')
   page.get_by_role('button',name=re.compile('选用单位 · 完全不符')).click();panel=page.locator('.finance-workload-issues:visible').last;expect(panel).to_contain_text(prefix_no+'-DEMO.n1');expect(panel).to_contain_text(prefix_no+'-DEMO.n2');capture(page,str(out/f'process-units-none-{module}.png'));panel.get_by_role('button',name='修改',exact=True).first.click();expect(page.locator('#clicked')).to_have_text('n1:NONE');page.locator('body').click(position={'x':5,'y':5})
   page.locator('.finance-process-query > form').get_by_role('button',name='重置',exact=True).click();select('同级统计口径','部分相符');expect(table.locator('tbody tr:visible')).to_have_count(1);expect(table).to_contain_text('母订单PARTIAL')
   page.get_by_role('button',name=re.compile('统计口径 · 部分相符')).click();expect(page.locator('.finance-workload-issues:visible').last).to_contain_text('我司 · 字数');capture(page,str(out/f'process-statistics-partial-{module}.png'));page.locator('body').click(position={'x':5,'y':5})
   page.locator('.finance-process-query > form').get_by_role('button',name='重置',exact=True).click();select('工作量','未填写');expect(table).to_contain_text('母订单MISSING')
   table.get_by_role('button',name='查看'+prefix_no+'-MISSING未填写单价的子订单',exact=True).click();panel=page.locator('.el-popover:visible').last;expect(panel).to_contain_text('子订单m2');capture(page,str(out/f'process-missing-children-{module}.png'));panel.get_by_role('button',name='填写单价',exact=True).click();expect(page.locator('#clicked')).to_have_text('m2:MISSING');page.locator('body').click(position={'x':5,'y':5})
   table.locator('.el-table__expand-icon').first.click();expect(table.get_by_text(prefix_no+'-DEMO.m2',exact=True)).to_be_visible();expect(table.get_by_text('子订单m2',exact=True)).to_be_visible();expect(table.locator('tbody tr:visible').last).to_contain_text('演示简称');expect(table.locator('tbody tr:visible').last).to_contain_text('演示经理');capture(page,str(out/f'process-children-expanded-{module}.png'))
   page.locator('.finance-process-query > form').get_by_role('button',name='重置',exact=True).click();select('翻译方向','未填写');expect(table).to_contain_text('母订单MISSING');expect(table).not_to_contain_text('母订单SAME')
   for label in ['报价单需求','对账单需求','发票（是否含税）']:
    page.locator('.finance-process-query > form').get_by_role('button',name='重置',exact=True).click();select(label,'已填写');expect(table).to_contain_text('母订单SAME')
    select(label,'未填写');expect(table.locator('tbody tr')).to_have_count(0)
   page.locator('.finance-process-query > form').get_by_role('button',name='重置',exact=True).click();select('工作量','已填写');expect(table.locator('tbody tr:visible')).to_have_count(3)
   select('选用计量单位','完全不符');expect(table.locator('tbody tr:visible')).to_have_count(1)
   page.get_by_role('button',name=re.compile('^高级筛选')).click();advanced=page.locator('.finance-process-advanced-popper:visible');advanced.get_by_role('button',name='清空高级条件',exact=True).click();expect(table.locator('tbody tr:visible')).to_have_count(3)
   advanced.get_by_role('button',name='关闭',exact=True).click()
   page.close();print('PASS',module,flush=True)
  browser.close()
 assert not errors,errors
 print('PASS: child fields, missing-child details and targeted edit; separate unit/statistic none/partial filters and direction.')
if __name__=='__main__':run()
