"""标注、招聘报价单真实组件验收；业务接口全部模拟。"""
import json,re
from copy import deepcopy
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
code=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(n):return json.dumps(re.search(r'from ["\']([^"\']*/'+n+r'\.js[^"\']*)',code).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;import Finance from '/src/views/project/BusinessFinance.vue';createApp({render:()=>h(Finance,{moduleOverride:MODULE})}).use(createRouter({history:createWebHistory(),routes:[{path:'/business-quote-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge')
 for module,title in [('annotation','标注服务报价单'),('recruitment','招聘服务报价单')]:
  page=browser.new_page(viewport={'width':1600,'height':1050});page.set_default_timeout(15000);errors=[];writes=[];revision=1
  row={'id':'p1','order_no':'DEMO-001','project_name':'演示项目','client_id':'c1','client_name':'演示客户','revision':1,'settlement_mode':'individual','children':[],'payload':{'rates':[],'settlement':{}},'billing_totals':{},'received_totals':{},'payment_difference':{}}
  document={'title':title,'client_name':'演示客户','items':[{'description':'文本标注' if module=='annotation' else '英语工程师','language_pair':'文本标注' if module=='annotation' else '月薪 2000 CNY × 0.5倍','quantity':2,'unit':'条' if module=='annotation' else '人','unit_price':10 if module=='annotation' else 1000,'currency':'CNY'}],'notes':'计费口径：不含税'}
  def api(r):
   global revision,document
   path=urlsplit(r.request.url).path
   assert not path.startswith('/api/translation-quotations/'),path
   if path.endswith('/quotation/project/p1'):
    if r.request.method=='PUT':
     writes.append(r.request.post_data_json);document=deepcopy(writes[-1]['document']);revision+=1
    data={'order_no':'DEMO-001','revision':revision,'document':document}
   elif path.endswith('/page'):data={'items':[row],'total':1}
   else:data={'items':[],'total':0,'users':[]}
   r.fulfill(json=data)
  page.add_init_script("localStorage.setItem('user_id','quote-demo');localStorage.setItem('user_permissions',JSON.stringify(['*']));")
  page.route(BASE+'/api/**',api);page.route(BASE+'/business-quote-check',lambda r:r.fulfill(content_type='text/html',body=html.replace('MODULE',json.dumps(module))))
  page.on('pageerror',lambda e:errors.append(e.stack));page.goto(BASE+'/business-quote-check')
  page.get_by_role('button',name='报价单',exact=True).first.click();dialog=page.locator('.customer-quotation-dialog:visible')
  expect(dialog.get_by_label('报价单标题',exact=True)).to_have_value(title)
  expect(dialog.get_by_text('薪资类型／计价方式' if module=='recruitment' else '标注类型／语种',exact=True)).to_be_visible()
  expect(dialog.get_by_text('语种方向',exact=True)).to_have_count(0)
  header=dialog.locator('.el-dialog__header').bounding_box();initial=dialog.bounding_box()
  page.mouse.move(header['x']+600,header['y']+20);page.mouse.down();page.mouse.move(header['x']+640,header['y']+45,steps=8);page.mouse.up()
  assert abs(dialog.bounding_box()['x']-initial['x'])>10
  amount=dialog.locator('.quotation-line .el-form-item').filter(has_text='单价').locator('input')
  amount.fill('123.45678901');amount.press('Tab')
  dialog.get_by_role('button',name='保存报价单',exact=True).click()
  expect(page.get_by_text('报价单已保存',exact=True)).to_be_visible()
  assert writes and writes[-1]['document']['items'][0]['unit_price']==123.45678901
  dialog.get_by_role('button',name='取消',exact=True).click()
  page.get_by_role('button',name='报价单',exact=True).first.click();dialog=page.locator('.customer-quotation-dialog:visible')
  expect(dialog.locator('.quotation-line .el-form-item').filter(has_text='单价').locator('input')).to_have_value('123.45678901')
  assert abs(dialog.bounding_box()['x']-initial['x'])<2
  page.set_viewport_size({'width':700,'height':650});page.wait_for_timeout(350)
  footer=dialog.locator('.el-dialog__footer');footer.scroll_into_view_if_needed();expect(footer.get_by_role('button',name='保存报价单',exact=True)).to_be_visible()
  assert dialog.bounding_box()['width']<=668
  assert not errors,errors
  print('PASS',module,flush=True);page.close()
 browser.close()
