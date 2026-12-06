"""客户及子客户分区帮助截图；仅模拟接口，不保存业务资料。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
code=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',code).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;import Clients from '/src/views/client/Clients.vue';createApp({render:()=>h(Clients,{ref:vm=>window.vm=vm})}).use(createRouter({history:createWebHistory(),routes:[{path:'/client-regions-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
def api(route):
 path=urlsplit(route.request.url).path
 if path.endswith('/page'):data={'items':[],'total':0}
 elif path.endswith('/editor-drafts'):data={'payload':None,'revision':0}
 elif '/business-numbers/' in path:data={'number':'CL-DEMO-001','token':'00000000-0000-4000-8000-000000000001'}
 else:data=[]
 route.fulfill(json=data)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1050});errors=[]
 page.add_init_script("localStorage.setItem('user_id','client-help-demo');localStorage.setItem('user_permissions','[\"*\"]');localStorage.setItem('user_roles','[\"admin\"]');")
 page.on('pageerror',lambda e:errors.append(str(e)));page.route(BASE+'/api/**',api);page.route(BASE+'/client-regions-check',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/client-regions-check')
 page.get_by_role('button',name='新增客户',exact=True).click();dialog=page.locator('.el-dialog:visible').last
 expect(dialog.locator('.client-basic-region')).to_have_attribute('open','')
 page.screenshot(path=str(ROOT/'frontend/public/help/20261206/client-basic-regions.png'),animations='disabled')
 region=dialog.locator('.customer-region-section');region.scroll_into_view_if_needed();page.screenshot(path=str(ROOT/'frontend/public/help/20261206/client-contact-region.png'),animations='disabled')
 dialog.get_by_role('button',name='关闭窗口',exact=True).click()
 page.evaluate("()=>window.vm.$.setupState.handleAddSubForParent({id:'00000000-0000-4000-8000-000000000001',client_short_name:'演示母客户',client_name:'演示母客户全称'})")
 dialog=page.locator('.el-dialog:visible').last;expect(dialog.get_by_text('子客户简称',exact=True).first).to_be_visible()
 page.screenshot(path=str(ROOT/'frontend/public/help/20261206/sub-client-basic-regions.png'),animations='disabled')
 dialog.locator('.customer-region-section').scroll_into_view_if_needed();page.screenshot(path=str(ROOT/'frontend/public/help/20261206/sub-client-contact-region.png'),animations='disabled')
 assert not errors,errors
 browser.close()
print('PASS: 客户及子客户基本信息、联系人和地域分区，模拟页面截图')
