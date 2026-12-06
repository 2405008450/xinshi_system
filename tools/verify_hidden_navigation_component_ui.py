"""公共导航收纳组件验收（系统/会话两种容器）；不加载业务页面或访问业务库。"""
import json
import re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE='http://127.0.0.1:3000'
ROOT=Path(__file__).resolve().parents[1]

def run():
    source=urlopen(BASE+'/src/layout/index.vue',timeout=20).read().decode()
    dep=lambda name:re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1)
    html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><style>html,body,#app{margin:0;height:100%;background:#f8fafc}nav{height:100%;box-sizing:border-box;float:left;width:210px;background:#1e293b;color:#e2e8f0;padding:14px 8px}nav.chat{width:90px;background:#f1f5f9;color:#475569;border-right:1px solid #cbd5e1}.nav-label{padding:18px 12px;font-size:14px;color:inherit;background:none;border:0;display:block;width:100%;text-align:left;cursor:pointer}h2{font-size:18px;margin:10px}article{padding:24px;margin-left:220px}nav.chat+article{margin-left:100px}li{list-style:none}.el-menu{background:transparent}.el-menu-item{color:#cbd5e1}nav.chat .nav-label{text-align:center;padding:14px 2px}nav.mobile{position:fixed;bottom:0;width:100%;height:70px;display:flex;padding:0;align-items:center}nav.mobile>.nav-label{flex:1}nav.mobile+article{margin:0}</style><div id="app"></div><script type="module">
import {createApp,h,reactive} from VUE;import {createRouter,createWebHistory} from ROUTER;
import Menu from '/src/components/common/NavigationHiddenMenu.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';import {useHiddenNavigation} from '/src/composables/useHiddenNavigation.js';
window.demo=reactive({chat:new URLSearchParams(location.search).has('chat'),mobile:false,current:'消息'});
const router=createRouter({history:createWebHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});
const items=[{key:'workbench',label:'工作台',path:'/workbench'},{key:'company',label:'公司管理',path:'/company-management'},{key:'clients',label:'客户管理',path:'/clients'}];const panes=[{key:'messages',label:'消息',badge:3},{key:'contacts',label:'通讯录'},{key:'summary',label:'总结'},{key:'settings',label:'设置'}];
createApp({setup(){const prefs=useHiddenNavigation(demo.chat?'chat':'system');return()=>h('div',{style:'height:100%'},[h('nav',{class:[demo.chat?'chat':'system',demo.mobile?'mobile':''], 'aria-label':demo.chat?'会话导航':'系统导航'},[!demo.mobile?h('h2',{},demo.chat?'会话':'项目管理'):null,...(demo.chat?panes:items).filter(item=>!prefs.isHidden(item.key)).map(item=>h('button',{class:'nav-label','aria-label':item.label,onClick:()=>demo.current=item.label},item.label)),h(Menu,{items:demo.chat?panes:items,preferences:prefs,compact:demo.chat,label:demo.chat?'会话隐藏导航':'系统隐藏导航',onSelect:item=>{demo.current=item.label;if(!demo.chat)router.push(item.path)}})]),h('article',{},[h('h2',{},'导航收纳 · 演示'),h('p',{class:'current-pane'},demo.current),h('p',{},'打开隐藏，可直接进入或恢复不常用的入口。')])])}}).use(router).mount('#app');
</script>'''.replace('from VUE','from '+json.dumps(dep('vue'))).replace('from ROUTER','from '+json.dumps(dep('vue-router')))
    output=ROOT/'frontend/public/help/20261206';output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        context=browser.new_context(viewport={'width':1050,'height':760})
        context.add_init_script("localStorage.setItem('user_id','navigation-demo')")
        context.route(BASE+'/api/**',lambda route:route.fulfill(content_type='application/json',body='[]'))
        context.route(BASE+'/hidden-navigation-test*',lambda route:route.fulfill(content_type='text/html',body=html))
        page=context.new_page();errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(BASE+'/hidden-navigation-test')
        nav=page.get_by_role('navigation',name='系统导航')
        expect(nav.get_by_role('button',name='公司管理',exact=True)).to_be_visible()
        nav.get_by_role('button',name='系统隐藏导航',exact=True).click()
        panel=page.locator('.navigation-hidden-panel:visible');panel.locator('summary').click()
        panel.get_by_role('button',name='隐藏公司管理',exact=True).click()
        expect(nav.get_by_role('button',name='公司管理',exact=True)).to_have_count(0)
        page.wait_for_timeout(350)
        page.screenshot(path=str(output/'system-hidden-navigation.png'),clip={'x':0,'y':0,'width':700,'height':600})
        panel.get_by_role('button',name='公司管理',exact=True).click()
        expect(page).to_have_url(re.compile('/company-management'))
        page.goto(BASE+'/hidden-navigation-test')
        expect(nav.get_by_role('button',name='公司管理',exact=True)).to_have_count(0)
        nav.get_by_role('button',name='系统隐藏导航',exact=True).click()
        panel=page.locator('.navigation-hidden-panel:visible');panel.get_by_role('button',name='恢复公司管理').click()
        expect(nav.get_by_role('button',name='公司管理',exact=True)).to_be_visible()
        page.goto(BASE+'/hidden-navigation-test?chat=1')
        nav=page.get_by_role('navigation',name='会话导航')
        nav.get_by_role('button',name='会话隐藏导航',exact=True).click()
        panel=page.locator('.navigation-hidden-panel:visible');panel.locator('summary').click()
        panel.get_by_role('button',name='隐藏通讯录',exact=True).click();panel.get_by_role('button',name='隐藏消息',exact=True).click()
        expect(nav.get_by_role('button',name='通讯录',exact=True)).to_have_count(0)
        expect(nav.get_by_role('button',name='会话隐藏导航',exact=True)).to_contain_text('3')
        page.wait_for_timeout(350)
        page.screenshot(path=str(output/'chat-hidden-navigation.png'),clip={'x':0,'y':0,'width':700,'height':600})
        panel.get_by_role('button',name='通讯录',exact=True).click()
        expect(page.locator('.current-pane')).to_have_text('通讯录')
        page.reload();expect(nav.get_by_role('button',name='通讯录',exact=True)).to_have_count(0)
        nav.get_by_role('button',name='会话隐藏导航',exact=True).click()
        panel=page.locator('.navigation-hidden-panel:visible');panel.get_by_role('button',name='恢复通讯录').click()
        expect(nav.get_by_role('button',name='通讯录',exact=True)).to_be_visible()
        page.mouse.click(900,700);page.evaluate('demo.mobile=true');page.set_viewport_size({'width':390,'height':844})
        nav.get_by_role('button',name='会话隐藏导航',exact=True).click()
        panel=page.locator('.navigation-hidden-panel:visible');expect(panel).to_be_in_viewport()
        panel.get_by_role('button',name='全部恢复').click();expect(nav.get_by_role('button',name='消息',exact=True)).to_be_visible()
        assert not errors,errors
        print(json.dumps({'system_container':'passed','chat_container':'passed','mobile':'passed','errors':errors},ensure_ascii=False))
        browser.close()

if __name__=='__main__':run()
