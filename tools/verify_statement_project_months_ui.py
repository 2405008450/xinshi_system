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
import Workspace from '/src/components/common/CustomerStatementWorkspace.vue';
import Finance from '/src/views/project/translation/CustomerFinance.vue';
const child=ref(false),special=ref(false);window.demo={child,special};
createApp({render:()=>h('main',[h('h2','月份多选与操作区 · 演示数据'),h(Workspace,{key:String(child.value)+String(special.value),clientId:'c1',subClientId:child.value?'s1':undefined,billingMonth:'2026-11',settlementScope:special.value?'special':undefined},{'client-actions':()=>h('span','客户历史与合并操作区'),'customer-projects':({months})=>h(Finance,{clientId:'c1',subClientId:child.value?'s1':undefined,clientScope:true,statementClientView:true,initialMonth:'2026-11',previewMonths:months,settlementScope:special.value?'special':undefined,managerQuery:{only_mine:true}})})])}).use(createRouter({history:createWebHistory(),routes:[{path:'/month-project-check',component:{render:()=>null}}]})).mount('#app');
</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    projects=[dict(id='p'+str(i),root_id='p'+str(i),order_no=f'TP-26{month}01-00{i}',project_name=name,
        client_id=client,sub_client_id='s1',billing_month='2026-'+month,first_billing_period={'month':'2026-'+month,'number':1},
        client_short_name='演示客户',pricing_mode='fixed',currency='CNY',children=[],prices=[],word_count_matrix={},statement_required=True)
        for i,(month,name,client) in enumerate([('10','OctoberProject','c1'),('11','NovemberProject','c1'),('12','DecemberProject','c1'),('10','OtherClientProject','c2')],1)]
    calls=[];errors=[]
    def api(route):
        path=urlsplit(route.request.url).path;q=parse_qs(urlsplit(route.request.url).query)
        if path.endswith('/page'):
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
        page.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','clients:read','clients:write']))")
        page.route(re.compile(r'^http://localhost:3000/api/'),api)
        page.route(BASE+'/month-project-check',lambda r:r.fulfill(content_type='text/html',body=html))
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(BASE+'/month-project-check')
        for kind in ['customer','child','special']:
            if kind!='customer':page.evaluate("k=>{window.demo.child.value=k==='child';window.demo.special.value=k==='special'}",kind)
            panel=page.locator('details.customer-projects-panel')
            if panel.get_attribute('open') is None:panel.locator('summary').first.click()
            table=panel.locator('.finance-project-table')
            expect(table).to_contain_text('NovemberProject');expect(table).not_to_contain_text('OctoberProject')
            picker=page.get_by_label('客户项目合并月份');picker.click()
            page.locator('.el-picker-panel:visible td').nth(9).click()
            page.locator('h2').click()
            expect(table).to_contain_text('OctoberProject');expect(table).to_contain_text('NovemberProject')
            expect(table).not_to_contain_text('DecemberProject');expect(table).not_to_contain_text('OtherClientProject')
            q=calls[-1];assert q['billing_months']==['2026-10','2026-11'] and 'billing_month' not in q,q
            assert q['first_billing_months']==['true'] and q['only_mine']==['true'] and q['client_ids']==['c1'],q
            if kind=='child':assert q['sub_client_id']==['s1']
            if kind=='special':assert q['settlement_scope']==['special']
            controls=panel.locator('.workspace-generation');expect(controls.get_by_role('button',name='生成对账单',exact=True)).to_be_visible()
            assert controls.bounding_box()['y']<table.bounding_box()['y']
            assert panel.locator('.workspace-toolbar').filter(has=page.get_by_label('对账单画布缩放')).count()==1
            out=ROOT/'tmp/statement-project-months';out.mkdir(parents=True,exist_ok=True)
            page.screenshot(path=str(out/(kind+'.png')))
            picker.click();page.locator('.el-picker-panel:visible td').nth(9).click();page.locator('h2').click()
            expect(table).not_to_contain_text('OctoberProject');expect(table).to_contain_text('NovemberProject')
        assert not errors,errors
        browser.close()
    print('PASS: customer/sub-client/special multi-month list, scope and toolbar layout')

if __name__=='__main__':run()
