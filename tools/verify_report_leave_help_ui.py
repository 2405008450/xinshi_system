"""用演示数据验证休息时间、工作时间请假上限及跨字段搜索。只在 --help-shots 时写两张图。"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:3000'
OUT = Path(__file__).resolve().parents[1] / 'frontend/public/help/20261212'


def demo_row(key, text):
    return {
        'id': key, 'source_type': 'manual', 'task_type': '非项目工作', 'task_name': '演示任务',
        'progress_content': text, 'duration_minutes': 30,
        'display_metadata': {
            '_feedback_key': key, 'report_types': ['非项目工作'], 'client_name': '演示客户',
            'quantity': 3, 'quantity_unit': '份',
        },
    }


def make_html():
    source = urlopen(BASE + '/src/components/common/AppForm.vue', timeout=20).read().decode()
    vue = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', source).group(1)
    report = {
        'user_name': '演示人员', 'report_date': '2026-12-12', 'shift': {'label': '固定班次'},
        'dinner': {'eaten': False}, 'idle_minutes': 65, 'idle_declaration_confirmed': True,
        'items': [demo_row('a', '核对交付资料'), demo_row('b', '整理归档记录')],
        'work_time_leave': {'enabled': True, 'entries': [
            {'key': 'leave-a', 'start': '14:00', 'end': '16:00', 'reason': '外出办证', 'minutes': 120},
        ]},
    }
    return '''<!doctype html><meta charset="utf-8">
      <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
      <link rel="stylesheet" href="/src/styles/theme.css">
      <link rel="stylesheet" href="/src/styles/common.css">
      <div id="app" style="padding:16px"></div>
      <script type="module">
        import {createApp, h, ref} from VUE
        import ElementPlus from '/node_modules/.vite/deps/element-plus.js'
        import zhCn from '/node_modules/element-plus/es/locale/lang/zh-cn.mjs'
        import Idle from '/src/views/schedule/components/ReportIdleTime.vue'
        import Leave from '/src/views/schedule/components/ReportWorkTimeLeave.vue'
        import Snapshot from '/src/views/schedule/components/ReportSnapshot.vue'
        const report = REPORT
        const current = ref('idle'), minutes = ref(20), confirmed = ref(true)
        const leave = ref({enabled: true, entries: Array.from({length:19},
            (_,i) => ({key: String(i), start:null, end:null, reason:''}))})
        window.showDemo = key => {current.value = key}
        createApp({render() {
          if(current.value === 'idle') return h(Idle, {
            editable: true, minutes: minutes.value, confirmed: confirmed.value,
            'onUpdate:minutes': value => minutes.value=value,
            'onUpdate:confirmed': value => confirmed.value=value
          })
          if(current.value === 'leave') return h(Leave, {
            editable: true, modelValue: leave.value, 'onUpdate:modelValue': value => leave.value=value
          })
          return h(Snapshot, {report})
        }}).use(ElementPlus, {locale:zhCn}).mount('#app')
      </script>'''.replace('from VUE', 'from ' + json.dumps(vue)).replace('REPORT', json.dumps(report))


def run(shots=False):
    html = make_html()
    errors = []

    def handle(route):
        path = urlsplit(route.request.url).path
        if route.request.url.startswith(BASE + '/') and route.request.method == 'GET':
            if path == '/report-leave-check':
                return route.fulfill(content_type='text/html', body=html)
            if path.startswith(('/src/', '/node_modules/', '/@', '/assets/')):
                return route.continue_()
            if path.startswith('/api/'):
                return route.fulfill(json={'items': [], 'total': 0})
            if path == '/favicon.ico':
                return route.abort()
        errors.append(f'Unexpected request: {route.request.method} {path}')
        return route.abort()

    if shots:
        OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True)
        ctx = browser.new_context(viewport={'width': 1380, 'height': 1250}, service_workers='block')
        ctx.route('**/*', handle)
        page = ctx.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(BASE + '/report-leave-check')
        page.get_by_role('button', name='填写休息时间').click(timeout=30000)
        dialog = page.locator('.report-idle-dialog:visible')
        check = dialog.get_by_role('checkbox', name='本人已阅读并确认上述声明')
        expect(check).to_be_checked()
        dialog.locator('.el-select').click()
        page.get_by_role('option', name='30分钟', exact=True).click()
        expect(check).not_to_be_checked()
        dialog.get_by_text('本人已阅读并确认上述声明', exact=True).click()
        expect(check).to_be_checked()
        page.mouse.move(0, 0)
        if shots:
            dialog.screenshot(path=OUT / 'report-rest-time.png', animations='disabled')
        dialog.get_by_role('button', name='确认', exact=True).click()
        expect(dialog).not_to_be_visible()
        expect(page.locator('.idle-summary')).to_contain_text('30分钟')
        expect(page.locator('.idle-summary')).to_contain_text('声明已确认')

        page.evaluate("window.showDemo('leave')")
        add = page.get_by_role('button', name='增加请假时段')
        expect(add).to_be_enabled()
        add.click()
        expect(page.locator('.work-time-leave-row')).to_have_count(20)
        expect(add).to_be_disabled()
        page.get_by_role('button', name='删除此时段').last.click()
        expect(add).to_be_enabled()

        page.evaluate("window.showDemo('snapshot')")
        expect(page.locator('.report-daily-notices')).to_contain_text('当日休息时间 65 分钟，超过 60 分钟')
        items = page.locator('article[data-search-item-index]:visible')
        expect(items).to_have_count(2)
        search = page.get_by_role('textbox', name='搜索本报告全部内容', exact=True)
        search.fill('14:00 16:00 办证')
        search.press('Enter')
        expect(items).to_have_count(2)
        search.fill('办证 交付')
        search.press('Enter')
        expect(items).to_have_count(1)
        expect(items.first).to_contain_text('核对交付资料')
        expect(page.locator('.work-time-leave-row')).to_contain_text('外出办证')
        page.mouse.move(0, 0)
        if shots:
            page.locator('#app').screenshot(path=OUT / 'report-leave-search.png', animations='disabled')
        search.fill('办证 缺失词')
        search.press('Enter')
        expect(items).to_have_count(0)
        search.fill('')
        expect(items).to_have_count(2)
        assert not errors, errors
        browser.close()
    print('PASS: 休息时间改值需重勾声明、请假上限 20 段、休息超限提示、请假时段及理由跨字段检索')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--help-shots', action='store_true', help='更新休息时间与请假检索的两张演示帮助图')
    run(shots=parser.parse_args().help_shots)
