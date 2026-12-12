"""Mock-only regression for source field and standalone sub-client tab."""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';OUT=Path('frontend/public/help/20261211');OUT.mkdir(parents=True,exist_ok=True)
compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createMemoryHistory} from ROUTER;import Clients from '/src/views/client/Clients.vue';const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});router.push('/clients');createApp({render:()=>h(Clients,{editorClientId:'c1'})}).use(router).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
client=dict(id='c1',client_code='CL-DEMO',client_name='演示客户全称',client_short_name='演示客户',client_status='pending',customer_type='企业客户',contact_names=['演示联系人'],contact_people=[dict(name='演示联系人',contact_method='',description='')],sub_clients=[dict(id='s1',parent_client_id='c1',sub_client_code='CL-DEMO.001',client_name='演示子客户全称',client_short_name='演示子客户',contact_names=[],contact_people=[])],client_source='',client_source_origin='manual')
updates=[]
def api(route):
 path=urlsplit(route.request.url).path
 if path=='/api/clients/c1':
  if route.request.method=='PUT':updates.append(route.request.post_data_json)
  data=client
 elif '/draft' in path:data=None
 else:data=[]
 route.fulfill(json=data)
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge');page=b.new_page(viewport={'width':1600,'height':1100});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.add_init_script("localStorage.setItem('user_roles',JSON.stringify(['admin']));localStorage.setItem('user_id','demo')");page.route(BASE+'/client-source-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.route(re.compile(r'^http://localhost:3000/api/'),api);page.goto(BASE+'/client-source-check');dialog=page.locator('.client-form-dialog:visible');expect(dialog.get_by_role('tab',name='客户来源',exact=True)).to_have_count(0);region=dialog.locator('details.customer-region-section');expect(region).not_to_have_attribute('open','');region.locator('summary').click();expect(region).to_have_attribute('open','');region.locator('summary').click();dialog.locator('.dialog-field-search-header__search input').fill('国家');page.locator('.project-field-search-popper:visible li').first.click();expect(region).to_have_attribute('open','');region.locator('summary').click();tabs=dialog.locator('.client-editor-tabs>.el-tabs__header .el-tabs__item').all_text_contents();assert tabs[:2]==['基本信息','子客户管理'],tabs
 field=dialog.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile('^客户来源$')));source=field.get_by_role('textbox');source.fill('朋友介绍');assert dialog.locator('details.client-basic-region .el-form-item').last.inner_text().startswith('客户来源');field.scroll_into_view_if_needed();dialog.screenshot(path=str(OUT/'client-source-manual-basic.png'));dialog.locator('.el-dialog__footer').get_by_role('button',name='确定',exact=True).click();expect(dialog).not_to_be_visible();assert updates[-1]['client_source']=='朋友介绍';assert 'client_source_origin' not in updates[-1]
 client.update(client_source='新咨询登记：搜索引擎',client_source_origin='consultation');page.reload();dialog=page.locator('.client-form-dialog:visible');field=dialog.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile('^客户来源$')));source=field.get_by_role('textbox');expect(source).to_have_value('新咨询登记：搜索引擎');expect(source).to_have_attribute('readonly','');field.scroll_into_view_if_needed();dialog.screenshot(path=str(OUT/'client-source-consultation-basic.png'));dialog.get_by_role('tab',name='子客户管理',exact=True).click();expect(dialog.get_by_role('button',name='添加子客户',exact=True)).to_be_visible();expect(dialog.get_by_role('cell',name='演示子客户全称',exact=True)).to_be_visible();dialog.screenshot(path=str(OUT/'client-subclients-tab.png'));dialog.get_by_role('button',name='添加子客户',exact=True).click();sub=page.locator('.sub-client-editor-dialog:visible');expect(sub).to_be_visible();expect(sub.locator('details.customer-region-section')).not_to_have_attribute('open','');sub.locator('details.customer-region-section summary').click();expect(sub.locator('details.customer-region-section')).to_have_attribute('open','');assert not errors,errors
 print('PASS source tab removed; source in basic region manual save/consultation readonly; sub-client second tab and add dialog; 3 screenshots')
 b.close()
