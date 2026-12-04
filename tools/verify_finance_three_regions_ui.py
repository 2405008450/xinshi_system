"""核对三类价格与付款和笔译一致的三分区排列，真实组件模拟接口。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]
def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode();vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ['interpretation','annotation','recruitment']:
            html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref,reactive,onMounted,nextTick} from VUE;import Oral from '/src/components/common/InterpretationFinanceEditor.vue';import Business from '/src/components/common/BusinessFinanceFields.vue';import AppForm from '/src/components/common/AppForm.vue';import {emptyInterpretationFinance} from '/src/utils/interpretationCustomerFinance.js';createApp({setup(){const editor=ref(),model=reactive(emptyInterpretationFinance());onMounted(async()=>{await nextTick();editor.value?.open()});return ()=> MODULE==='interpretation'?h(Oral,{ref:editor,canWrite:true,deferSave:true,project:{orderNo:'DEMO-261204-001',projectName:'演示项目'}}):h(AppForm,{model},()=>h(Business,{modelValue:model,project:{id:'demo',order_no:'DEMO-261204-001'},module:MODULE}))}}).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('MODULE',json.dumps(module))
            page=browser.new_page(viewport={'width':1500,'height':1100});page.set_default_timeout(15000);page.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:write','projects:read']));")
            page.route(BASE+'/finance-regions-test',lambda r:r.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',lambda r:r.fulfill(json={'items':[],'total':0,'users':[]}));page.on('pageerror',lambda e:errors.append(e.stack));page.goto(BASE+'/finance-regions-test')
            selector='.interpretation-order-config' if module=='interpretation' else '.finance-order-config';grid=page.locator(selector);expect(grid).to_be_visible();children=grid.locator(':scope > section');expect(children).to_have_count(3)
            rects=[children.nth(i).bounding_box() for i in range(3)];assert rects[0]['x']<rects[1]['x'] and abs(rects[1]['x']-rects[2]['x'])<3 and rects[1]['y']<rects[2]['y'],rects
            page.screenshot(path=str(ROOT/f'frontend/public/help/20261204/finance-regions-{module}.png'))
            page.set_viewport_size({'width':700,'height':850});expect(grid).to_be_visible();rects=[children.nth(i).bounding_box() for i in range(3)];assert max(r['x'] for r in rects)-min(r['x'] for r in rects)<3,rects
            if module=='interpretation':assert page.locator('.interpretation-finance-dialog .el-dialog__footer').is_visible()
            page.close()
        browser.close()
    assert not errors,errors
    print('PASS: three-region desktop placement and mobile stacking, real oral editor and business fields')
if __name__=='__main__':run()
