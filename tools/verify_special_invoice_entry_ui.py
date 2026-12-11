"""Four special-settlement entry dialogs open the unified invoice modal. APIs mocked."""
import json,re,sys
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tools.verify_invoice_lifecycle_ui import fixtures
BASE='http://localhost:3000';OUT=ROOT/'frontend/public/help/20261211'


def run():
    source=urlopen(BASE+'/src/components/common/FinanceInvoiceWorkspace.vue',timeout=30).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ('translation','interpretation','annotation','recruitment'):
            units,_,_=fixtures(module)
            units=deepcopy(units[:2]);units[0].update(invoice_scope='special',ledger_kind='statement',ledger_label='特殊结算演示单据')
            units[0]['audit_projects'][0].update(payment_method='special',project_name='特殊结算演示项目',invoice_required=True)
            units[1].update(invoice_scope='standard',ledger_label='普通结算演示项目')
            units[1]['audit_projects'][0]['project_name']='普通结算演示项目'
            ctx=browser.new_context(viewport={'width':1800,'height':1100})
            ctx.add_init_script("localStorage.setItem('user_id','demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']))")
            def api(route):
                assert route.request.method=='GET','No business writes during UI verification'
                path=urlsplit(route.request.url).path
                route.fulfill(json={'items':units} if '/settlement-units/' in path else {'items':[],'documents':[],'total':0,'allowed':False,'ready':True})
            ctx.route(BASE+'/api/**',api)
            component='CustomerStatementDialog' if module=='translation' else 'BusinessSpecialSettlementDialog'
            props={'modelValue':True,'module':module,'settlementScope':'special','title':'特殊结算','managerQuery':{'only_mine':False},'query':{'only_mine':False}}
            html='''<meta charset="UTF-8"><script type="module" src="/@vite/client"></script><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';import C from COMPONENT;createApp({render:()=>h(C,PROPS)}).use(ElementPlus).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('from COMPONENT','from '+json.dumps('/src/components/common/'+component+'.vue')).replace('C,PROPS','C,'+json.dumps(props))
            ctx.route(BASE+'/special-invoice-check',lambda route:route.fulfill(content_type='text/html',body=html))
            page=ctx.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(BASE+'/special-invoice-check')
            for _ in range(4):
                page.wait_for_timeout(1500)
                if page.locator('.special-invoice-button').count():break
                errors.clear();page.reload()
            expect(page.get_by_role('tab',name='特殊结算发票',exact=True)).to_have_count(0)
            button=page.locator('.special-invoice-button');expect(button).to_be_visible()
            OUT.mkdir(exist_ok=True);page.screenshot(path=str(OUT/f'special-{module}-invoice-entry.png'),animations='disabled')
            before=page.url;button.click()
            modal=page.locator('.settlement-invoice-workspace');expect(modal).to_be_visible()
            expect(modal.locator('.el-table__body-wrapper').get_by_text('特殊结算演示单据',exact=True)).to_be_visible()
            expect(modal.locator('.el-table__body-wrapper')).not_to_contain_text('普通结算演示项目')
            assert page.url==before
            page.screenshot(path=str(OUT/f'special-{module}-invoice-filter.png'),animations='disabled')
            modal.get_by_role('button',name='重置',exact=True).click()
            expect(modal.locator('.el-table__body-wrapper')).to_contain_text('普通结算演示项目')
            modal.get_by_role('button',name='关闭',exact=True).click();expect(modal).to_have_count(0)
            button.click();expect(modal).to_be_visible()
            expect(modal.locator('.el-table__body-wrapper')).not_to_contain_text('普通结算演示项目')
            # Dragging and reopening retain the common dialog constraints.
            bounds=modal.bounding_box();header=modal.locator('.el-dialog__header').bounding_box()
            page.mouse.move(header['x']+header['width']*.85,header['y']+15);page.mouse.down();page.mouse.move(header['x']+header['width']*.85-50,header['y']+35);page.mouse.up()
            moved=modal.bounding_box();assert moved['x']>=0 and moved['x']+moved['width']<=1801
            assert moved['x']!=bounds['x'] or moved['y']!=bounds['y']
            modal.get_by_role('button',name='关闭',exact=True).click();button.click();expect(modal).to_be_visible()
            reset=modal.bounding_box();assert abs(reset['x']-bounds['x'])<2
            assert not errors,errors
            ctx.close()
        browser.close()
    print('PASS four modules: old tab removed; modal entry; special filter resettable; reopen default; draggable; no navigation; screenshots')


if __name__=='__main__':run()
