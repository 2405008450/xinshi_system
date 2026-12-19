import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
code=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(n):return json.dumps(re.search(r'from ["\']([^"\']*/'+n+r'\.js[^"\']*)',code).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,reactive} from VUE;import {createRouter,createWebHistory} from ROUTER;import AppForm from '/src/components/common/AppForm.vue';import Fields from '/src/components/common/BusinessFinanceFields.vue';import {businessPaymentForm} from '/src/utils/businessFinancePayment.js';const model=reactive({rates:[],settlement:{payment_method:MODE,tax_basis:'incl_tax',payments:[]},settlement_adjustments:[],...businessPaymentForm()});createApp({render:()=>h(AppForm,{model},()=>h(Fields,{modelValue:model,module:MODULE,project:{id:'p1',client_id:'c1',sub_client_id:'s1',order_no:'DEMO-001',project_name:'付款演示',billing_month:'2026-11'},documentDisabled:false}))}).use(createRouter({history:createWebHistory(),routes:[{path:'/payment-region-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
errors=[];calls=[];mode='monthly'
def api(r):
 path=urlsplit(r.request.url).path;calls.append(path)
 if path.endswith('/merged-settlement'):data={'orders':[],'documents':[{'id':'b1','name':'演示对账单','number':'DEMO-001'}],'billing_totals':{'CNY':'200.00'},'totals_excl_tax':{'CNY':'180.00'},'totals_incl_tax':{'CNY':'200.00'},'revision':1,'pending':False}
 elif path.endswith('/statement-payments/p1/unbilled'):
  if r.request.method=='PUT':saved.append(r.request.post_data_json['registration'])
  data={'revision':1+len(saved),'totals':{'CNY':'200.00'},'registration':saved[-1] if saved else {'confirmation':{},'payments':[]},'notice':''}
 elif '/statement-payments/p1/b1/history' in path:data={'items':[],'total':0}
 elif '/statement-payments/p1/b1' in path:data={'revision':1,'totals':{'CNY':'200.00'},'registration':{'confirmation':{'is_paid':False},'payments':[]},'notice':''}
 else:data={'items':[],'total':0,'ready':True,'users':[]}
 if plan_only and path.endswith('/merged-settlement'):
  data.update(orders=[{'id':'p1','order_no':'DEMO-001','payload':{'settlement':{}}}],documents=[])
 r.fulfill(json=data)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge')
 for module in ('annotation','recruitment'):
  for mode,label,plan_only in [('monthly','多单合并结算',False),('sub_client','子客户合并结算',False),('individual',None,False),
                               ('monthly','多单合并结算',True),('sub_client','子客户合并结算',True)]:
   saved=[]
   page=browser.new_page(viewport={'width':1500,'height':1050});page.set_default_timeout(15000)
   page.add_init_script("localStorage.setItem('user_id','payment-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read','finance:write']));")
   page.route(BASE+'/api/**',api);page.route(BASE+'/payment-region-check',lambda r:r.fulfill(content_type='text/html',body=html.replace('MODULE',json.dumps(module)).replace('MODE',json.dumps(mode))));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/payment-region-check')
   dialog=page.locator('.recruitment-finance-tabs')
   expect(dialog.get_by_role('tab')).to_have_count(2 if label else 1)
   if label:
    expect(dialog.locator('.payment-registration-fields')).to_have_count(0)
    dialog.get_by_role('tab',name=label,exact=True).click()
    panel=dialog.locator('.oral-merged-settlement')
    expect(panel.get_by_role('heading',name=('子客户 · ' if mode=='sub_client' else '多订单 · ')+'费用汇总',exact=True)).to_be_visible()
    payment=panel.locator('.payment-registration-fields')
   else:payment=dialog.locator('.payment-registration-fields')
   expect(payment).to_be_visible()
   expect(payment).not_to_have_attribute('open','')
   if plan_only:
    plan=panel.locator('details.settlement-payment-plan')
    expect(plan).not_to_have_attribute('open','')
    plan.locator(':scope > summary').click()
    plan.locator('.el-radio').filter(has_text='一次性付款').click()
    save=panel.get_by_role('button',name='保存付款计划',exact=True)
    with page.expect_response(lambda response: response.request.method=='PUT' and '/unbilled' in response.url):
     save.click()
    expect(save).to_be_disabled()
    assert len(saved)==1 and set(saved[0])=={'confirmation'} and set(saved[0]['confirmation'])=={'payment_plan'},saved
    value=saved[0]['confirmation']['payment_plan']
    assert value['mode']=='once' and value['total']=='200.00' and value['items']==[{'stage':'full','amount':'200.00'}],value
    print('PASS',module,mode,'unbilled',flush=True);page.close();continue
   payment.locator(':scope > summary').click()
   payment.locator('.el-radio').filter(has_text='已付全款').click()
   expect(payment.get_by_text('付款方式',exact=True).first).to_be_visible()
   payment.locator('.el-radio').filter(has_text='已付定金').click()
   if page.locator('.el-message-box:visible').count():page.get_by_role('button',name='继续并清除',exact=True).click()
   payment.locator('details.payment-details > summary').click()
   expect(payment.locator('.project-payment-row')).to_have_count(1)
   payment.get_by_role('button',name='新增付款明细',exact=True).click()
   expect(payment.locator('.project-payment-row')).to_have_count(2)
   second=payment.locator('.project-payment-row').nth(1)
   second.locator('.el-form-item').filter(has_text='阶段').locator('.el-select__wrapper').click()
   page.get_by_role('option',name='尾款',exact=True).click()
   expect(second).to_contain_text('尾款')
   expect(payment.get_by_role('button',name='付款修改记录',exact=True)).to_be_visible()
   if label:
    dialog.get_by_role('tab',name='本订单情况',exact=True).click()
    expect(page.locator('.el-message-box:visible')).to_contain_text('付款尚未保存')
    page.get_by_role('button',name='继续编辑',exact=True).click()
    expect(panel).to_be_visible()
   assert not any('/translation-payments/' in call for call in calls),calls
   print('PASS',module,mode,flush=True);page.close()
 assert not errors,errors
 browser.close()
