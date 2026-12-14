"""开发须知真实组件隔离界面验收，所有 API 使用演示数据。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
vr=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import{createApp,h}from VUE;import{createRouter,createWebHistory,RouterView}from VR;import Page from '/src/views/technology/TechnologyManagement.vue';import Notices from '/src/views/technology/TechnicalNotices.vue';import '/src/styles/theme.css';import '/src/styles/common.css';createApp({render:()=>h(RouterView)}).use(createRouter({history:createWebHistory(),routes:[{path:'/technology-management',component:Page,children:[{path:'notices',component:Notices}]}]})).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr))
uid='11111111-1111-4111-8111-111111111111'
row=dict(id=uid,title='开发流程与规范',section_key='technical-demo',parent_id=None,sort_order=0,has_content=True,is_active=True,children=[],content_json={'type':'doc','content':[{'type':'paragraph','content':[{'type':'text','text':'开发前确认需求，完成后记录进度与验收结果。'}]}]},updated_at=None,structure_updated_at=None)
errors=[];writes=[]
def api(route):
    path=route.request.url.split('/api/',1)[1].split('?')[0]
    if path=='project-notices/technical/tree':result=[row]
    elif path.endswith('/attachments'):result=[]
    elif path.endswith('/content'):
        data=route.request.post_data_json;row.update(content_json=data['content_json'],updated_at='2026-12-14T10:00:00+08:00');writes.append(data);result=row
    elif path=='project-notices/technical/sections/'+uid:result=row
    else:result={'items':[]}
    route.fulfill(json=result)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/technology-management/notices',lambda r:r.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/technology-management/notices')
    expect(page.get_by_role('heading',name='开发须知',exact=True)).to_be_visible()
    page.get_by_text('开发流程与规范',exact=True).first.click()
    expect(page.get_by_text('开发前确认需求，完成后记录进度与验收结果。',exact=True)).to_be_visible()
    shots=Path('frontend/public/help/20261214');shots.mkdir(exist_ok=True)
    expect(page.locator('.el-loading-mask:visible')).to_have_count(0)
    page.screenshot(path=str(shots/'technical-notices-page.png'))
    page.get_by_role('button',name='编辑内容',exact=True).click();edit=page.get_by_role('dialog',name='编辑开发须知 · 开发流程与规范',exact=True);expect(edit).to_be_visible()
    edit.locator('[contenteditable=true]').fill('开发规范演示：确认需求、更新进度、完成验收。');edit.get_by_role('button',name='保存',exact=True).click();expect(edit).not_to_be_visible();assert writes
    page.get_by_role('button',name='栏目管理',exact=True).click();manager=page.get_by_role('dialog',name='开发须知栏目管理',exact=True);expect(manager.get_by_role('button',name='新增一级栏目',exact=True)).to_be_visible()
    manager.screenshot(path=str(shots/'technical-notices-columns.png'))
    assert not errors,errors
    print('notices navigation, rich text save, section manager: passed');browser.close()
