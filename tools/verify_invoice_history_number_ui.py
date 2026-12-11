"""Historical request header regression; all API requests are mocked."""
import json,re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'


def run():
    source=urlopen(BASE+'/src/components/common/InvoiceRequestDialog.vue',timeout=30).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    out=ROOT/'frontend/public/help/20261211';out.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ('translation','interpretation','annotation','recruitment'):
            snapshot=dict(request_number='IR-261209-003',sender='演示发送人',client_name='演示客户',month='2026-12',
                subject={'name':'演示开票主体','title':'演示开票主体'},invoice_type='电子普票',projects=[],recipient_ids=[])
            request=dict(id='history-demo',snapshot=snapshot,created_at='2026-12-09T10:00:00+08:00',recipients=[],is_sender=True,is_recipient=False,can_process=False,customer_groups=[],request_receipts={},completion_receipts={})
            ctx=browser.new_context(viewport={'width':1300,'height':900})
            errors=[]
            def api(route):
                path=urlsplit(route.request.url).path
                route.fulfill(json=request if path.endswith('/history-demo') else {'items':[]})
            ctx.route(BASE+'/api/**',api)
            component='InvoiceRequestDialog' if module=='translation' else 'BusinessInvoiceRequestDialog'
            html='''<meta charset="UTF-8"><script type="module" src="/@vite/client"></script><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';import C from COMPONENT;createApp({render:()=>h(C,PROPS)}).use(ElementPlus).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('from COMPONENT','from '+json.dumps('/src/components/common/'+component+'.vue')).replace('C,PROPS','C,'+json.dumps({'modelValue':True,'module':module,'requestId':'history-demo'}))
            ctx.route(BASE+'/history-number-test',lambda route:route.fulfill(content_type='text/html',body=html))
            page=ctx.new_page();page.on('pageerror',lambda error:errors.append(str(error)));page.goto(BASE+'/history-number-test')
            for warmup in range(4):
                page.wait_for_timeout(4000)
                if page.locator('.invoice-request-number').count():break
                page.reload()
            assert not errors,errors
            expect(page.locator('.invoice-request-number')).to_contain_text('IR-261209-003',timeout=15000)
            expect(page.locator('.invoice-request-number')).not_to_contain_text('生成中')
            page.screenshot(path=str(out/f'invoice-{module}-historical-number.png'))
            assert not errors,errors
            ctx.close()
        browser.close()
    print('PASS four historical request headers display saved IR numbers; no indefinite loading; mocked API only')


if __name__=='__main__':run()
