"""四类价格与付款：结算模式说明直接显示，接口全部模拟；生成帮助截图。"""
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
const module=MODULE;createApp({setup(){const editor=ref(),model=reactive(emptyInterpretationFinance());const root={id:'',orderNo:'TP-DEMO-001',projectName:'演示项目',languagePair:'英语→中文',wordCountMatrix:{},customerChargeItems:[]};onMounted(async()=>{await nextTick();if(module==='translation')editor.value.openForForm(root,root);else if(module==='interpretation')editor.value.open()});return()=>module==='translation'?h(Translation,{ref:editor,editorOnly:true}):module==='interpretation'?h(Oral,{ref:editor,canWrite:true,deferSave:true,project:root}):h(AppForm,{model},()=>h(Business,{modelValue:model,project:{id:'demo',order_no:'DEMO-001'},module}))}}).use(createRouter({history:createWebHistory(),routes:[{path:'/settlement-hints-test',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');errors=[]
        for module in ['translation','interpretation','annotation','recruitment']:
            page=browser.new_page(viewport={'width':1500,'height':1100});page.set_default_timeout(15000)
            page.add_init_script("localStorage.setItem('user_id','settlement-hints-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));")
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.route(BASE+'/api/**',lambda route:route.fulfill(json={'items':[],'total':0,'users':[],'ready':True}))
            page.route(BASE+'/settlement-hints-test',lambda route:route.fulfill(content_type='text/html',body=html.replace('MODULE',json.dumps(module))))
            page.goto(BASE+'/settlement-hints-test');group=page.get_by_role('radiogroup',name='结算模式',exact=True);expect(group).to_be_visible()
            hints=group.locator('p,small');expect(hints).to_have_count(4)
            for hint in hints.all():expect(hint).to_be_visible();assert hint.inner_text().strip()
            expect(group.locator('details,summary,.collapsible-hint')).to_have_count(0)
            expect(group.get_by_role('radio',name='子客户合并结算',exact=True)).to_be_disabled()
            group.screenshot(path=str(ROOT/f'frontend/public/help/20261205/settlement-hints-visible-{module}.png'),animations='disabled')
            page.set_viewport_size({'width':700,'height':850})
            for hint in hints.all():expect(hint).to_be_visible()
            page.close();print('PASS',module,flush=True)
        browser.close();assert not errors,errors

if __name__=='__main__':run()
