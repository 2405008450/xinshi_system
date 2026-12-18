"""用本地 Vite 和模拟数据验证客户金额显示与实际录入精度分离。"""
import json
import re
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:3000'


def run():
    source = urlopen(BASE + '/src/components/common/FinanceNumberInput.vue', timeout=15).read().decode()
    vue_path = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', source).group(1)
    digits_path = re.search(r'from ["\']([^"\']*/financeAmountDisplay\.js[^"\']*)', source).group(1)
    html = """<!doctype html><meta charset="UTF-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <div id="app"></div>
    <script type="module">
    import {createApp,h,ref} from VUE
    import ElementPlus from '/node_modules/.vite/deps/element-plus.js'
    import NumberInput from '/src/components/common/FinanceNumberInput.vue'
    import Cell from '/src/components/common/FinanceAmountCell.vue'
    import RevenueTree from '/src/components/common/RevenueOrderTree.vue'
    import TaxFields from '/src/components/common/TaxPriceFields.vue'
    import Amounts from '/src/components/common/InterpretationRateTotals.vue'
    import {saveClientAmountSettings} from DIGITS
    const first='customer-a', second='customer-b'
    saveClientAmountSettings(first,{unit_price:1,subtotal:3,total:0})
    saveClientAmountSettings(second,{unit_price:5,subtotal:0,total:4})
    const value=ref(3.145679),client=ref(first)
    window.events=[]
    window.changes=[]
    window.current=()=>value.value
    window.setCustomer=id=>client.value=id
    window.adjust=()=>saveClientAmountSettings(first,{unit_price:2,total:1})
    createApp({setup:()=>()=>h('main',[
      h(NumberInput,{class:'unit',module:'annotation',clientId:client.value,kind:'unit_price',
        onChange:v=>window.changes.push(v),
        min:0,precision:6,modelValue:value.value,'onUpdate:modelValue':v=>{window.events.push(v);value.value=v}}),
      h(NumberInput,{class:'tiny',module:'recruitment',clientId:first,precision:2,min:0.01,modelValue:0.01,
        'onUpdate:modelValue':v=>window.events.push(v)}),
      h('button',{id:'other'},'other'),
      ...[first,second].map(clientId=>h(Cell,{clientId,module:'recruitment',excl:{CNY:4.57},project:{CNY:4.57}})),
      h(TaxFields,{clientId:first,module:'annotation',modelValue:{unitPriceExclTax:1.245679,totalExclTax:22.56}}),
      h(Amounts,{clientId:first,module:'interpretation',rows:[{currency:'CNY'}],title:'小计',kind:'subtotal',totals:()=>({CNY:1256n})}),
      h(RevenueTree,{clientId:first,orders:[{id:'mock-order',module:'translation',order_no:'TEST',
        prices:[{currency:'CNY',excl:'12345.6789'}],totals_excl_tax:{CNY:22.59},billing_totals:{CNY:22.59}}]})
    ])}).use(ElementPlus).mount('#app')
    </script>""".replace('from VUE', 'from ' + json.dumps(vue_path)).replace('from DIGITS', 'from ' + json.dumps(digits_path))

    def local_only(route):
        url = route.request.url
        if not url.startswith(BASE + '/') or route.request.method != 'GET':
            return route.abort()
        path = urlsplit(url).path
        if path == '/finance-number-test':
            return route.fulfill(content_type='text/html', body=html)
        if path.startswith(('/src/', '/node_modules/', '/@', '/assets/')):
            return route.continue_()
        return route.abort()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        context = browser.new_context(service_workers='block')
        context.route('**/*', local_only)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(BASE + '/finance-number-test')
        unit = page.locator('.unit input')
        expect(unit).to_have_value('3.1')
        expect(page.locator('.tiny input')).to_have_value('0')
        cells = page.locator('.finance-project-amount')
        expect(cells.nth(0)).to_contain_text('CNY 5')
        expect(cells.nth(1)).to_contain_text('CNY 4.5700')
        expect(page.locator('.tax-price-fields input').nth(0)).to_have_value('1.2')
        expect(page.locator('.tax-price-fields input').nth(2)).to_have_value('23')
        expect(page.locator('.interpretation-rate-totals input').first).to_have_value('12.560')
        expect(page.locator('.revenue-order-rate').first).to_contain_text('CNY 12,345.7')
        expect(cells.nth(2)).to_contain_text('CNY 23')
        unit.focus()
        expect(unit).to_have_value('3.145679')
        page.evaluate('adjust()')
        expect(unit).to_have_value('3.145679')
        page.locator('#other').click()
        expect(unit).to_have_value('3.15')
        expect(cells.nth(0)).to_contain_text('CNY 4.6')
        page.evaluate('setCustomer("customer-b")')
        expect(unit).to_have_value('3.14568')
        assert page.evaluate('events') == []
        assert page.evaluate('changes') == []
        assert page.evaluate('current()') == 3.145679
        unit.fill('5.912345')
        unit.press('Tab')
        expect(unit).to_have_value('5.91235')
        assert page.evaluate('current()') == 5.912345
        assert page.evaluate('changes') == [5.912345]
        unit.focus()
        expect(unit).to_have_value('5.912345')
        unit.fill('')
        unit.press('Tab')
        expect(unit).to_have_value('')
        assert page.evaluate('current()') is None
        assert not errors, errors
        browser.close()
        print('客户金额行级隔离、原始录入精度、失焦预览及清空验证通过')


if __name__ == '__main__':
    run()
