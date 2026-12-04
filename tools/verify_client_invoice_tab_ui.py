"""开票需求入口直接打开对应客户财务发票页，全部接口模拟。"""
import json,re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;
import Request from '/src/components/common/InvoiceRequestDialog.vue';import ClientWindow from '/src/components/common/ClientManagementWindow.vue';
import {clientManagementTarget} from '/src/utils/clientManagementWindow.js';
createApp({setup(){return ()=>h('main',[h(Request,{projectIds:['p1']}),clientManagementTarget.value?h(ClientWindow):null])}}).use(createRouter({history:createWebHistory(),routes:[{path:'/invoice-tab-test',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    errors=[];calls=[]
    def api(route):
        path=urlsplit(route.request.url).path;calls.append(path)
        if path.endswith('/invoice-workflow/requests/preview'):
            result={'projects':[{'project_id':'p1','client_id':'c1','client_name':'演示客户','order_no':'TP-261204-001','project_name':'演示项目','default_subject':'guangzhou','client_party':{},'invoice_selection':{'invoice_type':'electronic_normal','revision':0}}],
                    'customer_groups':[{'client_id':'c1','client_name':'演示客户','project_ids':['p1'],'totals':{'CNY':'100'}}],'recipients':[],'subjects':[]}
        elif path=='/api/clients/c1':result={'id':'c1','client_code':'DEMO-001','client_name':'演示客户','client_short_name':'演示客户','customer_type':'corporate','contacts':[],'sub_clients':[]}
        elif path.endswith('/buyers'):result={'client':{'id':'c1','name':'演示客户','code':'DEMO-001'},'sub_clients':[]}
        elif path=='/api/invoice-parties/clients/c1':result={'revision':0,'party':{},'parties':[],'invoice_type':'electronic_normal'}
        else:result={'items':[],'total':0}
        route.fulfill(json=result)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1600,'height':1100})
        page.set_default_timeout(30000)
        page.add_init_script("localStorage.setItem('user_id','invoice-demo');localStorage.setItem('user_permissions',JSON.stringify(['clients:read','clients:write','projects:read','projects:write']))")
        page.route(BASE+'/invoice-tab-test',lambda r:r.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',api)
        page.on('pageerror',lambda e:errors.append(e.stack))
        page.goto(BASE+'/invoice-tab-test')
        page.get_by_role('button',name='查看客户管理开票设置',exact=True).click()
        tabs=page.locator('.client-editor-tabs')
        expect(tabs.get_by_role('tab',name='财务信息',exact=True)).to_have_attribute('aria-selected','true')
        panel=tabs.locator('.customer-finance-panel')
        # The finance tab nests the shared invoice management component.
        invoice=tabs.get_by_role('tab',name='发票',exact=True)
        expect(invoice).to_have_attribute('aria-selected','true')
        expect(tabs).to_contain_text('客户开票信息')
        assert '/api/clients/c1' in calls
        page.wait_for_timeout(400)
        out=Path(__file__).resolve().parents[1]/'tmp/client-invoice-tab';out.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(out/'invoice-tab.png'))
        assert not errors,errors
        browser.close()
    print('PASS: invoice request link opens the matching client with finance/invoice tabs selected')

if __name__=='__main__':run()
