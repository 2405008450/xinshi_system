"""总价选项卡及项目金额联动；使用实际口译表单，接口全部模拟。"""
import json
import re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]


def run():
    source=urlopen(BASE+'/src/components/common/InterpretationSettlementAmounts.vue',timeout=20).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <style>body{font-family:Arial,"Microsoft YaHei",sans-serif;color:#334155}#app{padding:16px}</style><div id="app"></div>
    <script type="module">import {createApp,h,ref} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';
    import Amounts from '/src/components/common/InterpretationSettlementAmounts.vue';import AppForm from '/src/components/common/AppForm.vue';
    import {emptyInterpretationFinance} from '/src/utils/interpretationCustomerFinance.js';
    createApp({setup(){const model=ref(emptyInterpretationFinance());model.value.settlement={...model.value.settlement,pricing_mode:'time',tax_basis:'incl_tax'};
    model.value.rates=[{currency:'CNY',unit:'小时',quantity:2,taxPrices:{unitPriceExclTax:100,unitPriceInclTax:110}}];
    return ()=>h(AppForm,{model:model.value,labelPosition:'top','data-auto-draft':'off'},()=>h(Amounts,{modelValue:model.value,'onUpdate:modelValue':v=>model.value=v}))}}).use(ElementPlus).mount('#app');</script>'''.replace('from VUE','from '+json.dumps(vue))
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        context=browser.new_context(viewport={'width':1450,'height':780})
        context.route(BASE+'/total-tabs-test',lambda route:route.fulfill(content_type='text/html',body=html))
        context.route(BASE+'/api/**',lambda route:route.fulfill(json={'items':[]}))
        page=context.new_page();errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(BASE+'/total-tabs-test')
        amount=page.locator('.finance-unified-amount')
        expect(amount.locator('.el-select')).to_have_count(0)
        expect(amount.get_by_role('tab')).to_have_count(2)
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 200.00')
        amount.get_by_role('tab',name='含税总价 CNY',exact=True).click()
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 220.00')
        manual=amount.get_by_role('spinbutton',name='CNY 含税调整后金额',exact=True)
        manual.fill('250');manual.press('Tab')
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 250.00')
        amount.get_by_role('tab',name='不含税总价 CNY',exact=True).click()
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 200.00')
        amount.get_by_role('tab',name='含税总价 CNY',exact=True).click()
        expect(manual).to_have_value('250.00')
        manual.fill('0');manual.press('Tab')
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 0.00')
        manual.fill('');manual.press('Tab')
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 220.00')
        image=ROOT/'frontend/public/help/20261210/finance-total-tax-tabs.png'
        image.parent.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(image),animations='disabled')
        assert not errors,errors
        browser.close()
    print('总价无下拉、口径选项卡、项目金额联动、调整额及零金额保留：通过')


if __name__=='__main__':run()
