"""真实笔译模式切换提醒及有效／废除账单红字；接口全部模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
code=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',code).group(1))
prefix='<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from '+dep('vue')+';import {createRouter,createWebHistory} from '+dep('vue-router')+';'
suffix=".use(createRouter({history:createWebHistory(),routes:[{path:'/mode-notice-check',component:{render:()=>null}}]})).mount('#app')</script>"
finance=prefix+"import Finance from '/src/views/project/translation/CustomerFinance.vue';createApp({render:()=>h(Finance,{clientId:'c1'})})"+suffix
root=dict(id='p1',root_id='p1',client_id='c1',sub_client_id='s1',order_no='TP-DEMO-001',project_name='结算切换演示.docx',children=[],prices=[],currency='CNY',metric='words',unit_size=1,word_count_matrix={},totals={},adjusted_totals={},incomplete=True,payment_method='sub_client',statement_required=False)
paper=dict(company='演示公司',title='对账单',client_name='演示客户',month='2026-11',issue_date='2026-12-06',rows=[],totals={},pending=[],settings={},settlement_mode_notices=[dict(message='TP-DEMO-001 的结算模式已由“子客户合并结算”改为“多单合并结算”；本对账单未相应调整，需要重新生成对账单。')])
history=prefix+"import History from '/src/components/common/HistoricalStatementDisplay.vue';createApp({render:()=>h(History,{boards:"+json.dumps([dict(displayKey='a',name='有效对账单演示',versionLabel='1',status='active',statement=paper),dict(displayKey='v',name='废除对账单演示',versionLabel='2',status='void',statement=paper)],ensure_ascii=False)+"})})"+suffix
html=finance;errors=[]
def api(route):
 path=urlsplit(route.request.url).path
 if path.endswith('/page'):data={'items':[root],'total':1,'client_subtotals':[]}
 elif path.endswith('/project/p1'):
  data={'ready':True,'version':'v1','item':root,'reference_prices':{'items':[]}}
  if route.request.method=='PUT':
   root['payment_method']=route.request.post_data_json['payment_method']
   data['settlement_mode_notice']={'boards':[{'name':'2026-11 演示对账单','number':'TB-DEMO-001'}]}
 else:data={'items':[],'total':0,'users':[]}
 route.fulfill(json=data)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1000});page.set_default_timeout(15000)
 page.add_init_script("localStorage.setItem('user_id','notice-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read']));")
 page.route(BASE+'/api/**',api);page.route(BASE+'/mode-notice-check',lambda r:r.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/mode-notice-check')
 combo=page.get_by_role('combobox',name='TP-DEMO-001 结算模式',exact=True)
 combo.locator('xpath=ancestor::div[contains(@class,"el-select__wrapper")][1]').click();page.get_by_role('option',name='多单合并结算',exact=True).click()
 message=page.locator('.el-message-box:visible');expect(message).to_contain_text('TB-DEMO-001');expect(message).to_contain_text('需要重新生成对账单')
 message.screenshot(path=str(ROOT/'frontend/public/help/20261206/settlement-mode-switch-notice.png'),animations='disabled');message.get_by_role('button',name='知道了',exact=True).click()
 html=history;page.reload();expect(page.locator('.statement-settlement-mode-notice')).to_have_count(2)
 for notice in page.locator('.statement-settlement-mode-notice').all():assert notice.evaluate('el=>getComputedStyle(el).color')=='rgb(220, 38, 38)'
 page.screenshot(path=str(ROOT/'frontend/public/help/20261206/settlement-mode-red-statements.png'),animations='disabled');assert not errors,errors;browser.close()
print('PASS: 结算切换弹窗列明有效账单；有效及废除对账单均显示红色重生成提示')
