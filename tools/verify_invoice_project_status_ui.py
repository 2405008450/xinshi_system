"""发票状态筛选实组件验收，全部业务接口拦截为演示数据。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]

def run():
 compiled=urlopen(BASE+'/src/components/common/BusinessInvoiceWorkspace.vue').read().decode()
 vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
 html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import Invoice from '/src/components/common/BusinessInvoiceWorkspace.vue';import Translation from '/src/components/common/ProjectPaymentDialog.vue';const module=ref('interpretation');window.setModule=m=>module.value=m;createApp({render:()=>module.value==='translation'?h(Translation,{key:module.value,modelValue:true}):h(Invoice,{key:module.value,modelValue:true,module:module.value})}).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
 statuses=['deal_pending_execution','in_progress','partially_cancelled','ended','settled','initial_follow_up','cancelled']
 errors=[];queries=[]
 def api(r):
  path=urlsplit(r.request.url).path;q=parse_qs(urlsplit(r.request.url).query)
  if path.endswith('/capability'):result={'allowed':True}
  elif path.endswith('/finance-delegated-invoices'):result={'items':[{'id':'delegated-demo','revision':1,'buyer':{'name':'演示代开客户'},'currency':'CNY','amount':'100.00','service':'演示服务','actor_name':'演示用户','history':[]}],'total':1}
  elif path.endswith('/page'):
   module='translation' if 'translation-' in path else 'annotation' if '/annotation/' in path else 'recruitment' if '/recruitment/' in path else 'interpretation'
   values=statuses if module=='interpretation' else ['confirmed','cancelled'] if module=='translation' else ['ended','cancelled'] if module=='annotation' else ['closed','cancelled']
   rows=[dict(id=str(i),order_no='DEMO-'+str(i),project_name='演示项目',project_status=s,payload={'settlement':{'invoice_required':True}},client_name='演示客户',children=[]) for i,s in enumerate(values)]
   if module=='translation':
    queries.append(q)
    if q.get('project_statuses'):rows=[row for row in rows if row['project_status'] in q['project_statuses']]
   result={'items':rows,'total':len(rows),'invoice_filter_applied':True}
  else:result=[]
  r.fulfill(content_type='application/json',body=json.dumps(result))
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');ctx=browser.new_context(viewport={'width':1800,'height':1000})
  ctx.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));localStorage.setItem('user_id','invoice-demo')")
  ctx.route(re.compile(r'^http://localhost:3000/api/'),api)
  ctx.route(BASE+'/invoice-status-test',lambda r:r.fulfill(content_type='text/html',body=html))
  page=ctx.new_page();page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(BASE+'/invoice-status-test')
  for module,label in [('interpretation','已成交待执行'),('annotation','已结束'),('recruitment','项目结案'),('translation','已确认')]:
   page.evaluate('window.setModule',module)
   selector=page.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text='项目状态')).first
   expect(selector).to_be_visible()
   summary=page.locator('.document-summary') if module!='translation' else page.locator('.payment-filter-summary')
   expect(summary).to_contain_text('5' if module=='interpretation' else '2')
   selector.locator('.el-select__wrapper').click(position={'x':8,'y':8})
   popup=page.locator('#'+selector.get_by_role('combobox').get_attribute('aria-controls'))
   expect(popup.locator('[role="option"][aria-selected="true"]')).to_have_count(5 if module=='interpretation' else 0)
   if module=='interpretation':
    page.screenshot(path=str(ROOT/'frontend/public/help/20261205/invoice-project-status-defaults.png'),animations='disabled')
    for text in ['已成交待执行','进行中','已部分取消','已结束','已结款']:popup.get_by_text(text,exact=True).click()
    expect(summary).to_contain_text('7')
    popup.get_by_text('初步跟进中',exact=True).click();expect(summary).to_contain_text('1')
   else:
    popup.get_by_text(label,exact=True).click();expect(summary).to_contain_text('1')
   page.keyboard.press('Escape')
   page.get_by_role('button',name='重置',exact=True).click()
   expect(summary).to_contain_text('5' if module=='interpretation' else '2')
   if module=='translation':assert any(q.get('project_statuses')==['confirmed'] for q in queries),queries
  page.evaluate('window.setModule','interpretation')
  page.get_by_role('tab',name='代开发票',exact=True).click()
  expect(page.get_by_role('button',name='开具',exact=True)).to_have_count(1)
  page.get_by_role('button',name='开具',exact=True).click()
  expect(page.get_by_role('button',name='保存',exact=True)).to_be_visible()
  page.screenshot(path=str(ROOT/'frontend/public/help/20261205/delegated-invoice-issue.png'),animations='disabled')
  assert not errors,errors
  browser.close()
 print('PASS: 四类发票项目状态选择、数量、清空、重置；口译五项默认；笔译服务器筛选参数')

if __name__=='__main__':run()
