"""真实Document PiP切换标签和最小化宿主浏览器验证；会话接口全部模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
router=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',compiled).group(1)
script='''import {openDesktopChat} from '/src/utils/chatDesktopWindow.js';import {createApp,h} from VUE;import {createRouter,createMemoryHistory} from ROUTER;import Desktop from '/src/views/chat/ChatDesktopWindow.vue';
if(window.frameElement||location.search.includes('preview')){const router=createRouter({history:createMemoryHistory(),routes:[{path:'/chat-desktop/:kind/:id',component:{render:()=>null}}]});const app=createApp({render:()=>h(Desktop)});app.use(router);await router.push('/chat-desktop/direct/00000000-0000-4000-8000-000000000001?title=演示桌面置顶会话&subtitle=切换软件及标签页后仍保留');await router.isReady();app.mount('#app')}else{document.querySelector('button').onclick=async()=>{try{window.pinned=await openDesktopChat({projectType:'direct',projectId:'00000000-0000-4000-8000-000000000001',title:'演示桌面置顶会话'},window)}catch(e){window.pinError=e.message}}}'''.replace('VUE',json.dumps(vue)).replace('ROUTER',json.dumps(router))
html='''<meta charset="UTF-8"><title>置顶功能隔离验收</title><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>html,body,#app{height:100%;margin:0}</style><div id="app"></div><button>验证桌面图钉</button><script type="module" src="/pin-visibility-entry.js"></script>'''
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=False,args=['--disable-background-timer-throttling'])
    context=browser.new_context(viewport={'width':900,'height':850});errors=[]
    context.route(BASE+'/api/**',lambda route:route.fulfill(json={'items':[],'users':[],'members':[],'messages':[],'participants':[],'enabled':True,'has_more':False,'id':'00000000-0000-4000-8000-000000000001','other_user':{'id':'demo-user','full_name':'演示会话对象'}}))
    context.route(BASE+'/pin-visibility-entry.js',lambda route:route.fulfill(content_type='text/javascript',body=script))
    context.route(BASE+'/pin-visibility-check*',lambda route:route.fulfill(content_type='text/html',body=html))
    page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(BASE+'/pin-visibility-check');page.get_by_role('button',name='验证桌面图钉').click()
    page.wait_for_function('window.pinned||window.pinError');assert not page.evaluate('window.pinError')
    assert page.evaluate("!pinned.closed&&pinned.document.visibilityState==='visible'")
    other=context.new_page();other.goto('about:blank');other.bring_to_front()
    assert page.evaluate("!pinned.closed&&pinned.document.visibilityState==='visible'")
    cdp=browser.new_browser_cdp_session();target=context.new_cdp_session(page).send('Target.getTargetInfo')['targetInfo']['targetId']
    window_id=cdp.send('Browser.getWindowForTarget',{'targetId':target})['windowId']
    cdp.send('Browser.setWindowBounds',{'windowId':window_id,'bounds':{'windowState':'minimized'}})
    assert cdp.send('Browser.getWindowBounds',{'windowId':window_id})['bounds']['windowState']=='minimized'
    assert page.evaluate("!pinned.closed&&pinned.document.visibilityState==='visible'")
    print('PASS: actual Document PiP visible after other tab activated and host browser minimized',flush=True)
    page.evaluate('pinned.close()')
    cdp.send('Browser.setWindowBounds',{'windowId':window_id,'bounds':{'windowState':'normal'}})
    preview=context.new_page();preview.goto(BASE+'/pin-visibility-check?preview')
    expect(preview.locator('.desktop-chat')).to_be_visible();preview.locator('.desktop-chat').screenshot(path='frontend/public/help/20261201/chat-desktop-window.png',animations='disabled')
    browser.close()
