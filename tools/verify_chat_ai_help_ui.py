"""真实会话组件的独立标签页和 AI 翻译入口。接口和新窗口均模拟。"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
ROUTE = '/chat-ai-platform-help'
OUTPUT = Path(__file__).resolve().parents[1] / 'frontend/public/help/20261212/chat-ai-platform.png'
MODULE_OUTPUT = OUTPUT.parents[1] / '20261213'
MODULES = {
    '标注项目': '/annotation-details',
    '笔译项目': '/translation-details',
    '口译项目': '/interpretation-details',
    '招聘项目': '/recruitment-details',
    '技术管理': '/technology-management',
    '新咨询管理': '/consultations',
}


def chat_html():
    with urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=30) as response:
        source = response.read().decode()

    def dependency(name):
        match = re.search(r'''from ["']([^"']*/''' + name + r'''\.js[^"']*)''', source)
        return json.dumps(match.group(1))

    return '''<!doctype html><meta charset="UTF-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <link rel="stylesheet" href="/src/styles/theme.css">
    <link rel="stylesheet" href="/src/styles/common.css">
    <style>html,body,#app{height:100%;margin:0}</style><div id="app"></div>
    <script type="module">
    import {createApp,h} from VUE;
    import {createRouter,createMemoryHistory} from ROUTER;
    import ElementPlus from '/node_modules/.vite/deps/element-plus.js';
    import Workspace from '/src/components/chat/ChatWorkspace.vue';
    const normal=location.search==='?normal';
    const sessions = [{key:'discussion:demo',projectId:'demo',projectType:'discussion',kind:'discussion',
      title:'产品使用手册英译',subtitle:'项目讨论',lastMessage:{preview:'请核对文档中的产品型号。',senderName:'演示同事'}}];
    createApp({render:()=>h(Workspace,{maximized:!normal,sessions,searchSessions:sessions,
      title:'项目沟通',sessionWidth:normal?540:340})}).use(ElementPlus).use(createRouter({
      history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}}]
    })).mount('#app');
    </script>'''.replace('from VUE', 'from ' + dependency('vue')).replace('from ROUTER', 'from ' + dependency('vue-router'))


def verify_module_tabs(page):
    MODULE_OUTPUT.mkdir(parents=True, exist_ok=True)
    for mode, selector in [('rail', '.chat-workspace__rail'), ('normal', '.chat-workspace__pane-tabs')]:
        url = BASE + ROUTE + '?' + mode
        page.goto(url, timeout=60000)
        nav = page.locator(selector)
        messages = nav.get_by_role('button', name='消息', exact=True)
        expect(messages).to_have_attribute('aria-pressed', 'true')
        expect(nav.get_by_role('button', name='技术管理', exact=True)).to_be_visible()
        expect(nav.get_by_role('button', name='在新标签页打开消息')).to_have_count(0)
        if mode == 'normal':
            nav.get_by_role('button', name='标注项目', exact=True).evaluate(
                "el=>el.scrollIntoView({block:'nearest',inline:'start'})"
            )
        nav.get_by_role('button', name='在新标签页打开笔译项目', exact=True).hover()
        sidebar = page.locator('.chat-workspace__sessions').bounding_box()
        top = nav.bounding_box()
        last = nav.get_by_role('button', name='新咨询管理', exact=True).bounding_box()
        page.screenshot(path=MODULE_OUTPUT / f'chat-module-tabs-{mode}.png', animations='disabled', clip={
            'x': top['x'], 'y': top['y'], 'width': sidebar['x'] + sidebar['width'] - top['x'],
            'height': last['y'] + last['height'] - top['y'] + 4 if mode == 'rail' else 265,
        })
        for index, (label, target) in enumerate(MODULES.items()):
            navigate = nav.get_by_role('button', name='在新标签页打开' + label, exact=True)
            navigate.click()
            assert page.evaluate('i=>window.demoTabs[i]?.url', index) == target
            assert page.evaluate('i=>window.demoTabs[i]?.target', index) == '_blank'
            assert page.evaluate('i=>window.demoTabs[i]?.options', index) == 'noopener,noreferrer'
            expect(messages).to_have_attribute('aria-pressed', 'true')
            expect(page).to_have_url(url)
        assert page.evaluate('window.demoTabs.length') == len(MODULES)


def verify(browser, module_tabs=False):
    html = chat_html()
    launches, errors = [], []

    def handle(route):
        request = route.request
        path = urlparse(request.url).path
        if not request.url.startswith(BASE + '/'):
            errors.append('已拦截外部请求')
            return route.abort()
        if path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if request.method == 'GET' and path.startswith(('/src/', '/@', '/node_modules/', '/assets/')):
            return route.continue_()
        if not path.startswith('/api/'):
            return route.abort()
        if path == '/api/technical-development/access' and request.method == 'GET':
            return route.fulfill(json={'can_enter': urlparse(request.frame.url).query in ('rail', 'normal')})
        if path == '/api/translation-projects/ai-sync/sso-launch' and request.method == 'POST':
            launches.append(request.post_data_json)
            return route.fulfill(json={'launch_url': 'about:blank#demo'} if len(launches) < 3 else {})
        if request.method != 'GET':
            errors.append((request.method, path))
        return route.fulfill(json={'items': [], 'total': 0, 'allowed': False})

    context = browser.new_context(viewport={'width': 1440, 'height': 1100}, service_workers='block')
    context.route('**/*', handle)
    context.add_init_script("""
        localStorage.setItem('user_id','chat-demo');
        localStorage.setItem('user_full_name','演示同事');
        localStorage.setItem('user_permissions',location.search==='?no-access' ? '[]' :
          location.search ? '["projects:read","consultations:read"]' : '["projects:read"]');
        window.WebSocket=class extends EventTarget{send(){} close(){}};
        window.demoTabs=[];
        window.open=(url,target,options)=>{
          const tab={url,target,options,opener:window,closed:false,close(){this.closed=true},
            location:{replace(value){tab.destination=value}}};
          window.demoTabs.push(tab);
          return tab;
        };
    """)
    page = context.new_page()
    page.set_default_timeout(12000)
    page.on('pageerror', lambda error: errors.append(str(error)))
    if module_tabs:
        verify_module_tabs(page)
        page.goto(BASE + ROUTE + '?no-access', timeout=60000)
        expect(page.get_by_role('button', name='消息', exact=True)).to_be_visible()
        expect(page.locator('.chat-workspace__rail-newtab')).to_have_count(0)
        assert not launches and not errors and len(context.pages) == 1, (launches, errors)
        context.close()
        return
    page.goto(BASE + ROUTE, timeout=60000)
    rail = page.locator('.chat-workspace__rail')
    ai = rail.get_by_role('button', name='AI翻译平台', exact=True)
    arrow = rail.get_by_role('button', name='在新标签页打开AI翻译平台', exact=True)
    messages = rail.get_by_role('button', name='消息', exact=True)
    expect(ai).to_be_visible()
    expect(ai.locator('small')).to_have_text('AI翻译')
    expect(ai).to_have_attribute('title', '打开 AI 翻译平台（自动单点登录）')
    ai.hover()
    expect(arrow).to_be_visible()
    sidebar = page.locator('.chat-workspace__sessions')
    top = rail.bounding_box()
    right = sidebar.bounding_box()
    last = rail.get_by_role('button', name='口译项目', exact=True).bounding_box()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=OUTPUT, animations='disabled', clip={
        'x': top['x'], 'y': top['y'], 'width': right['x'] + right['width'] - top['x'],
        'height': last['y'] + last['height'] - top['y'] + 3,
    })
    for index, button in enumerate([ai, arrow]):
        button.click()
        page.wait_for_function("""index=>{
            const tab=window.demoTabs[index];
            return tab?.url==='about:blank' && tab.target==='_blank' && tab.opener===null
              && tab.destination==='about:blank#demo'
        }""", arg=index)
        expect(messages).to_have_attribute('aria-pressed', 'true')
        expect(page).to_have_url(BASE + ROUTE)
    ai.click()
    expect(page.get_by_text('尚未配置 AI 翻译平台访问地址', exact=True)).to_be_visible()
    assert page.evaluate('window.demoTabs[2].closed') and len(context.pages) == 1
    assert launches == [{'target_path': '/projects'}] * 3, launches
    page.goto(BASE + ROUTE + '?no-access')
    expect(messages).to_be_visible()
    expect(ai).to_have_count(0)
    expect(arrow).to_have_count(0)
    assert not errors, errors
    context.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--module-tabs', action='store_true', help='只验证并截图六类业务入口')
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        verify(browser, module_tabs=args.module_tabs)
        browser.close()
    print('PASS: six module tabs, normal/maximized, permissions' if args.module_tabs else
          'PASS: chat AI entry, projects permission, two mocked launches and missing-address warning')
