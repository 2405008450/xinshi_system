"""手动刷新 @我：真实组件及请求队列，全部业务接口模拟。"""
import json
import re
from urllib.parse import urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:3000'
source = urlopen(BASE + '/src/components/common/ProjectBillingPeriods.vue', timeout=20).read().decode()
vue = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', source).group(1)
html = '''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';
import Favorites from '/src/components/chat/AnnotationChatInbox.vue';import Inbox from '/src/components/chat/ChatMentionInbox.vue';
import {useChatMentionSenders} from '/src/composables/useChatMentionSenders.js';
createApp({setup(){useChatMentionSenders(ref(true));return()=>h('main',{style:'width:430px;padding:12px'},[h('header',{style:'display:flex;align-items:center'},[h('strong','消息'),h(Favorites)]),h(Inbox,{active:true})])}}).use(ElementPlus).mount('#app');
</script>'''.replace('from VUE', 'from ' + json.dumps(vue))
counts = {'mentions': 0, 'senders': 0, 'sessions': 0}


def api(route):
    path = urlparse(route.request.url).path
    data = {}
    if path == '/api/chat/mentions':
        counts['mentions'] += 1
        newer = counts['mentions'] > 1
        data = {'items': [{'message_id': 'new' if newer else 'old', 'sequence_no': 2 if newer else 1,
                          'project_id': 'demo', 'project_type': 'discussion', 'sender_name': '测试同事',
                          'title': '刷新测试群', 'preview': '刷新后新增提及' if newer else '原有提及',
                          'created_at': '2026-12-13T11:00:00+08:00', 'unread': True}],
                'total': 2 if newer else 1, 'has_more': False}
    elif path == '/api/chat/mentions/senders':
        counts['senders'] += 1
        data = {'items': [], 'total': 2, 'unread_total': 2}
    elif path == '/api/chat/sessions':
        counts['sessions'] += 1
        data = {'items': [], 'mention_total': 2, 'mention_history_total': 2}
    route.fulfill(json=data)


with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page(viewport={'width': 1100, 'height': 800})
    page.set_default_timeout(20000)
    page.add_init_script("localStorage.setItem('user_id','demo');localStorage.setItem('user_roles','[\"admin\"]')")
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.route(BASE + '/api/**', api)
    page.route(BASE + '/mention-refresh-check', lambda route: route.fulfill(content_type='text/html', body=html))
    page.goto(BASE + '/mention-refresh-check')
    expect(page.locator('.chat-mention-inbox__preview')).to_contain_text('原有提及')
    expect(page.get_by_role('button', name='收藏夹', exact=True)).to_be_visible()
    button = page.get_by_role('button', name='刷新@我信息', exact=True)
    assert button.bounding_box()['x'] < page.get_by_role('button', name='收藏夹', exact=True).bounding_box()['x']
    before = counts.copy()
    button.click()
    expect(page.locator('.chat-mention-inbox__preview')).to_contain_text('刷新后新增提及')
    expect(button).to_be_enabled()
    assert all(counts[key] > before[key] for key in counts), (before, counts)
    assert not errors, errors
    browser.close()
    print('PASS: refresh is left of favorites; click reloads mentions, sender counts and session counts immediately')
