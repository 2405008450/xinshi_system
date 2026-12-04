"""Real statement project list month selection and toolbar placement; all APIs mocked."""
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;
import Settings from '/src/components/common/ClientSettlementSettings.vue';
import {clientManagementTarget} from '/src/utils/clientManagementWindow.js';
const module=ref('translation');window.demo={module,target:clientManagementTarget};
createApp({render:()=>h('main',[h('h2','客户自身结算设置 · 演示数据'),h(Settings,{clientId:'c1',module:module.value})])}).use(createRouter({history:createWebHistory(),routes:[{path:'/month-project-check',component:{render:()=>null}}]})).mount('#app');
</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    projects=[dict(id='p'+str(i),root_id='p'+str(i),order_no=f'TP-26{month}01-00{i}',project_name=name,
        client_id=client,sub_client_id='s1',billing_month='2026-'+month,first_billing_period={'month':'2026-'+month,'number':1},
        client_short_name='演示客户',pricing_mode='fixed',currency='CNY',children=[],prices=[],word_count_matrix={},statement_required=True)
        for i,(month,name,client) in enumerate([('10','OctoberProject','c1'),('11','NovemberProject','c1'),('12','DecemberProject','c1'),('10','OtherClientProject','c2')],1)]
    calls=[];errors=[]
    def api(route):
        path=urlsplit(route.request.url).path;q=parse_qs(urlsplit(route.request.url).query)
        if path.endswith('/statement-preference'):
            result={'revision':1,'statement_default':'required','quotation_required':True,'invoice_required':False,'payment_method':'monthly','tax_included':True}
        elif '/settlement-settings/client/' in path:
            result={'revision':1,'statement_required':True,'quotation_required':False,'invoice_required':True,'payment_method':'monthly'}
        elif path.endswith('/page'):
            calls.append(q);months=q.get('billing_months',q.get('billing_month',[]))
            rows=[r for r in projects if r['client_id'] in q.get('client_ids',['c1']) and (not months or r['first_billing_period']['month'] in months)]
            result={'items':rows,'total':len(rows),'client_subtotals':[]}
        elif '/translation-statement-workspaces/' in path:result={'client_id':'c1','revision':0,'documents':[],'payload':{'tasks':{},'roots':{}},'pending_tasks':[]}
        elif path.endswith('/generation-status'):result={'exists':False}
        elif path.endswith('/preferences'):result={'revision':0}
        else:result={'items':[],'total':0}
        route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1600,'height':1100})
        page.set_default_timeout(15000)
        page.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','clients:read']))")
        page.route(re.compile(r'^http://localhost:3000/api/'),api)
        page.route(BASE+'/month-project-check',lambda r:r.fulfill(content_type='text/html',body=html))
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(BASE+'/month-project-check')
        for module in ['translation','interpretation','annotation','recruitment']:
            page.evaluate('value=>window.demo.module.value=value',module)
            page.get_by_text('查看客户自身设置',exact=True).click() if module=='translation' else None
            section=page.locator('.client-settlement-settings')
            expect(section).to_contain_text('以下为客户自身的设置')
            if module=='translation':expect(section.get_by_role('combobox',name='是否需报价单',exact=True)).to_be_disabled()
            if module in ['annotation','recruitment']:expect(section).to_contain_text('暂无独立的客户级结算设置')
            section.get_by_role('button',name='客户管理 · 客户结算设置',exact=True).click()
            dialog=page.locator('.client-settlement-readonly:visible')
            expect(dialog).to_be_visible()
            expect(dialog.locator('.el-dialog__header')).to_contain_text({'translation':'笔译','interpretation':'口译','annotation':'标注','recruitment':'招聘'}[module])
            if module=='translation':
                before=dialog.bounding_box();handle=dialog.locator('.el-dialog__header').bounding_box()
                page.mouse.move(handle['x']+14,handle['y']+14);page.mouse.down();page.mouse.move(handle['x']+64,handle['y']+44);page.mouse.up()
                after=dialog.bounding_box();assert after['x']>=0 and after['y']>=0 and abs(after['x']-before['x'])>10
                dialog.locator('.el-dialog__body').evaluate('(element)=>element.scrollTop=900')
                expect(dialog.locator('.el-dialog__footer')).to_be_visible()
            out=ROOT/'tmp/client-settlement-settings' ;out.mkdir(parents=True,exist_ok=True)
            dialog.screenshot(path=str(out/(module+'.png')))
            dialog.get_by_role('button',name='关闭',exact=True).last.click();expect(dialog).not_to_be_visible()
        page.evaluate("localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','clients:read','clients:write']))")
        page.locator('.client-settlement-settings').get_by_role('button',name='客户管理 · 客户结算设置',exact=True).click()
        assert page.evaluate('window.demo.target.value')=={'client_id':'c1','financeSection':'settings','financeModule':'recruitment'}
        assert not errors,errors
        browser.close()
    print('PASS: independent customer settings and readonly customer management entry for four modules')

if __name__=='__main__':run()
