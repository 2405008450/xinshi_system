"""隔离验证项目工作报告弹窗与主页面同步；所有 API 模拟，不写业务库。"""
import json
import re
from copy import deepcopy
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
            if entry['revision'] != server['revision']:
                data.append({**entry, 'conflict': True, 'revision': server['revision']})
                continue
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
    # 强制云端版本先行，重现旧窗口保存冲突；接口严格验证 revision。
    seed = {'report_date': page.locator('input[aria-label="工作报告日期"]').input_value() if page.locator('input[aria-label="工作报告日期"]').count() else server['payload']['report_date'], 'items': [{'source_type':'manual','task_type':'非项目工作','task_name':'','progress_content':'共同读取的任务','duration_minutes':10,'display_metadata':{'_feedback_key':'conflict-row','report_types':['非项目工作'],'quantity':1,'quantity_unit':'次'}}], 'unfinished_tasks':[], 'dinner':None,'supplemental_note':'','idle_minutes':None,'idle_declaration_confirmed':False,'amending':False}
    page.context.close()
    server.update(payload=deepcopy(seed), revision=server['revision']+1)
    context=browser.new_context(viewport={'width':1600,'height':1000})
    context.add_init_script("localStorage.setItem('user_id','demo-sync-owner')")
    context.route(re.compile(r'^http://localhost:3000/api/'),api)
    context.route(BASE+'/report-sync-harness',lambda route:route.fulfill(content_type='text/html',body=html))
    page=context.new_page();page.set_default_timeout(20000)
    page.on('pageerror',lambda error:errors.append(str(error)))
    main=page.locator('#main-report')
    page.goto(BASE+'/report-sync-harness')
    page.wait_for_function("[...document.querySelectorAll('#main-report textarea')].some(e=>e.value==='共同读取的任务')")
    remote = deepcopy(seed)
    extra = deepcopy(seed['items'][0]);extra['progress_content']='另一窗口新增的任务';extra['display_metadata']['_feedback_key']='remote-added'
    remote['items'].append(extra)
    server.update(payload=remote, revision=server['revision']+1)
    main.locator('textarea[aria-label$="具体任务"]:visible').first.fill('本机对共同任务的修改')
    recovery = main.get_by_role('button', name='处理草稿冲突', exact=True)
    expect(recovery).to_be_visible(timeout=10000)
    page.screenshot(path=str(shots/'report-draft-conflict-entry.png'), animations='disabled')
    fail[0]=True
    recovery.click()
    expect(recovery).to_have_count(0)
    page.wait_for_function("[...document.querySelectorAll('#main-report textarea')].some(e=>e.value==='另一窗口新增的任务')")
    expect(main.get_by_text('演示保存失败',exact=True).first).to_be_visible()
    fail[0]=False
    expect(main.get_by_text('草稿已同步云端',exact=True).first).to_be_visible(timeout=15000)
    assert server['payload']['items'][0]['progress_content']=='本机对共同任务的修改'
    expect(main.get_by_role('button',name='下载冲突前备份',exact=True)).to_be_visible()
    page.screenshot(path=str(shots/'report-draft-conflict-recovered.png'), animations='disabled')
    # 双方修改同一项，关闭核对提示不覆盖；重试后可仅冲突项采用云端。
    remote=deepcopy(server['payload']);remote['items'][0]['progress_content']='云端对同一项的第二次修改'
    server.update(payload=remote,revision=server['revision']+1)
    main.locator('textarea[aria-label$="具体任务"]:visible').first.fill('本机对同一项的第二次修改')
    expect(recovery).to_be_visible(timeout=10000)
    recovery.click()
    prompt=page.get_by_role('dialog',name='核对工作报告草稿冲突')
    expect(prompt).to_be_visible()
    prompt.screenshot(path=str(shots/'report-draft-conflict-choice.png'),animations='disabled')
    prompt.locator('.el-message-box__headerbtn').click()
    expect(recovery).to_be_visible()
    assert server['payload']['items'][0]['progress_content']=='云端对同一项的第二次修改'
    recovery.click()
    prompt.get_by_role('button',name='冲突项用云端版本',exact=True).click()
    expect(recovery).to_have_count(0)
    page.wait_for_function("[...document.querySelectorAll('#main-report textarea')].some(e=>e.value==='云端对同一项的第二次修改')")
    assert len(server['payload']['items'])==2
    # 冲突恢复后点击“新增一行”，等待超过400ms自动草稿防抖，新增空行必须保留不得被清空。
    main.get_by_role('button',name='＋ 新增一行',exact=True).click()
    expect(main.locator('[data-report-row]:visible')).to_have_count(3)
    page.wait_for_timeout(700)
    expect(main.locator('[data-report-row]:visible')).to_have_count(3)
    # 项目弹窗直接保存遇到冲突：核对提示须在弹窗上方，处理成功才自动关闭。
    page.get_by_role('button',name='打开项目工作报告',exact=True).click()
    dialog=page.locator('.work-report-dialog')
    expect(dialog.get_by_text('TP-DEMO-001',exact=True)).to_be_visible()
    remote=deepcopy(server['payload']);remote['items'][0]['progress_content']='项目弹窗期间的云端修改'
    server.update(payload=remote,revision=server['revision']+1)
    dialog.locator('textarea[aria-label$="具体任务"]:visible').first.fill('项目弹窗期间的本机修改')
    dialog.locator('textarea[aria-label$="具体任务"]:visible').last.fill('项目弹窗新任务')
    dialog.get_by_role('button',name='保存',exact=True).click()
    expect(prompt).to_be_visible()
    prompt.get_by_role('button',name='冲突项用本机版本',exact=True).click()
    expect(dialog).to_have_count(0)
    page.wait_for_function("[...document.querySelectorAll('#main-report textarea')].some(e=>e.value==='项目弹窗期间的本机修改')")
    assert any(item['progress_content']=='项目弹窗新任务' for item in server['payload']['items'])
    assert not errors, errors
    assert writes
    print('PASS: 项目保存关闭、双窗口及跨标签页同步、严格版本冲突恢复、独立任务合并、同项选择版本、取消核对不覆盖及备份')
    browser.close()
