"""Verify global local usage vs module help with real dialog components; APIs are mocked."""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';OUT=Path('tmp/dec13-dialog-usage');OUT.mkdir(parents=True,exist_ok=True)
compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import {createRouter,createMemoryHistory} from ROUTER;import Primary from '/src/components/common/CustomerPrimaryManagers.vue';import Clients from '/src/views/client/Clients.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
const mode=ref('primary');window.demoMode=mode;const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});router.push('/clients');createApp({render:()=>mode.value==='primary'?h(Primary,{clientId:'c1',canWrite:true}):h(Clients,{editorClientId:'c1'})}).use(router).component('DraggableFormDialog',Dialog).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
people=[dict(id='a',key='a',name='演示甲',username='demo-a'),dict(id='b',key='b',name='演示乙',username='demo-b')]
primary=dict(owner_type='client',owner_id='c1',name='演示客户',revision=1,source='manual',storage_ready=True,primaries=[people[0]],base_primaries=[people[0]],ranking=[],missing_projects=0,project_count=3,people=people,children=[])
client=dict(id='c1',client_code='CL-DEMO',client_name='演示客户全称',client_short_name='演示客户',client_status='active',addresses=[],contact_names=[],contact_people=[],sub_clients=[])
def api(route):
 path=urlsplit(route.request.url).path
 if path.endswith('/projects'):data={'items':[]}
 elif path.endswith('/history'):data={'items':[],'total':0}
 elif '/primary-managers/' in path:data=primary
 elif path=='/api/clients/c1':data=client
 elif '/draft' in path:data=None
 else:data=[]
 route.fulfill(json=data)
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge');page=b.new_page(viewport={'width':1500,'height':1050});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.add_init_script("localStorage.setItem('user_roles',JSON.stringify(['admin']));localStorage.setItem('user_id','a')");page.route(BASE+'/dialog-usage-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.route(re.compile(r'^http://localhost:3000/api/'),api);page.goto(BASE+'/dialog-usage-check');page.locator('.customer-primary-managers > details > summary').nth(1).click()
 for button,title,key in [('恢复自动统计','恢复自动统计','restore'),('交接及转交项目','交接主负责人及项目','handover'),('调整主负责人','调整主负责人','adjust')]:
  page.get_by_role('button', name=button, exact=True).click()
  dialog = page.locator('.primary-manager-edit-dialog:visible')
  usage = dialog.locator('.el-dialog__body > details.dialog-usage-instructions')
  expect(usage).to_have_count(1)
  expect(dialog.get_by_role('button', name=title+'帮助', exact=True)).to_have_count(0)
  expect(usage.locator('summary')).to_contain_text('使用说明')
  assert not usage.evaluate('node=>node.open')
  usage.locator('summary').click()
  expect(usage).to_contain_text({'adjust':'当前有效负责人','restore':'撤销当前客户','handover':'接收人'}[key])
  expect(page.locator('.module-help-dialog')).to_have_count(0)
  assert not any(word in usage.inner_text() for word in ['客户跟进行动','汇率','外勤管理'])
  usage.screenshot(path=OUT/('dialog-usage-'+key+'.png'), animations='disabled')
  usage.locator('summary').click()
  expect(usage.locator('.dialog-usage-content')).not_to_be_visible()
  dialog.get_by_role('button', name='最大化窗口', exact=True).click()
  expect(usage).to_be_visible()
  dialog.locator('.el-dialog__footer').get_by_role('button', name='取消', exact=True).click()
  expect(dialog).not_to_be_visible()
 page.evaluate("window.demoMode.value='clients'");large=page.locator('.client-form-dialog:visible');expect(large).to_be_visible();help_button=large.locator('.app-window-header-meta').get_by_role('button',name=re.compile('帮助$'));expect(help_button).to_be_visible();expect(large.locator(':scope > .el-dialog__body > .dialog-usage-instructions')).to_have_count(0);large.locator(':scope > .el-dialog__header').screenshot(path=OUT/'module-dialog-help.png',animations='disabled');help_button.click();help_dialog=page.locator('.module-help-dialog:visible');expect(help_dialog.locator('.project-operation-help')).to_be_visible();help_dialog.screenshot(path=str(OUT/'dialog-module-help-large-client.png'));assert not errors,errors
 print('PASS restore/handover/adjust local instructions; no cross-module content; close/maximize retained; real client edit keeps full module help; 5 screenshots')
 b.close()
