"""口译组合单价分区、按钮顺序与动态分组标题；业务请求全部模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
    html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{font-family:Arial;padding:24px}#app{max-width:1200px;margin:auto}</style><div id="app"></div><script type="module">import {createApp,h,reactive} from VUE;import Fields from '/src/components/common/InterpretationFinanceFields.vue';import AppForm from '/src/components/common/AppForm.vue';import {emptyInterpretationFinance} from '/src/utils/interpretationCustomerFinance.js';createApp({setup(){const model=reactive(emptyInterpretationFinance());return()=>h(AppForm,{model},()=>h(Fields,{modelValue:model,hideTotals:true,directions:['中 ↔ 英','中 ↔ 日','中 ↔ 韩'].map(label=>({label}))}))}}).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
    out=ROOT/'frontend/public/help/20261205'
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1100});page.set_default_timeout(15000);errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.route(BASE+'/api/**',lambda route:route.fulfill(json={'items':[],'total':0}))
        page.route(BASE+'/combination-layout-test',lambda route:route.fulfill(content_type='text/html',body=html));page.goto(BASE+'/combination-layout-test')
        region=page.locator('.combination-pricing-region');overtime=page.locator('.overtime-region');button=region.get_by_role('button',name='添加组合单价',exact=True)
        expect(region).to_be_visible();assert region.evaluate('el=>getComputedStyle(el).borderTopStyle')=='solid'
        assert region.evaluate('el=>getComputedStyle(el).borderTopColor')==overtime.evaluate('el=>getComputedStyle(el).borderTopColor')
        assert button.bounding_box()['y']<region.locator('p').first.bounding_box()['y']
        assert int(button.locator('strong').evaluate('el=>getComputedStyle(el).fontWeight'))>=600
        region.screenshot(path=str(out/'interpretation-combinations-empty.png'),animations='disabled')
        for index,direction in enumerate(['中 ↔ 英','中 ↔ 日','中 ↔ 韩']):
            button.click();groups=region.locator('.combination-rate-group');expect(groups).to_have_count(index+1)
            expected=['组合单价'] if index==0 else ['组合单价'+str(n+1) for n in range(index+1)]
            assert groups.locator('.combination-rate-title').all_text_contents()==expected
            group=groups.nth(index);title=group.locator('.combination-rate-title');assert int(title.evaluate('el=>getComputedStyle(el).fontWeight'))>=600
            field=group.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text='口译方向'));assert title.bounding_box()['y']<field.bounding_box()['y']
            field.locator('.el-select__wrapper').click();popup=field.get_by_role('combobox').get_attribute('aria-controls');page.locator('[id="'+popup+'"]').get_by_role('option',name=direction,exact=True).click()
            if index==0:region.screenshot(path=str(out/'interpretation-combinations-single.png'),animations='disabled')
        region.screenshot(path=str(out/'interpretation-combinations-multiple.png'),animations='disabled')
        groups.last.get_by_role('button',name='移除',exact=True).click();expect(groups).to_have_count(2);assert groups.locator('.combination-rate-title').all_text_contents()==['组合单价1','组合单价2']
        groups.last.get_by_role('button',name='移除',exact=True).click();expect(groups).to_have_count(1);expect(groups.locator('.combination-rate-title')).to_have_text('组合单价')
        page.set_viewport_size({'width':700,'height':900});expect(button).to_be_visible();assert region.bounding_box()['x']+region.bounding_box()['width']<=700
        assert not errors,errors;browser.close()
    print('PASS: border, button/hint order, bold labels, add 1/2/3 groups, renumber on removal and small viewport.')

if __name__=='__main__':run()
