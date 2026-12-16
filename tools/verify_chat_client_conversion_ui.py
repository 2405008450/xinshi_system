"""仅使用本地 Vite 前端和模拟业务接口，验证客户转换在各类聊天标题中的展示。"""
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
PAGE = BASE + '/chat-client-conversion-check'
HTML = """
<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
<style>body{font:14px/1.7 sans-serif;color:#334155}header{margin:8px;padding:16px;border:1px solid #e2e8f0}</style>
<main id="app"></main><script type="module">
import { createApp, h, ref } from VUE
import { ensureConnected } from SOCKET
import Translation from '/src/components/chat/TranslationChatHeading.vue'
import Technical from '/src/components/chat/ChatTechnicalTaskHeading.vue'
import Annotation from '/src/components/chat/ChatOrderIdentity.vue'
localStorage.setItem('user_id','demo')
localStorage.setItem('token','demo')
const socket = ensureConnected()
socket.onopen()
window.reconnect = () => socket.onopen()
window.notify = payload => socket.onmessage({data: JSON.stringify({type:'chat_sessions_changed', ...payload})})
const room = ref('interpretation')
window.switchRoom = () => { room.value = 'unrelated' }
const discussion = (projectId, projectType='discussion') => h(Technical, {projectType, projectId, active:true},
  {default:()=>h('strong','会话原始标题')})
createApp({render:()=>[
  ['translation',h(Translation,{projectId:'translation',orderNo:'TP-261216-001'})],
  ['linked',discussion('linked')],
  ['annotation',h(Annotation,{projectId:'annotation',projectType:'annotation',orderNo:'AP-261216-001',title:'图像标注',showManagers:true})],
  ['interpretation',discussion(room.value)],
  ['recruitment',discussion('recruitment')],
  ['technical',discussion('technical')],
  ['direct',discussion('private','direct')]
].map(([id, child])=>h('header',{id},[child]))}).mount('#app')
</script>"""
PROJECTS = {
    'translation': ('translation', 'TP-261216-001', '技术手册'),
    'linked': ('translation', 'TP-261216-001', '技术手册'),
    'annotation': ('annotation', 'AP-261216-001', '图像标注'),
    'interpretation': ('interpretation', 'IP-261216-001', '现场口译'),
    'recruitment': ('recruitment', 'RP-261216-001', '人才招聘'),
    'technical': ('annotation', 'AP-261216-001', '技术需求 · 图像标注'),
}


def verify():
    compiled = urlopen(BASE + '/src/composables/useChatHeadingContext.js', timeout=20).read().decode()
    vue = re.search(r'from ["\x27]([^"\x27]*/vue\.js[^"\x27]*)', compiled).group(1)
    socket = re.search(r'from ["\x27]([^"\x27]*/realtimeSocket\.js[^"\x27]*)', compiled).group(1)
    html = HTML.replace('from VUE', 'from ' + json.dumps(vue)).replace('from SOCKET', 'from ' + json.dumps(socket))
    requests = Counter()
    client_name = ''

    def api(route):
        path = urlparse(route.request.url).path
        room = path.split('/')[-2]
        data = {}
        if path.endswith('/project-context'):
            requests[room] += 1
            if room in PROJECTS:
                module, number, name = PROJECTS[room]
                data['project'] = dict(id=room, type=module, order_no=number, name=name)
                if client_name:
                    title = name if module == 'annotation' else f'{number} · {client_name} · 上海分部 · {name}'
                    data['client_conversion'] = dict(client_short_name=client_name, title=title, history=[{
                        'before': dict(client_short_name='李女士', client_name='李女士', customer_type='个人客户'),
                        'after': dict(client_short_name=client_name, client_name=client_name + '有限公司', customer_type='企业客户'),
                        'actor_name': '陈经理', 'occurred_at': '2026-12-16T08:21:00+08:00',
                    }])
        if path.endswith('/deadline-context'):
            data = dict(order_no='TP-261216-001', client_short_name='李女士', sub_client_name='上海分部',
                        project_name='技术手册', service_content='专业翻译', language_pair='英语→中文',
                        deadline='2026-12-17T18:00:00+08:00')
        route.fulfill(json=data)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 1080, 'height': 860}, timezone_id='America/Los_Angeles')
        page.set_default_timeout(15000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.route(BASE + '/api/**', api)
        page.route(PAGE, lambda route: route.fulfill(content_type='text/html', body=html))
        page.add_init_script("""const Native = window.WebSocket
          window.WebSocket = class extends Native {
            constructor(url, ...args) {
              if (url.includes('/api/')) return {readyState: 1, send(){}, close(){}}
              super(url, ...args)
            }
          }""")
        page.goto(PAGE)
        expect(page.locator('#linked')).to_contain_text('李女士 · 上海分部 · 技术手册')
        expect(page.locator('.chat-converted-client')).to_have_count(0)
        assert requests == Counter(PROJECTS.keys()), requests

        client_name = '星河科技'
        page.evaluate("notify({client_conversion:true})")
        for room in PROJECTS:
            header = page.locator('#' + room)
            button = header.get_by_role('button', name=client_name + '，查看客户变更记录')
            expect(button).to_have_css('color', 'rgb(220, 38, 38)')
            assert header.inner_text().count(client_name) == 1, header.inner_text()
        expect(page.locator('#translation')).to_contain_text('星河科技 · 上海分部 · 技术手册')
        expect(page.locator('#interpretation')).to_contain_text('IP-261216-001 · 星河科技 · 上海分部 · 现场口译')
        expect(page.locator('#technical')).to_contain_text('星河科技 · 技术需求 · 图像标注')
        expect(page.locator('#annotation').get_by_role('button', name='查看项目进度')).to_have_text('图像标注')
        expect(page.locator('#direct')).to_have_text('会话原始标题')
        for selector, width in [('#translation', 1080), ('#interpretation', 390)]:
            page.set_viewport_size({'width': width, 'height': 860})
            page.locator(selector + ' .chat-converted-client').click()
            panel = page.locator('.chat-client-history:visible')
            for label in ['李女士 · 个人客户', '星河科技 · 星河科技有限公司 · 企业客户', '陈经理', '08:21:00']:
                expect(panel).to_contain_text(label)
            box = panel.bounding_box()
            assert box['x'] >= 0 and box['x'] + box['width'] <= width + 1, box
            if width == 1080:
                if '--help-image' in sys.argv:
                    hidden = page.add_style_tag(content='main > header:not(#translation){display:none}')
                    handle = panel.locator('.app-window-popover__header').bounding_box()
                    page.mouse.move(handle['x'] + 320, handle['y'] + 25)
                    page.mouse.down()
                    page.mouse.move(480, 145, steps=8)
                    page.mouse.up()
                    box = panel.bounding_box()
                    screenshot = Path(__file__).resolve().parents[1] / 'frontend/public/help/20261216/client-conversion-chat.png'
                    screenshot.parent.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(screenshot), animations='disabled',
                                    clip={'x': 0, 'y': 0, 'width': width, 'height': box['y'] + box['height'] + 28})
                    hidden.evaluate('node => node.remove()')
                panel.get_by_role('button', name='关闭窗口').click()
            else:
                page.evaluate('switchRoom()')
                expect(page.locator('#interpretation')).to_have_text('会话原始标题')
            expect(panel).to_be_hidden()
        client_name = '星河集团'
        page.evaluate("notify({kind:'client_conversion'})")
        expect(page.locator('#recruitment')).to_contain_text('星河集团')
        expect(page.locator('#interpretation')).to_have_text('会话原始标题')
        client_name = '星河文化'
        page.evaluate('reconnect()')
        expect(page.locator('#translation')).to_contain_text('星河文化')
        assert not errors, errors
        browser.close()
    print('PASS: chat client conversion, live updates, linked titles, mobile history and room isolation')


if __name__ == '__main__':
    verify()
