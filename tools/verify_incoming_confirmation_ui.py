"""在本机 Vite 上验证会话通知中的进账关联。拦截全部业务请求，仅使用模拟数据。"""
import json
import re
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:3000'
IMAGE = '11111111-1111-4111-8111-111111111111'
REFERENCE = 'screenshot://' + IMAGE + '#' + 'a' * 64
PAYMENT = dict(stage='full', stage_label='全款', currency='CNY', amount='240.00',
               method='LULU微信', payment_id='p', start_date='2026-12-17')
UNIT = dict(key='demo', signature='demo-signature', module='translation', clientName='演示客户',
            label='演示订单', period='2026-12', registration=PAYMENT, issues=[], gap='0.00')
ROW = dict(account='lulu', bank='LULU微信', receipt='demo', image=IMAGE, line=2, payer='*陆',
           fingerprint='demo', manager='演示经理', manager_id='manager', notes=[], replies=[],
           amount='240.00', registered_link=PAYMENT, target=UNIT, current_label=UNIT['label'])


def dependency(path, name):
    source = urlopen(BASE + path, timeout=15).read().decode()
    return json.dumps(re.search(r'from ["\x27]([^"\x27]*/' + name + r'\.js[^"\x27]*)', source)[1])


def run():
    html = """<!doctype html><meta charset="utf-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <div id="app"></div><script type="module">
    import {createApp,h} from VUE;
    import {ElConfigProvider} from ELEMENT;
    import Dialog from '/src/components/common/DraggableFormDialog.vue';
    import Form from '/src/components/common/AppForm.vue';
    import Assignments from '/src/components/common/IncomingAssignments.vue';
    // App.vue 的外层 Provider 和会话通知的内层 Provider 必须同时存在。
    createApp({render:()=>h(ElConfigProvider,{},()=>h(ElConfigProvider,{zIndex:10000},()=>
      h(Dialog,{modelValue:true,title:'进账核对',width:'1240px',appendToBody:true},()=>h(Assignments))
    ))}).component('AppForm',Form).mount('#app')
    </script>""".replace('VUE', dependency('/src/main.js', 'vue')).replace(
        'ELEMENT', dependency('/src/components/common/PaymentScreenshotsButton.vue', 'element-plus'))
    writes = []

    def guard(route):
        request = route.request
        path = urlsplit(request.url).path
        if not request.url.startswith(BASE + '/'):
            return route.abort()
        if path == '/test-incoming-confirmation':
            return route.fulfill(body=html, content_type='text/html')
        if path == '/api/incoming-assignments':
            return route.fulfill(json=dict(items=[] if writes else [ROW], matched=[]))
        if path.startswith('/api/incoming-assignments/') and request.method == 'POST':
            data = request.post_data_json
            if data.get('action') == 'options':
                return route.fulfill(json=dict(registration_mode=True, options=[UNIT]))
            writes.append(data)
            return route.fulfill(json=dict(target=UNIT))
        if path.startswith('/api/editor-screenshots'):
            return route.fulfill(json=dict(reference=REFERENCE))
        if path.startswith('/api/'):
            return route.abort()
        return route.continue_()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport=dict(width=1390, height=870), service_workers='block')
        page.route('**/*', guard)
        page.set_default_timeout(6500)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(BASE + '/test-incoming-confirmation')

        def click(name):
            page.get_by_role('button', name=name, exact=True).first.click()

        box = page.locator('.el-message-box')
        click('确认关联')
        box.locator('textarea').fill('核对原付款')
        box.locator('.el-button').first.click()
        expect(box).to_have_count(0)
        click('人工匹配和调整')
        click('选择')
        page.locator('.match-form input[type=file]').first.set_input_files(
            dict(name='demo.png', mimeType='image/png', buffer=page.screenshot()))
        expect(page.locator('.match-form textarea')).to_have_value('▧')
        click('确认关联已有付款')
        box.locator('.el-button').first.click()
        expect(box).to_have_count(0)
        assert not writes
        click('确认关联已有付款')
        box.locator('.el-button--primary').click()
        expect(page.locator('.incoming-match-dialog')).to_be_hidden()
        expect(page.locator('.assigned-incoming .heading')).to_contain_text('0 笔')
        assert len(writes) == 1 and writes[0]['action'] == 'manual'
        assert writes[0]['registration_only'] and writes[0]['signature'] == UNIT['signature']
        assert writes[0]['match_note'] == f'![截图]({REFERENCE})'
        assert not errors, errors
        print('通知内确认关联、取消、保留截图后重新确认及单次提交均通过')


if __name__ == '__main__':
    run()
