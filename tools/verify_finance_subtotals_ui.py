"""四类财务主表金额小计默认折叠；业务接口全部模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');errors=[]
        for module in ['translation','interpretation','annotation','recruitment']:
            path=module+'/CustomerFinance' if module in ['translation','interpretation'] else 'BusinessFinance'
            props={} if module in ['translation','interpretation'] else {'moduleOverride':module}
            html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;import Component from COMPONENT;createApp({render:()=>h(Component,PROPS)}).use(createRouter({history:createWebHistory(),routes:[{path:'/subtotal-ui-test',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router')).replace('from COMPONENT','from '+json.dumps('/src/views/project/'+path+'.vue')).replace('PROPS',json.dumps(props))
            page=browser.new_page(viewport={'width':1800,'height':1100});page.set_default_timeout(15000)
            page.add_init_script("localStorage.setItem('user_id','subtotal-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));")
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.route(BASE+'/api/**',lambda route:route.fulfill(json={'items':[],'total':0,'client_subtotals':[],'customer_subtotals':[],'subtotals':[],'periods':[],'clients':[],'sub_clients':[]}))
            page.route(BASE+'/subtotal-ui-test',lambda route:route.fulfill(content_type='text/html',body=html));page.goto(BASE+'/subtotal-ui-test')
            summary=page.locator('summary').filter(has_text='客户金额小计' if module=='translation' else '当前筛选金额小计');expect(summary).to_have_count(1)
            details=summary.locator('..');assert details.evaluate('el=>el.tagName')=='DETAILS';assert not details.evaluate('el=>el.open')
            summary.click();assert details.evaluate('el=>el.open')
            expect(details.locator('.el-table' if module=='translation' else '.el-descriptions' if module=='interpretation' else 'p')).to_be_visible()
            summary.click();assert not details.evaluate('el=>el.open')
            details.screenshot(path=str(ROOT/f'frontend/public/help/20261205/subtotals-collapsed-{module}.png'),animations='disabled')
            page.close();print('PASS',module,flush=True)
        browser.close();assert not errors,errors

if __name__=='__main__':run()
