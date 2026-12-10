"""历史提及已读/未读颜色回归；接口全部模拟，不读取或修改业务数据。"""
import json
import re
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

BASE = 'http://localhost:3000'
ROOT = Path(__file__).resolve().parents[1]


def run():
    compiled = urlopen(BASE + '/src/components/chat/ChatMentionInbox.vue', timeout=20).read().decode()
    vue = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', compiled).group(1)
    html = '''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <style>body{margin:0;background:#f8fafc;font-family:Arial,"Microsoft YaHei",sans-serif}#app{width:380px;padding:20px}</style>
    <div id="app"></div><script type="module">import {createApp,h,ref} from VUE;
    import Inbox from '/src/components/chat/ChatMentionInbox.vue';
    createApp({setup(){const revision=ref(0);return ()=>h('div',[h('button',{id:'reload',onClick:()=>revision.value++},'重新读取演示数据'),h(Inbox,{key:revision.value})])}}).mount('#app')</script>'''.replace('from VUE', 'from ' + json.dumps(vue))
    unread = True
    reads = []

    def api(route):
        if '/chat/mentions' not in route.request.url:
            route.fulfill(json={'items': []})
            return
        reads.append(True)
        items = [dict(messageId=str(i), title=title, senderName='演示发送人', preview='演示提及内容',
                      unread=value, mentionAll=broadcast, projectType='annotation', subtitle=f'AP-DEMO-00{i}',
                      createdAt='2026-12-10T11:00:00+08:00')
                 for i, (title, value, broadcast) in enumerate([
                     ('状态切换演示项目', unread, False), ('已读个人提及项目', False, False),
                     ('未读全体提及项目', True, True), ('已读全体提及项目', False, True)])]
        route.fulfill(json=dict(items=items, total=len(items), hasMore=False, senders=[]))

    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge')
        context = browser.new_context(viewport={'width': 430, 'height': 850})
        context.route(BASE + '/mention-style-test', lambda route: route.fulfill(content_type='text/html', body=html))
        context.route(BASE + '/api/**', api)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(BASE + '/mention-style-test')
        rows = page.locator('.chat-mention-inbox__message')
        expect(rows).to_have_count(4)
        expect(rows.nth(0).locator('strong')).to_have_css('color', 'rgb(185, 28, 28)')
        expect(rows.nth(1).locator('strong')).to_have_css('color', 'rgb(51, 65, 85)')
        expect(rows.nth(1).locator('mark')).to_have_css('color', 'rgb(146, 64, 14)')
        expect(rows.nth(2).locator('mark')).to_have_css('color', 'rgb(220, 38, 38)')
        expect(rows.nth(3).locator('mark')).to_have_css('color', 'rgb(51, 65, 85)')
        unread = False
        page.locator('#reload').click()
        expect(rows.nth(0)).not_to_have_class(re.compile(r'is-unread'))
        expect(rows.nth(0).locator('strong')).to_have_css('color', 'rgb(51, 65, 85)')
        expect(rows.nth(0).locator('mark')).to_have_text('[@我]')
        expect(rows.nth(0).locator('mark')).to_have_css('color', 'rgb(146, 64, 14)')
        expect(rows.nth(2)).to_have_class(re.compile(r'is-unread'))
        path = ROOT / 'frontend/public/help/20261210/chat-mention-inbox-read-state.png'
        path.parent.mkdir(parents=True, exist_ok=True)
        page.locator('#reload').evaluate('(el)=>el.style.display="none"')
        page.screenshot(path=str(path), animations='disabled')
        assert not errors, errors
        assert len(reads) >= 2
        browser.close()
    print('历史提及实际组件：已读/未读个人及全体提及颜色、状态切换和标记保留均通过')


if __name__ == '__main__':
    run()
