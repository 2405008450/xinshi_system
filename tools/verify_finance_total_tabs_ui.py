"""用实际口译表单和模拟数据核对总价选项卡、自动切换与计费口径。"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]


def run(shots=False):
    source=urlopen(BASE+'/src/components/common/InterpretationSettlementAmounts.vue',timeout=20).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <style>body{font-family:Arial,"Microsoft YaHei",sans-serif;color:#334155}#app{padding:16px}</style><div id="app"></div>
    <script type="module">import {createApp,h,ref} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';
    import Amounts from '/src/components/common/InterpretationSettlementAmounts.vue';import AppForm from '/src/components/common/AppForm.vue';
    import {emptyInterpretationFinance} from '/src/utils/interpretationCustomerFinance.js';
    createApp({setup(){const model=ref(emptyInterpretationFinance());model.value.settlement={...model.value.settlement,pricing_mode:'time',tax_basis:'incl_tax'};
    window.replaceFinanceDraft=()=>{model.value=JSON.parse(JSON.stringify(model.value))};
    window.setPrices=([excl,incl,billing])=>{
      if (billing) {
        const next=emptyInterpretationFinance();
        next.settlement={...next.settlement,pricing_mode:'time',tax_basis:billing};
        model.value=next;
      }
      model.value.rates=[{currency:'CNY',unit:'小时',quantity:2,taxPrices:{unitPriceExclTax:excl,unitPriceInclTax:incl}}];
    };
    window.setPrices([100,110]);
    return ()=>h(AppForm,{model:model.value,labelPosition:'top','data-auto-draft':'off'},()=>h(Amounts,{modelValue:model.value,'onUpdate:modelValue':v=>model.value=v}))}}).use(ElementPlus).mount('#app');</script>'''.replace('from VUE','from '+json.dumps(vue))
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge', headless=True)
        context=browser.new_context(viewport={'width':1280,'height':780}, service_workers='block')
        def respond(route):
            url = route.request.url
            if not url.startswith(BASE + '/') or route.request.method != 'GET':
                return route.abort()
            path = urlsplit(url).path
            if path == '/total-tabs-test':
                return route.fulfill(content_type='text/html',body=html)
            if path.startswith('/api/'):
                return route.fulfill(json={'items':[]})
            return route.continue_() if path.startswith(('/src/','/node_modules/','/@','/assets/')) else route.abort()
        context.route('**/*',respond)
        page=context.new_page();errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(BASE+'/total-tabs-test')
        amount=page.locator('.finance-unified-amount')
        expect(amount.locator('.el-select')).to_have_count(0)
        expect(amount.get_by_role('tab')).to_have_count(2)
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 220.00')
        expect(amount.get_by_role('tab',name='含税总价 CNY',exact=True)).to_have_attribute('aria-selected','true')
        expect(amount.locator('.finance-view-basis-hint')).to_have_count(0)
        manual=amount.get_by_role('spinbutton',name='CNY 含税调整后金额',exact=True)
        manual.fill('250');manual.press('Tab')
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 250.00')
        amount.get_by_role('tab',name='不含税总价 CNY',exact=True).click()
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 200.00')
        expect(amount.locator('.finance-view-basis-hint')).to_contain_text('当前仅切换查看为「不含税」，实际收费口径仍为「含税」')
        expect(page.get_by_role('radio',name='含税',exact=True)).to_be_checked()
        def capture(name):
            if not shots:
                return
            image=ROOT/'frontend/public/help/20261212'/name
            image.parent.mkdir(parents=True,exist_ok=True)
            page.mouse.move(0,0)
            page.locator('#app').screenshot(path=image,animations='disabled')
        capture('finance-total-view-warning.png')
        amount.get_by_role('tab',name='含税总价 CNY',exact=True).click()
        expect(amount.locator('.finance-view-basis-hint')).to_have_count(0)
        expect(manual).to_have_value('250.00')
        manual.fill('0');manual.press('Tab')
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 0.00')
        manual.fill('');manual.press('Tab')
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 220.00')
        amount.get_by_role('tab',name='不含税总价 CNY',exact=True).click()
        expect(amount.locator('.finance-view-basis-hint')).to_be_visible()
        page.evaluate('window.replaceFinanceDraft()')
        expect(amount.get_by_role('tab',name='含税总价 CNY',exact=True)).to_have_attribute('aria-selected','true')
        expect(amount.locator('.finance-view-basis-hint')).to_have_count(0)
        page.get_by_role('radio',name='不含税',exact=True).check(force=True)
        expect(amount.get_by_role('tab',name='不含税总价 CNY',exact=True)).to_have_attribute('aria-selected','true')
        expect(amount.locator('.finance-view-basis-hint')).to_have_count(0)
        page.get_by_role('radio',name='含税',exact=True).check(force=True)
        expect(amount.get_by_role('tab',name='含税总价 CNY',exact=True)).to_have_attribute('aria-selected','true')
        capture('finance-total-default-basis.png')
        incl = amount.get_by_role('tab',name='含税总价 CNY',exact=True)
        excl = amount.get_by_role('tab',name='不含税总价 CNY',exact=True)
        # 只填一侧的金额优先，即使它与实际收费口径不同。
        page.evaluate('window.setPrices([null,110,"excl_tax"])')
        expect(incl).to_have_attribute('aria-selected','true')
        expect(page.get_by_role('radio',name='不含税',exact=True)).to_be_checked()
        expect(amount.locator('.finance-view-basis-hint')).to_contain_text('实际收费口径仍为「不含税」')
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 220.00')
        capture('finance-total-auto-incl.png')
        excl.click()
        page.evaluate('window.setPrices([null,125])')
        expect(excl).to_have_attribute('aria-selected','true')
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：待计算')
        page.evaluate('window.setPrices([0,null,"incl_tax"])')
        expect(excl).to_have_attribute('aria-selected','true')
        expect(page.get_by_role('radio',name='含税',exact=True)).to_be_checked()
        expect(amount.locator('.finance-project-amount')).to_have_text('项目金额：CNY 0.00')
        expect(amount.locator('.finance-view-basis-hint')).to_contain_text('实际收费口径仍为「含税」')
        capture('finance-total-auto-zero.png')
        page.evaluate('window.setPrices([100,110])')
        expect(excl).to_have_attribute('aria-selected','true')
        page.evaluate('window.setPrices([null,110])')
        expect(incl).to_have_attribute('aria-selected','true')
        assert not errors,errors
        browser.close()
    print('PASS: single amount, zero amount, manual view, billing changes and adjustments (mocked)')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--help-shots', action='store_true', help='用演示数据生成总价自动展示帮助图')
    run(shots=parser.parse_args().help_shots)
