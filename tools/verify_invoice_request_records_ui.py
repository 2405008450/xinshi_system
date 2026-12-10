"""四类项目共用的发送记录入口验证；仅模拟数据，不访问真实业务记录。"""
import json
import re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]


def run():
    source=urlopen(BASE+'/src/components/common/InvoiceRequestRecords.vue',timeout=20).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div>
    <script type="module">import {createApp,h} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';
    import Records from '/src/components/common/InvoiceRequestRecords.vue';
    const records=[{id:'second',sender:'发送人乙',created_at:'2026-12-10T14:30:00+08:00'},
    {id:'first',sender:'发送人甲',created_at:'2026-12-10T02:00:00Z'}];
    createApp({render:()=>h('main',{style:'padding:28px;width:700px'},[
    h('h2','发票需求记录'),h('p','演示数据 · 点击次数查看发送人和时间'),
    ...['笔译','口译','标注','招聘'].map(name=>h('section',{style:'display:flex;justify-content:space-between;padding:18px;border:1px solid #ddd'},[h('strong',name),h(Records,{records})])),
    h('p','没有发送记录：'),h(Records,{records:[]})])}).use(ElementPlus).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        ctx=browser.new_context(viewport={'width':1050,'height':720},timezone_id='America/New_York')
        ctx.route(BASE+'/invoice-records-test',lambda route:route.fulfill(content_type='text/html',body=html))
        ctx.route(BASE+'/api/**',lambda route:route.abort())
        page=ctx.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(BASE+'/invoice-records-test')
        buttons=page.get_by_role('button',name='发票需求记录（2）',exact=True)
        expect(buttons).to_have_count(4)
        for index in range(4):
            buttons.nth(index).click()
            popover=page.locator('.invoice-request-records-popover:visible')
            expect(popover).to_contain_text('发送人甲')
            expect(popover).to_contain_text('发送人乙')
            expect(popover).to_contain_text('2026/12/10 10:00:00')
            expect(popover).to_contain_text('2026/12/10 14:30:00')
            if index==0:page.screenshot(path=str(ROOT/'frontend/public/help/20261210/invoice-request-records.png'),animations='disabled')
            page.locator('h2').click()
            expect(page.locator('.invoice-request-records-popover:visible')).to_have_count(0)
        page.get_by_role('button',name='发票需求记录（0）',exact=True).click()
        expect(page.locator('.invoice-request-records-popover:visible')).to_contain_text('暂无发送记录')
        assert not errors,errors
        browser.close()
    print('四类项目发送记录次数、点击明细、空记录、跨时区北京时间展示通过')


if __name__=='__main__':run()
