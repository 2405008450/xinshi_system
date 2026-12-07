"""招聘价格窗口多组薪资计价：接口模拟，覆盖添加、删除、保存与重开。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]
source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1))
payload=dict(revision=1,salary_pricing=True,salary_period='monthly',salary_basis=2000,salary_multiplier=0.5,rates=[dict(direction='工程师',amount=1000,currency='CNY',unit='人',quantity=1)],settlement=dict(payment_method='individual',tax_basis='incl_tax',billing_month='2026-12',payments=[],invoice_required=True,statement_required=True),settlement_adjustments=[],explanation='')
row=dict(id='p1',module='recruitment',order_no='HP-DEMO-001',project_name='招聘组合计价演示',position_title='工程师',client_id='c1',client_short_name='演示客户',headcount_min=1,revision=1,service_fee_type='monthly_salary_multiple',service_fee_multiplier=0.5,payload=payload)
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;import Finance from '/src/views/project/BusinessFinance.vue';let initial=ROW;createApp({setup(){const current=ref(initial);window.reopen=data=>current.value=data;return()=>h(Finance,{editorOnly:true,moduleOverride:'recruitment',editorRow:current.value})}}).use(createRouter({history:createWebHistory(),routes:[{path:'/salary-combinations-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router')).replace('ROW',json.dumps(row,ensure_ascii=False))
writes=[];errors=[]
def api(route):
 path=urlsplit(route.request.url).path
 if path.endswith('/business-finance/recruitment/project/p1') and route.request.method=='PUT':
  data=route.request.post_data_json;writes.append(data);row['payload']={**data,'revision':2};row['revision']=2;result=row
 elif path.endswith('/page'):result={'items':[row],'total':1}
 else:result={'items':[],'users':[],'total':0,'revision':1}
 route.fulfill(json=result)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1600,'height':1050});page.set_default_timeout(12000)
 page.add_init_script("localStorage.setItem('user_id','salary-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read','finance:write']));")
 page.on('pageerror',lambda e:errors.append(str(e)));page.route(BASE+'/api/**',api);page.route(BASE+'/salary-combinations-check',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/salary-combinations-check')
 dialog=page.locator('.business-finance-editor:visible');expect(dialog).to_be_visible();groups=dialog.locator('.salary-combination')
 expect(groups).to_have_count(1);expect(groups.first.locator('h4')).to_have_text('组合单价');expect(groups.first.locator('input').nth(2)).to_have_value('2000.00')
 dialog.get_by_role('button',name='添加组合单价',exact=True).click();expect(groups).to_have_count(2)
 expect(groups.first.locator('h4')).to_have_text('组合单价1');expect(groups.nth(1).locator('h4')).to_have_text('组合单价2')
 second=groups.nth(1);second.get_by_text('年薪',exact=True).click()
 second.locator('.el-form-item').filter(has_text='年薪金额').get_by_role('spinbutton').fill('100000')
 second.locator('.el-form-item').filter(has_text='倍数').get_by_role('spinbutton').fill('0.1');second.locator('h4').click()
 expect(dialog.get_by_text('结算总价：11000.00',exact=True)).to_be_visible()
 dialog.get_by_role('button',name='添加组合单价',exact=True).click();expect(groups).to_have_count(3)
 groups.nth(2).get_by_role('button',name='移除组合单价',exact=True).click();expect(groups).to_have_count(2)
 page.screenshot(path=str(ROOT/'tmp/recruitment-salary-combinations.png'),animations='disabled')
 dialog.locator('.el-dialog__footer').get_by_role('button',name='保存并记录',exact=True).click();expect(dialog).not_to_be_visible()
 assert len(writes)==1 and len(writes[0]['rates'])==2 and writes[0]['rates'][1]['salary_period']=='annual'
 assert writes[0]['rates'][1]['salary_multiplier']==0.1 and writes[0]['rates'][0]['salary_basis']==2000
 page.evaluate('(data)=>window.reopen(data)',row);expect(dialog).to_be_visible();expect(groups).to_have_count(2)
 expect(groups.nth(1).locator('.el-form-item').filter(has_text='年薪金额').get_by_role('spinbutton')).to_have_value('100000.00')
 page.set_viewport_size({'width':650,'height':850});bounds=dialog.bounding_box();assert bounds['x']>=0 and bounds['x']+bounds['width']<=651
 assert not errors,errors
 browser.close()
print('PASS: 新增组合、独立月薪年薪、实时合计、移除、保存重开及小屏')
