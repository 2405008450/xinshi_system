"""四类项目及特殊结算的无需开票状态验收，接口全部模拟。"""
import json
import re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]


def run():
    compiled=urlopen(BASE+'/src/components/common/ProjectInvoiceDialog.vue',timeout=20).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
    out=ROOT/'tmp/invoice-not-required';out.mkdir(parents=True,exist_ok=True)
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ['translation','interpretation','annotation','recruitment','special']:
            for required in [False,True,None]:
                context=browser.new_context(viewport={'width':1400,'height':1000})
                context.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:write']))")
                kind='translation' if module=='special' else module
                name={'translation':'笔译','interpretation':'口译','annotation':'标注','recruitment':'招聘','special':'特殊结算'}[module]
                html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h} from VUE;
import Translation from '/src/components/common/ProjectInvoiceDialog.vue';
import Business from '/src/components/common/InterpretationInvoiceDialog.vue';
import Special from '/src/components/common/SpecialStatementInvoices.vue';
createApp({setup(){return ()=>h(COMPONENT,PROPS)}}).mount('#app')</script>'''
                component='Translation' if module=='translation' else 'Special' if module=='special' else 'Business'
                props={'modelValue':True,'context':{'projectId':'p1'},'projectId':'p1','module':kind,'canWrite':True}
                if module=='special':props={'editorOnly':True,'invoiceClientId':'c1','focusBoardId':'b1'}
                html=html.replace('from VUE','from '+json.dumps(vue)).replace('COMPONENT',component).replace('PROPS',json.dumps(props))
                def api(route):
                    path=route.request.url.split('?')[0]
                    if path.endswith('/special-invoice-documents'):
                        result={'items':[{'client_id':'c1','board_id':'b1','revision':1,'name':'演示账单','invoice_required':required,'invoice':{'status':'unissued'},'statement':{'statement_number':'DEMO-001','client_name':'演示客户','month':'2026-12','rows':[]}}]}
                    elif path.endswith('/invoice-scope'):result={'merged':False,'items':[]}
                    elif path.endswith('/invoice'):
                        result={'project_id':'p1','order_no':'TP-261204-001','required':required,'invoice_status':'unissued','version':'v1','proofs':'','totals':{'CNY':'100'}}
                    elif '/invoice/project/' in path or '/business-finance/' in path and path.endswith('/invoice'):
                        result={'mode':'individual','items':[{'id':'p1','order_no':'DEMO-261204-001','required':required,'invoice_status':'unissued','revision':1,'totals':{'CNY':'100'},'pricing':{}}]}
                    else:result={'items':[]}
                    # Business invoice URLs also end in /invoice; keep their grouped response.
                    if module in ['interpretation','annotation','recruitment'] and ('/invoice/project/' in path or '/business-finance/' in path and path.endswith('/invoice')):
                        result={'mode':'individual','items':[{'id':'p1','order_no':'DEMO-261204-001','required':required,'invoice_status':'unissued','revision':1,'totals':{'CNY':'100'},'pricing':{}}]}
                    route.fulfill(json=result)
                context.route(BASE+'/invoice-not-required-test',lambda route:route.fulfill(content_type='text/html',body=html))
                context.route(BASE+'/api/**',api)
                page=context.new_page();page.set_default_timeout(12000)
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(BASE+'/invoice-not-required-test')
                status=page.get_by_role('combobox',name=re.compile(r'发票状态$'))
                if required is False:
                    expect(status).to_be_disabled()
                    wrapper=status.locator('xpath=ancestor::div[contains(@class,"el-select__wrapper")][1]')
                    expect(wrapper).to_have_class(re.compile('is-disabled'))
                    page.wait_for_timeout(350)
                    page.screenshot(path=str(out/f'{module}.png'))
                else:
                    expect(status).to_be_enabled()
                    status.locator('xpath=ancestor::div[contains(@class,"el-select__wrapper")][1]').click()
                    expect(page.get_by_role('option',name='已开票',exact=True)).to_be_visible()
                context.close()
        browser.close()
    assert not errors,errors
    print('PASS: 4 project types and special statements disable only explicitly unnecessary invoice statuses (15 cases)')


if __name__=='__main__':run()
