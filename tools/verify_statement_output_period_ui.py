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
const projectRef=ref();const child=ref(false),special=ref(false);window.demo={child,special};
createApp({render:()=>h('main',[h('h2','月份多选与操作区 · 演示数据'),h(Workspace,{key:String(child.value)+String(special.value),clientId:'c1',subClientId:child.value?'s1':undefined,billingMonth:'2026-11',projectSelection:options=>projectRef.value.statementSelection(options),settlementScope:'special'},{'client-actions':()=>h('span','客户历史与合并操作区'),'customer-projects':({months,previewChanged,selectionChanged})=>h(Finance,{ref:projectRef,'onStatement-preview-change':previewChanged,'onStatement-selection-change':selectionChanged,clientId:'c1',subClientId:child.value?'s1':undefined,clientScope:true,statementClientView:true,initialMonth:'2026-11',previewMonths:months,settlementScope:special.value?'special':undefined,managerQuery:{only_mine:true}})})])}).use(createRouter({history:createWebHistory(),routes:[{path:'/month-project-check',component:{render:()=>null}}]})).mount('#app');
</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    projects=[dict(id='p'+str(i),root_id='p'+str(i),order_no=f'TP-26{month}01-00{i}',project_name=name,
        client_id=client,sub_client_id='s1',billing_month='2026-'+month,first_billing_period={'month':'2026-'+month,'number':1},
        client_short_name='演示客户',pricing_mode='fixed',currency='CNY',children=[],prices=[],word_count_matrix={},statement_required=True)
        for i,(month,name,client) in enumerate([('10','OctoberProject','c1'),('11','NovemberProject','c1'),('12','DecemberProject','c1'),('10','OtherClientProject','c2')],1)]
    calls=[];errors=[];generated=[];revision=0
    def api(route):
        nonlocal revision
        path=urlsplit(route.request.url).path;q=parse_qs(urlsplit(route.request.url).query)
        if path.endswith('/page'):
            calls.append(q);months=q.get('billing_months',q.get('billing_month',[]))
            rows=[r for r in projects if r['client_id'] in q.get('client_ids',['c1']) and (not months or r['first_billing_period']['month'] in months)]
            result={'items':rows,'total':len(rows),'client_subtotals':[]}
        elif path.endswith('/statement-preview'):
            result={'company':'演示公司','title':'对账单','client_name':'演示客户','months':['2026-11'],'rows':[],'totals':{},'pending':[],'settings':{}}
        elif path.endswith('/generation-status'):
            result={'exists':bool(generated),'preview_generated':any(x['generation_source']=='preview' for x in generated),'direct_generated':any(x['generation_source']=='direct' for x in generated)}
        elif path.endswith('/translation-statement-workspaces/import'):
            if not route.request.post_data_json.get('billing_adjustment_plan'):
                route.fulfill(status=409,content_type='application/json',body=json.dumps({'detail':{'code':'statement_billing_adjustment_required','message':'是否确认要调整项目的账单月份／账期？确认后只修改第二账期，保留第一账期和操作记录。','plan':'demo-output-plan','projects':[{'order_no':'TP-261001-001','before':{'first':{'month':'2026-10','number':1},'second':None},'after':{'month':'2026-11','number':1}}]}},ensure_ascii=False));return
            generated.append(route.request.post_data_json);revision+=1
            result={'client_id':'c1','revision':revision,'documents':[],'payload':{'tasks':{},'roots':{}},'pending_tasks':[],'generation_saved':True}
        elif '/translation-statement-workspaces/' in path:result={'client_id':'c1','revision':revision,'documents':[],'payload':{'tasks':{},'roots':{}},'pending_tasks':[]}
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
        out=ROOT/'tmp/statement-preview-generation';out.mkdir(parents=True,exist_ok=True)
        panel=page.locator('details.customer-projects-panel')
        expect(panel.locator('.finance-project-table')).to_contain_text('NovemberProject')
        source=page.get_by_label('客户项目合并月份');source.click()
        page.locator('.el-picker-panel:visible td').nth(9).click();page.locator('h2').click()
        expect(panel.locator('.finance-project-table')).to_contain_text('OctoberProject')
        output=page.get_by_role('combobox',name='账单月份',exact=True)
        output.click();page.wait_for_timeout(400)
        page.locator('.el-picker-panel:visible td[aria-label=October]').last.click(force=True);page.locator('h2').click()
        assert '2026-10' in source.input_value() and '2026-11' in source.input_value()
        expect(panel.locator('.finance-project-table')).to_contain_text('OctoberProject')
        expect(panel.locator('.finance-project-table')).to_contain_text('NovemberProject')
        button=panel.get_by_role('button',name='生成对账单',exact=True)
        button.click();page.locator('.el-message-box:visible').get_by_role('button',name='确认并记录',exact=True).click()
        confirm=page.locator('.el-message-box:visible').filter(has_text='确认调整项目账单月份');expect(confirm).to_contain_text('是否确认要调整')
        out=ROOT/'tmp/statement-output-period';out.mkdir(parents=True,exist_ok=True)
        page.wait_for_timeout(500)
        page.screenshot(path=str(out/'confirm.png'))
        confirm.get_by_role('button',name='取消',exact=True).click()
        expect(button).to_be_enabled();assert not generated
        button.click();page.locator('.el-message-box:visible').get_by_role('button',name='确认并记录',exact=True).click()
        page.locator('.el-message-box:visible').get_by_role('button',name='确认调整并生成',exact=True).click()
        expect(panel.get_by_role('button',name='再生成对账单',exact=True)).to_be_visible()
        assert set(generated[-1]['project_months'])=={'2026-10','2026-11'}
        assert generated[-1]['months']==['2026-11']
        assert generated[-1]['order_ids']==['p1','p2'] or set(generated[-1]['order_ids'])=={'p1','p2'}
        assert generated[-1]['billing_adjustment_plan']=='demo-output-plan'
        assert not errors,errors
        browser.close()
    print('PASS: independent source/output months, cancellation and confirmed generation')

if __name__=='__main__':run()
