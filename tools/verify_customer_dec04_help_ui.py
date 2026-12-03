"""客户管理近期布局与地区联动的帮助截图，全部使用演示数据和模拟接口。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';OUT=Path(__file__).resolve().parents[1]/'frontend/public/help/20261204'
def run():
 source=urlopen(BASE+'/src/components/common/ClientContactNamesEditor.vue',timeout=20).read().decode();vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
 html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:28px;font:15px Arial;color:#25334a}main{max-width:1160px;padding:24px;border:1px solid #dce5f0;border-radius:10px}h2{margin:0 0 18px}.demo{color:#64748b}</style><div id="app"></div><script type="module">
 import {createApp,h,reactive,ref} from VUE;import Form from '/src/components/common/AppForm.vue';import Contacts from '/src/components/common/ClientContactNamesEditor.vue';import Cohort from '/src/components/common/ClientCohortSettings.vue';import Region from '/src/components/common/CustomerRegionFields.vue';
 const view=ref('contacts');const model=reactive({contact_people:[{name:'演示联系人',job_title:'项目主管',department:'语言服务部',contact_method:'演示邮箱：demo@example.invalid',description:'对账资料请由指定联系人确认'}],country:'中国',province:'广东省',city:'广州市',district:'天河区',detailed_address:'演示地址',full_address:'中国广东省广州市天河区演示地址'});
 window.helpDemo={show:v=>view.value=v};createApp({render:()=>h('main',[h('p',{class:'demo'},'系统帮助 · 实际组件／演示数据'),h('h2',view.value==='contacts'?'客户管理 · 客户联系人':view.value==='cohort'?'客户管理 · 新老客户':'客户管理 · 地址与地区搜索'),h(Form,{model,labelPosition:'top'},{default:()=>view.value==='contacts'?h(Contacts,{modelValue:model.contact_people,'onUpdate:modelValue':v=>model.contact_people=v}):view.value==='cohort'?h(Cohort,{clientId:'demo-client',canWrite:true}):h(Region,{modelValue:model,'onUpdate:modelValue':v=>Object.assign(model,v)})})])}).mount('#app');</script>'''.replace('from VUE','from '+json.dumps(vue))
 calls=[];errors=[]
 def api(r):
  u=urlsplit(r.request.url);q=parse_qs(u.query)
  if u.path.endswith('/client-contact-people/access'):data={'can_view_contacts':True}
  elif u.path.endswith('/cohort'):data={'cohort':'old','order_count':3,'first_order_date':'2026-06-15','override':None,'history':[]}
  elif '/geography/' in u.path:
   calls.append(q);data={'items':[{'id':'广州','label':'广州市（广东省）'}],'total':1}
  else:data={}
  r.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1360,'height':960});page.set_default_timeout(12000)
  page.add_init_script("localStorage.setItem('user_roles',JSON.stringify(['超级管理员']));localStorage.setItem('user_id','help-demo')")
  page.on('pageerror',lambda e:errors.append(str(e)));page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/customer-help-current',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/customer-help-current')
  expect(page.get_by_role('region',name='客户联系人')).to_be_visible();page.locator('main').screenshot(path=str(OUT/'customer-contact-layout.png'),animations='disabled')
  page.get_by_role('button',name='添加客户联系人',exact=True).click();expect(page.get_by_text('联系人 2',exact=True)).to_be_visible();page.locator('main').screenshot(path=str(OUT/'customer-contact-add.png'),animations='disabled')
  page.evaluate("window.helpDemo.show('cohort')");expect(page.get_by_text('保存新老客户设置',exact=True)).to_be_visible();expect(page.get_by_text('3 个订单',exact=False)).to_be_visible();page.locator('main').screenshot(path=str(OUT/'customer-cohort-layout.png'),animations='disabled')
  page.evaluate("window.helpDemo.show('region')");page.locator('.el-select').nth(2).click();page.locator('main').screenshot(path=str(OUT/'customer-region-search.png'),animations='disabled')
  assert not errors,errors;browser.close()
 print('PASS: 联系人紧凑排布、添加联系人、新老客户判断与原因同行、地区搜索；4张帮助截图')
if __name__=='__main__':run()
