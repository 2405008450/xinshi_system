"""开票通知发票读取失败后的重试；模拟接口，不读取或保存真实发票。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]


def run():
    source=urlopen(BASE+'/src/components/common/ProjectInvoiceDialog.vue',timeout=20).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div>
    <script type="module">import {createApp,h} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';
    import Invoice from '/src/components/common/ProjectInvoiceDialog.vue';
    createApp({render:()=>h(Invoice,{modelValue:true,requestId:'demo-request',readonly:true,context:{projectId:'demo-project'}})}).use(ElementPlus).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
    attempts=[]
    def api(route):
        if '/invoice-workflow/requests/demo-request/projects/demo-project/invoice' not in route.request.url:
            route.fulfill(json={'items':[]});return
        assert route.request.method=='GET'
        attempts.append(True)
        if len(attempts)==1:route.fulfill(status=422,json={'detail':'请求超时，请稍后重试'});return
        route.fulfill(json={'version':'demo-version','order_no':'TP-DEMO-001','client_name':'演示客户','required':True,
                            'totals':{'CNY':'200.00'},'invoice_status':'issued','proofs':'演示发票备注','note':'演示发票说明'})
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        ctx=browser.new_context(viewport={'width':1150,'height':850})
        ctx.route(BASE+'/invoice-request-retry-test',lambda route:route.fulfill(content_type='text/html',body=html))
        ctx.route(BASE+'/api/**',api)
        page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(BASE+'/invoice-request-retry-test')
        dialog=page.locator('.project-invoice-dialog')
        expect(dialog.locator('.el-alert')).to_contain_text('请求超时')
        dialog.get_by_role('button',name='重新加载',exact=True).click()
        expect(dialog.locator('.el-alert--error')).to_have_count(0)
        expect(dialog).to_contain_text('TP-DEMO-001')
        expect(dialog.get_by_role('textbox',name='项目计费金额',exact=True)).to_have_value('CNY 200.00')
        assert len(attempts)==2 and not errors,errors
        shot=ROOT/'frontend/public/help/20261210/invoice-request-reload.png';shot.parent.mkdir(exist_ok=True,parents=True)
        page.screenshot(path=str(shot),animations='disabled')
        browser.close()
    print('开票通知实际发票组件：错误提示、重新加载、发票状态及金额显示通过')


if __name__=='__main__':run()
