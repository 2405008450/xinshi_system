import json,re,copy
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000';OUT=ROOT/'frontend/public/help/20261211';OUT.mkdir(exist_ok=True)
src=urlopen(BASE+'/src/components/common/InvoiceIssuerFields.vue').read().decode();vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',src).group(1)
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';import Business from '/src/components/common/BusinessInvoiceRequestDialog.vue';import Translation from '/src/components/common/InvoiceRequestDialog.vue';const module=ref('translation');window.demo={set(v){module.value=v}};createApp({render:()=>module.value==='translation'?h(Translation,{key:module.value,projectIds:['p1','p2']}):h(Business,{key:module.value,modelValue:true,module:module.value,projectId:'p1',projectIds:['p1','p2']})}).use(ElementPlus).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
subjects=[{'key':key,'name':name,'title':name,'party':{}} for key,name in [('guangzhou','广州开票主体'),('shenzhen','深圳开票主体'),('shanghai','上海开票主体')]]
settings={row['key']:{'settings_revision':1,'recipients':[{'id':'receiver','name':'演示接收人'}]} for row in subjects}
projects=[dict(id='p'+str(i),project_id='p'+str(i),order_no='DEMO-00'+str(i),project_name='演示项目'+str(i),client_id='c'+str(i),client_name='演示客户'+str(i),buyer_group='c'+str(i),buyer_options=[{'title':'演示客户'+str(i)}],client_party={'title':'演示客户'+str(i)},client_party_options=[{'title':'演示客户'+str(i)}],default_subject='guangzhou',invoice_selection={'subject_key':'guangzhou','invoice_type':'electronic_normal','revision':0},totals={'CNY':'100.00'},revision=1) for i in [1,2]]
preview=dict(client_name='演示客户',month='2026-11',projects=projects,subjects=subjects,recipients=[{'id':'receiver','name':'演示接收人'}],settings_revision=1,recipient_settings=settings,customer_groups=[{'client_id':row['client_id'],'group_id':row['client_id'],'project_ids':[row['project_id']],'totals':row['totals']} for row in projects])
writes=[];errors=[]
def api(route):
 path=urlsplit(route.request.url).path
 if path.endswith('/request-number'):result={'request_number':'IR-261211-004'}
 elif path.endswith('/preview'):result=preview
 elif path.endswith('/history'):result={'items':[]}
 elif path.endswith('/send') or path.endswith('/batch'):
  data=json.loads(route.request.post_data);writes.append(data)
  rows=copy.deepcopy(projects)
  for row in rows:
   issuer=data['buyer_issuers'][row['buyer_group']];row['issuer']={**issuer,'subject':next(v for v in subjects if v['key']==issuer['subject_key']),'invoice_type_label':'电子普票'}
  result={'id':'request-demo','created_at':'2026-12-08T15:00:00+08:00','snapshot':{**preview,'request_number':data['request_number'],'issuer_mode':'multiple','projects':rows,'subject':subjects[0],'invoice_type':'电子普票','sender':'演示发送人'},'can_process':False,'is_sender':True,'module':'annotation'}
 else:result={'items':[],'total':0}
 route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge');ctx=browser.new_context(viewport={'width':1400,'height':1050});ctx.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));localStorage.setItem('user_id','demo')");ctx.route(re.compile(r'^http://localhost:3000/api/'),api);ctx.route(BASE+'/issuer-test',lambda r:r.fulfill(content_type='text/html',body=html));page=ctx.new_page();page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/issuer-test')
 for module in ['translation','interpretation','annotation','recruitment']:
  page.evaluate('v=>demo.set(v)',module);page.get_by_role('tab',name='多主体多客户',exact=True).click()
  expect(page.locator('.invoice-request-number')).to_contain_text('IR-261211-004')
  groups=page.locator('.invoice-customer-group') if module=='translation' else page.locator('.business-invoice-request .el-form details')
  expect(groups).to_have_count(2)
  assert groups.evaluate_all('(els)=>els.every(e=>!e.open)')
  groups.nth(0).locator('summary').first.click();groups.nth(1).locator('summary').first.click()
  second=groups.nth(1).locator('.invoice-issuer-fields .el-select').first;second.click();page.get_by_role('option',name='上海开票主体',exact=True).click()
  page.screenshot(path=str(OUT/(module+'-multiple-issuers.png')))
  page.get_by_role('button',name='发送开票需求',exact=True).click()
  page.wait_for_timeout(350)
  assert writes[-1]['request_number']=='IR-261211-004' and writes[-1]['issuer_mode']=='multiple' and writes[-1]['buyer_issuers']['c1']['subject_key']=='guangzhou' and writes[-1]['buyer_issuers']['c2']['subject_key']=='shanghai'
  if module!='translation':expect(page.get_by_text('上海开票主体 · 电子普票',exact=False)).to_be_visible();page.screenshot(path=str(OUT/(module+'-received-issuers.png')))
 assert not errors,errors
 browser.close()
print('PASS: four modules; two tabs; per-customer sections initially collapsed; different issuer payloads; recipient issuer labels; mocked sends only')
