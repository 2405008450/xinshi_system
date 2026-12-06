import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
code=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(n):return json.dumps(re.search(r'from ["\']([^"\']*/'+n+r'\.js[^"\']*)',code).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,reactive} from VUE;import {createRouter,createWebHistory} from ROUTER;import Editor from '/src/components/common/InterpretationFinanceEditor.vue';import Business from '/src/components/common/BusinessFinanceFields.vue';import AppForm from '/src/components/common/AppForm.vue';import {emptyInterpretationFinance} from '/src/utils/interpretationCustomerFinance.js';const module=MODULE;const model=reactive(emptyInterpretationFinance());model.settlement.payment_method=MODE;model.settlement.billing_month='2026-11';createApp({render:()=>module==='interpretation'?h(Editor,{targetId:'p1',canWrite:true}):h(AppForm,{model},()=>h(Business,{modelValue:model,module,documentDisabled:false,project:{id:'p1',client_id:'c1',sub_client_id:'s1',billing_month:'2026-11',order_no:'DEMO-001',project_name:'合并结算演示'}}))}).use(createRouter({history:createWebHistory(),routes:[{path:'/oral-settlement-tabs-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
errors=[];mode='monthly';queries=[]
def api(r):
 path=urlsplit(r.request.url).path;q=parse_qs(urlsplit(r.request.url).query)
 if path.endswith('/project/p1/history'):data={'items':[],'total':0}
 elif path=='/api/interpretation-customer-finance/project/p1':data={'id':'p1','ready':True,'revision':1,'client_id':'c1','sub_client_id':'s1','client_short_name':'演示客户','order_no':'IP-DEMO-001','project_name':'口译结算页签演示','billing_month':'2026-11','directions':[],'payload':{'rates':[],'settlement':{'payment_method':mode,'pricing_mode':'time','tax_basis':'excl_tax','billing_month':'2026-11'},'fixed_totals':[],'adjusted_totals':[],'settlement_adjustments':[]}}
 elif path.endswith('/merged-settlement/project/p1'):data={'orders':[],'documents':[],'billing_totals':{'CNY':'200.00'},'totals_excl_tax':{'CNY':'180.00'},'totals_incl_tax':{'CNY':'200.00'},'revision':1,'pending':False}
 elif '/statement-workspace/project/p1' in path:queries.append(q);data={'client_id':'c1','client_name':'演示客户','revision':1,'documents':[],'history':[],'candidates':[],'pending':[]}
 elif '/period-options/' in path:data=[1,2]
 else:data={'items':[],'total':0,'ready':True,'users':[]}
 r.fulfill(json=data)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge')
 for module,mode,label in [(m,mode,label) for m in ['interpretation','annotation','recruitment'] for mode,label in [('monthly','多单合并结算'),('sub_client','子客户合并结算'),('individual',None)]]:
  page=browser.new_page(viewport={'width':1500,'height':1050});page.set_default_timeout(15000)
  page.add_init_script("localStorage.setItem('user_id','oral-tabs-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read','finance:write']));")
  page.route(BASE+'/api/**',api);page.route(BASE+'/oral-settlement-tabs-check',lambda r:r.fulfill(content_type='text/html',body=html.replace('MODULE',json.dumps(module)).replace('MODE',json.dumps(mode))));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/oral-settlement-tabs-check')
  if module=='interpretation':
   page.get_by_role('button',name='价格与付款',exact=True).click();dialog=page.locator('.interpretation-finance-dialog:visible')
  else:dialog=page.locator('.recruitment-finance-tabs')
  expect(dialog.get_by_role('tab',name='本订单情况',exact=True)).to_be_visible()
  expect(dialog.get_by_role('tab')).to_have_count(2 if label else 1)
  if label:
   dialog.get_by_role('tab',name=label,exact=True).click()
   if module=='interpretation':
    expect(dialog.locator('.oral-merged-settlement')).to_be_visible()
    expect(dialog.get_by_text('当前账期尚无有效对账单。生成对账单后可保存付款，避免重复登记。',exact=True)).to_be_visible()
   else:
    expect(dialog.locator('.statement-embedded')).to_be_visible()
    expect(dialog.get_by_text('所选月份／账期尚无有效对账单',exact=True)).to_be_visible()
    assert queries[-1]['mode']==[mode]
    assert queries[-1]['module']==[module]
   page.screenshot(path=str(ROOT/f'frontend/public/help/20261206/settlement-tab-{module}-{mode}.png'),animations='disabled')
   dialog.get_by_role('tab',name='本订单情况',exact=True).click()
   expect(dialog.get_by_role('radiogroup',name='结算模式',exact=True)).to_be_visible()
  page.close();print('PASS',module,mode,flush=True)
 assert not errors,errors
 browser.close()
print('PASS: 口译、标注、招聘逐个验证多单／子客户合并结算页签和范围，逐笔不显示第二页签；无业务写入')
