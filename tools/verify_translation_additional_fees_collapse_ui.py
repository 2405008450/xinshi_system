"""笔译整理排版默认折叠及重开复位、字段定位；其他三类无费用区域，接口全模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{padding:24px;font-family:Arial}</style><div id="app"></div><script type="module">
import {createApp,h,ref,reactive,onMounted,nextTick} from VUE;import {createRouter,createWebHistory} from ROUTER;
import Translation from '/src/views/project/translation/CustomerFinance.vue';import Oral from '/src/components/common/InterpretationFinanceEditor.vue';import Business from '/src/components/common/BusinessFinanceFields.vue';import AppForm from '/src/components/common/AppForm.vue';import {emptyInterpretationFinance} from '/src/utils/interpretationCustomerFinance.js';
const module=MODULE;createApp({setup(){const editor=ref(),model=reactive(emptyInterpretationFinance());const root={id:'',orderNo:'TP-DEMO-001',projectName:'演示项目',languagePair:'英语→中文',wordCountMatrix:{},customerChargeItems:[]};window.reopenFees=()=>editor.value.openForForm(root,root);onMounted(async()=>{await nextTick();if(module==='translation')editor.value.openForForm(root,root);else if(module==='interpretation')editor.value.open()});return()=>module==='translation'?h(Translation,{ref:editor,editorOnly:true}):module==='interpretation'?h(Oral,{ref:editor,canWrite:true,deferSave:true,project:root}):h(AppForm,{model},()=>h(Business,{modelValue:model,project:{id:'demo',order_no:'DEMO-001'},module}))}}).use(createRouter({history:createWebHistory(),routes:[{path:'/settlement-hints-test',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');errors=[]
        for module in ['translation','interpretation','annotation','recruitment']:
            page=browser.new_page(viewport={'width':1500,'height':1100});page.set_default_timeout(15000)
            page.add_init_script("localStorage.setItem('user_id','settlement-hints-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));")
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.route(BASE+'/api/**',lambda route:route.fulfill(json={'items':[],'total':0,'users':[],'ready':True}))
            page.route(BASE+'/settlement-hints-test',lambda route:route.fulfill(content_type='text/html',body=html.replace('MODULE',json.dumps(module))))
            page.goto(BASE+'/settlement-hints-test')
            if module=='translation':
                dialog=page.locator('.customer-finance-dialog:visible');details=dialog.locator('details.translation-additional-fees')
                expect(details).to_be_visible();assert not details.evaluate('e=>e.open')
                expect(details.get_by_role('spinbutton',name='整理单价不含税金额',exact=True)).not_to_be_visible()
                details.scroll_into_view_if_needed();dialog.screenshot(path=str(ROOT/'frontend/public/help/20261206/translation-additional-fees-collapsed.png'),animations='disabled')
                details.locator('summary').click()
                expect(details.get_by_role('spinbutton',name='整理单价不含税金额',exact=True)).to_be_visible()
                expect(details.get_by_role('spinbutton',name='排版单价不含税金额',exact=True)).to_be_visible()
                dialog.screenshot(path=str(ROOT/'frontend/public/help/20261206/translation-additional-fees-expanded.png'),animations='disabled')
                dialog.get_by_role('button',name='取消',exact=True).click();expect(dialog).not_to_be_visible()
                page.evaluate('window.reopenFees()');expect(dialog).to_be_visible();assert not details.evaluate('e=>e.open')
                search=dialog.locator('.dialog-field-search-header input').first;search.fill('整理单价')
                page.locator('.el-autocomplete-suggestion:visible li').filter(has_text='整理单价').first.click()
                assert details.evaluate('e=>e.open')
            else:
                expect(page.get_by_role('radiogroup',name='结算模式',exact=True)).to_be_visible()
                expect(page.locator('.additional-service-prices')).to_have_count(0)
                expect(page.get_by_role('button',name='整理单价／排版单价',exact=True)).to_have_count(0)
            page.close();print('PASS',module,flush=True)
        browser.close();assert not errors,errors

if __name__=='__main__':run()
