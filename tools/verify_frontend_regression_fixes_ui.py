"""前端回归修复：真实公共浮层标题、拖动、关闭及财务说明；所有接口模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:4179'
def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    html='<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:32px;font-family:Arial}#app{max-width:1100px;margin:auto}.demo{margin:32px 0;padding:24px;border:1px solid #ddd}</style><div id="app"></div><script type="module">import {createApp,h,ref} from '+dep('vue')+';import {createRouter,createWebHistory} from '+dep('vue-router')+""";
import Settings from '/src/components/common/StatementDisplaySettings.vue';
import Heading from '/src/components/chat/TranslationChatHeading.vue';
import Fields from '/src/components/common/BusinessFinanceFields.vue';
import AppForm from '/src/components/common/AppForm.vue';
import {emptyInterpretationFinance} from '/src/utils/interpretationCustomerFinance.js';
createApp({setup(){const options=ref({clientNameMode:'full',subClientDisplay:'header',hiddenColumns:[],amountDigits:{unit:4,subtotal:2,total:2}});const draft=ref({...emptyInterpretationFinance(),pricing_mode:'workload'});draft.value.settlement.payment_method='monthly';return()=>h('main',[h('h2','界面帮助演示'),h('section',{class:'demo'},[h(Heading,{projectId:'demo',orderNo:'TP-DEMO-001',active:true})]),h('section',{class:'demo'},[h(Settings,{modelValue:options.value,'onUpdate:modelValue':v=>options.value=v,module:'translation'})]),h('section',{class:'demo'},[h(AppForm,{model:draft.value},{default:()=>h(Fields,{modelValue:draft.value,'onUpdate:modelValue':v=>draft.value=v,module:'annotation',project:{id:'demo',client_id:'c',project_status:'in_progress',ready:true}})})])])}}).use(createRouter({history:createWebHistory(),routes:[{path:'/regression-help',component:{render:()=>null}}]})).mount('#app')</script>"""
    output=ROOT/'frontend/public/help/20261205';output.mkdir(parents=True,exist_ok=True)
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1440,'height':1100});page.set_default_timeout(15000)
        page.add_init_script("localStorage.setItem('user_id','ui-regression-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:write']));")
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:errors.append(m.text) if m.type=='warning' and 'Failed to resolve component' in m.text else None)
        page.route(BASE+'/regression-help',lambda r:r.fulfill(content_type='text/html',body=html))
        def api(route):
            path=urlsplit(route.request.url).path
            if path.endswith('deadline-context'):data={'order_no':'TP-DEMO-001','project_name':'演示多方向项目','language_pair':'中→英；英→日；中→法','deadline':'2026-12-05T18:00:00+08:00'}
            else:data={'items':[],'total':0,'exists':False,'ready':True}
            route.fulfill(json=data)
        page.route(BASE+'/api/**',api);page.goto(BASE+'/regression-help')
        page.get_by_role('button',name='显示设置',exact=True).click()
        panel=page.locator('.app-window-popover:visible').filter(has=page.get_by_text('显示设置',exact=True));expect(panel).to_be_visible()
        header=panel.locator('.app-window-popover__header');expect(header.get_by_text('显示设置',exact=True)).to_be_visible()
        box=header.bounding_box();before=panel.bounding_box();page.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2);page.mouse.down();page.mouse.move(box['x']+box['width']/2-80,box['y']+box['height']/2+60,steps=8);page.mouse.up()
        after=panel.bounding_box();assert abs(after['y']-before['y'])>20
        page.screenshot(path=str(output/'statement-display-window-controls.png'))
        header.get_by_role('button',name='关闭窗口',exact=True).click();expect(panel).not_to_be_visible()
        page.get_by_role('button',name='显示设置',exact=True).click();expect(panel).to_be_visible();assert abs(panel.bounding_box()['y']-before['y'])<10
        panel.locator('.app-window-popover__header').get_by_role('button',name='关闭窗口',exact=True).click()
        page.get_by_role('button',name='查看全部3个翻译方向').click();directions=page.locator('.app-window-popover:visible').filter(has=page.get_by_text('全部翻译方向',exact=True));expect(directions).to_contain_text('英→日');expect(directions).to_contain_text('中→法');page.wait_for_timeout(300);page.screenshot(path=str(output/'chat-direction-window-controls.png'));directions.locator('.app-window-popover__header').get_by_role('button',name='关闭窗口',exact=True).click()
        hint=page.locator('details').filter(has_text='同客户、同月份项目合并制作对账单。').first
        expect(hint).to_be_visible();assert hint.get_attribute('open') is None;hint.locator('summary').click();expect(hint.locator('.collapsible-hint__body small')).to_be_visible();page.wait_for_timeout(300);page.screenshot(path=str(output/'finance-settlement-hint.png'))
        assert not errors,errors
        browser.close()
    print('PASS: 显示设置标题、拖动、关闭与复位，多方向标题与关闭、财务结算说明折叠；帮助截图已保存。')
if __name__=='__main__':run()
