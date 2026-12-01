"""隔离验证项目工作报告弹窗与主页面同步；所有 API 模拟，不写业务库。"""
import json
import re
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE = 'http://localhost:3000'
shots = Path('frontend/public/help/20261201')
shots.mkdir(parents=True, exist_ok=True)
vue = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', urlopen(BASE + '/src/components/common/AppForm.vue').read().decode()).group(1)
html = '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;
import Panel from '/src/views/schedule/components/DailyReportPanel.vue';
import Dialog from '/src/components/common/WorkReportDialog.vue';
import AppForm from '/src/components/common/AppForm.vue';
import {reportBusinessDate} from '/src/utils/workReportForm.js';
createApp({setup(){const open=ref(false),date=ref(reportBusinessDate());return()=>h('div',[
h('button',{onClick:()=>open.value=true},'打开项目工作报告'),
h('section',{id:'main-report'},[h(Panel,{reportDate:date.value,'onUpdate:reportDate':v=>date.value=v})]),
open.value?h(Dialog,{modelValue:true,'onUpdate:modelValue':v=>open.value=v,project:{id:'demo-project',type:'translation',orderNo:'TP-DEMO-001',name:'演示翻译项目',clientName:'演示客户'}}):null
])}}).component('AppForm',AppForm).mount('#app');
</script>'''.replace('VUE', json.dumps(vue))
server = {'payload': None, 'revision': 0}
fail = [False]
writes = []


def api(route):
    path = urlparse(route.request.url).path
    if path.endswith('/daily-reports/preview'):
        date = parse_qs(urlparse(route.request.url).query)['report_date'][0]
        data = {'report_date': date, 'status': 'draft', 'items': [], 'unfinished_tasks': []}
    elif path.endswith('/editor-context'):
        data = {'user_name': '演示人员', 'departments': [], 'work_categories': {}, 'common_types': []}
    elif path.endswith('/editor-drafts'):
        data = server
    elif path.endswith('/editor-drafts/batch'):
        if fail[0]:
            route.fulfill(status=503, content_type='application/json', body='{"detail":"演示保存失败"}')
            return
        data = []
        for entry in route.request.post_data_json['drafts']:
            writes.append(entry)
            server.update(payload=entry['payload'], revision=server['revision'] + 1)
            data.append({**entry, 'revision': server['revision'], 'updated_at': '2026-12-01T12:00:00+08:00'})
    else:
        data = {'items': [], 'total': 0}
    route.fulfill(content_type='application/json', body=json.dumps(data, ensure_ascii=False))


with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', headless=True)
    context = browser.new_context(viewport={'width': 1600, 'height': 1000})
    page = context.new_page()
    page.set_default_timeout(20000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.add_init_script("localStorage.setItem('user_id','demo-sync-owner')")
    page.context.route(re.compile(r'^http://localhost:3000/api/'), api)
    page.context.route(BASE + '/report-sync-harness', lambda route: route.fulfill(content_type='text/html', body=html))
    page.goto(BASE + '/report-sync-harness')
    main = page.locator('#main-report')
    expect(main.locator('[data-report-row]:visible')).to_have_count(1)
    # 主页面已有未完成编辑，项目弹窗另追加一行。
    main.locator('textarea[aria-label$="具体任务"]:visible').first.fill('主页面尚未提交的任务')
    page.get_by_role('button', name='打开项目工作报告', exact=True).click()
    dialog = page.locator('.work-report-dialog')
    task = dialog.locator('textarea[aria-label$="具体任务"]:visible').last
    task.fill('在项目弹窗填写的实际操作')
    save = dialog.get_by_role('button', name='保存', exact=True)
    expect(save).to_have_css('background-color', 'rgb(51, 65, 85)')
    save.screenshot(path=str(shots / 'report-project-save-button.png'))
    dialog.screenshot(path=str(shots / 'report-project-save-dialog.png'), animations='disabled')
    save.click()
    expect(dialog).to_have_count(0)
    page.wait_for_function("[...document.querySelectorAll('#main-report textarea')].filter(e=>e.value==='在项目弹窗填写的实际操作').length===1")
    assert main.locator('textarea').evaluate_all('(els)=>els.map(e=>e.value)').count('主页面尚未提交的任务') == 1
    expect(main.locator('[data-report-row]:visible')).to_have_count(2)
    page.screenshot(path=str(shots / 'report-project-synced.png'), animations='disabled')
    page.reload()
    page.wait_for_function("[...document.querySelectorAll('#main-report textarea')].filter(e=>e.value==='在项目弹窗填写的实际操作').length===1")
    # 重新打开不会重复新增已带入的项目；保存失败不得关闭。
    page.get_by_role('button', name='打开项目工作报告', exact=True).click()
    page.wait_for_function("[...document.querySelectorAll('.work-report-dialog textarea')].filter(e=>e.value==='在项目弹窗填写的实际操作').length===1")
    dialog.locator('textarea[aria-label$="具体任务"]:visible').last.fill('保存失败时保留的操作')
    fail[0] = True
    save.click()
    expect(dialog.get_by_text(re.compile('云端草稿保存失败')).first).to_be_visible()
    expect(dialog).to_be_visible()
    fail[0] = False
    save.click()
    expect(dialog).to_have_count(0)
    page.wait_for_function("[...document.querySelectorAll('#main-report textarea')].filter(e=>e.value==='保存失败时保留的操作').length===1")
    # 同一浏览器第二个标签页使用 storage 事件同步；不覆盖原页的任务。
    other = page.context.new_page()
    other.on('pageerror', lambda error: errors.append(str(error)))
    other.goto(BASE + '/report-sync-harness')
    other.wait_for_function("[...document.querySelectorAll('#main-report textarea')].some(e=>e.value==='保存失败时保留的操作')")
    other.locator('#main-report textarea[aria-label$="具体任务"]:visible').last.fill('另一个标签页的更新')
    page.wait_for_function("[...document.querySelectorAll('#main-report textarea')].some(e=>e.value==='另一个标签页的更新')")
    assert main.locator('textarea').evaluate_all('(els)=>els.map(e=>e.value)').count('主页面尚未提交的任务') == 1
    other.close()
    assert not errors, errors
    assert writes
    print('PASS: 项目保存成功关闭、深蓝灰按钮、主页面即时同步、未提交任务保留、刷新恢复、失败保留及重试、跨标签页同步')
    browser.close()
