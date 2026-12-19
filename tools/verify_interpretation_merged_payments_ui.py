import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
code=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(n):return json.dumps(re.search(r'from ["\']([^"\']*/'+n+r'\.js[^"\']*)',code).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;import Editor from '/src/components/common/InterpretationFinanceEditor.vue';createApp({render:()=>h(Editor,{targetId:'p1',canWrite:true})}).use(createRouter({history:createWebHistory(),routes:[{path:'/oral-settlement-tabs-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
errors=[];mode='monthly';queries=[]
def api(r):
 path=urlsplit(r.request.url).path;q=parse_qs(urlsplit(r.request.url).query)
 if path.endswith('/project/p1/history'):data={'items':[],'total':0}
 elif path=='/api/interpretation-customer-finance/project/p1':data={'id':'p1','ready':True,'revision':1,'client_id':'c1','sub_client_id':'s1','client_short_name':'演示客户','order_no':'IP-DEMO-001','project_name':'口译结算页签演示','billing_month':'2026-11','directions':[],'payload':{'rates':[],'settlement':{'payment_method':mode,'pricing_mode':'time','tax_basis':'excl_tax','billing_month':'2026-11'},'fixed_totals':[],'adjusted_totals':[],'settlement_adjustments':[]}}
 elif path.endswith('/merged-settlement/project/p1'):
  orders=[{'id':f'p{i}','order_no':f'IP-DEMO-00{i}','project_name':f'口译演示项目{i}','payload':{'settlement':{'quotation_required':False,'statement_required':i==1,'invoice_required':False,'tax_basis':'excl_tax'}}} for i in (1,2)]
  data={'orders':orders,'documents':[{'id':'b1','name':'当前合并账单','number':'DEMO-001'}],'billing_totals':{},'totals_excl_tax':{},'totals_incl_tax':{'CNY':'200.00'},'tax_basis':'excl_tax','warnings':[{'id':'p2','order_no':'IP-DEMO-002','reason':'缺少不含税单价或金额'}],'differences':[{'key':'statement_required','label':'对账单需求'}],'revision':1,'pending':True}
 elif '/statement-payments/p1/b1/history' in path:data={'items':[],'total':0}
 elif '/statement-payments/p1/b1' in path:data={'revision':1,'totals':{'CNY':'200.00'},'registration':{'confirmation':{'is_paid':False},'payments':[]},'notice':''}
 elif '/statement-workspace/project/p1' in path:queries.append(q);data={'client_id':'c1','client_name':'演示客户','revision':1,'documents':[],'history':[],'candidates':[],'pending':[]}
 elif '/period-options/' in path:data=[1,2]
 else:data={'items':[],'total':0,'ready':True,'users':[]}
 r.fulfill(json=data)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge')
 for entry,mode,label in [(entry,mode,label) for entry in ('finance','project') for mode,label in [('monthly','多单合并结算'),('sub_client','子客户合并结算')]]:
  page=browser.new_page(viewport={'width':1500,'height':1050});page.set_default_timeout(15000)
  page.add_init_script("localStorage.setItem('user_id','oral-tabs-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read','finance:write']));")
  page.route(BASE+'/api/**',api);page.route(BASE+'/oral-settlement-tabs-check',lambda r:r.fulfill(content_type='text/html',body=html.replace("targetId:'p1',canWrite:true","targetId:'p1',canWrite:true,deferSave:true,project:{clientId:'c1',subClientId:'s1',orderNo:'IP-DEMO-001',directions:[]}") if entry=='project' else html));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/oral-settlement-tabs-check')
  page.get_by_role('button',name='价格与付款',exact=True).click();dialog=page.locator('.interpretation-finance-dialog:visible')
  expect(dialog.get_by_role('tab',name='本订单情况',exact=True)).to_be_visible()
  expect(dialog.get_by_role('tab')).to_have_count(2 if label else 1)
  if label:
   dialog.get_by_role('tab',name=label,exact=True).click()
   expect(dialog.locator('.oral-merged-settlement')).to_be_visible()
   panel=dialog.locator('.oral-merged-settlement')
   expect(panel.get_by_role('heading',name=('子客户 · ' if mode=='sub_client' else '多订单 · ')+'费用汇总',exact=True)).to_be_visible()
   expect(panel.get_by_text('合并结算订单明细（2）',exact=True)).to_be_visible()
   expect(panel.get_by_text('汇总金额待核对',exact=True)).to_be_visible()
   expect(panel.get_by_text('参与合并结算的订单，单据需求或计费口径存在差异。',exact=True)).to_be_visible()
   expect(panel.get_by_text('应收金额：待计算',exact=True)).to_be_visible()
   payment=panel.locator('.payment-registration-fields')
   expect(payment).to_be_visible()
   expect(payment).not_to_have_attribute('open','')
   payment.locator(':scope > summary').click()
   payment.locator('.el-radio').filter(has_text='已付全款').click()
   expect(payment.get_by_text('付款方式',exact=True).first).to_be_visible()
   payment.locator('.el-radio').filter(has_text='已付定金').click()
   if page.locator('.el-message-box:visible').count():page.get_by_role('button',name='继续并清除',exact=True).click()
   expect(payment.locator('details.payment-details')).to_be_visible()
   payment.locator('details.payment-details > summary').click()
   expect(payment.locator('.project-payment-row')).to_have_count(1)
   expect(payment.locator('.project-payment-row').first).to_contain_text('定金')
   payment.get_by_role('button',name='新增付款明细',exact=True).click()
   expect(payment.locator('.project-payment-row')).to_have_count(2)
   second=payment.locator('.project-payment-row').nth(1)
   expect(second).to_contain_text('中期款')
   stage=second.locator('.el-form-item').filter(has_text='阶段').locator('.el-select')
   stage.locator('.el-select__wrapper').click();page.get_by_role('option',name='尾款',exact=True).click()
   expect(second).to_contain_text('尾款')
   expect(payment.get_by_role('button',name='付款修改记录',exact=True)).to_be_visible()
   payment.locator('details.payment-details > summary').click()
   panel.get_by_role('heading').first.scroll_into_view_if_needed()
   dialog.screenshot(path=str(ROOT/f'frontend/public/help/20261206/oral-merged-payments-{mode}.png'),animations='disabled')
   dialog.get_by_role('tab',name='本订单情况',exact=True).click()
   confirm=page.locator('.el-message-box:visible');expect(confirm).to_contain_text('付款尚未保存')
   confirm.get_by_role('button',name='继续编辑',exact=True).click()
   expect(panel).to_be_visible()
   dialog.get_by_role('tab',name='本订单情况',exact=True).click()
   page.locator('.el-message-box:visible').get_by_role('button',name='放弃修改',exact=True).click()

   mode_region=dialog.locator('details[data-dialog-field-search-group-title$="结算模式"]')
   mode_region.locator(':scope > summary').click()
   expect(dialog.get_by_role('radiogroup',name='结算模式',exact=True)).to_be_visible()
  page.close();print('PASS',entry,mode,flush=True)
 assert not errors,errors
 browser.close()
print('PASS: 费用汇总、订单明细、全款、定金、中期款、尾款、付款记录及未保存保护；接口全模拟')
