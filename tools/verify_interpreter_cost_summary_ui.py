"""译员费用小计与全部译员合计：使用真实组件，仅拦截业务 API。"""
import json,re
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'

def run():
    source=urlopen(BASE+'/src/main.js').read().decode()
    vue=json.dumps(re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1))
    html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
    import {createApp,h,reactive} from VUE;
    import Form from '/src/components/common/AppForm.vue';
    import Fields from '/src/views/project/interpretation/InterpreterArrangementFields.vue';
    import Summary from '/src/components/interpretation/InterpreterCostSummary.vue';
    import {interpreterAssignmentsTotals} from '/src/utils/interpreterPricing.js';
    const rate=(excl,incl,quantity=1,currency='CNY')=>({direction:'中文 ↔ 英语',unit:'小时',currency,quantity,taxPrices:{unitPriceExclTax:excl,unitPriceInclTax:incl}});
    const items=reactive([{languageIds:['zh','en'],rates:[rate(800,848,2),rate(400,424)],hasOvertime:true,overtime:{pricing_mode:'total',currency:'CNY',taxPrices:{totalExclTax:200,totalInclTax:212}}},{languageIds:['zh','en'],rates:[rate(500,530)],hasOvertime:false}]);window.costCases=items;
    createApp({render:()=>h(Form,{model:{items},labelPosition:'top'},()=>[...items.map((item,i)=>h('section',{'data-interpreter':i},[h('h2',{},'译员'+(i+1)),h(Fields,{modelValue:item,'onUpdate:modelValue':value=>items[i]=value,directions:[{languageIds:['zh','en'],label:'中文 ↔ 英语'}],prefix:'items.'+i})])),h('button',{onClick:()=>items.splice(1,1)},'删除译员2'),h(Summary,{totals:interpreterAssignmentsTotals(items),title:'全部译员费用合计',amountLabel:'合计',description:'各译员费用小计已含加班费，此处不重复加计。'})])}).mount('#app');</script>'''.replace('from VUE','from '+vue)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        context=browser.new_context(viewport={'width':1360,'height':950},service_workers='block')
        context.route(re.compile(r'^http://localhost:3000/api/'),lambda r:r.fulfill(content_type='application/json',body='{}'))
        context.route(BASE+'/interpreter-cost-summary-test',lambda r:r.fulfill(content_type='text/html',body=html))
        page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(BASE+'/interpreter-cost-summary-test')
        first=page.locator('[data-interpreter="0"]')
        own=first.locator('.interpreter-cost-summary')
        total=page.locator('.interpreter-cost-summary').filter(has=page.get_by_role('heading',name='全部译员费用合计',exact=True))
        expect(own).to_contain_text('该译员费用小计')
        expect(own.locator('input').nth(0)).to_have_value('2200.00')
        expect(own.locator('input').nth(1)).to_have_value('2332.00')
        expect(total.locator('input').nth(0)).to_have_value('2700.00')
        expect(total.locator('input').nth(1)).to_have_value('2862.00')
        expect(total.locator('input').first).to_have_attribute('readonly','')
        price=first.locator('.combination-direction-prices .el-input-number input').first
        price.fill('900');price.press('Tab')
        expect(own.locator('input').first).to_have_value('2400.00')
        expect(total.locator('input').first).to_have_value('2900.00')
        first.locator('.arrangement-overtime-region .el-checkbox').click()
        expect(own.locator('input').first).to_have_value('2200.00')
        expect(total.locator('input').first).to_have_value('2700.00')
        expect(total.locator('input').nth(1)).to_have_value('2650.00')
        page.get_by_role('button',name='删除译员2',exact=True).click()
        expect(total.locator('input').first).to_have_value('2200.00')
        page.evaluate("costCases[0].rates.push({direction:'中文 ↔ 英语',unit:'小时',currency:'USD',quantity:1,taxPrices:{unitPriceExclTax:10}})")
        expect(total.locator('input').nth(2)).to_have_value('10.00')
        expect(total.locator('input').nth(3)).to_have_value('')
        expect(total.locator('input').nth(3)).to_have_attribute('placeholder','未填写含税金额')
        total.screenshot(path='scratch/interpreter-cost-summary-desktop.png')
        page.set_viewport_size({'width':560,'height':800});total.scroll_into_view_if_needed()
        rect=total.bounding_box();assert rect['x']>=0 and rect['width']<=560
        total.screenshot(path='scratch/interpreter-cost-summary-mobile.png')
        page.evaluate('costCases.splice(0,costCases.length)')
        expect(total.locator('input').first).to_have_value('')
        page.evaluate('costCases.push({rates:[],hasOvertime:false})')
        expect(page.locator('[data-interpreter="0"] .interpreter-cost-summary input').first).to_have_value('')
        assert not errors,errors
        browser.close()
    print('PASS: per-interpreter subtotal, all-interpreter total, overtime counted once, live edits/removal, tax/currency separation, missing values, readonly copy, empty/new state and mobile')

if __name__=='__main__':run()
