"""模拟报告接口验证内容搜索、防抖、日期范围及清空，不读取业务数据。"""
import json,re
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app" style="padding:16px"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js';import Reports from '/src/views/schedule/components/ReceivedWorkReports.vue';const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:Reports}]});const app=createApp({render:()=>h(Reports)});app.use(router);await router.isReady();app.mount('#app')</script>'''.replace('VUE',json.dumps(vue))
requests=[]
def api(route):
    u=urlparse(route.request.url)
    if u.path.endswith('/received'):
        requests.append(parse_qs(u.query));data={'items':[],'total':0,'idle_over_limit_count':0}
    else:data={'people':[],'departments':[]}
    route.fulfill(content_type='application/json',body=json.dumps(data))

with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1500,'height':950});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api)
    page.route(BASE+'/report-content-search-check',lambda r:r.fulfill(content_type='text/html',body=html))
    page.goto(BASE+'/report-content-search-check')
    field=page.get_by_role('textbox',name='搜索全部工作报告内容',exact=True)
    expect(field).to_be_visible()
    field.fill('演示客户 复核');page.wait_for_timeout(700)
    assert requests[-1]['content_keyword']==['演示客户 复核'] and 'date_from' not in requests[-1],requests
    assert requests[-1]['page']==['1']
    page.locator('.report-content-search .el-checkbox').click()
    page.wait_for_timeout(150);assert 'date_from' in requests[-1]
    page.locator('.report-content-search .el-checkbox').click()
    page.locator('.received-reports').screenshot(path='tmp/report-content-search-full.png')
    page.screenshot(path='frontend/public/help/20261129/work-report-content-search.png',clip={'x':16,'y':16,'width':1468,'height':265})
    field.fill('');page.wait_for_timeout(150)
    assert 'content_keyword' not in requests[-1] and 'date_from' in requests[-1]
    field.fill('检查');field.press('Enter');page.wait_for_timeout(100)
    assert requests[-1]['content_keyword']==['检查']
    page.get_by_role('button',name='重置',exact=True).click();page.wait_for_timeout(100)
    expect(field).to_have_value('');assert 'content_keyword' not in requests[-1]
    assert not errors,errors
    browser.close()
print('PASS: cross-report content search, 400ms auto-query, Enter, all-date/selected-date scope, clearing and reset')
