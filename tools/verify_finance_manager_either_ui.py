"""Four financial modules, six entry types; all requests use mocked business data."""
import json,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'frontend/public/help/20261212'


def run():
    source=urlopen(BASE+'/src/components/common/FinanceManagerFilterButton.vue',timeout=30).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    router_source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    router=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',router_source).group(1)
    components={'translationMain':'/src/views/project/translation/CustomerFinance.vue','interpretationMain':'/src/views/project/interpretation/CustomerFinance.vue','businessMain':'/src/views/project/BusinessFinance.vue','quotation':'/src/components/common/CustomerQuotationDialog.vue','translationStatement':'/src/components/common/CustomerStatementDialog.vue','statement':'/src/components/common/InterpretationStatementDialog.vue','special':'/src/components/common/BusinessSpecialSettlementDialog.vue','invoice':'/src/components/common/FinanceInvoiceWorkspace.vue','translationAudit':'/src/components/common/ProjectPaymentDialog.vue','audit':'/src/components/common/BusinessFinanceLedgerDialog.vue'}
    html='''<meta charset="utf-8"><script type="module" src="/@vite/client"></script><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,shallowRef} from VUE;import {createRouter,createWebHistory} from ROUTER;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';const paths=PATHS;const component=shallowRef(null),props=shallowRef({});window.openScenario=async(key,data)=>{component.value=null;props.value=data;component.value=(await import(paths[key])).default};createApp({render:()=>component.value?h(component.value,props.value):null}).use(ElementPlus).use(createRouter({history:createWebHistory(),routes:[{path:'/finance-either-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('from ROUTER','from '+json.dumps(router)).replace('PATHS',json.dumps(components))
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ('translation','interpretation','annotation','recruitment'):
            ctx=browser.new_context(viewport={'width':1700,'height':1150});ctx.add_init_script("localStorage.setItem('user_id','11111111-1111-4111-8111-111111111111');localStorage.setItem('user_full_name','演示经理');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read','finance:write']))")
            queries=[];errors=[]
            def api(route):
                assert route.request.method=='GET','No live business mutations'
                url=urlsplit(route.request.url);params=parse_qs(url.query);queries.append((url.path,params))
                result={'items':[],'total':0,'units':[],'audit_units':[],'documents':[],'covered_project_ids':[],'allowed':False,'ready':True,'clientSubtotals':[],'subtotals':[],'settings':{},'options':[],'languages':[],'ledger_summary':None}
                if '/catalog' in url.path or url.path.endswith('/languages/'):result=[]
                route.fulfill(json=result)
            ctx.route(BASE+'/api/**',api);ctx.route(BASE+'/finance-either-check',lambda route:route.fulfill(content_type='text/html',body=html))
            page=ctx.new_page();page.on('pageerror',lambda error:errors.append(str(error)));page.goto(BASE+'/finance-either-check')
            page.wait_for_function("()=>typeof window.openScenario==='function'")
            for kind in ('main','quotation','statement','invoice','special','audit'):
                key=('translationMain' if module=='translation' else 'interpretationMain' if module=='interpretation' else 'businessMain') if kind=='main' else ('translationStatement' if module=='translation' else 'statement') if kind=='statement' else ('translationStatement' if module=='translation' else 'special') if kind=='special' else ('translationAudit' if module=='translation' else 'audit') if kind=='audit' else kind
                props={'modelValue':True,'module':module,'query':{'only_mine':False},'managerQuery':{'only_mine':False},'ledgerOnly':kind=='audit','settlementScope':'special' if kind=='special' else 'standard','title':'特殊结算' if kind=='special' else '对账单'}
                errors.clear();page.evaluate('([key,props])=>window.openScenario(key,props)',[key,props])
                control=page.locator('.finance-manager-control').first;expect(control).to_be_visible(timeout=30000)
                expect(control.locator('small')).to_have_text('客户经理默认为客户主负责人')
                expect(page.locator('.finance-window-managers').filter(has_text='客户主负责人：')).to_have_count(0)
                control.locator('.el-button').click()
                picker=page.locator('.el-dialog:visible').filter(has=page.locator('.finance-manager-basis')).last
                expect(picker.get_by_role('radio',name='仅客户主负责人',exact=True)).to_be_visible()
                expect(picker.get_by_role('radio',name='仅项目登记经理',exact=True)).to_be_visible()
                expect(picker.get_by_role('radio',name='客户主负责人或项目登记经理',exact=True)).to_be_visible()
                picker.get_by_text('客户主负责人或项目登记经理',exact=True).click()
                picker.get_by_role('button',name='取消',exact=True).click()
                control.locator('.el-button').click()
                expect(picker.get_by_role('radio',name='仅客户主负责人',exact=True)).to_be_checked()
                picker.get_by_text('本人（演示经理）',exact=True).click()
                picker.get_by_text('客户主负责人或项目登记经理',exact=True).click()
                OUT.mkdir(exist_ok=True)
                if kind in ('main','special','statement'):page.screenshot(path=str(OUT/f'finance-manager-{module}-{kind}-either.png'),animations='disabled')
                first=len(queries);picker.get_by_role('button',name='确定',exact=True).click();expect(picker).not_to_be_visible()
                page.wait_for_timeout(650)
                assert any(params.get('manager_basis')==['either'] and params.get('only_mine')==['true'] for _,params in queries[first:]),(module,kind,queries[first:])
                control.locator('.el-button').click();expect(picker.get_by_role('radio',name='客户主负责人或项目登记经理',exact=True)).to_be_checked()
                picker.get_by_role('button',name='取消',exact=True).click()
                assert not errors,(module,kind,errors)
                print(module,kind,'PASS',flush=True)
            ctx.close()
        browser.close()
    print('PASS 24 financial entry views: caption, three bases, cancel, applied either query, reopen; mock APIs only')


if __name__=='__main__':run()
