"""已有母单首次按目录建单。只读取本地 Vite 资源，目录、文件、统计和业务接口全部模拟。"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
# 只让 Vite 本机静态模块直接加载，避免无头浏览器为数千个依赖逐个往返 Python。
MOCK_REQUESTS = re.compile(r'^(?!' + re.escape(BASE) + r'/(?:src/|node_modules/|@|assets/))')
ROUTE = '/existing-project-batch-test'
ORDER = 'TP-261212-999'
RELATIVE = '子目录/合同.docx'
ENTRIES = [
    {'relative_path': '客户资料', 'files': []},
    {'relative_path': '客户资料/子目录', 'files': ['合同.docx']},
]
REMOVED = '子目录/不导入.pdf'
UNC_ORIGINAL = [ENTRIES[0], {**ENTRIES[1], 'files': ['不导入.pdf', '合同.docx']}]
COUNT_LABELS = ('计入 Excel 隐藏内容', '计入备注、页眉页脚等额外内容')


def count_request(request):
    """读取实际上传的 multipart 字段或共享目录请求的 JSON，不依赖模拟统计结果。"""
    if urlparse(request.url).path.endswith('/upload'):
        fields = dict(re.findall(
            rb'name="(extraction_mode|include_hidden|include_extra)"\r\n\r\n([^\r\n]*)',
            request.post_data_buffer,
        ))
        flags = tuple({b'true': True, b'false': False}[fields.get(name, b'false')]
                      for name in (b'include_hidden', b'include_extra'))
        return 'local', fields[b'extraction_mode'].decode(), *flags
    fields = request.post_data_json
    flags = tuple(fields.get(name, False) for name in ('include_hidden', 'include_extra'))
    assert all(isinstance(flag, bool) for flag in flags), fields
    return 'unc', fields['extraction_mode'], *flags


def expect_count_options(panel, mode, checked=None):
    for index, label in enumerate(COUNT_LABELS):
        box = panel.get_by_role('checkbox', name=label, exact=True)
        if mode == 'pages_only':
            expect(box).to_be_disabled()
            expect(box).not_to_be_checked()
        else:
            expect(box).to_be_enabled()
        if checked is not None:
            expect(box).to_be_checked(checked=checked[index])


def set_count_options(panel, hidden=True, extra=True):
    for label, checked in zip(COUNT_LABELS, (hidden, extra)):
        box = panel.get_by_role('checkbox', name=label, exact=True)
        expect(box).to_be_enabled()
        if box.is_checked() != checked:
            panel.locator('label.el-checkbox:visible').filter(has_text=label).click()
    expect_count_options(panel, 'full', (hidden, extra))


def expect_count_column(counter, label, expected):
    """精确匹配统计列，避免把“外文字数”误判为“字数”。None 表示该列不应显示。"""
    header = counter.locator('th').filter(has_text=re.compile(rf'^\s*{re.escape(label)}\s*$'))
    expect(header).to_have_count(0 if expected is None else 1)
    if expected is None:
        return
    column = header.evaluate('cell=>cell.cellIndex + 1')
    expect(counter.locator(f'.el-table__body tbody tr > td:nth-child({column})')).to_have_text(expected)


def verify_small_order(page, parent, *, editor_tabs=False, uploads=None, shots=None):
    """分别从新增、编辑和子订单管理入口打开同一套小量新增统计。"""
    if editor_tabs:
        header = page.locator('.project-editor-dialog:visible > .el-dialog__header')
        expect(header.get_by_text('帮助', exact=True)).to_be_visible()
    launch = parent.get_by_role('button', name='小量新增', exact=True)
    small = page.locator('.suborder-editor-dialog:visible')
    usage = small.locator('details.dialog-usage-instructions:visible')
    summary = usage.locator('summary')
    purpose = usage.get_by_text('逐个填写新增')

    def open_collapsed():
        launch.click()
        expect(usage).to_have_count(1)
        expect(summary).to_contain_text('使用说明')
        expect(usage).to_have_js_property('open', False)
        expect(purpose).to_be_hidden()
        expect(small.locator(':scope > .el-dialog__header').get_by_text(
            re.compile('^(帮助|使用说明)$'))).to_have_count(0)
        assert usage.evaluate('''el => {
            const body = el.closest('.el-dialog__body')
            return !!body && el.getBoundingClientRect().top < body.querySelector('form').getBoundingClientRect().top
        }'''), '小量新增的说明应在弹窗正文最上方'

    open_collapsed()
    summary.click()
    expect(purpose).to_be_visible()
    expect(usage).to_contain_text(re.compile(r'1\s*份'))
    expect(usage).to_contain_text(re.compile(r'A.*字数.*B.*页数', re.S))
    expect(small.get_by_text('逐个填写新增')).to_have_count(1)
    if shots:
        page.mouse.move(0, 0)
        expect(summary).to_contain_text('收起')
        box = small.bounding_box()
        bottom = usage.bounding_box()
        page.screenshot(path=shots / 'translation-small-instructions.png', animations='disabled',
                        clip={**box, 'height': bottom['y'] + bottom['height'] - box['y'] + 10})
    small.get_by_role('button', name='取消', exact=True).click()
    expect(small).not_to_be_visible()
    open_collapsed()
    if editor_tabs:
        expect(small.get_by_role('tab')).to_have_text(['基础信息', '分配与预估（暂停使用）', '进度跟踪（暂停使用）'])
    counter = small.locator('.document-counter')
    expect(counter).to_be_visible()
    expect(counter.get_by_role('radio', name='A：文件名、份数、页数和字数', exact=True)).to_be_checked()
    expect_count_options(counter, 'full', (False, False))
    if shots:
        page.mouse.move(0, 0)
        small.screenshot(path=shots / 'translation-small-entry.png', animations='disabled')
    set_count_options(counter)
    if uploads is not None:
        filename = small.locator('.el-form-item').filter(
            has=page.locator('.el-form-item__label', has_text='文件名称')
        ).locator('input').first
        expect(filename).to_have_value('')
        picker = counter.get_by_label('选择待统计文件',exact=True)
        start = counter.get_by_role('button', name='开始统计', exact=True)
        picker.set_input_files({'name': 'sample.et', 'mimeType': 'application/octet-stream', 'buffer': b'demo'})
        start.click()
        expect(counter.locator('.counter-summary')).to_be_visible()
        expect_count_column(counter, '外文字数', ['5'])
        expect(filename).to_have_value('sample.et')
        assert uploads[-1] == ('local', 'full', True, True), uploads
        filename.fill('手动确认.et')
    counter.locator('label.el-radio').filter(has_text='B：').click()
    expect(counter.get_by_role('radio', name='B：文件名、份数和页数，不提取字数', exact=True)).to_be_checked()
    expect_count_options(counter, 'pages_only')
    if uploads is not None:
        picker.set_input_files({'name': 'sample.et', 'mimeType': 'application/octet-stream', 'buffer': b'demo'})
        start.click()
        expect(counter.locator('.counter-summary')).to_be_visible()
        expect_count_column(counter, '外文字数', None)
        expect(filename).to_have_value('手动确认.et')
        assert uploads[-1] == ('local', 'pages_only', False, False), uploads
    small.get_by_role('button', name='取消', exact=True).click()
    expect(small).not_to_be_visible()


def project_page():
    with urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=30) as response:
        source = response.read().decode()

    def dependency(name):
        match = re.search(r'''from ["']([^"']*/''' + name + r'''\.js[^"']*)''', source)
        return json.dumps(match.group(1))

    return '''<!doctype html><meta charset="UTF-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <link rel="stylesheet" href="/src/styles/common.css">
    <style>html,body,#app{height:100%;margin:0}#app{display:flex;flex-direction:column}</style>
    <div id="app"></div><script type="module">
    import {createApp,h} from VUE;
    import {createRouter,createWebHistory} from ROUTER;
    import Projects from '/src/views/project/translation/ProjectDetails.vue';
    import AppForm from '/src/components/common/AppForm.vue';
    import Dialog from '/src/components/common/DraggableFormDialog.vue';
    const app=createApp({render:()=>h(Projects)});
    app.component('AppForm',AppForm);
    app.component('DraggableFormDialog',Dialog);
    app.use(createRouter({history:createWebHistory(),routes:[
        {path:location.pathname,component:{render:()=>null}}
    ]}));
    app.mount('#app');
    </script>'''.replace('from VUE', 'from ' + dependency('vue')).replace('from ROUTER', 'from ' + dependency('vue-router'))


def verify(browser, html, kind, mode, shots=None, *, supplement_only=False):
    root_path = r'D:\客户资料' if kind == 'local' else r'\\batch-test.invalid\share\客户资料'
    values = {'pages': 7}
    if mode == 'full':
        values.update(words=123, characters_no_spaces=180, cjk_chars_korean_words=78, foreign_words=45)
    children, imports, counts, errors, requested_files = [], [], [], [], []
    project = {
        'id': 'p1', 'order_no': ORDER, 'project_name': '原项目', 'source_file_name': '原项目',
        'project_status': 'confirmed', 'client_name': '测试客户', 'client_short_name': '测试客户',
        'contact_name': '测试人员', 'customer_type': '企业客户', 'service_content': '翻译',
        'language_pair': '中文→英语', 'sub_orders': children, 'sub_order_count': 0,
        'word_count_matrix': {'company': {}}, 'word_count_sub_order_count': 0,
    }

    def respond(route):
        request = route.request
        url = urlparse(request.url)
        path = url.path
        if not request.url.startswith(BASE + '/'):
            return route.abort()
        if path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if not path.startswith('/api/'):
            if request.method == 'GET' and path.startswith(('/src/', '/node_modules/', '/@', '/assets/')):
                return route.continue_()
            return route.abort()

        data = []
        if path in ('/api/projects/translation/list-page', '/api/projects/translation/page'):
            data = {'items': [{**project, 'list_projection': True}], 'total': 1}
        elif path == '/api/projects/translation/p1':
            if request.method != 'GET':
                errors.append('导入时不应提交外层母单表单')
            data = project
        elif path == '/api/sub-orders/project/p1':
            data = children
        elif path == '/api/projects/languages':
            data = [
                {'id': 'zh', 'code': 'zh-CN', 'label': '中文（简体）', 'aliases': ['中文']},
                {'id': 'en', 'code': 'en-US', 'label': '英语（美国）', 'aliases': ['英语']},
            ]
        elif path.endswith('/editor-drafts'):
            data = {'payload': None, 'revision': 0}
        elif path.endswith('/business-numbers/reserve'):
            data = {'token': '00000000-0000-4000-8000-000000000099', 'number': ORDER + ('.002' if children else '.001')}
        elif path.endswith('/sub-orders/shared-folder/tree'):
            data = {'storage_path': root_path, 'folder_entries': UNC_ORIGINAL}
        elif path.endswith('/document-word-count/discover'):
            data = {'files': [{'relative_path': name, 'size': 4} for name in [REMOVED, RELATIVE]]}
        elif path.endswith('/document-word-count/upload'):
            counts.append(count_request(request))
            data = {'job_id': 'qa'}
        elif path.endswith('/document-word-count/paths'):
            args = request.post_data_json
            counts.append(count_request(request))
            requested_files.append(args['relative_paths'])
            if args['path'] != root_path:
                errors.append('共享目录统计路径不匹配')
            data = {'job_id': 'qa'}
        elif path.endswith('/document-word-count/jobs/qa'):
            names = requested_files[-1] if kind == 'unc' else ['合同.docx']
            data = {'status': 'completed', 'completed': len(names), 'files': [
                {'file_index': index, 'name': name, 'status': 'counted',
                 **({'pages': 99} if name == REMOVED else values)}
                for index, name in enumerate(names)
            ]}
        elif path == '/api/sub-orders/folders/import' and request.method == 'POST':
            payload = request.post_data_json
            imports.append(payload)
            submitted = {item['relative_path']: item['values'] for item in payload.get('file_counts', [])}
            folder = {'source_kind': kind, 'root_path': root_path, **ENTRIES[1]}
            for suffix, name, location, info in [
                ('.001', '子目录', '子目录', folder),
                ('.001.001', '合同.docx', RELATIVE, None),
            ]:
                children.append({
                    'id': 's' + suffix, 'parent_project_id': 'p1', 'sub_order_no': ORDER + suffix,
                    'sub_project_name': name, 'folder_info': info, 'status': 'confirmed',
                    'network_file_path': root_path + '\\' + location.replace('/', '\\'),
                    'word_count_matrix': {'company': submitted.get(location, {})},
                })
            project.update(project_name='客户资料', source_file_name='客户资料', network_file_path=root_path,
                           sub_order_count=len(children), word_count_sub_order_count=len(children))
            data = {'project_id': 'p1', 'order_no': ORDER, 'project_name': '客户资料',
                    'network_file_path': root_path, 'created': children, 'created_root': False,
                    'created_count': len(children), 'skipped_count': 0}
        elif path.endswith('/page'):
            data = {'items': [], 'total': 0}
        return route.fulfill(json=data)

    viewport = {'width': 1700, 'height': 1270} if shots else {'width': 1500, 'height': 1000}
    context = browser.new_context(viewport=viewport, service_workers='block')
    context.route(MOCK_REQUESTS, respond)
    page = context.new_page()
    page.set_default_timeout(12000)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.add_init_script("""
        localStorage.setItem('user_id','batch-qa');
        localStorage.setItem('token','mock-token');
        localStorage.setItem('user_roles','["admin"]');
        localStorage.setItem('user_permissions','["projects:read","projects:write","project_files:read","project_files:write"]');
        const folder=(name,children)=>({name,kind:'directory',async *values(){yield* children}});
        window.showDirectoryPicker=async()=>folder('客户资料',[folder('子目录',[
          {kind:'file',name:'合同.docx',getFile:async()=>new File(['demo'],'合同.docx')}
        ])]);
    """)
    page.goto(BASE + ROUTE, timeout=45000)
    page.get_by_role('button', name='编辑', exact=True).first.click()
    editor = page.locator('.project-editor-dialog:visible')
    tab = editor.get_by_role('tab', name='批量新增子订单', exact=True)
    tab.click()
    special = editor.locator('[data-field-key="customerRequirementSpecial"] textarea:visible')
    special.fill('保留这条未保存的要求')
    expect_count_options(editor, 'full', (False, False))
    set_count_options(editor)
    label = 'A：文件夹名、文件名、份数、页数和字数' if mode == 'full' else 'B：文件夹名、文件名、份数和页数，不提取字数'
    editor.locator('label.el-radio').filter(has_text=label).click()
    enabled = mode == 'full'
    expect_count_options(editor, mode, (True, True) if enabled else None)
    editor.get_by_role('button', name='读取路径', exact=True).click()
    batch = page.locator('.suborder-batch-create-dialog:visible')
    expect(batch.get_by_role('radio', name=re.compile(label))).to_be_checked()
    expect_count_options(batch, mode, (True, True) if enabled else None)
    if kind == 'local':
        batch.get_by_role('tab', name='本地', exact=True).click()
        batch.get_by_role('button', name='选择本地文件夹', exact=True).click()
        batch.get_by_placeholder('请粘贴所选根文件夹的完整路径').fill(root_path)
    else:
        batch.get_by_role('tab', name='UNC', exact=True).click()
        batch.get_by_placeholder('请输入企业 UNC 共享文件夹路径', exact=True).fill(root_path)
        batch.get_by_role('button', name='读取共享文件夹', exact=True).click()

    counter = batch.locator('.pending-file-counts:visible')
    expect(counter).to_contain_text('已完成')
    if kind == 'unc':
        expect_count_column(counter, '份数', ['1', '1'])
        expect(counter.get_by_role('cell', name='99', exact=True)).to_be_visible()
        batch.get_by_role('button', name='删除不导入.pdf', exact=True).click()
        expect(counter).to_contain_text('已完成')
        expect(counter).not_to_contain_text('不导入.pdf')
        assert set(requested_files[0]) == {RELATIVE, REMOVED} and requested_files[-1] == [RELATIVE]
    expect(counter.get_by_role('cell', name='7', exact=True)).to_be_visible()
    expect_count_column(counter, '份数', ['1'])
    expect(counter).to_contain_text(ORDER + '.001.001')
    expect(counter.locator('th').filter(has_text='子订单号')).to_have_count(1)
    expect(counter).not_to_contain_text('编号以导入结果为准')
    expect_count_column(counter, '字数', ['123'] if enabled else None)
    expect_count_column(counter, '外文字数', ['45'] if enabled else None)
    assert counts == [(kind, mode, enabled, enabled)] * (2 if kind == 'unc' else 1) and not imports, (counts, imports)
    if shots and not supplement_only:
        page.mouse.move(0, 0)
        counter.scroll_into_view_if_needed()
        batch.screenshot(path=shots / 'translation-batch-counts.png', animations='disabled')
    batch.get_by_role('button', name='按目录导入 2 单', exact=True).click()
    expect(batch).not_to_be_visible()
    assert len(imports) == 1, imports
    payload = imports[0]
    assert payload['parent_project_id'] == 'p1' and payload['require_empty_project'] is True, payload
    assert payload['source_kind'] == kind and payload['root_path'] == root_path, payload
    assert payload['entries'] == ENTRIES, payload
    if kind == 'unc':
        assert payload['original_entries'] == UNC_ORIGINAL, payload
    assert payload['file_counts'] == [{'relative_path': RELATIVE, 'values': {**values, 'documents': 1}}], payload

    manager = page.locator('.project-suborder-manager-dialog:visible')
    expect(manager.locator('.suborder-management-table')).to_contain_text('合同.docx')
    expect(page.get_by_role('dialog', name='编辑子订单', exact=True)).to_have_count(0)
    expect(manager).not_to_contain_text('不导入.pdf')
    grid = manager.locator('.suborder-statistics-grid')
    field = grid.get_by_label(ORDER + '.001.001 我司统计', exact=True)
    metric = grid.get_by_label('我司统计统计口径', exact=True)
    initial_metric = 'words' if mode == 'full' else 'pages'
    expect(grid.get_by_label(ORDER + '.001.001 我司统计统计口径', exact=True)).to_have_value(initial_metric)
    expect(metric).to_have_value(initial_metric)
    expect(field).to_have_value(str(values[initial_metric]))
    if shots:
        page.mouse.move(0, 0)
        expect(page.locator('.el-message:visible')).to_have_count(0, timeout=8000)
    if shots and not supplement_only:
        manager.screenshot(path=shots / 'translation-batch-manager.png', animations='disabled')
    metric.select_option('documents')
    expect(field).to_have_value('1')
    expect(grid.get_by_label(ORDER + '.001 我司统计', exact=True)).to_have_value('')
    for key in ['pages', 'words', 'foreign_words']:
        metric.select_option(key)
        expect(field).to_have_value(str(values.get(key, '')))
    manager.get_by_role('button', name='关闭窗口', exact=True).click()
    expect(manager).not_to_be_visible()
    expect(tab).to_have_class(re.compile(r'\bis-disabled\b'))
    expect(editor.locator('[data-field-key="sourceFileName"] input:visible')).to_have_value('客户资料')
    expect(special).to_have_value('保留这条未保存的要求')
    editor.get_by_role('tab', name='补充子订单', exact=True).click()
    supplement = editor.get_by_role('tabpanel', name='补充子订单', exact=True)
    expect(supplement.get_by_role('button', name='小量新增', exact=True)).to_be_visible()
    expect(supplement.get_by_text('本次按目录导入的子订单已保存，请点击“子订单管理”核对文件和工作量。')).to_be_visible()
    expect(supplement).not_to_contain_text('合同.docx')
    expect(supplement).not_to_contain_text(ORDER + '.001')
    if shots:
        page.mouse.move(0, 0)
        box = editor.bounding_box()
        top = tab.bounding_box()['y'] - 12
        bottom = supplement.locator('.sub-order-table').bounding_box()['y']
        page.screenshot(path=shots / 'translation-supplement-after-import.png', animations='disabled',
                        clip={'x': box['x'], 'y': top, 'width': box['width'], 'height': bottom - top})
    verify_small_order(page, supplement, editor_tabs=True, shots=shots)
    supplement.get_by_role('button', name='子订单管理', exact=True).click()
    expect(manager.locator('.suborder-management-table')).to_contain_text('合同.docx')
    verify_small_order(page, manager)
    assert len(imports) == 1 and not errors, (imports, errors)
    context.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--help-shots', nargs='?', const='all', choices=['all', 'supplement'],
                        help='使用模拟数据更新帮助截图，指定 supplement 仅更新补充子订单和小量新增')
    selection = parser.parse_args().help_shots
    shots_dir = None
    if selection:
        shots_dir = Path(__file__).resolve().parents[1] / 'frontend/public/help/20261212'
        shots_dir.mkdir(parents=True, exist_ok=True)
    page_html = project_page()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        for source, extraction in [('local', 'full'), ('unc', 'full'), ('unc', 'pages_only')]:
            verify(browser, page_html, source, extraction, shots_dir if source == 'local' else None,
                   supplement_only=selection == 'supplement')
            print(f'PASS: existing project, {source} {extraction}, counts and suborder navigation, mocked APIs', flush=True)
        browser.close()
