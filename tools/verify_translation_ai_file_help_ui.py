"""用 Vite 挂载笔译 AI 平台真实弹窗，隔离所有接口，验证已有文件并生成帮助图。"""
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
ROUTE = '/ai-sync-files-demo'
ROOT = '/api/translation-projects'
PROJECT = ROOT + '/demo/ai-sync'
OUTPUT = Path(__file__).resolve().parents[1] / 'frontend/public/help/20261212'
PAIR = {'source_language': 'zh-CN', 'target_language': 'en-US'}
FILES = [
    {**PAIR, 'id': key, 'filename': filename, 'status': status, 'total_segments': total,
     'translated_segments': translated, 'progress': 100 * translated // total}
    for key, filename, status, total, translated in [
        ('guide', '产品使用手册.docx', 'translating', 200, 40),
        ('faq', '常见问题.xlsx', 'draft', 100, 0),
        ('notice', '安装须知.docx', 'completed', 100, 100),
    ]
]
OPTIONS = {
    'available': True, 'configured': True,
    'languages': [{'code': 'zh-CN', 'name': '中文（简体）'}, {'code': 'en-US', 'name': '英语（美国）'}],
    'term_bases': [{**PAIR, 'name': '产品文档术语库', 'id': 'terms'}],
    'glossary_bases': [{'name': '产品名称对照表', 'id': 'glossary'}],
}
STATE = {
    'binding': {'ai_project_id': 'remote-demo', 'sync_status': 'synced',
                'last_synced_at': '2026-12-12T10:30:00+08:00'},
    'remote_project': {
        'project': {**PAIR, 'status': 'translating', 'name': '产品文档英译', 'progress': 35,
                    'translated_segments': 140, 'total_segments': 400},
        'files': FILES,
    },
    'unc_files': [
        {'name': name, 'path': '\\\\demo.invalid\\文档\\' + name, 'size': size}
        for name, size in [('产品使用手册.docx', 153600), ('更新说明.docx', 34816)]
    ],
}


def dialog_html():
    with urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=30) as response:
        source = response.read().decode()
    vue = re.search(r'''from ["']([^"']*/vue\.js[^"']*)''', source).group(1)
    return '''<!doctype html><meta charset="utf-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <link rel="stylesheet" href="/src/styles/common.css">
    <div id="app"></div>
    <script type="module">
    import {createApp,h,ref} from VUE;
    import Dialog from '/src/views/project/translation/components/TranslationAiSyncDialog.vue';
    const visible=ref(true);
    createApp({render:()=>h(Dialog,{projectId:'demo',modelValue:visible.value,canWrite:true,
        'onUpdate:modelValue':value=>visible.value=value})}).mount('#app');
    </script>'''.replace('from VUE', 'from ' + json.dumps(vue))


def verify(browser):
    html = dialog_html()
    errors, starts, cancellations = [], [], []
    run = {
        'id': 'demo-run', 'status': 'running', 'progress': 70, 'total_files': 2, 'completed_files': 1,
        'message': '正在预翻译',
        'tasks': [
            {'id': 'task-1', 'file_record_id': 'guide', 'status': 'running', 'progress': 55,
             'total_segments': 200, 'processed_segments': 110},
            {'id': 'task-2', 'file_record_id': 'faq', 'status': 'completed', 'progress': 100,
             'total_segments': 100, 'processed_segments': 100},
        ],
    }

    def handle(route):
        request = route.request
        path = urlparse(request.url).path
        if not request.url.startswith(BASE + '/'):
            errors.append('非本机请求已拦截')
            return route.abort()
        if path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if request.method == 'GET' and path.startswith(('/src/', '/node_modules/', '/@', '/assets/')):
            return route.continue_()
        if not path.startswith('/api/'):
            return route.abort()
        if request.method == 'GET' and path == ROOT + '/ai-sync/options':
            return route.fulfill(json=OPTIONS)
        if request.method == 'GET' and path == PROJECT:
            return route.fulfill(json=STATE)
        if request.method == 'GET' and path == PROJECT + '/pretranslation-tasks/active':
            return route.fulfill(json={'tasks': []})
        if request.method == 'POST' and path == PROJECT + '/pretranslation-runs':
            starts.append(request.post_data_json)
            return route.fulfill(json=run)
        if request.method == 'GET' and path == PROJECT + '/pretranslation-runs/demo-run':
            return route.fulfill(json=run)
        if request.method == 'POST' and path == PROJECT + '/pretranslation-tasks/task-1/cancel':
            cancellations.append(path)
            run['tasks'][0]['status'] = 'canceling'
            return route.fulfill(json={'status': 'canceling'})
        errors.append((request.method, path))
        return route.fulfill(status=404, json={'detail': '未配置模拟接口'})

    context = browser.new_context(viewport={'width': 1360, 'height': 1500}, service_workers='block')
    context.route('**/*', handle)
    page = context.new_page()
    page.set_default_timeout(10000)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(BASE + ROUTE)
    dialog = page.locator('.translation-ai-sync-dialog:visible')
    card = dialog.locator('.el-card').filter(has=page.locator('.ai-files-header'))

    def shot(locator, name):
        page.mouse.move(0, 0)
        locator.screenshot(path=OUTPUT / ('ai-sync-' + name + '.png'), animations='disabled')

    expect(dialog.get_by_text('AI 平台已有同名文件')).to_be_visible()
    expect(card).to_contain_text('AI 平台已有文件（3）')
    start = card.get_by_role('button', name=re.compile('^开始预翻译'))
    expect(start).to_be_disabled()
    for file in FILES[:2]:
        card.get_by_role('row').filter(has_text=file['filename']).locator('.el-checkbox').click()
    expect(start).to_have_text('开始预翻译（2）')
    expect(start).to_be_enabled()
    shot(dialog, 'files')

    card.get_by_role('button', name='预翻译配置', exact=True).click()
    config = card.locator('.ai-pretranslate-config')
    for label, field, option in [
        ('绑定术语库', '选择术语库', '产品文档术语库'),
        ('启用词汇表（LLM）', '选择词汇表', '产品名称对照表'),
    ]:
        config.locator('label.el-checkbox').filter(has_text=label).click()
        config.locator('.el-form-item').filter(has_text=field).locator('.el-select').click()
        page.get_by_role('option', name=option, exact=True).click()
        page.keyboard.press('Escape')
        expect(config.get_by_text(option, exact=True)).to_be_visible()
    prompt = '保留产品型号和参数单位，操作步骤使用简洁的祈使句。'
    config.locator('textarea').fill(prompt)
    card.get_by_text('AI 平台已有文件（3）', exact=True).click()
    expect(page.locator('.el-select-dropdown:visible')).to_have_count(0)
    shot(card, 'config')

    start.click()
    progress = card.locator('.ai-pretranslate-progress')
    expect(progress).to_contain_text('已完成 1 / 2 个文件')
    expect(progress).to_contain_text('110 / 200 句')
    expect(card).to_contain_text('预翻译中 55%')
    assert len(starts) == 1
    payload = starts[0]
    assert payload['file_ids'] == ['guide', 'faq'] and payload['temporary_prompt'] == prompt
    assert payload['term_base_ids'] == ['terms'] and payload['glossary_base_ids'] == ['glossary']
    assert all(payload[key] for key in ('use_tm', 'use_llm', 'use_term_base', 'use_glossary'))
    expect(page.locator('.el-message:visible')).to_have_count(0)
    shot(card, 'progress')
    progress.get_by_role('button', name='取消', exact=True).click()
    expect(progress).to_contain_text(re.compile('取消中|canceling'))
    assert len(cancellations) == 1 and not errors, (cancellations, errors)
    dialog.get_by_role('button', name='关闭', exact=True).last.click()
    expect(dialog).not_to_be_visible()
    context.close()


if __name__ == '__main__':
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        verify(browser)
        browser.close()
    print('PASS: mocked AI file selection, pretranslation settings, progress and per-file cancellation')
